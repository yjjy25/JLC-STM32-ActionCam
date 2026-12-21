import unittest

from netreader import expect_pins, read_netlist


def verify_cc(nets):
    for side, pin, resistor in [(1, "A5", "R1"), (2, "B5", "R2")]:
        if nets.get(f"CC{side}") != {f"J1-{pin}", resistor + "-1"}:
            raise ValueError(f"CC{side} needs its own Rd")


class Power(unittest.TestCase):
    def setUp(self):
        self.parts, self.pins, self.nets = read_netlist()

    def test_usb(self):
        verify_cc(self.nets)
        for ref in ("R1", "R2"):
            self.assertEqual(self.parts[ref]["Value"], "5.1kΩ")
        expect_pins(self.pins, {
            "GND": "R1-2 R2-2 J1-A12 J1-B12 J1-1 J1-2 J1-3 J1-4",
            "VBUS": "J1-A9 J1-B9 F1-1",
            "VUSB": "F1-2",
        })

    def test_charge(self):
        self.assertEqual(self.parts["U1"]["Manufacturer Part"], "MCP73831T-2ACI/OT")
        expect_pins(self.pins, {
            "VUSB": "U1-4 C1-1 R4-1", "GND": "U1-2 J2-2 R3-2 C1-2 C2-2",
            "BAT": "U1-3 C2-1 J2-1", "PROG": "U1-5 R3-1",
            "STAT": "U1-1 D2-2", "CHG_A": "R4-2 D2-1",
        })
        self.assertEqual(self.parts["R4"]["Value"], "2.2kΩ")
        self.assertEqual(self.parts["C1"]["Value"], "4.7uF")
        self.assertEqual(self.parts["C2"]["Value"], "10uF")
        rprog = self.parts["R3"]["Value"]
        self.assertTrue(rprog.endswith("kΩ"))
        self.assertAlmostEqual(1000 / float(rprog[:-2]), 83.33, places=2)

    def test_load_sharing(self):
        self.assertEqual(self.parts["Q1"]["Manufacturer Part"], "AO3401A")
        expect_pins(self.pins, {
            "VUSB": "D1-2 Q1-1 R5-1", "BAT": "Q1-3",
            "SYS": "D1-1 Q1-2 SW1-3", "VLED": "SW1-2 C3-1",
            "GND": "R5-2 C3-2 SW1-4 SW1-5",
        })
        self.assertNotIn("SW1-1", self.pins)
        self.assertEqual(self.parts["R5"]["Value"], "10kΩ")

    def test_missing_cc2_is_caught(self):
        # Test a faulty in-memory copy without editing the EDA project.
        damaged = dict(self.nets, CC2={"J1-B5"})
        with self.assertRaisesRegex(ValueError, "CC2"):
            verify_cc(damaged)


if __name__ == "__main__":
    unittest.main()
