import json
import tempfile
import unittest
import zipfile
from pathlib import Path

from camcheck import fab

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT/"outputs/manufacturing"
PLAN = ROOT/"design/board.json"


class FabTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board = json.loads(PLAN.read_text(encoding="utf-8"))
        with zipfile.ZipFile(DIR/"Gerber.zip") as z:
            cls.probe = z.read(fab.PROBE)
            cls.paste = z.read(fab.PASTE)

    def test_r1(self):
        result = fab.audit(DIR, PLAN)
        self.assertEqual("PASS", result["state"], result)
        self.assertEqual((331, 71, 69), tuple(result[k] for k in ("pads", "fitted", "placement")))

    def test_charge_jumper_and_origin_confusion(self):
        _, comp, _ = fab.probe(json.loads(self.probe), self.board)
        pos = fab.parts(fab.table(DIR/"Placement.csv"))
        pos["R7"] = dict(pos["R6"])
        pos["J1"]["Mid Y"] = pos["J1"]["Ref Y"]
        errors = fab.compare_assembly(self.board, fab.parts(fab.table(DIR/"BOM.csv")), pos, comp)
        self.assertIn("PNP EXTRA R7", errors)
        self.assertIn("PLACEMENT J1", errors)

    def test_battery_polarity_and_probe_duplicates(self):
        obj = json.loads(self.probe)
        rows = obj["pins"]["rows"]
        for row in rows:
            if row[1] == "J2_1":
                row[6] = "GND"
        rows.append(next(r for r in rows if r[1] == "U1_1"))
        issues, _, _ = fab.probe(obj, self.board)
        self.assertTrue(any("PROBE_NET J2_1" in s for s in issues))
        self.assertIn("DUPLICATE_PAD U1_1", issues)

    def test_paste_flash_or_missing_window(self):
        extra = self.paste+b"\nG01X3950000Y2200000D03*\n"
        self.assertTrue(any(s.startswith("U3_FLASH") for s in fab.check_paste(extra)))
        missing = self.paste.replace(b"X3875000Y2210000", b"X3870000Y2210000", 1)
        self.assertTrue(any(s.startswith("U3_STENCIL") for s in fab.check_paste(missing)))

    def test_r7_mask_is_applied_once_only(self):
        with self.assertRaises(ValueError):
            fab.safe_paste(self.paste)
        additions = b""
        for x in (4760500, 4919500):
            additions += (f"G36*\nG01X{x-45000}Y1640000D02*\n"
                          f"G01X{x+45000}Y1730000D01*\nG37*\n").encode()
        candidate = additions+self.paste
        self.assertTrue(fab.check_paste(candidate))
        self.assertEqual(self.paste, fab.safe_paste(candidate))
        with self.assertRaises(ValueError):
            fab.safe_paste(candidate.replace(b"Y1730000", b"Y1700000", 1))

    def test_incomplete_layers(self):
        with tempfile.TemporaryDirectory() as d:
            dst = Path(d)
            for name in ("BOM.csv", "Placement.csv"):
                (dst/name).write_bytes((DIR/name).read_bytes())
            with zipfile.ZipFile(dst/"Gerber.zip", "w") as z:
                z.writestr("Gerber_TopLayer.GTL", "M02*")
            with self.assertRaises(ValueError):
                fab.audit(dst, PLAN)


if __name__ == "__main__":
    unittest.main()

