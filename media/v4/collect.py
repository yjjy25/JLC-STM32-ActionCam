"""Collect genuine host test outputs for the TRAIL 407 R1 film. No device access."""

import json
import os
import shutil
import struct
import subprocess as sp
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FW = ROOT / "firmware"
HOST = FW / "build/host"
BUILD = ROOT / "build/v4"
OUT = HERE / "evidence"
TMP = BUILD / "host-film"
NOTICES = ("LOW SYS", "CARD REMOVED", "CARD FULL", "SENSOR")


# Only the temporary copy of the host fixture has observation hooks.
# The camera, storage, AVI, display and state machine code are unchanged.
def collect():
    if not __debug__:
        raise SystemExit("Run without -O to keep host checks active.")
    TMP.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    for p in ["QVGA.JPG", "VGA.JPG", "SYNTH.AVI"]:
        shutil.copy2(HOST / p, TMP / p)
    fixture = (FW / "tests/controller.c").read_text("utf8")

    def insert(old, new):
        nonlocal fixture
        assert fixture.count(old) == 1
        fixture = fixture.replace(old, new)

    insert(
        "assert(a && b);",
        """assert(a && b);
        view_notice(a,b);
        if (!strcmp(a,"LOW SYS") || !strcmp(a,"CARD REMOVED") ||
            !strcmp(a,"SENSOR") || !strcmp(a,"CARD FULL")) {
            char path[80]; snprintf(path,sizeof path,"notice-%s.bin",a);
            FILE *fp=fopen(path,"wb");
            assert(fp && fwrite(view_pixels(),2,12800,fp)==12800 && !fclose(fp));
            printf("screen: %s\\n",a);
        }""",
    )
    insert(
        'check_video("TC000002.AVI",3);',
        """check_video("TC000002.AVI",3);
    FILE *image=fopen("card603.img","wb");
    assert(image && fwrite(disk,1,sizeof disk,image)==sizeof disk && !fclose(image));""",
    )
    insert(
        "assert(writes==count && !indicator);",
        """assert(writes==count && !indicator);
    printf("removed: writes before %u, after %u\\n",count,writes);""",
    )
    insert("int main(void) {", "int main(void) {\n    render_screens();")
    prefix = """#include "view.h"
#include <stdio.h>
#include <string.h>
#include <assert.h>
extern uint8_t coverage[78][104];
static void render_screens(void) {
    FILE *avi=fopen("SYNTH.AVI","rb"), *out=fopen("frames.bin","wb");
    assert(avi && out && !fseek(avi,224,SEEK_SET));
    static uint8_t bytes[MAX_JPEG];
    for(unsigned i=0;i<75;i++) {
        uint8_t tag[4]; uint32_t n; Jpeg jpg;
        assert(fread(tag,1,4,avi)==4 && !memcmp(tag,"00dc",4));
        assert(fread(&n,4,1,avi)==1 && n<=MAX_JPEG);
        assert(fread(bytes,1,n,avi)==n && jpeg_find(bytes,n,&jpg));
        if(n&1) assert(fgetc(avi)==0);
        memset(coverage,0,sizeof coverage);
        assert(view_image(&jpg));
        for(unsigned y=0;y<78;y++) for(unsigned x=0;x<104;x++) assert(coverage[y][x]==1);
        view_status("REC",3810,false,i*7508/75000,i+1);
        assert(fwrite(view_pixels(),2,12800,out)==12800);
    }
    assert(!fclose(out) && !fclose(avi));
}
"""
    (TMP / "fixture.c").write_text(prefix + fixture, encoding="utf8")
    c = shutil.which(os.getenv("CC", "gcc"))
    assert c, "gcc missing"
    cc = [c, "-B" + Path(c).parent.as_posix() + "/"] if os.name == "nt" else [c]
    target = TMP / ("film.exe" if os.name == "nt" else "film")
    sp.run(
        [
            *cc,
            "-O2",
            "-std=c11",
            "-Wall",
            "-Wextra",
            "-Werror",
            "-DTRAIL_VIEW_TEST",
            "-Iinclude",
            "-Itests",
            "-Ithird_party/tjpgd",
            "-Ithird_party/fatfs",
            "../build/v4/host-film/fixture.c",
            "src/recorder.c",
            "src/app.c",
            "src/view.c",
            "src/storage.c",
            "third_party/tjpgd/tjpgd.c",
            "third_party/fatfs/ff.c",
            "-o",
            "../build/v4/host-film/" + target.name,
        ],
        cwd=FW,
        check=True,
    )
    lines = sp.check_output([str(target)], cwd=TMP, text=True).splitlines(keepends=True)
    # Require all four buffers from this run, even when old .bin files exist.
    captured = {s.removeprefix("screen: ").strip() for s in lines if s.startswith("screen: ")}
    assert captured == set(NOTICES), captured
    log = "".join(s for s in lines if not s.startswith("screen: "))
    print(log)
    (OUT / "controller.txt").write_text(log, encoding="utf8")
    for name in NOTICES:
        p = TMP / f"notice-{name}.bin"
        assert p.stat().st_size == 160 * 80 * 2
        pix = rgb(p.read_bytes())[0]
        (OUT / (p.stem.replace(" ", "-") + ".png")).write_bytes(
            cv2.imencode(".png", pix[:, :, ::-1])[1].tobytes()
        )
    lcd = rgb((TMP / "frames.bin").read_bytes())
    assert lcd.shape == (75, 80, 160, 3)
    vid = cv2.VideoCapture(os.path.relpath(TMP / "SYNTH.AVI"))
    errors = []
    for screen in lcd:
        ok, frame = vid.read()
        assert ok
        p = cv2.resize(frame, (160, 120), interpolation=cv2.INTER_AREA)
        ref = p[
            ((np.arange(78) * 119 + 38) // 77)[:, None], (np.arange(104) * 159 + 51) // 103, ::-1
        ]
        errors.append(float(cv2.absdiff(screen[1:79, 1:105], ref).mean()))
    assert max(errors) < 9 and not vid.read()[0]
    vid.release()
    np.savez_compressed(OUT / "rgb565.npz", frames=lcd)
    shutil.copy2(HOST / "SYNTH.AVI", OUT / "SYNTH.AVI")
    report = walk()
    report["chart"] = {
        "frames": 75,
        "buffer": [160, 80],
        "image": [104, 78],
        "each_pixel_once": True,
        "max_frame_mae": round(max(errors), 4),
        "mean_mae": round(np.mean(errors).item(), 4),
    }
    (OUT / "readback.json").write_text(json.dumps(report, indent=2) + "\n")
    print(report)


def rgb(data):
    a = np.frombuffer(data, dtype="<u2").reshape(-1, 80, 160)
    return np.stack(((a >> 11) * 8, ((a >> 5) & 63) * 4, (a & 31) * 8), axis=-1).astype("uint8")


def walk():
    img = (TMP / "card603.img").read_bytes()
    u16 = lambda off: struct.unpack_from("<H", img, off)[0]
    bps = u16(11)
    size = bps * img[13]
    fat = bps * u16(14)
    length = u16(22) * bps
    root = fat + length * img[16]
    base = root + u16(17) * 32
    assert img[16] == 2 and img[fat : fat + length] == img[fat + length : root]
    used = set()
    directory = {}
    for pos in range(root, base, 32):
        if img[pos] in (0, 229):
            continue
        s = img[pos : pos + 11].decode("ascii")
        name = s[:8].strip() + "." + s[8:].strip()
        assert name in ("TC000000.JPG", "TC000001.AVI", "TC000002.AVI") and name not in directory
        block = u16(pos + 26)
        n = struct.unpack_from("<I", img, pos + 28)[0]
        buf = bytearray()
        while block < 0xFFF8:
            assert 2 <= block < 2 + (len(img) - base) // size and block not in used
            used.add(block)
            off = base + (block - 2) * size
            buf.extend(img[off : off + size])
            block = u16(fat + 2 * block)
        assert n <= len(buf) < n + size
        raw = buf[:n]
        path = TMP / name
        path.write_bytes(raw)
        directory[name] = {"bytes": n}
        if name.endswith(".JPG"):
            assert raw == (TMP / "VGA.JPG").read_bytes()
            continue
        expected = 600 if name == "TC000001.AVI" else 3
        u32 = lambda off, raw=raw: struct.unpack_from("<I", raw, off)[0]
        assert raw[:4] == b"RIFF" and u32(4) + 8 == n and u32(48) == u32(140) == expected
        idx = 220 + u32(216)
        assert (
            raw[idx : idx + 4] == b"idx1"
            and u32(idx + 4) == 16 * expected
            and idx + 8 + 16 * expected == n
        )
        ref = (TMP / "QVGA.JPG").read_bytes()
        offset = 224
        for k in range(expected):
            assert struct.unpack_from("<4sIII", raw, idx + 8 + 16 * k) == (
                b"00dc",
                0x10,
                offset - 220,
                len(ref),
            )
            assert raw[offset : offset + 4] == b"00dc" and u32(offset + 4) == len(ref)
            assert raw[offset + 8 : offset + 8 + len(ref)] == ref
            offset += 8 + len(ref) + len(ref) % 2
        assert offset == idx
        vid = cv2.VideoCapture(os.path.relpath(path))
        total = 0
        while True:
            ok, frame = vid.read()
            if not ok:
                break
            assert frame.shape == (240, 320, 3)
            total += 1
        vid.release()
        assert total == expected
        directory[name].update(indexed=expected, decoded=total)
    assert len(directory) == 3
    return {
        "volume": "simulated FAT16",
        "fat_copies_match": True,
        "distinct_clusters": len(used),
        "files": directory,
        "sensor": "repeated QVGA fixture for 603 frames",
    }


if __name__ == "__main__":
    os.chdir(ROOT)
    collect()
