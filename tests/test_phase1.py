import os
import tempfile
import unittest

from shapely.geometry import Polygon

from core.seam_engine import (
    calculate_mitre_ratio,
    generate_cut_contour,
    will_be_bevelled,
)
from core.undo_stack import UndoStack
from core.units import LengthUnit, from_mm, to_mm
from models.project import create_default_sample_project
from persistence.spd_format import load_spd_project, save_spd_project


class TestPhase1Foundation(unittest.TestCase):
    def test_unit_conversion(self):
        self.assertAlmostEqual(to_mm(1.0, LengthUnit.INCH), 25.4, places=4)
        self.assertAlmostEqual(from_mm(25.4, LengthUnit.INCH), 1.0, places=4)
    def test_mitre_ratio(self):
        sq = Polygon([(0,0), (100,0), (100,100), (0,100)])
        self.assertAlmostEqual(calculate_mitre_ratio(sq, 1), 1.4142, places=3)
        self.assertFalse(will_be_bevelled(90.0, 2.5)); self.assertTrue(will_be_bevelled(30.0, 2.5))
    def test_dual_contour(self):
        cut, ok, _ = generate_cut_contour([(0,0),(100,0),(100,100),(0,100)], 10.0)
        self.assertTrue(ok); self.assertEqual(len(cut), 4)
    def test_undo_and_spd(self):
        proj = create_default_sample_project(); undo = UndoStack()
        undo.push_state("Rename", proj); proj.pieces[0].name = "Changed"
        _, restored = undo.undo(proj); self.assertEqual(restored.pieces[0].name, "75x25 cm Block")
        with tempfile.TemporaryDirectory() as d:
            fp = os.path.join(d, "t.spd"); save_spd_project(restored, fp)
            loaded, ok, _ = load_spd_project(fp); self.assertTrue(ok); self.assertEqual(len(loaded.pieces), 1)

if __name__ == "__main__": unittest.main()


