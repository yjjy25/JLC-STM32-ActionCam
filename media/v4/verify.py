"""Decode the delivered MP4, compare EDA window edges, captions, and narration.
Runs entirely locally. Missing reference audio is regenerated from the included speech clips.
"""

import argparse
import hashlib
import itertools
import json
import os
import re
import subprocess as sp
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "build/v4/deps"))

import av
import cv2
import numpy as np
from film import (
    BMONO,
    BOLD,
    CAP,
    FF,
    FPS,
    MEDIA,
    MINT,
    NAME,
    ROOT,
    TOTAL,
    WHITE,
    B,
    S,
    data,
    fit_asset,
    foot,
    measured,
    tx,
)
from PIL import Image
from scipy import signal
from scipy.io import wavfile
from soundtrack import read, tc


def shasum(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()


def secs(v):
    return round(float(v), 5)


def meter(p):
    proc = sp.run(
        [
            FF,
            "-hide_banner",
            "-nostats",
            "-i",
            str(p),
            "-vn",
            "-af",
            "loudnorm=I=-16:TP=-1.5:LRA=8:print_format=json",
            "-f",
            "null",
            "-",
        ],
        stdout=sp.DEVNULL,
        stderr=sp.PIPE,
        check=True,
    )
    r = json.loads(re.findall(r'\{[^{}]*"input_i"[^{}]*\}', proc.stderr.decode("utf8"))[-1])
    return {k[6:]: float(v) for k, v in r.items() if k.startswith("input_")}


def check_audio(path):
    raw = sp.check_output(
        [FF, "-v", "error", "-xerror", "-i", str(path), "-map", "0:a:0", "-f", "f32le", "-"]
    )
    samples = TOTAL * 1600
    stereo = np.frombuffer(raw, "<f4").reshape(-1, 2)
    trim = len(stereo) - samples
    assert 0 <= trim < 1024, trim
    stereo = stereo[:samples]
    audio = stereo.mean(axis=1)
    rate, v = wavfile.read(B / "voice.wav")
    assert rate == 48000 and len(audio) == len(v)
    voice_only = HERE / "voice-only.m4a"
    with av.open(str(voice_only)) as c:
        assert len(c.streams.audio) == 1 and not c.streams.video
        a = c.streams.audio[0]
        assert a.start_time == 0 and a.duration * a.time_base * 48000 == samples
        assert a.name == "aac" and a.codec_context.sample_rate == 48000
    clean = read(voice_only)
    assert 0 <= len(clean) - samples < 1024
    rows = []
    for i, d in enumerate(data["scenes"]):
        loc = d["start"] * 1600
        n = d["samples"]
        gap = loc - (0 if not rows else rows[-1]["sample0"] + rows[-1]["length"])
        assert gap > 0
        # Cross-check against the actual AAC data, including the start and end of each TTS clip.
        part = v[loc : loc + n]
        decoded = audio[loc : loc + n]
        p = signal.correlate(decoded, part, mode="full", method="fft")
        delta = int(np.argmax(p) - n + 1)
        sim = float(np.corrcoef(decoded, part)[0, 1])
        solo = float(np.corrcoef(clean[loc : loc + n], part)[0, 1])
        assert solo > 0.98, (d["name"], solo)
        active = np.where(np.abs(part) > 0.015)[0]
        head = active[0]
        tail = active[-1]
        ends = [
            float(np.corrcoef(decoded[sel], part[sel])[0, 1])
            for sel in (slice(head, head + 13000), slice(tail - 13000, tail))
        ]
        assert abs(delta) < 96 and sim > 0.92 and min(ends) > 0.80, (d["name"], sim, delta, ends)
        rows.append(
            {
                "clip": d["name"],
                "sample0": loc,
                "length": n,
                "gap_ms": round(gap / 48, 2),
                "lag_samples": delta,
                "match": round(sim, 5),
                "voice_only_match": round(solo, 5),
                "edge_match": round(min(ends), 5),
            }
        )
    levels = meter(path)
    bed = meter(B / "bed.wav")
    vo = meter(voice_only)
    assert -17 <= levels["i"] <= -15 and levels["tp"] < -1 and vo["i"] - bed["i"] >= 14
    assert abs(stereo).max() < 1 and np.isfinite(stereo).all()
    assert len(stereo) - rows[-1]["sample0"] - rows[-1]["length"] > 24000
    report = {
        "stereo_samples": samples,
        "aac_tail_padding": trim,
        "integrated_lufs": levels["i"],
        "true_peak_dbtp": levels["tp"],
        "lra_lu": levels["lra"],
        "voice_lufs": vo["i"],
        "bed_lufs": bed["i"],
        "minimum_gap_ms": min(r["gap_ms"] for r in rows[1:]),
        "maximum_abs_lag_samples": max(abs(r["lag_samples"]) for r in rows),
        "minimum_match": min(r["match"] for r in rows),
        "minimum_voice_only_match": min(r["voice_only_match"] for r in rows),
        "tail_ms": round((samples - rows[-1]["sample0"] - rows[-1]["length"]) / 48, 2),
    }
    print("Audio", report, flush=True)
    return {**report, "clips": rows}


def luma(pic):
    a = np.asarray(pic, dtype="float32")
    return np.rint(
        16 + 219 / 255 * (a[:, :, 0] * 0.2126 + a[:, :, 1] * 0.7152 + a[:, :, 2] * 0.0722)
    ).astype("uint8")


def capture_ranges():
    """Expected zero-based, end-exclusive cuts, independent of the compositor."""
    split = S["size"]["in"] + 78
    windows = {
        "3D-quarter": (S["idea"]["in"] + 72, S["idea"]["out"]),
        "P1": (S["tree"]["in"], S["tree"]["out"]),
        "P2": (S["mcu"]["in"], S["mcu"]["out"]),
        "P3": (S["periph"]["in"], S["periph"]["out"]),
        "PCB": (S["size"]["in"], split),
        "3D-top": (split, S["size"]["out"]),
        "PCB-DRC": (S["drc"]["in"], S["drc"]["out"]),
        "3D-rear": (S["faces"]["in"], S["faces"]["in"] + 53),
    }
    start = S["routes"]["in"]
    cuts = [
        S["rats"]["in"],
        S["power"]["in"],
        start,
        start + 37,
        start + 72,
        start + 114,
        S["routes"]["out"],
    ]
    assert [s["ratlines"] for s in measured["stages"]] == [217, 51, 36, 25, 12, 0]
    stages = {
        s["stage"]: cut for s, cut in zip(measured["stages"], itertools.pairwise(cuts), strict=True)
    }
    return windows, stages


def capture_references():
    windows, stages = capture_ranges()
    frames = {}
    refs = {}
    for tag, (first, stop) in (windows | stages).items():
        if tag in windows:
            p = CAP / (tag + "-window.png")
            dims = (2556, 1443)
            x, y, w, h = 70, 12, 1780, 938
        else:
            p = CAP / "stages" / (tag + ".png")
            dims = (1480, 1220)
            x, y, w, h = 65, 35, 1093, 901
        with Image.open(p) as src:
            assert src.size == dims, (tag, src.size)
        image = luma(fit_asset(p, w, h))
        refs[tag] = (x + (w - image.shape[1]) // 2, y + (h - image.shape[0]) // 2, image)
        assert 0 <= first < stop <= TOTAL
        for j in range(first, stop):
            assert j not in frames
            frames[j] = tag
    # Only a few traces change between adjacent late PCB revisions. Inspect
    # these pixels separately so an accidentally repeated stage cannot pass.
    later = np.stack([refs[k][2] for k in list(stages)[1:]])
    changed = np.nonzero(np.ptp(later, axis=0) > 24)
    assert changed[0].size > 0
    traces = {k: refs[k][2][changed] for k in stages}
    return frames, refs, changed, traces


def capture_error(yy, tag, ref, changed, traces, frame):
    x, y, image = ref
    h, w = image.shape
    actual = yy[y : y + h, x : x + w]
    diff = cv2.absdiff(image, actual)
    errors = [
        float(cv2.mean(part)[0])
        for part in (diff, diff[:44], diff[-32:], diff[:, :45], diff[:, -46:])
    ]
    assert max(errors) < 5.5, (frame, tag, errors)
    if tag in traces:
        sample = actual[changed]
        distances = {k: cv2.norm(sample, v, cv2.NORM_L1) for k, v in traces.items()}
        assert min(distances, key=distances.get) == tag, (frame, tag, distances)
    return errors


def check_video(path, subs, preview):
    c = av.open(path.as_posix())
    assert len(c.streams.video) == len(c.streams.audio) == 1
    v = c.streams.video[0]
    a = c.streams.audio[0]
    assert (v.codec_context.width, v.codec_context.height, v.name, a.name) == (
        1920,
        1080,
        "h264",
        "aac",
    )
    assert v.average_rate == FPS and v.codec_context.pix_fmt == "yuv420p"
    codec = v.codec_context
    assert (codec.color_primaries, codec.color_trc, codec.colorspace, codec.color_range) == (
        1,
        1,
        1,
        1,
    )
    assert a.codec_context.profile == "LC"
    assert a.codec_context.sample_rate == 48000 and a.codec_context.layout.name == "stereo"
    assert (
        v.start_time == a.start_time == 0
        and abs(float(v.duration * v.time_base) - TOTAL / FPS) < 1e-5
    )
    assert abs(float(a.duration * a.time_base) - TOTAL / FPS) < 1e-5
    assert c.duration == round(TOTAL / FPS * 1000000)
    chapters = c.chapters() if callable(c.chapters) else c.chapters
    assert len(chapters) == 10 and all(
        i["end"] == j["start"] for i, j in itertools.pairwise(chapters)
    )
    assert chapters[-1]["end"] * chapters[-1]["time_base"] * FPS == TOTAL
    ch = [
        {"start_s": secs(t["start"] * t["time_base"]), "title": t["metadata"]["title"]}
        for t in chapters
    ]
    assert [i["start_s"] for i in ch] == [
        secs(S[n]["in"] / FPS)
        for n in (
            "inspire",
            "tree",
            "mcu",
            "periph",
            "size",
            "drc",
            "nets",
            "firmware",
            "card",
            "tray",
        )
    ]
    blocks = re.split(r"\n\s*\n", subs.read_text("utf-8-sig").strip())
    assert len(blocks) == len(data["subtitles"])
    caption_box = (320, 977, 1600, 1056)
    check = [None] * TOTAL
    blank = Image.new("RGB", (1920, 1080))
    foot(blank, 0, "", "")
    blank = luma(blank.crop(caption_box))
    for i, (txt, d) in enumerate(zip(blocks, data["subtitles"])):
        assert txt.splitlines() == [str(i + 1), f"{tc(d['start'])} --> {tc(d['end'])}", d["text"]]
        pic = Image.new("RGB", (1920, 1080))
        foot(pic, d["start"], "", "")
        target = luma(pic.crop(caption_box))
        assert target.max() > 190 and d["end"] - d["start"] >= 30
        for j in range(d["start"], d["end"]):
            assert check[j] is None
            check[j] = target
    frames, refs, changed, traces = capture_references()
    errors = {tag: [] for tag in refs}
    picks = [
        (1.37, "自制骑行相机"),
        (10.8, "P1  电源"),
        (28.43, "P2  主控引脚"),
        (37.83, "P3  影像与存储"),
        (54.41, "PCB  器件布局"),
        (64.43, "PCB  飞线清零"),
        (67.43, "DRC  设计规则"),
        (72.23, "三维预览  正反面"),
        (80.16, "制造资料"),
        (92.55, "合成图卡回放"),
        (100.1, "虚拟卡分段"),
        (106.73, "托架与量规"),
    ]
    shots = {round(t * FPS): (i, title) for i, (t, title) in enumerate(picks)}
    contact = Image.new("RGB", (1920, 4 * 407 + 10), "#07131E")
    v.codec_context.thread_type = "AUTO"
    v.codec_context.thread_count = 5
    count = 0
    highest = 0
    minstd = 1e9
    bottom_error = 0
    for j, f in enumerate(c.decode(v)):
        assert f.pts * f.time_base * FPS == j, (j, f.pts)
        yy = np.frombuffer(f.planes[0], np.uint8).reshape(-1, f.planes[0].line_size)[:1080, :1920]
        contrast = float(yy[:955:9, ::9].std())
        minstd = min(minstd, contrast)
        assert contrast > 14, (j, contrast)
        tgt = check[j] if check[j] is not None else blank
        err = cv2.absdiff(yy[977:1056, 320:1600], tgt)
        mae = err.mean()
        bottom_error = max(bottom_error, mae)
        assert mae < 2.5, (j, mae)
        if check[j] is not None:
            high = err[tgt > 172].mean()
            assert high < 8, (j, high)
            highest = max(highest, high)
        if j in frames:
            tag = frames[j]
            errors[tag].append(capture_error(yy, tag, refs[tag], changed, traces, j))
        if j in shots:
            i, title = shots[j]
            x = 640 * (i % 3) + 8
            y = 407 * (i // 3) + 7
            thumb = f.to_image().resize((624, 351), Image.Resampling.LANCZOS)
            contact.paste(thumb, (x, y))
            tx(contact, x + 10, y + 373, tc(j)[3:8], 22, MINT, BMONO)
            tx(contact, x + 108, y + 373, title, 23, WHITE, BOLD)
        count += 1
    assert count == TOTAL == v.frames and sum(map(len, errors.values())) == len(frames)
    c.close()
    captures = {}
    for tag, rows in errors.items():
        maxima = [round(float(x), 3) for x in np.max(rows, axis=0)]
        captures[tag] = {"frames": len(rows), "max_mae_all_top_bottom_left_right": maxima}
        print(tag, len(rows), "frames", maxima, flush=True)
    contact.save(preview, "JPEG", quality=93, subsampling=0)
    return {
        "duration_s": TOTAL / FPS,
        "decoded_frames": count,
        "monotonic_pts": True,
        "frame_rate": FPS,
        "resolution": [1920, 1080],
        "codec": "H.264 / yuv420p",
        "color": "BT.709 / limited range",
        "audio": "AAC-LC / stereo / 48000",
        "min_luma_sd": round(minstd, 2),
        "subtitles": len(blocks),
        "max_caption_mae": round(float(bottom_error), 3),
        "max_caption_ink_mae": round(float(highest), 3),
        "window_frames_checked": sum(len(rows) for k, rows in errors.items() if k not in traces),
        "routing_frames_checked": sum(len(errors[k]) for k in traces),
        "captures": captures,
        "chapters": ch,
    }


def main():
    if not __debug__:
        raise SystemExit("Run without -O to keep verification active.")
    os.chdir(ROOT)
    opt = argparse.ArgumentParser()
    opt.add_argument("path", nargs="?", type=Path, default=MEDIA / (NAME + ".mp4"))
    opt.add_argument("--report", type=Path, default=B / "verification.json")
    opt.add_argument("--preview", type=Path, default=B / "preview.jpg")
    args = opt.parse_args()
    if not all((B / p).is_file() for p in ["voice.wav", "bed.wav"]):
        from soundtrack import main as synthesize

        synthesize(publish=False)
    srt = MEDIA / (NAME + ".srt")
    path = args.path
    head = path.read_bytes()
    assert 0 < head.index(b"moov") < head.index(b"mdat")
    reports = {
        "sha256": {NAME + ".mp4": shasum(path), srt.name: shasum(srt)},
        "size_bytes": path.stat().st_size,
    }
    reports["video"] = check_video(path, srt, args.preview)
    reports["audio"] = check_audio(path)
    args.report.write_text(
        json.dumps(reports, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(
        "PASS",
        reports["video"]["decoded_frames"],
        "frames,",
        reports["video"]["subtitles"],
        "captions",
    )


if __name__ == "__main__":
    main()
