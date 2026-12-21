"""Read JLCEDA Pro 4.1.128 document streams for this design (mil)."""
from collections import defaultdict
import json

from netreader import ROOT

PCB = ROOT / "hardware" / "pcb" / "PCB1.epcb2"
MIL = 0.0254


def documents(path=PCB):
    docs = {}
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        if not line.strip():
            continue
        head, body = line.rstrip("|").split("||", 1)
        meta, obj = json.loads(head), json.loads(body)
        typ = meta["type"]
        if typ == "DOCHEAD":
            current = defaultdict(list)
            docs[obj["docType"], obj["uuid"]] = current
        else:
            current[typ].append((meta.get("id"), obj))
    return docs


def unpack_board(path=PCB):
    docs = documents(path)
    board, = [v for (t, uid), v in docs.items() if t == "PCB"]
    parts = dict(board["COMPONENT"])
    attrs = defaultdict(dict)
    for _, att in board["ATTR"]:
        attrs[att["parentId"]][att["key"]] = att["value"]
    names = {pid: attrs[pid]["Designator"] for pid in parts}
    if len(set(names.values())) != len(parts) or not parts:
        raise ValueError("Invalid PCB designators")
    fps, nets, placed = {}, {}, {}
    for pid, part in parts.items():
        ref = names[pid]
        fp = docs["FOOTPRINT", attrs[pid]["Footprint"]]
        fps[ref] = dict(fp["PAD"])
        placed[ref] = part
    for key, data in board["PAD_NET"]:
        kind, pid, number, pad_id = json.loads(key)
        ref = names[pid]
        pin = f"{ref}-{number}"
        if kind != "PAD_NET" or fps[ref][pad_id]["num"] != number or pin in nets:
            raise ValueError("Invalid PCB pad " + pin)
        nets[pin] = data["padNet"]
    return board, placed, nets, fps
