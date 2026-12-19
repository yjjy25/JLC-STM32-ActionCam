import unittest
from camcheck.pins import PACKAGE, inspect, read_io


class PinTests(unittest.TestCase):
    def setUp(self):
        self.rows = read_io("design/io.csv")
        self.io = {row["net"]: row for row in self.rows}

    def test_package(self):
        self.assertEqual(len(PACKAGE), 100)
        self.assertEqual(inspect(self.rows)["issues"], [])
        self.assertEqual(len(self.rows), 38)

    def test_clock_and_spi_cannot_share_pa6(self):
        self.io["LCD_SCK"].update(gpio="PA6", pin="31")
        issues = inspect(self.rows)["issues"]
        self.assertTrue(any(s.startswith("CONFLICT gpio=PA6") for s in issues))

    def test_no_silent_bit_swap(self):
        self.io["D0"]["net"], self.io["D1"]["net"] = "D1", "D0"
        self.assertEqual(len(inspect(self.rows)["issues"]), 2)

    def test_missing_vsync(self):
        self.rows.remove(self.io["VSYNC"])
        self.assertIn("MISSING VSYNC", inspect(self.rows)["issues"])

    def test_reject_wrong_mode_and_pin_zero(self):
        self.io["CAM_RST"].update(mode="output", pin="0")
        self.assertEqual(len(inspect(self.rows)["issues"]), 2)

