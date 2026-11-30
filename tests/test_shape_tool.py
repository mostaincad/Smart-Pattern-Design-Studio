import unittest

from core.shape_ops import (
    divide_segment_equal,
    insert_signed_points_from_vertex,
    round_single_corner,
    set_piece_origin_to_point,
    set_segment_length,
)
from models.project import PatternPiece, PatternPoint


class TestShapeToolComplete(unittest.TestCase):
    def test_signed_point_insertion(self):
        pts = [PatternPoint(0, 0), PatternPoint(750, 0), PatternPoint(750, 250), PatternPoint(0, 250)]
        self.assertTrue(insert_signed_points_from_vertex(pts, 1, [50.0, -20.0], True))
        self.assertEqual(len(pts), 6)
        self.assertIn((730.0, 0.0), [(p.x, p.y) for p in pts])
        self.assertIn((750.0, 50.0), [(p.x, p.y) for p in pts])

    def test_divide_and_set_length(self):
        pts = [PatternPoint(0, 0), PatternPoint(100, 0), PatternPoint(100, 100), PatternPoint(0, 100)]
        pts = divide_segment_equal(pts, 0, 4)
        self.assertEqual(len(pts), 7)
        self.assertTrue(set_segment_length(pts, 0, 50.0))
        self.assertAlmostEqual(pts[1].x, 50.0)

    def test_single_corner_fillet_and_origin(self):
        pts = [PatternPoint(10, 10), PatternPoint(110, 10), PatternPoint(110, 110), PatternPoint(10, 110)]
        ox, oy = set_piece_origin_to_point(pts, 0)
        self.assertEqual((ox, oy), (10.0, 10.0))
        self.assertEqual(len(round_single_corner(pts, 1, 10.0, arc_steps=4)), 8)

    def test_dual_handle_bezier_contour(self):
        piece = PatternPiece("Test", points=[PatternPoint(0, 0, ctrl_x=30, ctrl_y=-20, ctrl2_x=70, ctrl2_y=-20), PatternPoint(100, 0), PatternPoint(100, 100), PatternPoint(0, 100)])
        self.assertEqual(len(piece.get_seam_coords()), 19)

if __name__ == "__main__":
    unittest.main()

