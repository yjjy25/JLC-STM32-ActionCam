import copy
import json
import unittest
from pathlib import Path

from camcheck.netlist import audit, compare, parse, read
from camcheck.pins import read_io

BOARD = Path("design/board.json")
SCH = Path("outputs/schematic.net")


class NetlistTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board = json.loads(BOARD.read_text(encoding="utf-8"))
        cls.sch = read(SCH)

    def test_schematic_and_firmware_agree(self):
        result = audit(BOARD, SCH, io=read_io("design/io.csv"))
        self.assertEqual(result["issues"], [])
        self.assertEqual((result["parts"], result["nets"], result["connected"]), (76, 69, 286))

    def test_100_pins_including_power_unit(self):
        pins = self.board["U1"]["nets"]
        self.assertEqual(set(pins), {str(n) for n in range(1, 101)})
        for n in (6, 11, 19, 28, 50, 75, 100):
            self.assertEqual(pins[str(n)], "3V3")
        self.assertEqual((pins["49"], pins["73"]), ("VCAP1", "VCAP2"))

    def test_detect_mirrored_battery(self):
        target = copy.deepcopy(self.sch)
        target.endpoints["J2-1"], target.endpoints["J2-2"] = "GND", "BAT"
        issues = compare(self.board, target, "fixture")
        self.assertEqual(len(issues), 2)
        self.assertIn("J2-1", issues[0])

    def test_nc_and_missing_node(self):
        target = copy.deepcopy(self.sch)
        target.endpoints["U1-1"] = "3V3"
        del target.endpoints["U1-100"]
        self.assertEqual(len(compare(self.board, target, "fixture")), 2)

    def test_footprint_and_dnp(self):
        target = copy.deepcopy(self.sch)
        target.parts["R7"]["Add into BOM"] = "yes"
        target.parts["J6"]["FOOTPRINT"] = ""
        self.assertEqual(len(compare(self.board, target, "fixture")), 2)

    def test_duplicates_are_rejected(self):
        raw = SCH.read_text(encoding="utf-8")
        with self.assertRaises(ValueError):
            parse(raw + "(\nDEMO\nJ2-1 x\n)\n")
        with self.assertRaises(ValueError):
            parse(raw + "(\nDEMO\n")

    def test_independent_cc_and_programming_resistors(self):
        for ref, net in (("R1", "CC1"), ("R2", "CC2")):
            self.assertEqual(self.board[ref]["nets"], {"1": net, "2": "GND"})
            self.assertEqual(self.board[ref]["value"], "5.1kΩ")
        self.assertTrue(self.board["R7"]["dnp"])
        self.assertEqual(self.board["R3"]["value"], "3.57kΩ")
        self.assertEqual(self.board["R5"]["value"], "56kΩ")

