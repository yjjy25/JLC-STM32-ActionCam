"""TRAIL 407 / R1. Offline speech editing and original score at 48 kHz.
Needs the cached Xiaoxiao clips, NumPy, SciPy and imageio-ffmpeg.
"""

import json
import math
import subprocess as sp
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
MEDIA = HERE.parent
ROOT = MEDIA.parent
B = ROOT / "build/v4"
B.mkdir(parents=True, exist_ok=True)
sys.path.insert(0, str(B / "deps"))
import itertools

import imageio_ffmpeg as iff
import numpy as np
from scipy import ndimage, signal
from scipy.io import wavfile

S = 48000
FPS = 30
SPF = S // FPS
FF = iff.get_ffmpeg_exe()
BASE = "TRAIL407-R1-camera-v4"
# A word boundary, not a nominal scene duration, determines each subtitle split.
CUTS = {
    "idea": [("能把", "能")],
    "pins": [("主控", "主控")],
    "supply": [("右边", "右边")],
    "data": [("拍照", "拍照")],
    "size": [("卡座", "卡座")],
    "routes": [("再接", "再")],
    "chart": [("取景", "取景")],
    "card": [("前 600", "前")],
    "fault": [("模拟拔卡", "模拟", 1)],
    "tray": [("电池", "电池")],
    "end": [("拿到", "拿到"), ("限流", "限流")],
}


def gain(db):
    return 10 ** (db / 20.0)


def db(a):
    return 20 * np.log10(np.maximum(1.0e-10, a))


def read(name):
    return np.frombuffer(
        sp.check_output(
            [FF, "-v", "error", "-i", str(name), "-ar", str(S), "-ac", "1", "-f", "f32le", "pipe:1"]
        ),
        "<f4",
    ).copy()


def loud(x, stereo=True):
    # ITU-R BS.1770 at 48 kHz. Stereo center speech is carried on both channels.
    sos = np.array(
        [
            [
                1.53512485958697,
                -2.69169618940638,
                1.19839281085285,
                1.0,
                -1.69065929318241,
                0.73248077421585,
            ],
            [1.0, -2.0, 1.0, 1.0, -1.99004745483398, 0.99007225036621],
        ]
    )
    w = signal.sosfilt(sos, x, axis=0) ** 2
    if w.ndim > 1:
        w = w.sum(axis=1)
    elif stereo:
        w *= 2
    stride = S // 10
    en = np.cumsum(np.r_[0.0, w])
    blocks = (en[stride * 4 :: stride] - en[: -stride * 4 : stride]) / (4 * stride)
    blocks = blocks[blocks > 10 ** ((-70 + 0.691) / 10)]
    blocks = blocks[blocks > 0.1 * blocks.mean()]
    return float(-0.691 + 10 * np.log10(blocks.mean()))


def tc(frame):
    ms = round(frame * 1000 / FPS)
    s, ms = divmod(ms, 1000)
    m, s = divmod(s, 60)
    return f"{m // 60:02d}:{m % 60:02d}:{s:02d},{ms:03d}"


def ceiling(x, peak):
    # Shared gain per sample for mono-compatible stereo. Attack looks ahead 6 ms.
    p = np.abs(x)
    if p.ndim == 2:
        p = p.max(axis=1)
    env = ndimage.maximum_filter1d(p, 2 * round(0.006 * S) + 1)
    req = np.maximum(0, db(env) - peak)
    release = np.exp(-1 / (0.049 * S))
    # A short hold followed by a longer, smooth release.
    slow = ndimage.maximum_filter1d(req, 2 * round(0.033 * S) + 1, origin=round(0.033 * S))
    smooth = signal.lfilter([1 - release], [1, -release], slow)
    atten = ndimage.uniform_filter1d(np.maximum(req, smooth), round(0.007 * S))
    a = gain(-atten).astype("float32")
    return x * (a if x.ndim == 1 else a[:, None])


def sequence(publish=True):
    talk = []
    cues = []
    f = 13
    acts = json.loads((HERE / "narration.json").read_bytes())
    for k, item in enumerate(acts):
        name, caption = item[:2]
        p = HERE / "voice" / name
        tokens = json.loads(p.with_suffix(".json").read_bytes())
        x = read(p.with_suffix(".mp3"))
        sig = np.flatnonzero(np.abs(x) > 0.0035)
        l = max(0, sig[0] - round(0.046 * S))
        r = min(len(x), sig[-1] + round(0.066 * S))
        x = x[l:r]
        x = signal.sosfilt(signal.butter(2, 75, "highpass", fs=S, output="sos"), x).astype("float32")
        # Tame the sibilant band only when high-frequency energy is strong.
        hi = signal.sosfilt(signal.butter(2, 5400, "highpass", fs=S, output="sos"), x)
        high = np.sqrt(np.maximum(0, ndimage.uniform_filter1d(hi**2, 900)))
        level = np.sqrt(np.maximum(1e-9, ndimage.uniform_filter1d(x.astype("float64") ** 2, 900)))
        x -= hi * (np.clip((high / level - 0.28) * 0.63, 0, 0.39) * np.clip(high / 0.014, 0, 1))
        env = ndimage.maximum_filter1d(abs(x), 1921)
        comp = ndimage.uniform_filter1d(np.maximum(db(env) + 12, 0), 1681)
        x *= gain(-0.26 * comp)
        x[:480] *= np.linspace(0, 1, 480)
        x[-900:] *= np.linspace(1, 0, 900)
        x *= gain(-15.75 - loud(x))
        x = ceiling(x, -2.6)
        n = math.ceil(len(x) / SPF)
        talk.append((f, x))
        gap = (
            10
            if name in ["idea", "open", "pins", "keys", "drc", "fab", "fault", "routes", "tray"]
            else 8
        )
        if name == "end":
            gap = 27
        event = {
            "name": name,
            "start": f,
            "end": f + n,
            "samples": len(x),
            "caption": caption,
            "level": round(loud(x), 2),
        }
        acts[k] = event
        parts = [(f - 2, 0)]
        for split in CUTS.get(name, []):
            first, word = split[:2]
            i = [j for j, w in enumerate(tokens) if w["text"] == word][split[2] if len(split) > 2 else 0]
            t = (
                tokens[i]["offset"] + tokens[i - 1]["offset"] + tokens[i - 1]["duration"]
            ) / 2.0e7 - l / S
            parts.append((int(f + round(t * FPS)), caption.index(first)))
        parts.append((f + n + 3, len(caption)))
        for a, bnd in itertools.pairwise(parts):
            sub = caption[a[1] : bnd[1]].strip().rstrip("，")
            assert bnd[0] - a[0] >= 31, (name, a, bnd)
            cues.append({"start": a[0], "end": bnd[0], "text": sub})
        f += n + gap
    total = f
    assert total <= 120 * FPS and 90 * FPS <= total, total
    y = np.zeros(total * SPF, "float32")
    tail = -1
    for f, x in talk:
        assert f * SPF > tail
        tail = f * SPF + len(x)
        y[f * SPF : tail] = x
    for i, v in enumerate(acts):
        v["in"] = 0 if not i else (acts[i - 1]["end"] + v["start"]) // 2
        if i:
            acts[i - 1]["out"] = v["in"]
    acts[-1]["out"] = total
    assert all(x["end"] <= y["start"] for x, y in itertools.pairwise(cues))
    if publish:
        (MEDIA / (BASE + ".srt")).write_text(
            "\n\n".join(
                f"{i + 1}\n{tc(s['start'])} --> {tc(s['end'])}\n{s['text']}" for i, s in enumerate(cues)
            )
            + "\n",
            encoding="utf-8",
        )
    doc = {
        "rate": FPS,
        "sampleRate": S,
        "total": total,
        "voice": "zh-CN-XiaoxiaoNeural",
        "rateChange": "+2%",
        "scenes": acts,
        "subtitles": cues,
    }
    if publish:
        (HERE / "timeline.json").write_text(
            json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
        )
    print(
        "frames",
        total,
        "sec",
        total / FPS,
        "cues",
        len(cues),
        "min gap ms",
        min((b[0] - a[0]) * 1000 / FPS - len(a[1]) * 1000 / S for a, b in itertools.pairwise(talk)),
        flush=True,
    )
    for s in acts:
        print(s["name"], round(s["in"] / FPS, 2), round((s["out"] - s["in"]) / FPS, 2), s["level"])
    return y, doc


def score(length):
    """Original D major instrumental. No recorded loops or third-party samples."""
    sr = S
    rng = np.random.default_rng(407)
    z = np.zeros((length, 2), dtype="float32")
    # 56 bars with a two-second resolution under the closing shot.
    beat = (length / S - 0.35) / (56 * 4 + 2)
    tau = np.pi * 2

    def hz(note):
        return 440 * 2 ** ((note - 69) / 12)

    def wave(dur):
        return np.arange(round(dur * sr)) / sr

    def env(t, a, d, release=0.1):
        return (1 - np.exp(-t / a)) * np.exp(-t / d) * np.clip((t[-1] - t) / release, 0, 1) ** 1.7

    def add(b, x, amp, pan=0):
        start = round((0.09 + b * beat) * sr)
        if start >= length:
            return
        n = min(len(x), length - start)
        aa = x[:n].astype("float32") * amp
        z[start : start + n, 0] += aa * math.sqrt(1 - pan)
        z[start : start + n, 1] += aa * math.sqrt(1 + pan)

    def key(b, n, dur, amp, p=0, soft=False):
        t = wave(dur * beat + 0.22)
        w = t * tau * hz(n)
        bend = np.sin(2.003 * w + 0.17) * np.exp(-t / 0.128) * (0.23 if soft else 0.48)
        x = (
            0.66 * np.sin(w + bend)
            + 0.22 * np.sin(0.999 * w + bend)
            + 0.12 * np.sin(1.999 * w + 0.08) * np.exp(-t / 0.22)
        )
        x += 0.026 * np.sin(w * 3.007) * np.exp(-t / 0.052)
        add(b, x * env(t, 0.014 if soft else 0.004, 0.96 if soft else 0.48, 0.21), amp, p)

    def pick(b, n, amp, p):
        t = wave(0.74)
        w = tau * hz(n) * t
        x = (
            np.sin(w)
            + 0.3 * np.sin(2.002 * w) * np.exp(-14 * t)
            + 0.15 * np.sin(3.003 * w + 0.14) * np.exp(-17 * t)
        )
        add(b, x * env(t, 0.003, 0.20), amp, p)

    def bass(b, n, dur, amp):
        t = wave(dur * beat)
        w = tau * hz(n) * (t + 0.00048 * (1 - np.exp(-100 * t)))
        x = (
            np.sin(w)
            + 0.33 * np.sin(2 * w + 0.1) * np.exp(-1.9 * t)
            + 0.18 * np.sin(3 * w) * np.exp(-6 * t)
        )
        add(b, x * env(t, 0.008, 0.45, 0.06), amp)

    def drum(b, which, amp, p=0):
        t = wave(0.34 if which == "bd" else 0.18)
        if which == "bd":
            x = np.sin(tau * (55 * t + 0.85 * (1 - np.exp(-70 * t)))) * env(t, 0.002, 0.084)
            x += 0.12 * np.sin(tau * 119 * t) * env(t, 0.001, 0.013)
        else:
            noise = rng.standard_normal(len(t))
            freq = {"sd": [900, 5200], "sh": [6900, 11500], "rim": [600, 2500]}[which]
            d = {"sd": 0.049, "sh": 0.028, "rim": 0.026}[which]
            x = signal.sosfilt(signal.butter(2, freq, "bandpass", fs=S, output="sos"), noise) * env(
                t, 0.002, d
            )
            if which == "sd":
                x += 0.33 * np.sin(195 * tau * t) * env(t, 0.002, 0.042)
            if which == "rim":
                x += 0.2 * np.sin(402 * tau * t) * env(t, 0.001, 0.022)
        add(b, x, amp, p)

    # bass note, voicing and responding melody
    chords = [
        (38, [54, 57, 61, 64], [69, 73, 76, 73]),
        (33, [52, 57, 59, 61], [69, 71, 73, 71]),
        (35, [54, 57, 62, 66], [69, 66, 74, 73]),
        (31, [50, 54, 59, 62], [71, 69, 66, 62]),
        (38, [52, 54, 57, 61], [66, 69, 73, 76]),
        (42, [52, 57, 61, 64], [76, 73, 69, 66]),
        (31, [54, 57, 59, 62], [67, 71, 74, 69]),
        (33, [52, 55, 59, 62], [71, 69, 64, 61]),
    ]
    for bar in range(56):
        b = bar * 4
        section = bar // 8
        k, r, mel = chords[bar % 8]
        if section in (2, 4) and bar % 8 < 4:
            k, r, mel = chords[[2, 3, 0, 1][bar % 4]]
        if bar == 55:
            k, r, mel = chords[0]
        airy = bar in (0, 1, 8, 15, 31, 38, 46, 51, 54, 55)
        for i, n in enumerate(r):
            key(
                b + i * 0.025,
                n,
                2.8 if airy else 1.35,
                0.120 if i < 2 else 0.095,
                (-0.28, -0.07, 0.1, 0.32)[i],
                True,
            )
            if not airy:
                key(b + 2.52 + i * 0.018, n, 1.18, 0.076, (-0.2, 0.02, 0.18, 0.31)[i], True)
        bass(b, k, 2.2 if airy else 1.33, 0.44)
        if not airy:
            bass(b + 1.53, k + 12, 0.42, 0.18)
            bass(b + 2.52, k, 0.91, 0.32)
            if bar % 2:
                bass(b + 3.52, k + 7, 0.42, 0.21)
        if not airy and bar < 54:
            for off, level in [(0, 0.42), (2 if bar % 2 == 0 else 2.53, 0.33)]:
                drum(b + off, "bd", level)
            for off in (1.01, 3.01):
                drum(b + off, "sd" if section in (1, 2, 3, 5) else "rim", 0.205)
            for i in range(8):
                if i % 2 == 0 and section in (0, 4):
                    continue
                drum(
                    b + i * 0.5 + 0.028 * (i % 2), "sh", rng.uniform(0.041, 0.084), (-0.28, 0.26)[i % 2]
                )
        if airy or bar % 4 == 0:
            for i, o in enumerate([0.03, 0.78, 1.55, 2.54] if bar % 2 == 0 else [0.5, 1.52, 2, 3.07]):
                if bar >= 54 and i > 1:
                    continue
                key(b + o, mel[i], 0.95, 0.092 if airy else 0.061, (-0.24, 0.25)[i % 2])
        elif bar % 4 in (1, 2, 3):
            steps = [0.53, 1.79, 2.18, 3.53] if section != 4 else [1.53, 2.54]
            for i, o in enumerate(steps):
                pick(b + o, r[(i + bar) % 4] + 12, 0.066 * rng.uniform(0.8, 1.12), (-0.42, 0.32)[i % 2])
        if bar % 8 == 7 and bar < 52:
            for j in range(3):
                drum(b + 3.25 + j * 0.246, "rim", 0.067 + 0.018 * j, (-0.29, 0.1, 0.24)[j])
    for i, n in enumerate((50, 57, 61, 64, 69)):
        key(224 + 0.05 * i, n, 2.4, 0.115, (-0.28 + i * 0.14), True)
    bass(224, 38, 2.3, 0.36)
    for delay, amp in [(0.375 * beat, 0.107), (0.75 * beat, 0.074), (0.42, 0.041)]:
        offset = round(delay * sr)
        z[offset:] += z[:-offset, ::-1] * amp
    z = signal.sosfilt(signal.butter(2, 37, "highpass", fs=S, output="sos"), z, axis=0).astype("float32")
    z[: int(S * 0.14)] *= np.linspace(0, 1, int(S * 0.14))[:, None]
    z[-int(S * 1.12) :] *= np.cos(np.linspace(0, np.pi / 2, int(S * 1.12)))[:, None] ** 1.5
    return z


def main(publish=True):
    if not __debug__:
        raise SystemExit("Run without -O to keep timing validation active.")
    voice, doc = sequence(publish)
    if not publish:
        assert doc == json.loads((HERE / "timeline.json").read_bytes()), (
            "Rebuilt timeline differs from the stored edit"
        )
    song = score(len(voice))
    song *= gain(-32.25 - loud(song))
    # Look ahead and hold under speech. Brief pauses stay quiet.
    active = ndimage.maximum_filter1d(abs(voice), round(0.30 * S))
    duck = ndimage.uniform_filter1d(np.clip(active / 0.043, 0, 1), round(0.22 * S))
    bed = song * gain(3.2 - 4.3 * duck[:, None])
    mix = voice[:, None] + bed
    mix = ceiling(mix * gain(-16 - loud(mix)), -1.95)
    print("VO", loud(voice), "Bed", loud(bed), "mix", loud(mix), "peak", db(abs(mix).max()))
    for name, x in (("mix", mix), ("bed", bed), ("voice", voice)):
        wavfile.write(B / (name + ".wav"), S, x.astype("float32"))
    if not publish:
        return
    sp.run(
        [
            FF,
            "-y",
            "-v",
            "error",
            "-i",
            str(B / "voice.wav"),
            "-af",
            "pan=stereo|c0=c0|c1=c0",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-movflags",
            "+faststart",
            str(HERE / "voice-only.m4a"),
        ],
        check=True,
    )


if __name__ == "__main__":
    main("--stems-only" not in sys.argv)
