import unittest


class MockPoint:
    def __init__(self, x, y):
        self.x = x
        self.y = y

class MockContour:
    def __init__(self, pts):
        self.points = pts

class MockPiece:
    def __init__(self):
        self.name = "Test Block"
        self.is_blocked = False
        self.fx = 0
        self.cut_contour = MockContour([MockPoint(10, 0), MockPoint(20, 0), MockPoint(20, 10), MockPoint(10, 10)])
        self.seam_contour = MockContour([MockPoint(11, 1), MockPoint(19, 1), MockPoint(19, 9), MockPoint(11, 9)])
        self.notches = []
        self.internal_lines = []

class MockCanvas:
    def __init__(self, piece):
        self.current_piece = piece
        self.updated = False
    def update(self):
        self.updated = True
    def save_undo_state(self, msg):
        pass

class TestFlipHorizontal(unittest.TestCase):
    def test_flip_math_and_reversal(self):
        from Tools.Pattern_Management.sub_tools.Flip_Horizontal.module import execute
        piece = MockPiece()
        canvas = MockCanvas(piece)
        success = execute(canvas, piece)
        self.assertTrue(success)
        self.assertEqual(piece.fx, 1)
        self.assertTrue(canvas.updated)

if __name__ == '__main__':
    unittest.main()
