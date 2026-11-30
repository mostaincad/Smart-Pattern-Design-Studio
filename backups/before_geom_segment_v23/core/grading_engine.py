import math
from models.project import PatternPiece, PatternPoint

DEFAULT_SIZE_SET = ["XXS", "XS", "S", "M", "L", "XL", "XXL", "XXXL"]
SIZE_COLORS = {
    "XXS": "#0284C7", "XS": "#059669", "S": "#16A34A", "M": "#111827",
    "L": "#D97706", "XL": "#DC2626", "XXL": "#7C3AED", "XXXL": "#DB2777"
}

def align_grainline_axis(piece: PatternPiece, mode: str = "H") -> None:
    xs = [p.x for p in piece.points]
    ys = [p.y for p in piece.points]
    if not xs or not ys:
        return
    cx, cy = (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    if mode == "H":
        span = max(30.0, w * 0.65)
        piece.grainline = ((round(cx - span / 2.0, 2), round(cy, 2)), (round(cx + span / 2.0, 2), round(cy, 2)))
    else:
        span = max(30.0, h * 0.65)
        piece.grainline = ((round(cx, 2), round(cy - span / 2.0, 2)), (round(cx, 2), round(cy + span / 2.0, 2)))

def compute_graded_polygons(piece: PatternPiece, sizes: list = None, base_size: str = "M") -> dict:
    sizes = sizes or list(getattr(piece, "size_set", DEFAULT_SIZE_SET))
    if base_size not in sizes and sizes:
        base_size = sizes[len(sizes) // 2]
    base_idx = sizes.index(base_size) if base_size in sizes else 0
    rules = getattr(piece, "grade_rules", dict())
    xs = [p.x for p in piece.points]
    ys = [p.y for p in piece.points]
    cx, cy = (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0

    result = dict()
    for s_idx, sz in enumerate(sizes):
        step = s_idx - base_idx
        poly_pts = list()
        for pt_i, pt in enumerate(piece.points):
            pt_rule = rules.get(pt_i, dict())
            if sz in pt_rule:
                dx, dy = pt_rule[sz]
            else:
                # Smart proportional default grade if custom point rule not yet entered
                rx = (pt.x - cx) / max(1.0, (max(xs) - min(xs)) / 2.0)
                ry = (pt.y - cy) / max(1.0, (max(ys) - min(ys)) / 2.0)
                dx = round(step * 10.0 * rx, 2)
                dy = round(step * 6.0 * ry, 2)
            poly_pts.append((round(pt.x + dx, 2), round(pt.y + dy, 2)))
        result[sz] = poly_pts
    return result
