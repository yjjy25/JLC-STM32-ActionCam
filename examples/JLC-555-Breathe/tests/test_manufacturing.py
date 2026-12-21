import unittest
import zipfile

from netreader import ROOT


OUT = ROOT / "outputs"


class ManufacturingExports(unittest.TestCase):
    def test_exports_are_present(self):
        with zipfile.ZipFile(OUT / "JLC-555-Breathe-Gerber.zip") as archive:
            names = set(archive.namelist())
        for name in (
            "Gerber_TopLayer.GTL",
            "Gerber_BottomLayer.GBL",
            "Gerber_TopSilkscreenLayer.GTO",
            "Gerber_BoardOutlineLayer.GKO",
            "Drill_PTH_Through.DRL",
        ):
            self.assertIn(name, names)
        self.assertGreater((OUT / "JLC-555-Breathe-BOM.csv").stat().st_size, 500)
        self.assertGreater((OUT / "JLC-555-Breathe-PNP.csv").stat().st_size, 1000)
        self.assertGreater((OUT / "JLC-555-Breathe-PCB.net").stat().st_size, 1000)
        self.assertGreater((OUT / "JLC-555-Breathe.step").stat().st_size, 1000000)


if __name__ == "__main__":
    unittest.main()
