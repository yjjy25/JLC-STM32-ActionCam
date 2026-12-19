"""Audit the R1 JLCEDA 4.1.128 CAM, probe and assembly exports locally.

The stencil change is deliberately narrow. It only accepts the two
R7 apertures exported by this revision in the specified absolute format.
The assembly checks also work with unmodified client exports.
"""
import csv
import io
import json
import math
import re
import zipfile
from collections import Counter
from pathlib import Path

PASTE = "Gerber_TopPasteMaskLayer.GTP"
PTH = "Drill_PTH_Through.DRL"
NPTH = "Drill_NPTH_Through.DRL"
VIA = "Drill_PTH_Through_Via.DRL"
PROBE = "FlyingProbeTesting.json"
REQUIRED = {PASTE, PTH, NPTH, VIA, PROBE, "Gerber_TopLayer.GTL",
            "Gerber_BottomLayer.GBL", "Gerber_InnerLayer1.G1",
            "Gerber_InnerLayer2.G2", "Gerber_BoardOutlineLayer.GKO",
            "Gerber_TopSilkscreenLayer.GTO", "Gerber_BottomSilkscreenLayer.GBO",
            "Gerber_TopSolderMaskLayer.GTS", "Gerber_BottomSolderMaskLayer.GBS"}
SKIP = {"J2", "J3", "J5", "J6", "R7"}
MANUAL = {"TH1", "J4"}
REGION = re.compile(rb"(?m)^G36\*\r?\n.*?^G37\*\r?\n", re.S)
XY = re.compile(rb"X(-?\d+)Y(-?\d+)")


def table(path):
    data = Path(path).read_bytes()
    encoding = "utf-16" if data[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
    text = data.decode(encoding)
    delimiter = "\t" if "\t" in text.splitlines()[0] else ","
    return list(csv.DictReader(io.StringIO(text), delimiter=delimiter))


def parts(rows):
    result = {}
    for row in rows:
        names = [s.strip() for s in row["Designator"].split(",")]
        if not names or int(row.get("Quantity", 1)) != len(names):
            raise ValueError(f"quantity differs for {names}")
        for ref in names:
            if ref in result or not ref:
                raise ValueError(f"duplicate/empty designator {ref}")
            result[ref] = row
    return result


def box(block):
    xy = [(int(x)/100000, int(y)/100000) for x, y in XY.findall(block)]
    if not xy:
        raise ValueError("empty region")
    x, y = zip(*xy)
    return min(x), min(y), max(x), max(y)


def regions(data):
    if b"%FSLAX45Y45*%" not in data or b"%MOMM*%" not in data:
        raise ValueError("expected JLCEDA metric 4.5 absolute paste data")
    for m in REGION.finditer(data):
        x, y, u, v = box(m.group())
        yield m, (x+u)/2, (y+v)/2, round(u-x, 3), round(v-y, 3)


def r7_windows(data):
    found = []
    for m, x, y, w, h in regions(data):
        if 47 < x < 49.9 and 16.25 < y < 17.45:
            found.append((m, x, y, w, h))
    return found


def safe_paste(data):
    found = sorted(r7_windows(data), key=lambda s: s[1])
    if len(found) != 2:
        raise ValueError("expected two separate R7 windows in the original paste")
    for (_, x, y, w, h), target in zip(found, (47.605, 49.195)):
        if abs(x-target) > .02 or abs(y-16.85) > .02 or not (.87 < w < .93 and .87 < h < .93):
            raise ValueError("R7 position or aperture shape changed")
    for m, *_ in sorted(found, key=lambda s: s[0].start(), reverse=True):
        data = data[:m.start()] + data[m.end():]
    if r7_windows(data):
        raise ValueError("residual R7 paste")
    return data


def check_paste(data):
    issues = []
    u3 = Counter()
    for _, x, y, w, h in regions(data):
        if abs(x-39.5) < .84 and abs(y-22) < 1.72:
            u3[round(x-39.5, 3), round(y-22, 3), w, h] += 1
    desired = Counter([(0, y, 1.5, 1.06) for y in (-.63, .63)] +
                      [(x, y, .25, .34) for y in (-1.53, 1.53) for x in (-.25, .25)])
    if u3 != desired:
        issues.append("U3_STENCIL six windows expected")
    if r7_windows(data):
        issues.append("R7_PASTE do not print charge enable")
    for x, y in re.findall(rb"X(-?\d+)Y(-?\d+)D03\*", data):
        x, y = int(x)/100000, int(y)/100000
        if abs(x-39.5) < .84 and abs(y-22) < 1.72:
            issues.append("U3_FLASH overlapping paste")
        if 47 < x < 49.9 and 16.25 < y < 17.45:
            issues.append("R7_PASTE extra flash")
    return issues


def probe(data, board):
    if data["lengthUnit"] != "mil":
        raise ValueError("probe data must use mil")
    expected = {ref+"_"+key: n for ref, p in board.items() for key, n in p["nets"].items()}
    issues = []
    pins = {}
    nc = set()
    counts = Counter()
    for row in data["pins"]["rows"]:
        rec = dict(zip(data["pins"]["fields"], row, strict=True))
        key = rec["PIN_NAME"]
        counts[key] += 1
        if key not in expected:
            issues.append(f"EXTRA_PAD {key}")
            continue
        if key in pins:
            if pins[key] != row[1:] or rec["PIN_TYPE"] != "DIP":
                issues.append(f"DUPLICATE_PAD {key}")
            continue
        pins[key] = row[1:]
        net = rec["NET_NAME"]
        if expected[key] is None:
            if not re.fullmatch(r"NET_\d+", net) or net in nc:
                issues.append(f"NC_CONNECTED {key} {net}")
            nc.add(net)
        elif net != expected[key]:
            issues.append(f"PROBE_NET {key} {net} != {expected[key]}")
        if rec["PIN_TYPE"] not in {"SMD", "DIP"}:
            issues.append(f"PAD_TYPE {key}")
    issues += [f"MISSING_PAD {k}" for k in sorted(set(expected)-pins.keys())]
    for key, record in pins.items():
        expected_count = 2 if record[4] == "DIP" else 1
        if counts[key] != expected_count:
            issues.append(f"PROBE_COUNT {key}")
    comp = {}
    for row in data["components"]["rows"]:
        a = dict(zip(data["components"]["fields"], row, strict=True))
        ref = a["COMPONENT_NAME"]
        if ref in comp:
            issues.append(f"DUPLICATE_COMPONENT {ref}")
        comp[ref] = (a["X_COORDINATE"]*.0254, a["Y_COORDINATE"]*.0254,
                     float(a["ANGLE"]), a["LAYER"])
    if set(comp) != set(board):
        issues.append("PROBE_PARTS do not match board")
    return issues, comp, len(pins)


def drills(data):
    if b"METRIC,LZ,0000.00000" not in data or b"G90" not in data:
        raise ValueError("unknown drill format")
    tools, entries = {}, []
    tool = None
    for s in data.decode("ascii").splitlines():
        if s.startswith("T"):
            number, _, value = s.partition("C")
            if value:
                tools[number] = float(value)
            else:
                tool = number
        if s.startswith("X"):
            points = re.findall(r"X(-?[\d.]+)Y(-?[\d.]+)", s)
            if tool is None or len(points) != (2 if "G85" in s else 1):
                raise ValueError("unrecognized drill")
            p = [(float(x), float(y)) for x, y in points]
            x, y = (sum(v)/len(p) for v in zip(*p))
            entries.append((round(x, 3), round(y, 3), round(tools[tool], 3),
                            round(tools[tool]+math.dist(p[0], p[-1]), 3)))
    return entries


def compare_assembly(board, bom, placements, comp):
    issues = []
    expected = {r for r, p in board.items() if not p["dnp"]}
    if set(board)-expected != SKIP:
        issues.append("DNP_POLICY check R7 and bare wire connectors")
    for label, actual, required in (("BOM", bom, expected), ("PNP", placements, expected-MANUAL)):
        for r in sorted(set(actual) ^ required):
            issues.append(f"{label} {'EXTRA' if r in actual else 'MISSING'} {r}")
    for r in set(board) & set(bom):
        if (bom[r]["Supplier Part"], bom[r]["Manufacturer Part"], bom[r]["Footprint"]) != (
                board[r]["lcsc"], board[r]["mpn"], board[r]["footprint"]):
            issues.append(f"PART_MISMATCH {r}")
    for r in set(placements) & set(comp):
        row = placements[r]
        x, y, a, layer = comp[r]
        mid = tuple(float(row[k].removesuffix("mm")) for k in ("Mid X", "Mid Y"))
        origin = tuple(float(row[k].removesuffix("mm")) for k in ("Ref X", "Ref Y"))
        # J1 has an asymmetric courtyard. Keep the assembly centre from the
        # client and check the footprint reference point separately.
        expected_mid = (x, y+.05) if r == "J1" else (x, y)
        angle = float(row["Rotation"])
        if not all(map(math.isfinite, [x, y, a, angle, *mid, *origin])):
            raise ValueError("invalid placement")
        if (math.dist(origin, (x, y)) > .015 or math.dist(mid, expected_mid) > .015
                or abs(math.remainder(angle-a, 360)) > .05
                or row["Layer"] != layer or row["Footprint"] != board[r]["footprint"]):
            issues.append(f"PLACEMENT {r}")
    return issues


def audit(directory, plan_path):
    base = Path(directory)
    board = json.loads(Path(plan_path).read_text(encoding="utf-8-sig"))
    bom = parts(table(base/"BOM.csv"))
    pnp = parts(table(base/"Placement.csv"))
    with zipfile.ZipFile(base/"Gerber.zip") as z:
        names = set(z.namelist())
        if len(names) != len(z.infolist()) or not REQUIRED.issubset(names):
            raise ValueError("missing or duplicate CAM members")
        if sum(a.file_size for a in z.infolist()) > 64*1024*1024:
            raise ValueError("unexpected CAM archive size")
        for layer in REQUIRED-{PROBE, PTH, NPTH, VIA}:
            if not z.read(layer).rstrip().endswith(b"M02*"):
                raise ValueError(f"incomplete {layer}")
        issues, comp, count = probe(json.loads(z.read(PROBE)), board)
        issues.extend(check_paste(z.read(PASTE)))
        holes = drills(z.read(PTH))
        vias = drills(z.read(VIA))
        mounts = drills(z.read(NPTH))
        expected = {(x, y, 2.2, 2.2) for x in (3.25, 52.75) for y in (3.25, 42.75)}
        if len(mounts) != 8 or not expected.issubset(mounts):
            issues.append("MOUNT four M2 clearances expected")
        slots = {(x, y, .6, 1.4) for x in (41.43, 50.07) for y in (1.81, 5.61)}
        if {h for h in holes if h[2] != h[3]} != slots:
            issues.append("USB_SLOT Type-C shell dimensions or locations")
        if len(vias) != 133 or len(holes) != len(vias)+45 or Counter(vias)-Counter(holes):
            issues.append("DRILL_COUNT check plated drills and via subset")
    issues.extend(compare_assembly(board, bom, pnp, comp))
    return dict(state="HOLD" if issues else "PASS", pads=count, parts=len(comp),
                fitted=len(bom), placement=len(pnp), vias=len(vias),
                plated_holes=len(holes), non_plated_holes=len(mounts), issues=issues)



def prepare(gerber, bom, positions, destination, plan):
    """Make one new directory, leaving design and native exports untouched."""
    from tempfile import TemporaryDirectory

    output = Path(destination)
    if output.exists():
        raise FileExistsError(output)
    raw_bom = table(bom)
    raw_positions = table(positions)
    board = json.loads(Path(plan).read_text(encoding="utf-8-sig"))
    if set(parts(raw_positions)) != set(board):
        raise ValueError("use all 76 native positions from the PCB editor")
    allowed = set(parts(raw_bom)) - MANUAL
    if allowed & SKIP or set(board) - SKIP - MANUAL != allowed:
        raise ValueError("check DNPs and manual placements before filtering")
    fields = ("Designator", "Footprint", "Mid X", "Mid Y", "Ref X", "Ref Y",
              "Layer", "Rotation", "Comment")
    placement = [{k: row[k] for k in fields} for row in raw_positions
                 if row["Designator"] in allowed]
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output.parent) as folder:
        tmp = Path(folder)/"pack"
        tmp.mkdir()
        for name, rows in (("BOM.csv", raw_bom), ("Placement.csv", placement)):
            with (tmp/name).open("w", encoding="utf-8-sig", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
        with zipfile.ZipFile(gerber) as native, zipfile.ZipFile(
                tmp/"Gerber.zip", "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as out:
            members = native.infolist()
            if len(members) != len(set(native.namelist())) or sum(
                    m.file_size for m in members) > 64*1024*1024:
                raise ValueError("unexpected original CAM archive")
            for name in sorted(native.namelist()):
                if name.endswith(".txt"):
                    continue
                if not re.fullmatch(r"[a-zA-Z0-9_]+\.[a-zA-Z0-9]+", name):
                    raise ValueError("unexpected CAM member")
                data = native.read(name)
                if name == PASTE:
                    data = safe_paste(data)
                out.writestr(name, data)
        result = audit(tmp, plan)
        if result["state"] == "PASS":
            tmp.rename(output)
        return result

