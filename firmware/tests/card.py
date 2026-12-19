"""Read the FatFs image independently, without mounting anything on the host."""
import struct
import subprocess
from media import OUT, compile_host, main as prepare, cv2


def extract():
    data = (OUT/"virtual.img").read_bytes()
    word = lambda i: struct.unpack_from("<H", data, i)[0]
    first = word(14)*512
    fat_bytes = word(22)*512
    root = first + data[16]*fat_bytes
    start = root + word(17)*32
    assert data[first:first+fat_bytes] == data[first+fat_bytes:root]
    files = {}
    clusters = set()
    for off in range(root, start, 32):
        if data[off] in (0, 229):
            continue
        name = data[off:off+8].decode().rstrip()+"."+data[off+8:off+11].decode().rstrip()
        size = struct.unpack_from("<I", data, off+28)[0]
        block = word(off+26)
        buf = bytearray()
        while block < 0xfff8:
            assert 2 <= block < (len(data)-start)//512+2 and block not in clusters
            clusters.add(block)
            pos = start+(block-2)*512
            buf.extend(data[pos:pos+512])
            block = word(first+block*2)
        assert size <= len(buf) < size+512 and name not in files
        files[name] = buf[:size]
    assert len(files) == 4 and files["TC000003.JPG"] == b"keep"
    assert files["TC000000.JPG"] == files["TC000004.JPG"] == (OUT/"F0000.JPG").read_bytes()
    avi = OUT/"FROMCARD.AVI"
    avi.write_bytes(files["TC000001.AVI"])
    v = cv2.VideoCapture(str(avi))
    assert v.isOpened() and abs(v.get(cv2.CAP_PROP_FPS)-8) < .001
    count = 0
    while v.read()[0]:
        count += 1
    v.release()
    assert count == 37
    print(f"PASS independent FAT walk: two matching FAT copies, {len(files)} files,"
          f" {len(clusters)} distinct clusters, decoded {count}/37 frames")


if __name__ == "__main__":
    prepare()
    exe = compile_host("card", ["tests/card.c", "src/storage.c", "src/recorder.c",
                                "third_party/fatfs/ff.c"], ["-Ithird_party/fatfs"])
    subprocess.run([str(exe)], cwd=OUT, check=True)
    extract()
