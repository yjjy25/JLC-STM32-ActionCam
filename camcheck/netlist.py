"""Read the Protel 2.0 exports produced by JLCEDA Pro 4.1.128."""

from dataclasses import dataclass
from pathlib import Path
import json


@dataclass
class Netlist:
    parts: dict
    endpoints: dict


def parse(text):
    lines = iter(text.lstrip("\ufeff").splitlines())
    if next(lines, "").strip() != "PROTEL NETLIST 2.0":
        raise ValueError("expected PROTEL NETLIST 2.0")
    parts, endpoints = {}, {}
    names = set()
    for line in lines:
        marker = line.strip()
        if not marker:
            continue
        if marker not in ("[", "("):
            raise ValueError(f"unexpected record {marker[:50]}")
        end = "]" if marker == "[" else ")"
        block = []
        for field in lines:
            if field.strip() == end:
                break
            block.append(field.strip())
        else:
            raise ValueError("truncated record")
        if marker == "[":
            if len(block) % 2 or block[:1] != ["DESIGNATOR"] or block[-2:] != ["", "*"]:
                raise ValueError("invalid component record")
            keys = block[:-2:2]
            if len(set(keys)) != len(keys):
                raise ValueError("ambiguous component attributes")
            props = dict(zip(keys, block[1:-2:2]))
            ref = props["DESIGNATOR"]
            if not ref or ref in parts:
                raise ValueError(f"duplicate/empty reference {ref}")
            parts[ref] = props
        else:
            if len(block) < 2 or not block[0] or block[0] in names:
                raise ValueError("empty or duplicate net")
            net = block[0]
            names.add(net)
            for term in block[1:]:
                if not term or "-" not in term:
                    raise ValueError(f"invalid node in {net}")
                key = term.split()[0]
                if key in endpoints:
                    raise ValueError(f"duplicate endpoint {key}")
                endpoints[key] = net
    if not parts or not endpoints:
        raise ValueError("incomplete netlist")
    return Netlist(parts, endpoints)


def read(path):
    return parse(Path(path).read_text(encoding="utf-8-sig"))


def compare(plan, target, label):
    issues = []
    for ref in sorted(set(plan) ^ set(target.parts)):
        issues.append(f"{label} PART {'missing' if ref in plan else 'extra'} {ref}")
    seen = {}
    for ref in sorted(set(plan) & set(target.parts)):
        part = plan[ref]
        fields = target.parts[ref]
        expected = {"Unique ID": part["uid"], "Supplier Part": part["lcsc"],
                    "Manufacturer Part": part["mpn"], "FOOTPRINT": part["footprint"],
                    "Add into BOM": "no" if part["dnp"] else "yes"}
        if "Value" in fields or ref.startswith(("R", "C", "L")):
            expected["Value"] = part["value"]
        for name, value in expected.items():
            if fields.get(name) != value:
                issues.append(f"{label} {ref} {name}: {fields.get(name)} != {value}")
        uid = fields.get("Unique ID")
        if uid in seen:
            issues.append(f"{label} REUSED_ID {ref} and {seen[uid]}")
        seen[uid] = ref
    expected = {f"{ref}-{pin}": net for ref, spec in plan.items()
                for pin, net in spec["nets"].items() if net is not None}
    for key in sorted(set(target.endpoints) | set(expected)):
        actual = target.endpoints.get(key)
        if expected.get(key) != actual:
            issues.append(f"{label} NET {key}: {actual} != {expected.get(key)}")
    return issues


def audit(path, sch_path, pcb_path=None, io=None):
    plan = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    sch = read(sch_path)
    issues = compare(plan, sch, "SCH")
    if pcb_path:
        issues.extend(compare(plan, read(pcb_path), "PCB"))
    if io is not None:
        for row in io:
            if plan["U1"]["nets"].get(row["pin"]) != row["net"]:
                issues.append(f"IO {row['gpio']} / {row['net']} not on U1-{row['pin']}")
    return {"state": "HOLD" if issues else "PASS", "parts": len(sch.parts),
            "nets": len(set(sch.endpoints.values())), "connected": len(sch.endpoints),
            "pcb": pcb_path is not None, "issues": issues}

