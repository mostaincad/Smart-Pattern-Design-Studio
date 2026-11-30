import unittest
import math

class MockPoint:
    def __init__(self, x, y):
        self.x = float(x)
        self.y = float(y)

class MockContour:
    def __init__(self, pts):
        self.points = pts

class MockLine:
    def __init__(self, pts):
        self.points = pts

class MockPiece:
    def __init__(self):
        self.name = "Test Pattern"
        self.is_blocked = False
        self.rotation = 45.0
        # ৪৫ ডিগ্রি কোণে বাঁকানো কনট্যুর
        self.cut_contour = MockContour([MockPoint(0, 0), MockPoint(10, 10), MockPoint(5, 15), MockPoint(-5, 5)])
        # ৪৫ ডিগ্রি কোণে বাঁকানো গ্রেইন লাইন
        self.internal_lines = [MockLine([MockPoint(0, 0), MockPoint(10, 10)])]
        self.notches = []

class MockCanvas:
    def __init__(self, piece):
        self.current_piece = piece
        self.updated = False
    def update(self):
        self.updated = True
    def save_undo_state(self, msg):
        pass

class TestAlignGrainAxis(unittest.TestCase):
    def test_horizontal_alignment(self):
        from Tools.Pattern_Management.sub_tools.Align_Grain_Axis.module import execute
        piece = MockPiece()
        canvas = MockCanvas(piece)

        # প্রাথমিক কোণ ৪৫ ডিগ্রি। হরাইজন্টাল এলাইন করলে গ্রেইন লাইনের dy হবে ০
        success = execute(canvas, piece, mode="horiz")
        self.assertTrue(success)
        gl_pts = piece.internal_lines[0].points
        dy = gl_pts[1].y - gl_pts[0].y
        self.assertAlmostEqual(dy, 0.0, places=4)

if __name__ == '__main__':
    unittest.main()
