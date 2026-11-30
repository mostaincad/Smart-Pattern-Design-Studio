from models.project import PatternPiece, PatternPoint
from Tools.Grading.sub_tools.Grade_Table.module import compute_graded_polygons, DEFAULT_SIZES

def test_grading_increments_and_base_preservation():
    pts = [PatternPoint(0.0, 0.0), PatternPoint(100.0, 0.0), PatternPoint(100.0, 200.0), PatternPoint(0.0, 200.0)]
    piece = PatternPiece("TestFront", "TF-01", points=pts)
    rules = {1: (10.0, 0.0), 2: (10.0, 15.0), 3: (0.0, 15.0)}
    nested = compute_graded_polygons(piece, "M", DEFAULT_SIZES, rules)
    assert nested["M"] == [(0.0, 0.0), (100.0, 0.0), (100.0, 200.0), (0.0, 200.0)]
    assert nested["L"] == [(0.0, 0.0), (110.0, 0.0), (110.0, 215.0), (0.0, 215.0)]
    assert nested["S"] == [(0.0, 0.0), (90.0, 0.0), (90.0, 185.0), (0.0, 185.0)]
