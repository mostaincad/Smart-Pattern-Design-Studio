import os
import tempfile
import unittest

from core.shape_generator import generate_shape_piece
from models.project import SPDProject
from persistence.spd_format import load_spd_project, save_spd_project
from ui.left_toolbar import MAIN_TOOLS


class TestNavigationAndShapeGenerator(unittest.TestCase):
    def test_seven_main_tools_order(self):
        expected = [
            "Pattern Management", "Geometry Editing", "Drafting Tools",
            "Garment Construction", "Pattern Grading", "Measurement & Verification", "Shape Generator"
        ]
        self.assertEqual([t[0].replace("\n", " ") for t in MAIN_TOOLS], expected)

    def test_shape_generator_and_spd_persistence(self):
        piece, msg = generate_shape_piece("Garment Shape Generator", "Bodice Front Block (Half)", 260.0, 420.0, 80.0, 6, "Front_Bodice")
        self.assertIsNotNone(piece)
        self.assertEqual(msg, "VALID")
        proj = SPDProject("Gen Test", unit="cm", pieces=[piece])
        fd, path = tempfile.mkstemp(suffix=".spd")
        os.close(fd)
        try:
            ok_s, _ = save_spd_project(proj, path)
            self.assertTrue(ok_s)
            loaded, ok_l, _ = load_spd_project(path)
            self.assertTrue(ok_l)
            self.assertEqual(loaded.pieces[0].name, "Front_Bodice")
            self.assertEqual(len(loaded.pieces[0].points), 6)
        finally:
            if os.path.exists(path): os.remove(path)

if __name__ == "__main__":
    unittest.main()



