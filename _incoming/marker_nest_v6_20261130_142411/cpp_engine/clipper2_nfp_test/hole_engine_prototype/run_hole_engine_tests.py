import hashlib
import inspect
import sys
from pathlib import Path

from shapely.geometry import Polygon, Point, box
from shapely.affinity import translate

ROOT = Path.cwd()
TEST_ROOT = ROOT / "cpp_engine" / "clipper2_nfp_test" / "hole_engine_prototype"
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(TEST_ROOT))

import hole_candidate_generator as holegen
import markernest.nesting as engine
from markernest.nesting import Piece, nest

print("========== ACTUAL NEST ENGINE TEST ==========")

# Record production source hash before testing
source_path = ROOT / "markernest" / "nesting.py"
before_hash = hashlib.sha256(source_path.read_bytes()).hexdigest()

print("Production nesting.py SHA256:", before_hash)
print("Original _scan_pockets signature:",
      inspect.signature(engine._scan_pockets))

original_scan = engine._scan_pockets

def patched_scan(*args, **kwargs):
    # Preserve all original candidates
    original = list(original_scan(*args, **kwargs))

    col_norm, col_w, col_h, max_y, placed, cur_len = args[:6]

    extra = holegen.generate_hole_candidates(
        col_norm, col_w, col_h, max_y, placed, cur_len
    )

    # Merge without changing original candidate format
    merged = list(dict.fromkeys(original + extra))

    # Retain the original engine's candidate ordering preference
    merged.sort(
        key=lambda c: (
            max(cur_len, c[0] + col_w),
            c[0],
            c[1]
        )
    )
    return merged

def run_case(name, hole, piece, spacing=0):
    master = Polygon(
        [(0,0), (100,0), (100,100), (0,100)],
        [list(hole.exterior.coords)]
    )

    pieces = [
        Piece(name="HOLLOW_MASTER", poly=master, qty=1, rotations=(0,)),
        Piece(name="SMALL_INSERT", poly=piece, qty=1, rotations=(0,))
    ]

    # Baseline: original candidate generation
    baseline = nest(
        pieces=pieces,
        fabric_width=100,
        spacing=spacing,
        edge_margin=0,
        search_trials=1
    )

    # Prototype: original + hole-aware candidates
    engine._scan_pockets = patched_scan
    try:
        improved = nest(
            pieces=pieces,
            fabric_width=100,
            spacing=spacing,
            edge_margin=0,
            search_trials=1
        )
    finally:
        engine._scan_pockets = original_scan

    master_result = next(
        (p for p in improved.placements if p.name == "HOLLOW_MASTER"),
        None
    )
    insert_result = next(
        (p for p in improved.placements if p.name == "SMALL_INSERT"),
        None
    )

    baseline_insert = next(
        (p for p in baseline.placements if p.name == "SMALL_INSERT"),
        None
    )

    if master_result is None or insert_result is None:
        print(name, "FAIL: Pattern missing")
        return False

    # Recover the actual placed hole using the master placement transform.
    # Test cases use rotation 0 and an axis-aligned master.
    master_x, master_y = master_result.poly.bounds[:2]
    placed_hole = translate(hole, master_x, master_y)

    material_overlap = master_result.poly.intersection(
        insert_result.poly
    ).area

    inside = insert_result.poly.within(placed_hole)

    spacing_ok = True
    if spacing > 0:
        safe_hole = placed_hole.buffer(-spacing / 2)
        safe_piece = insert_result.poly.buffer(spacing / 2)
        spacing_ok = (
            not safe_hole.is_empty
            and safe_piece.within(safe_hole)
        )

    print("\nCASE:", name)
    print("Baseline placed:", len(baseline.placements))
    print("Baseline insert in hole:",
          baseline_insert is not None and
          baseline_insert.poly.within(
              translate(hole, master_x, master_y)
          ))
    print("Prototype placed:", len(improved.placements))
    print("Insert bounds:", insert_result.poly.bounds)
    print("Insert inside hole:", inside)
    print("Material overlap:", material_overlap)
    print("Spacing valid:", spacing_ok)
    print("Baseline length:", baseline.length)
    print("Prototype length:", improved.length)

    passed = (
        inside
        and material_overlap < 1e-5
        and spacing_ok
        and len(improved.unplaced) == 0
    )

    print("RESULT:", "PASS" if passed else "FAIL")
    return passed

tests = [
    (
        "L-shaped hole",
        Polygon([(20,20),(80,20),(80,40),(40,40),(40,80),(20,80)]),
        box(0,0,10,10),
        0
    ),
    (
        "U-shaped concave hole",
        Polygon([(20,20),(80,20),(80,80),(65,80),
                 (65,35),(35,35),(35,80),(20,80)]),
        box(0,0,10,10),
        0
    ),
    (
        "Round hole",
        Point(50,50).buffer(20, resolution=64),
        box(0,0,10,10),
        0
    ),
    (
        "Square hole with spacing",
        box(30,30,70,70),
        box(0,0,20,20),
        4
    )
]

passed = 0

for name, hole, piece, spacing in tests:
    if run_case(name, hole, piece, spacing):
        passed += 1

engine._scan_pockets = original_scan

after_hash = hashlib.sha256(source_path.read_bytes()).hexdigest()

print("\n========== SUMMARY ==========")
print("Engine integration tests:", passed, "/", len(tests))
print("Production source unchanged:", before_hash == after_hash)

if before_hash != after_hash:
    raise SystemExit("FAIL: Production source hash changed")

if passed != len(tests):
    raise SystemExit("DIAGNOSTIC: Integration tests need correction")

print("PASS: Prototype integration tests")
print("Production files modified: NO")

