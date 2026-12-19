"""TRAIL 407 R1 non-clamping battery cradle. Units are millimetres.

From repo root: python mechanical/holder.py
Uses real solids, independent triangle mesh checks and the original board STEP.
The lid is a continuous barrier between solder tails and the cell.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import os
import shutil
import zipfile
import trimesh
from OCP.gp import gp_Pnt, gp_Vec, gp_Ax2, gp_Dir, gp_Trsf
from OCP.BRepPrimAPI import BRepPrimAPI_MakeBox, BRepPrimAPI_MakeCylinder
from OCP.BRepAlgoAPI import BRepAlgoAPI_Cut, BRepAlgoAPI_Fuse, BRepAlgoAPI_Common
from OCP.BRepFilletAPI import BRepFilletAPI_MakeFillet
from OCP.BRepBuilderAPI import BRepBuilderAPI_Transform
from OCP.BRepBndLib import BRepBndLib
from OCP.Bnd import Bnd_Box
from OCP.BRepCheck import BRepCheck_Analyzer
from OCP.BRepGProp import BRepGProp
from OCP.GProp import GProp_GProps
from OCP.TopExp import TopExp_Explorer
from OCP.TopAbs import TopAbs_SOLID, TopAbs_EDGE
from OCP.TopoDS import TopoDS
from OCP.STEPControl import STEPControl_Writer, STEPControl_Reader, STEPControl_AsIs
from OCP.IFSelect import IFSelect_RetDone
from OCP.BRepMesh import BRepMesh_IncrementalMesh
from OCP.StlAPI import StlAPI_Writer

ROOT = Path(__file__).resolve().parents[1]
DEST = ROOT/"outputs"/"holder"
# R1 board frame, viewed from component side. +X right, +Y towards microSD.
W, H = 56.0, 46.0
HOLES = [(x, y) for x in (3.25, 52.75) for y in (3.25, 42.75)]
D = 2.40
FLOOR, CAVITY, BARRIER, RISER = 1.3, 10.8, 1.4, 3.6
INSIDE = (44.0, 33.6)
WALL = 1.4
RADIUS = 1.8
TRAY = FLOOR+CAVITY
Z_BOARD = TRAY+BARRIER+RISER
CELL = (40.0, 30.0, 8.0)
GAUGE = (42.0, 31.5, 9.3)
PETG = 1.27  # g/cm3. Solid model only. Check filament and slicer.
BBOX = (W/2-INSIDE[0]/2, H/2-INSIDE[1]/2)


def solids(shape, kind=TopAbs_SOLID):
    exp = TopExp_Explorer(shape, kind)
    while exp.More():
        yield exp.Current()
        exp.Next()


def bounds(shape):
    box = Bnd_Box()
    BRepBndLib.AddOptimal_s(shape, box, False, False)
    return tuple(round(v, 5) for v in box.Get())


def volume(shape):
    p = GProp_GProps()
    BRepGProp.VolumeProperties_s(shape, p)
    return p.Mass()


def box(x, y, z, dx, dy, dz, r=0):
    b = BRepPrimAPI_MakeBox(gp_Pnt(x, y, z), dx, dy, dz).Shape()
    if r:
        fillet = BRepFilletAPI_MakeFillet(b)
        for e in solids(b, TopAbs_EDGE):
            a = bounds(e)
            if abs(a[5]-a[2]-dz) < .0001:
                fillet.Add(r, TopoDS.Edge_s(e))
        b = fillet.Shape()
    return b


def cyl(x, y, z, r, h):
    return BRepPrimAPI_MakeCylinder(gp_Ax2(gp_Pnt(x, y, z),gp_Dir(0,0,1)), r, h).Shape()


def shift(shape, dz):
    t = gp_Trsf()
    t.SetTranslation(gp_Vec(0,0,dz))
    return BRepBuilderAPI_Transform(shape, t, True).Shape()


def op(a, b, method):
    job = method(a, b)
    if not job.IsDone():
        raise ValueError("Boolean operation failed")
    job.SimplifyResult()
    return job.Shape()


def fuse(a, b):
    return op(a, b, BRepAlgoAPI_Fuse)


def cut(a, b):
    return op(a, b, BRepAlgoAPI_Cut)


def overlap(a, b):
    return abs(volume(op(a, b, BRepAlgoAPI_Common)))


def outline(h):
    x,y = BBOX
    body = box(x-WALL, y-WALL, 0, INSIDE[0]+2*WALL, INSIDE[1]+2*WALL, h, RADIUS+WALL)
    for px,py in HOLES:
        body = fuse(body,box(.6 if px<28 else W-8.8,
                             .6 if py<23 else H-8.8,0,8.2,8.2,h,2.65))
    return body


def drill(body,h):
    for x,y in HOLES:
        body = cut(body,cyl(x,y,-1,D/2,h+2))
    return body


def tray():
    part = outline(TRAY)
    # Small external tongue and two tie slots. The loop is entirely outside the pouch.
    part = fuse(part,box(48.3,7.1,0,7.1,16.1,FLOOR,1.4))
    part = cut(part,box(*BBOX,FLOOR,*INSIDE,CAVITY+1,RADIUS))
    part = cut(part,box(49,10,FLOOR,8,10.4,CAVITY+1))
    for y in (8.1,20.8):
        part = cut(part,box(51.7,y,-1,2.9,1.5,4,.55))
    return drill(part,TRAY)


def lid():
    part = outline(BARRIER)
    for x,y in HOLES:
        part = fuse(part,cyl(x,y,BARRIER,2.5,RISER))
    return drill(part,BARRIER+RISER)


def blank(size,z=0):
    x,y,h = size
    return box((W-x)/2,(H-y)/2,z,x,y,h,1.5)


def step_write(name, parts):
    w = STEPControl_Writer()
    for p in parts:
        if w.Transfer(p, STEPControl_AsIs) != IFSelect_RetDone:
            raise ValueError("STEP transfer failed")
    if w.Write(name) != IFSelect_RetDone:
        raise ValueError("STEP write failed")


def step_read(name):
    r = STEPControl_Reader()
    if r.ReadFile(name) != IFSelect_RetDone or not r.TransferRoots():
        raise ValueError("STEP read failed")
    return r.OneShape()


def part_export(name, shape):
    assert len(list(solids(shape))) == 1 and BRepCheck_Analyzer(shape).IsValid()
    step_write(name+".step", [shape])
    reference = volume(shape)
    assert reference > 0 and abs(volume(step_read(name+".step"))-reference)<0.01
    mesh = BRepMesh_IncrementalMesh(shape, .025, False, .15, True)
    mesh.Perform()
    writer = StlAPI_Writer()
    writer.ASCIIMode = False
    assert writer.Write(shape, name+".stl")
    stl = trimesh.load_mesh(name+".stl")
    assert stl.is_watertight and stl.is_winding_consistent
    adjacent = [set() for _ in stl.vertices]
    for i,j in stl.edges_unique:
        adjacent[i].add(j)
        adjacent[j].add(i)
    reached, stack = {0}, [0]
    while stack:
        new = adjacent[stack.pop()] - reached
        reached.update(new)
        stack.extend(new)
    assert len(reached) == len(stl.vertices)
    assert abs(stl.volume-reference)<reference*.002
    return {"bounds_mm": bounds(shape), "volume_mm3": round(reference,2),
            "solid_PETG_g": round(reference*PETG/1000,2), "triangles":len(stl.faces),
            "closed":True, "single_body":True}


def board_verify(top):
    with zipfile.ZipFile(ROOT/"outputs/Trail407-R1-3D.zip") as archive:
        source = next(x for x in archive.namelist() if x.lower().endswith((".step",".stp")))
        Path("board.step").write_bytes(archive.read(source))
    board = step_read("board.step")
    bodies = list(solids(board))
    lower = [bounds(s) for s in bodies]
    pcb = next(s for s,b in zip(bodies,lower) if b[3]-b[0]>55 and b[4]-b[1]>45)
    for x,y in HOLES:
        # A 2.10 mm pin should pass the nominal 2.20 mm board hole.
        assert overlap(pcb,cyl(x,y,-1,1.05,4)) < .001
        assert overlap(pcb,cyl(x,y,-1,1.18,4)) > .1
    for s,b in zip(bodies,lower):
        if b[2] >= -.001:
            continue
        assert overlap(shift(s,Z_BOARD),top) < .001
    low = min(b[2] for b in lower)
    assert RISER+low > 1
    return {"solids":len(bodies),"pcb_mm":bounds(pcb)[5],"rear_tip_mm":round(-low,4),
            "tip_to_lid_mm":round(RISER+low,4), "hole_centres_mm":HOLES,
            "rear_interferences":0}


def make():
    if not __debug__:
        raise SystemExit("Run with assertions enabled")
    t,l,g = tray(),lid(),blank(GAUGE)
    top = shift(l,TRAY)
    gauge = shift(g,FLOOR+.45)
    assert overlap(t,top)<.001 and overlap(t,gauge)<.001 and overlap(top,gauge)<.001
    for x,y in HOLES:
        pin = cyl(x,y,-1,1.10,Z_BOARD+2)
        assert overlap(t,pin)<.001 and overlap(top,pin)<.001
    result = {"mm":{"cavity":[*INSIDE,CAVITY],"nominal":CELL,"gauge":GAUGE,"floor":FLOOR,
              "barrier":BARRIER,"standoff":RISER,"hole_diameter":D,"depth_below_board":round(Z_BOARD,2)},
              "board":board_verify(top)}
    for name,shape in (("tray",t),("shield",l),("dummy-maximum",g)):
        result[name] = part_export(name,shape)
    result["holder_solid_PETG_g"] = round(sum(result[k]["solid_PETG_g"] for k in ("tray","shield")),2)
    step_write("holder-fit.step",[t,top,gauge])
    assert len(list(solids(step_read("holder-fit.step")))) == 3
    Path("verify.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf-8")
    DEST.mkdir(exist_ok=True,parents=True)
    for item in Path(".").iterdir():
        if item.suffix in {".step",".json",".stl"} and item.name!="board.step":
            shutil.copyfile(item,DEST/item.name)
    print(json.dumps(result,indent=2))


if __name__=="__main__":
    # OCCT versions on Windows can require an ASCII filename.
    cwd = Path.cwd()
    with TemporaryDirectory() as folder:
        try:
            os.chdir(folder)
            make()
        finally:
            os.chdir(cwd)
