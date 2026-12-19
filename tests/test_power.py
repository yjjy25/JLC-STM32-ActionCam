import json
import subprocess
import sys
import unittest
from pathlib import Path

from camcheck.power import evaluate


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.profile = json.loads(Path("design/power.json").read_text(encoding="utf-8"))

    def test_default(self):
        b = evaluate(self.profile)
        self.assertEqual((b.state, b.average_ma, b.peak_ma), ("PASS", 210, 530))
        self.assertAlmostEqual(b.runtime_h, 3.844, places=2)
        self.assertAlmostEqual(b.charge_typ_ma, 249.30, places=1)
        self.assertGreater(b.charge_high_ma, b.charge_typ_ma)

    def test_low_and_exact_threshold(self):
        for v in (3.2, 3.3):
            b = evaluate(self.profile, v)
            self.assertEqual(b.issues, ("LOW_VOLTAGE",))
            self.assertGreater(b.battery_peak_ma, evaluate(self.profile).battery_peak_ma)

    def test_inrush_does_not_change_average(self):
        b = evaluate(self.profile, extra_peak_ma=300)
        self.assertEqual(b.issues, ("RAIL_OVERLOAD", "CELL_BUDGET"))
        self.assertEqual(b.runtime_h, evaluate(self.profile).runtime_h)

    def test_charge_current_tolerance(self):
        self.profile["charge"]["iset_ohm"] = 3000
        self.assertIn("CHARGE_BUDGET", evaluate(self.profile).issues)

    def test_units_and_missing_limits(self):
        for v in (0, 5, float("nan"), float("inf"), True):
            with self.assertRaises(ValueError):
                evaluate(self.profile, v)
        self.profile["rail"]["peak_efficiency"] = 85
        with self.assertRaises(ValueError):
            evaluate(self.profile)

    def test_exit_codes(self):
        for args, expected in (([], 0), (["--cell-v", "3.2"], 1),
                               (["--extra-peak-ma", "300"], 1), (["--cell-v", "nan"], 2)):
            p = subprocess.run([sys.executable, "-m", "camcheck", "power", *args],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, expected, p.stderr)
            if expected != 2:
                self.assertIn("state", json.loads(p.stdout))

