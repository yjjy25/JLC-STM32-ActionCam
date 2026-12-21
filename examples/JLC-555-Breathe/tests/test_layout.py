import unittest

from netreader import read_netlist
from pcbreader import MIL, unpack_board


class Board(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pcb, cls.parts, cls.pins, cls.fps = unpack_board()

    def test_schematic_matches_pcb(self):
        parts, pins, _ = read_netlist()
        self.assertEqual(set(self.parts), set(parts))
        for name, component in self.parts.items():
            self.assertEqual(component["attrs"]["Unique ID"], parts[name]["Unique ID"])
        self.assertEqual({k: v for k, v in self.pins.items() if v}, pins)
        self.assertEqual({k for k, v in self.pins.items() if not v}, {"SW1-1", "U2-7"})
        self.assertEqual(sum(len(pads) for pads in self.fps.values()), len(self.pins))

    def test_outline_and_placement(self):
        outline, = [o for _, o in self.pcb["POLY"] if o["layerId"] == 11]
        cmd, x, y, w, h, angle, radius = outline["path"]
        self.assertEqual((cmd, angle), ("R", 0))
        for actual, target in zip((x, y, w, h, radius), (0, 32, 48, 32, 2)):
            self.assertAlmostEqual(actual * MIL, target, places=3)
        for ref, part in self.parts.items():
            self.assertEqual(part["layerId"], 1)
            self.assertTrue(x < part["x"] < x + w and y - h < part["y"] < y, ref)
        for name, front in (("J1", 3.76), ("SW1", 2.45)):
            self.assertEqual(self.parts[name]["angle"], 0)
            self.assertAlmostEqual(self.parts[name]["y"] * MIL, front, places=3)

    def test_usb_shell_slots(self):
        shell = [pad for pad in self.fps["J1"].values() if pad["hole"]]
        self.assertEqual(len(shell), 4)
        for pad in shell:
            self.assertEqual(pad["hole"]["holeType"], "SLOT")
            self.assertTrue(pad["plated"])
            self.assertAlmostEqual(pad["hole"]["height"] * MIL, 0.60, places=3)
            self.assertAlmostEqual(pad["hole"]["width"] * MIL, 1.40, places=3)
        centres = {(round(p["centerX"] * MIL, 2), round(p["centerY"] * MIL, 2)) for p in shell}
        self.assertEqual(centres, {(x, y) for x in (-4.32, 4.32) for y in (-1.95, 1.85)})
