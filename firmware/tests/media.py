"""Generate a moving chart, record it with the target C code, decode and compare."""
from __future__ import annotations
import shutil
import struct
import subprocess
import os
from pathlib import Path
import cv2
import numpy as np

FW = Path(__file__).resolve().parents[1]
OUT = FW / "build" / "host"
N, MS = 75, 7508  # deliberately non-integral frame rate


def chart(i):
    canvas = np.full((240, 320, 3), (38, 30, 20), np.uint8)
    colors = [(238, 242, 242), (37, 202, 251), (209, 219, 24), (97, 205, 58),
              (188, 68, 219), (64, 59, 247), (225, 88, 40)]
    for k, color in enumerate(colors):
        canvas[47:138, 13+42*k:55+42*k] = color
    for k in range(12):
        canvas[142:159, 13+k*24:37+k*24] = 21*k
    cv2.line(canvas, (13, 183), (306, 183), (78, 79, 60), 1)
    cv2.circle(canvas, (20 + int(139*(1-np.cos(2*np.pi*i/N))), 183),
               10, (95, 221, 253), -1, cv2.LINE_AA)
    for s, xy, sc in [("TRAIL 407   /   SYNTHETIC", (12, 28), .58),
                      (f"TEST  {i+1:02d}/{N:02d}       320 x 240", (13, 222), .55)]:
        cv2.putText(canvas, s, xy, cv2.FONT_HERSHEY_SIMPLEX, sc, (239, 244, 236), 1, cv2.LINE_AA)
    ok, jpeg = cv2.imencode(".jpg", canvas, [cv2.IMWRITE_JPEG_QUALITY, 84])
    assert ok
    return jpeg.tobytes()


def inspect(path, frames):
    data = path.read_bytes()
    u = lambda p: struct.unpack_from("<I", data, p)[0]
    assert data[:4] == b"RIFF" and u(4) == len(data) - 8 and data[8:12] == b"AVI "
    assert u(44) == 16 and u(48) == u(140) == N and u(56) == 1
    assert (u(64), u(68)) == (320, 240) and u(128)*N*1000 == u(132)*MS
    assert abs(u(32) - 1000*MS/N) <= .5 and u(60) == max(map(len, frames))
    assert data[220:224] == b"movi"
    idx = 220 + u(216)
    assert data[idx:idx+4] == b"idx1" and u(idx+4) == N*16 and len(data) == idx+8+16*N
    pos = 224
    odd = 0
    for k, jpg in enumerate(frames):
        header = struct.unpack_from("<4sIII", data, idx+8+16*k)
        assert header == (b"00dc", 0x10, pos-220, len(jpg))
        assert data[pos:pos+4] == b"00dc" and u(pos+4) == len(jpg)
        assert data[pos+8:pos+8+len(jpg)] == jpg
        pos += 8+len(jpg)
        if len(jpg) % 2:
            assert data[pos] == 0
            pos += 1
            odd += 1
    assert pos == idx and 0 < odd < N
    # Pixel comparison guards against missing, truncated or reordered frames.
    video = cv2.VideoCapture(str(path))
    assert video.isOpened() and abs(video.get(cv2.CAP_PROP_FPS) - N*1000/MS) < .005
    errors = []
    for jpg in frames:
        ok, decoded = video.read()
        ref = cv2.imdecode(np.frombuffer(jpg, np.uint8), cv2.IMREAD_COLOR)
        assert ok and decoded.shape == ref.shape == (240, 320, 3)
        errors.append(float(np.mean(cv2.absdiff(decoded, ref))))
    assert not video.read()[0] and max(errors) < 4
    video.release()
    print(f"PASS decoded={N}/{N}, index={N}/{N}, odd packets={odd}, "
          f"max frame MAE={max(errors):.3f}/255, file={len(data)} bytes")
    print("Synthetic chart only. No hardware measurements.")


def compile_host(name, sources, flags=()):
    OUT.mkdir(parents=True, exist_ok=True)
    cc = shutil.which(os.getenv("CC", "gcc"))
    if not cc:
        raise SystemExit("Install a C11 compiler (GCC) or set CC to its path.")
    out = OUT/(name + (".exe" if os.name == "nt" else ""))
    prefix = ["-B"+Path(cc).parent.as_posix()+"/"] if os.name == "nt" else []
    subprocess.run([cc, *prefix, "-Wall", "-Wextra", "-Werror", "-O2", "-std=c11",
                    "-Iinclude", *flags, *sources, "-o", str(out.relative_to(FW))],
                   cwd=FW, check=True)
    return out


def main():
    if not __debug__:
        raise SystemExit("Enable assertions (remove -O and PYTHONOPTIMIZE).")
    exe = compile_host("host_record", ["tests/host_record.c", "src/recorder.c"])
    frames = [chart(k) for k in range(N)]
    for k, jpg in enumerate(frames):
        (OUT/f"F{k:04d}.JPG").write_bytes(jpg)
    subprocess.run([str(exe), str(N), str(MS)], cwd=OUT, check=True)
    inspect(OUT/"SYNTH.AVI", frames)


if __name__ == "__main__":
    main()
