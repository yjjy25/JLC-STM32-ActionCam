"""Regenerate P2's 38 U1 signal wires on a new R1 copy, never on the source project."""

import argparse
import base64
import hashlib
import json
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from camcheck import netlist
from camcheck.reproduce import check, parse_answer, read_answer

# Fixed editor code. Model data can only reach __CLI__.args after the offline checks.
READY = """
if (!await eda.dmt_Project.waitForReady(undefined, 10000)) return false;
const project = await eda.dmt_Project.getCurrentProjectInfo();
if (!project?.uuid) return false;
const sheets = await eda.dmt_Schematic.getAllSchematicsInfo();
const pages = await eda.dmt_Schematic.getAllSchematicPagesInfo();
return sheets?.length === 1 && sheets[0].name === 'Schematic1' &&
       ['P1', 'P2', 'P3'].every(name => pages?.some(page => page.name === name));
"""
IDENTITY = """
if (!await eda.dmt_Project.waitForReady(undefined, 30000)) throw Error('project not ready');
const project = await eda.dmt_Project.getCurrentProjectInfo();
const sheets = await eda.dmt_Schematic.getAllSchematicsInfo();
if (!project?.uuid || sheets.length !== 1 || sheets[0].name !== 'Schematic1')
    throw Error('expected the R1 project');
const id = {projectId: project.uuid, schematicName: sheets[0].name, pageName: 'P2'};
function unwrap(r) {
    if (!r?.ok) throw Error(JSON.stringify(r?.error || 'source call failed'));
    return r.value;
}
"""
GEOMETRY = (
    IDENTITY
    + """
const parts = [];
for (const primitiveId of __CLI__.args.parts)
    parts.push(unwrap(await eda.sch_SourcePin.getGeometry({...id, primitiveId})));
return parts;
"""
)
REWIRE = (
    IDENTITY
    + """
const changed = [];
for (const w of __CLI__.args.wires) {
    if (__CLI__.args.remove) {
        unwrap(await eda.sch_SourcePrimitiveWire.remove({...id, primitiveId: w.old}));
        changed.push(w.old);
    } else {
        const result = unwrap(await eda.sch_SourcePrimitiveWire.add({...id, line: w.line, net: w.net}));
        if (!result.primitiveId || result.net !== w.net) throw Error('unexpected wire ' + w.net);
        changed.push(result.primitiveId);
    }
}
unwrap(await eda.sch_SourceDocument.waitForPersistReady({projectId:id.projectId, timeoutMs:60000}));
return changed;
"""
)
READBACK = (
    IDENTITY
    + """
const ctrl = eda.dmt_EditorControl;
const pcb = __CLI__.args.pcb;
const docs = pcb ? await eda.dmt_Pcb.getAllPcbsInfo() : await eda.dmt_Schematic.getAllSchematicPagesInfo();
const doc = docs.find(d => d.name === (pcb ? 'PCB1' : 'P2'));
if (!doc) throw Error('expected R1 document');
const tab = await ctrl.openDocument(doc.uuid);
if (!tab || !await ctrl.waitForDocumentReady(tab, 45000) || !await ctrl.activateDocument(tab))
    throw Error('editor tab not ready');
if (!pcb) unwrap(await eda.sch_Document.waitForAllDocsConsistent({timeoutMs:60000}));
const data = pcb ? eda.pcb_ManufactureData : eda.sch_ManufactureData;
const file = await data.getNetlistFile('check', 'Protel2');
if (!file?.size) throw Error('missing netlist');
const result = {text:await file.text()};
if (pcb) {
    const r = await eda.pcb_Document.getRatlines({limit:400});
    result.ratlines = r.total ?? (r.hasMore ? -1 : r.items.length);
    result.strict = await eda.pcb_Drc.check(true, false, false);
    const drc = await eda.pcb_Drc.checkDetailed({includeGroups:true});
    result.drc = {state:drc.state, count:drc.totalCount, failed:drc.failedItems};
} else {
    result.strict = await eda.sch_Drc.check(true, false, false);
    if (!await ctrl.zoomToAllPrimitives(tab)) throw Error('could not fit the schematic');
    result.tab = tab;
}
return result;
"""
)
SNAPSHOT = """
const blob = await eda.dmt_EditorControl.getCurrentRenderedAreaImage(__CLI__.args.tab);
if (!blob?.size) throw Error('empty schematic preview');
return await new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result).split(',')[1]);
    reader.onerror = reject;
    reader.readAsDataURL(blob);
});
"""


class Editor:
    def __init__(self, exe):
        self.exe = exe

    def cli(self, *args):
        proc = subprocess.run([self.exe, *args], capture_output=True, timeout=215, check=False)
        reply = json.loads(proc.stdout)
        if not reply.get("ok") or proc.returncode:
            raise RuntimeError(reply.get("error", "editor command failed"))
        return reply["value"]

    @contextmanager
    def opened(self, project=None):
        before = {s["sessionId"] for s in self.cli("session", "list")}
        args = ["--path", project.as_posix()] if project else []
        session = self.cli("open", *args, "--headless", "true")
        sid = session["sessionId"]
        if not session["headless"] or session.get("origin") == "user" or sid in before:
            raise RuntimeError("not a new private session")
        try:
            if project and Path(session["path"]).resolve() != project.resolve():
                raise RuntimeError("editor did not open the requested copy")

            def invoke(code, **params):
                return self.cli(
                    "invoke",
                    "--session",
                    str(sid),
                    "--timeout",
                    "180000",
                    "--args",
                    json.dumps(params, separators=(",", ":")),
                    "--code",
                    code,
                )

            if project:
                # A new session can exist before its project is bound. Only retry read-only probes.
                deadline = time.monotonic() + 45
                while not invoke(READY):
                    if time.monotonic() >= deadline:
                        raise RuntimeError("R1 project and its three pages did not become ready")
                    time.sleep(0.6)
            yield invoke
        finally:
            closed = self.cli("session", "close", "--session", str(sid), "--destroy", "true")
            if closed.get("status") != "closed":
                raise RuntimeError("editor did not close the private session")

    def preflight(self, out):
        with self.opened() as invoke:
            info = self.cli("doctor")
            if not info.get("connected") or not info.get("versionMatch"):
                raise RuntimeError("editor and bridge versions differ")
            version = invoke("return eda.sys_Environment.getEditorCurrentVersion();")
            if version.split(".")[:3] != ["4", "1", "128"]:
                raise RuntimeError(
                    "this R1 template needs the verified 4.1.128 API and file format"
                )
            roots = invoke("return await eda.sys_FileSystem.getProjectsPaths();")
            if not any(Path(p).resolve() in out.parents for p in roots):
                raise ValueError("choose a new directory inside the editor's project roots")
            return info["bridgeVersion"]


def source_records(page):
    """Read live P2 groups, respecting DOCHEAD boundaries and empty record tombstones."""
    live = {}
    active = False
    for line in page.read_text(encoding="utf-8-sig").splitlines():
        if not line:
            continue
        # The last tombstone can end in '||' without the usual record terminator.
        head, raw = line.split("||", 1)
        raw = raw.removesuffix("|")
        h = json.loads(head)
        if h["type"] == "DOCHEAD":
            active = json.loads(raw)["docType"] == "SCH_PAGE"
        elif active and h["type"] in ("WIRE", "LINE", "ATTR"):
            if raw:
                live[h["id"]] = (h["type"], json.loads(raw))
            else:
                live.pop(h["id"], None)
    return live


def signal_wires(records, geometries, rows):
    """Require the R1 single-segment stubs and the correct unit of the multi-part U1."""
    stubs = {}
    for kind, data in records.values():
        if kind == "LINE" and data.get("lineGroup"):
            stubs.setdefault(data["lineGroup"], []).append(data)
    labels = {
        x["parentId"]: x["value"]
        for k, x in records.values()
        if k == "ATTR" and x.get("key") == "NET" and x.get("parentId") in stubs
    }
    wires = []
    for row in rows:
        found = []
        for geometry in geometries:
            for pin in geometry:
                if pin["pinNumber"] != row["pin"] or pin["side"] not in ("left", "right"):
                    continue
                if pin["pinName"].split("(")[0].split("-")[0] != row["gpio"]:
                    continue
                x, y = pin["x"], pin["y"]
                end = x - 100 if pin["side"] == "left" else x + 80
                for group, label in labels.items():
                    if label != row["net"] or len(stubs[group]) != 1 or records[group][0] != "WIRE":
                        continue
                    line = stubs[group][0]
                    if [line[k] for k in ("startX", "startY", "endX", "endY")] == [x, y, end, y]:
                        found.append(
                            {
                                "old": group,
                                "net": row["net"],
                                "gpio": row["gpio"],
                                "pin": row["pin"],
                                "line": [x, y, end, y],
                            }
                        )
        if len(found) != 1:
            raise ValueError("R1 signal stub not unique: " + row["net"])
        wires.append(found[0])
    if len({w["old"] for w in wires}) != 38:
        raise ValueError("expected 38 independent U1 stubs")
    return wires


def without_groups(records, groups):
    """Exclude only the targeted wire groups, their line segments and their net labels."""
    groups = set(groups)
    return {
        key: (kind, data)
        for key, (kind, data) in records.items()
        if not (
            (kind == "WIRE" and key in groups)
            or (kind == "LINE" and data.get("lineGroup") in groups)
            or (kind == "ATTR" and data.get("key") == "NET" and data.get("parentId") in groups)
        )
    }


def rebuild(editor, answer, out):
    with answer.open("rb") as f:
        report, rows, plan = check(parse_answer(read_answer(f)))
    if report["state"] != "PASS":
        raise ValueError(report["issues"])
    if out.exists() or out.is_relative_to((ROOT / "hardware").resolve()):
        raise ValueError("use a new project folder outside the source project")
    version = editor.preflight(out)
    out.mkdir(parents=True, exist_ok=False)
    # A failed or interrupted run must never look like a verified project.
    marker = out / "verification.json"
    marker.write_text('{"state":"INCOMPLETE"}\n', encoding="utf-8")
    folder = shutil.copytree(ROOT / "hardware", out / "hardware")
    project = folder / "JLC-STM32-ActionCam.eprj3"
    (page,) = folder.rglob("P2.esch2")
    original = source_records(page)
    parts = [
        x["parentId"]
        for kind, x in original.values()
        if kind == "ATTR" and x.get("key") == "Designator" and x.get("value") == "U1"
    ]
    if len(parts) != 2:
        raise ValueError("expected both units of U1")
    with editor.opened(project) as invoke:
        geometry = invoke(GEOMETRY, parts=parts)
        wires = signal_wires(original, geometry, rows)
        removed = invoke(REWIRE, remove=True, wires=wires)
        intermediate = source_records(page)
        if removed != [w["old"] for w in wires] or intermediate != without_groups(
            original, removed
        ):
            raise RuntimeError("unexpected change after removing the signal wires")
        print("Confirmed 38 removed signal stubs on the private copy", flush=True)
        created = invoke(REWIRE, remove=False, wires=wires)
    current = source_records(page)
    saved = signal_wires(current, geometry, rows)
    if (
        created != [w["old"] for w in saved]
        or set(created) & original.keys()
        or without_groups(current, created) != intermediate
    ):
        raise RuntimeError("saved wires, labels or other P2 connections differ from the plan")
    validation = editor.cli("format", "validate", "--file", page.as_posix(), "--max-problems", "4")
    if not validation["ok"]:
        raise RuntimeError(validation.get("problems"))
    print("New P2 saved. Reopening to export schematic and PCB netlists.", flush=True)
    with editor.opened(project) as invoke:
        schematic = invoke(READBACK, pcb=False)
        tab = schematic.pop("tab")
        image = base64.b64decode(invoke(SNAPSHOT, tab=tab), validate=True)
        if not image.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValueError("unexpected preview format")
        (out / "P2.png").write_bytes(image)
        pcb = invoke(READBACK, pcb=True)
    for name, result in (("schematic", schematic), ("pcb", pcb)):
        (out / (name + ".net")).write_bytes(result.pop("text").encode("utf-8"))
        if netlist.read(out / (name + ".net")) != netlist.read(ROOT / "outputs" / (name + ".net")):
            raise ValueError(f"{name} export differs from R1")
    for source in (ROOT / "hardware").rglob("*"):
        if (source.suffix in {".esch2", ".epcb2"} and source.name != page.name
                and (folder / source.relative_to(ROOT / "hardware")).read_bytes() != source.read_bytes()):
                raise ValueError(f"unexpected changes outside P2 in {source.name}")
    nets = netlist.audit(ROOT / "design/board.json", out / "schematic.net", out / "pcb.net", rows)
    if (
        nets["state"] != "PASS"
        or schematic["strict"] is not True
        or pcb["strict"] is not True
        or pcb["ratlines"] != 0
        or pcb["drc"] != {"state": "passed", "count": 0, "failed": 0}
    ):
        raise ValueError((nets, schematic, pcb))
    digest = hashlib.sha256(json.dumps(plan, sort_keys=True).encode()).hexdigest()
    result = {
        "state": "PASS",
        "editor": version,
        "normalized_plan_sha256": digest,
        "removed": len(removed),
        "regenerated": len(created),
        "format_valid": True,
        "other_p2_wires_preserved": sum(kind == "WIRE" for kind, _ in intermediate.values()),
        "p1_p3_pcb_unchanged": True,
        "exports_match_r1": True,
        "schematic": schematic,
        "pcb": pcb,
        "netlists": nets,
    }
    (out / "plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
    (out / "wires.json").write_text(
        json.dumps([dict(w, new=n) for w, n in zip(wires, created, strict=True)], indent=2) + "\n",
        encoding="utf-8",
    )
    pending = marker.with_suffix(".tmp")
    pending.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    pending.replace(marker)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--answer", type=Path, required=True)
    parser.add_argument(
        "--out", type=Path, required=True, help="new folder under a JLCEDA project root"
    )
    parser.add_argument("--eda", default="lceda-pro")
    args = parser.parse_args()
    print(json.dumps(rebuild(Editor(args.eda), args.answer, args.out.resolve()), indent=2))


if __name__ == "__main__":
    main()
