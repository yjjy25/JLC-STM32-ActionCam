"""Check the timer and its LED current feedback path in the actual export."""
import unittest

from netreader import expect_pins, read_netlist


class BreathingLight(unittest.TestCase):
    def setUp(self):
        self.parts, self.pins, self.nets = read_netlist()

    def test_timer(self):
        self.assertEqual(self.parts["U2"]["Manufacturer Part"], "LMC555CMX/NOPB")
        expect_pins(self.pins, {
            "GND": "U2-1 C4-2 C5-2 C6-2",
            "VLED": "U2-4 U2-8 C6-1",
            "RAMP": "U2-2 U2-6 R6-2 C4-1 R7-1",
            "DRIVE": "U2-3 R6-1",
            "CTRL": "U2-5 C5-1",
        })
        self.assertNotIn("U2-7", self.pins)
        self.assertEqual(self.parts["C4"]["Value"], "22uF")
        self.assertEqual(self.parts["R6"]["Value"], "100kΩ")
        self.assertEqual(self.parts["C5"]["Value"], "10nF")
        self.assertEqual(self.parts["C6"]["Value"], "100nF")

    def test_current_feedback(self):
        self.assertEqual(self.parts["U3"]["Manufacturer Part"], "TLV9001IDBVR")
        self.assertEqual(self.parts["D3"]["Manufacturer Part"], "17-21SURC/S530-A3/TR8")
        expect_pins(self.pins, {
            "GND": "U3-2 R8-2 R11-2 C7-2",
            "VLED": "U3-5 R9-2 C7-1",
            "LEVEL": "U3-3 R7-2 R8-1",
            "FB": "U3-4 R9-1 R10-1 C8-2",
            "LED_A": "U3-1 D3-1 C8-1",
            "SENSE": "D3-2 R10-2 R11-1",
        })
        for ref, value in {"R7": "1MΩ", "R8": "470kΩ", "R9": "100kΩ",
                           "R10": "12kΩ", "R11": "150Ω", "C7": "100nF",
                           "C8": "1nF"}.items():
            self.assertEqual(self.parts[ref]["Value"], value, ref)

    def test_complete_netlist(self):
        self.assertEqual((len(self.parts), len(self.pins), len(self.nets)), (30, 82, 18))
        self.assertTrue(all(len(pins) >= 2 for pins in self.nets.values()))
        self.assertTrue(all(p["Convert to PCB"] == "yes" for p in self.parts.values()))
