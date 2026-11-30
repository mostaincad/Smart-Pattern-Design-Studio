import unittest

from core.garment_ops import (
    add_dart_on_edge,
    add_hem_turnup_on_edge,
    add_pleat_on_edge,
    add_typed_notch_on_edge,
)
from models.project import PatternPiece, PatternPoint


class TestGarmentConstruction(unittest.TestCase):
    def test_notch_dart_pleat_hem(self):
        p = PatternPiece("Bodice", points=[PatternPoint(0, 0), PatternPoint(0, 300), PatternPoint(250, 300), PatternPoint(250, 0)])
        self.assertTrue(add_typed_notch_on_edge(p, 0, 100.0, "T", 6.0))
        self.assertEqual(p.notches[0].notch_type, "T")
        self.assertTrue(add_dart_on_edge(p, 1, 25.0, 80.0))
        self.assertEqual(len(p.drill_holes), 1)
        self.assertTrue(add_hem_turnup_on_edge(p, 1, 20.0))
        self.assertEqual(len(p.internal_lines), 1)
        p2 = PatternPiece("Skirt", points=[PatternPoint(0, 0), PatternPoint(0, 300), PatternPoint(250, 300), PatternPoint(250, 0)])
        self.assertTrue(add_pleat_on_edge(p2, 1, 30.0, "Box"))
        self.assertEqual(len(p2.points), 7)

if __name__ == "__main__":
    unittest.main()

