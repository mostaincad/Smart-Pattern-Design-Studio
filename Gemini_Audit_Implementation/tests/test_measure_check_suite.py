import sys

sys.path.insert(0, r"C:\Users\Mostain\SmartPatternDesignStudio")
from Gemini_Audit_Implementation.engines.measure_check_engine import (
    assembly_pieces_exact,
    marry_pieces_exact,
    walk_piece_along_edge,
)
from models.project import PatternPiece, PatternPoint


def run_tests():
    p_mob = PatternPiece("Sleeve", "SL-1", points=[PatternPoint(0.0, 0.0), PatternPoint(100.0, 0.0), PatternPoint(100.0, 200.0)], position=(10.0, 20.0))
    p_fix = PatternPiece("Bodice", "BD-1", points=[PatternPoint(0.0, 0.0), PatternPoint(150.0, 0.0), PatternPoint(150.0, 300.0)], position=(200.0, 100.0))
    marry_pieces_exact(p_mob, 1, p_fix, 0)
    assert abs((p_mob.position[0] + p_mob.points[1].x) - 200.0) < 1e-12
    assert abs((p_mob.position[1] + p_mob.points[1].y) - 100.0) < 1e-12

    p_mob2 = PatternPiece("Collar", "CL-1", points=[PatternPoint(0.0, 0.0), PatternPoint(0.0, 100.0), PatternPoint(40.0, 100.0)], position=(0.0, 0.0))
    deg = assembly_pieces_exact(p_mob2, 0, 1, p_fix, 0, 1)
    assert abs(abs(deg) - 90.0) < 1e-9
    assert abs((p_mob2.position[0] + p_mob2.points[0].x) - 200.0) < 1e-12
    assert abs((p_mob2.position[0] + p_mob2.points[1].x) - 300.0) < 1e-12

    res = walk_piece_along_edge(p_mob, 0, p_fix, 0, fraction=0.5)
    assert abs(res["fixed_length_mm"] - 150.0) < 1e-9
    assert abs(res["mobile_length_mm"] - 100.0) < 1e-9
    assert abs(res["diff_mm"] - (-50.0)) < 1e-9
    print("ALL ASSEMBLY, MARRY & WALKING PIECES IEEE-754 PRECISION TESTS PASSED!")

if __name__ == "__main__":
    run_tests()
