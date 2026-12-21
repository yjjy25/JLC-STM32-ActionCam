import csv
import json
import unittest
from pathlib import Path

from netreader import ROOT
from pcbreader import unpack_board

OUT = ROOT / "outputs"


class RoutedBoard(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.report = json.loads((OUT / "pcb-check.json").read_text(encoding="utf-8"))
        cls.pcb, cls.parts, cls.pins, cls.fps = unpack_board()

    def test_live_cli_report(self):
        self.assertEqual(self.report["client"], "4.1.128")
        self.assertEqual(self.report["parts"], 30)
        self.assertGreaterEqual(self.report["lines"], 200)
        self.assertGreaterEqual(self.report["vias"], 1)
        self.assertEqual(self.report["pours"], 1)
        self.assertEqual(self.report["ratlines"], 0)
        self.assertEqual(self.report["board"], 1)
        self.assertEqual(self.report["drc"], "passed")
        self.assertEqual(self.report["drcCount"], 0)

    def test_all_pcb_nets_have_schematic_pad_mapping(self):
        self.assertEqual(set(self.parts), {
            "J1", "J2", "F1", "U1", "U2", "U3", "Q1", "D1", "D2", "D3", "SW1",
            *[f"R{i}" for i in range(1, 12)], *[f"C{i}" for i in range(1, 9)],
        })
        self.assertEqual(len(self.pins), 84)
        self.assertEqual(sum(bool(net) for net in self.pins.values()), 82)
        self.assertEqual({pin for pin, net in self.pins.items() if not net}, {"SW1-1", "U2-7"})

    def test_board_outline(self):
        outline, = [o for _, o in self.pcb["POLY"] if o.get("layerId") == 11]
        self.assertEqual(outline["path"][0], "R")
        self.assertAlmostEqual(outline["path"][2] * 0.0254, 32, places=3)
        self.assertAlmostEqual(outline["path"][3] * 0.0254, 48, places=3)
        self.assertAlmostEqual(outline["path"][4] * 0.0254, 32, places=3)
        self.assertAlmostEqual(outline["path"][6] * 0.0254, 2, places=3)


if __name__ == "__main__":
    unittest.main()

