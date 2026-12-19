"""Read address-bearing Intel HEX records independently of objcopy."""
from pathlib import Path


def read_hex(path: Path) -> bytes:
    image = {}
    base = 0
    end = False
    for i, line in enumerate(path.read_text(encoding="ascii").splitlines(), 1):
        if end or not line.startswith(":"):
            raise ValueError(f"{path}:{i} unexpected record")
        row = bytes.fromhex(line[1:])
        if len(row) < 5 or len(row) != row[0]+5 or sum(row) % 256:
            raise ValueError(f"{path}:{i} length/checksum")
        off = int.from_bytes(row[1:3], "big")
        kind, data = row[3], row[4:-1]
        if kind == 0:
            addr = base+off
            if addr < 0x08000000 or addr+len(data) > 0x08080000:
                raise ValueError(f"{path}:{i} outside F407VE flash")
            for j, b in enumerate(data, addr):
                if j in image:
                    raise ValueError(f"{path}:{i} overlapping data")
                image[j] = b
        elif kind == 4 and len(data) == 2 and not off:
            base = int.from_bytes(data, "big") << 16
        elif kind == 5 and len(data) == 4 and not off:
            continue
        elif kind == 1 and not data and not off:
            end = True
        else:
            raise ValueError(f"{path}:{i} unsupported record")
    if not end or 0x08000000 not in image:
        raise ValueError(f"{path}: missing vectors or EOF")
    return bytes(image.get(i, 0) for i in range(0x08000000, max(image)+1))
