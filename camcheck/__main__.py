"""Run from the checkout with python -m camcheck."""

import argparse
import json
import sys
from pathlib import Path
from xml.etree.ElementTree import ParseError
from zipfile import BadZipFile

from . import fab, reproduce
from .netlist import audit
from .pins import inspect, read_io
from .power import evaluate, report


def main(argv=None):
    parser = argparse.ArgumentParser(description="Camera engineering checks")
    actions = parser.add_subparsers(required=True, dest="action")
    power = actions.add_parser("power", help="evaluate one battery-only load scenario")
    power.add_argument("--profile", type=Path, default=Path("design/power.json"))
    power.add_argument("--cell-v", type=float)
    power.add_argument("--extra-peak-ma", type=float, default=0)
    pins = actions.add_parser("pins", help="check the selected STM32F407VE routes")
    pins.add_argument("--csv", type=Path, default=Path("design/io.csv"))
    pins.add_argument("--xml", type=Path, help="optional ST open pin data XML")
    nets = actions.add_parser("nets", help="compare a JLCEDA Protel2 export with design intent")
    nets.add_argument("--board", type=Path, default=Path("design/board.json"))
    nets.add_argument("--sch", type=Path, default=Path("outputs/schematic.net"))
    nets.add_argument("--pcb", type=Path)
    nets.add_argument("--io", type=Path, default=Path("design/io.csv"))
    cam = actions.add_parser("fab", help="audit R1 placement, CAM, drill and probe exports")
    cam.add_argument("--dir", type=Path, default=Path("outputs/manufacturing"))
    cam.add_argument("--board", type=Path, default=Path("design/board.json"))
    prepare = actions.add_parser(
        "prepare", help="derive an R1 assembly package from native exports"
    )
    prepare.add_argument("gerber", type=Path)
    prepare.add_argument("bom", type=Path)
    prepare.add_argument("positions", type=Path)
    prepare.add_argument("destination", type=Path, help="new directory")
    prepare.add_argument("--board", type=Path, default=Path("design/board.json"))
    replica = actions.add_parser(
        "reproduce", help="rebuild the R1 IO table from a model answer, offline"
    )
    source = replica.add_mutually_exclusive_group(required=True)
    source.add_argument(
        "--prompt", action="store_true", help="print the model-neutral task in UTF-8"
    )
    source.add_argument("--answer", help="UTF-8 JSON answer file or - for stdin")
    replica.add_argument(
        "--out", type=Path, help="new folder for a verified plan, IO table and report"
    )
    args = parser.parse_args(argv)
    try:
        if args.action == "reproduce":
            if hasattr(sys.stdout, "reconfigure"):
                sys.stdout.reconfigure(encoding="utf-8")
            if args.prompt:
                if args.out:
                    replica.error("--out requires --answer")
                print(reproduce.prompt())
                return 0
            if args.answer == "-":
                text = reproduce.read_answer(sys.stdin.buffer)
            else:
                with Path(args.answer).open("rb") as f:
                    text = reproduce.read_answer(f)
            result = reproduce.reproduce(text, args.out)
        elif args.action == "power":
            profile = json.loads(args.profile.read_text(encoding="utf-8-sig"))
            result = report(evaluate(profile, args.cell_v, args.extra_peak_ma))
        elif args.action == "pins":
            result = inspect(read_io(args.csv), args.xml)
        elif args.action == "fab":
            result = fab.audit(args.dir, args.board)
        elif args.action == "prepare":
            result = fab.prepare(
                args.gerber, args.bom, args.positions, args.destination, args.board
            )
        elif args.action == "nets":
            result = audit(args.board, args.sch, args.pcb, read_io(args.io))
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0 if result["state"] == "PASS" else 1
    except (
        ParseError,
        BadZipFile,
        IndexError,
        ValueError,
        KeyError,
        TypeError,
        OSError,
        AttributeError,
        OverflowError,
        RecursionError,
    ) as exc:
        if args.action == "reproduce":
            print(json.dumps({"state": "INVALID", "issues": [str(exc)]}, ensure_ascii=False))
            return 2
        print(f"invalid input: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
