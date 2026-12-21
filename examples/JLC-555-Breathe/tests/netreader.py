"""Read the Protel2 export from JLCEDA Pro. No third-party libraries needed."""
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def read_netlist(file=ROOT / "outputs" / "schematic.net"):
    text = file.read_text(encoding="utf-8-sig")
    if not text.startswith("PROTEL NETLIST 2.0"):
        raise ValueError("Export a Protel2 netlist first")
    parts, pins, nets = {}, {}, {}
    for body in re.findall(r"^\[\n(.*?)\n\]$", text, re.M | re.S):
        lines = body.splitlines()
        attrs = dict(zip(lines[::2], lines[1::2]))
        key = attrs["DESIGNATOR"]
        if key in parts or not attrs.get("FOOTPRINT") or not attrs.get("Supplier Part"):
            raise ValueError("Duplicate or incomplete part " + key)
        parts[key] = attrs
    for group in re.findall(r"^\(\n(.*?)\n\)$", text, re.M | re.S):
        name, *items = group.splitlines()
        net = name.strip()
        if not net or net in nets:
            raise ValueError("Duplicate or empty net " + net)
        nets[net] = set()
        for item in items:
            if not item.strip():
                continue
            pin = item.split()[0]
            if pin in pins or pin.partition("-")[0] not in parts:
                raise ValueError("Duplicate pin or unknown part " + pin)
            pins[pin] = net
            nets[net].add(pin)
    if not parts or not nets:
        raise ValueError("Empty netlist")
    return parts, pins, nets


def expect_pins(pins, groups):
    for net, members in groups.items():
        for pin in members.split():
            if pins.get(pin) != net:
                raise ValueError(f"{pin} expected {net}, got {pins.get(pin)}")
