"""
Full-Precision Garment Symmetry, Fold & Unfold Engine (Zero-Regression Standard).
"""
import math
import copy
from models.project import PatternPoint, Notch, DrillHole, InternalLine

def _reflect_point(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> tuple[float, float]:
    dx, dy = bx - ax, by - ay
    len_sq = dx * dx + dy * dy
    if len_sq < 1e-12:
        return (px, py)
    t = ((px - ax) * dx + (py - ay) * dy) / len_sq
    proj_x = ax + t * dx
    proj_y = ay + t * dy
    return (2.0 * proj_x - px, 2.0 * proj_y - py)

def get_symmetry_axis_points(piece) -> tuple[int, tuple[float, float], tuple[float, float]]:
    pts = list(getattr(piece, "points", None) or list())
    n = len(pts)
    if n < 2:
        return -1, (0.0, 0.0), (0.0, 0.0)

    # Priority 1: Check if user defined a symmetry_fold internal line
    for il in getattr(piece, "internal_lines", []):
        if getattr(il, "line_type", "") in ("symmetry_fold", "fold") or getattr(il, "label", "") in ("SYMMETRY AXIS", "ON FOLD"):
            for i in range(n):
                p1, p2 = pts[i], pts[(i + 1) % n]
                d1 = math.hypot(p1.x - il.x1, p1.y - il.y1) + math.hypot(p2.x - il.x2, p2.y - il.y2)
                d2 = math.hypot(p1.x - il.x2, p1.y - il.y2) + math.hypot(p2.x - il.x1, p2.y - il.y1)
                if d1 < 8.0 or d2 < 8.0:
                    return i, (float(p1.x), float(p1.y)), (float(p2.x), float(p2.y))
            return -1, (float(il.x1), float(il.y1)), (float(il.x2), float(il.y2))

    # Priority 2: Use fold_edge_idx if set
    f_idx = int(getattr(piece, "fold_edge_idx", -1))
    if 0 <= f_idx < n:
        p1 = pts[f_idx]
        p2 = pts[(f_idx + 1) % n]
        return f_idx, (float(p1.x), float(p1.y)), (float(p2.x), float(p2.y))

    # Priority 3: Fallback to the most vertical edge (Center Front/Back), NEVER the diagonal shoulder!
    best_i = 0
    min_ratio = 999.0
    for i in range(n):
        p1, p2 = pts[i], pts[(i + 1) % n]
        dx = abs(p2.x - p1.x)
        dy = abs(p2.y - p1.y)
        if math.hypot(dx, dy) > 15.0:
            ratio = dx / (dy + 1e-5)
            if ratio < min_ratio:
                min_ratio = ratio
                best_i = i

    p1 = pts[best_i]
    p2 = pts[(best_i + 1) % n]
    return best_i, (float(p1.x), float(p1.y)), (float(p2.x), float(p2.y))

def define_symmetry_axis(piece, edge_idx: int = -1) -> bool:
    pts = list(getattr(piece, "points", None) or list())
    if len(pts) < 3:
        return False
    if 0 <= edge_idx < len(pts):
        f_idx = int(edge_idx)
    else:
        f_idx, _, _ = get_symmetry_axis_points(piece)
    piece.fold_edge_idx = f_idx
    piece.is_symmetrical_fold = True
    piece.mirror_pair = False
    return True

def unfold_symmetric_piece(piece) -> bool:
    pts = list(getattr(piece, "points", None) or list())
    n = len(pts)
    if n < 3:
        return False
    f_idx, (ax, ay), (bx, by) = get_symmetry_axis_points(piece)
    if f_idx < 0 and math.hypot(bx - ax, by - ay) < 1e-4:
        return False

    ordered = [pts[(f_idx + 1 + k) % n] for k in range(n)] if f_idx >= 0 else list(pts)
    interior = ordered[1:-1] if f_idx >= 0 else ordered
    reflected = list()

    for pt in reversed(interior):
        rx, ry = _reflect_point(pt.x, pt.y, ax, ay, bx, by)
        new_pt = copy.deepcopy(pt)
        new_pt.x = rx
        new_pt.y = ry

        # Reflect Bezier control points across symmetry axis!
        c1x = getattr(new_pt, "ctrl_x", None)
        c1y = getattr(new_pt, "ctrl_y", None)
        c2x = getattr(new_pt, "ctrl2_x", None)
        c2y = getattr(new_pt, "ctrl2_y", None)

        rc1x, rc1y = (_reflect_point(float(c1x), float(c1y), ax, ay, bx, by) if c1x is not None and c1y is not None else (None, None))
        rc2x, rc2y = (_reflect_point(float(c2x), float(c2y), ax, ay, bx, by) if c2x is not None and c2y is not None else (None, None))

        # Reverse traversal order requires swapping C1 and C2!
        if rc2x is not None:
            new_pt.ctrl_x, new_pt.ctrl_y = rc2x, rc2y
            new_pt.ctrl2_x, new_pt.ctrl2_y = rc1x, rc1y
        elif rc1x is not None:
            new_pt.ctrl_x, new_pt.ctrl_y = rc1x, rc1y

        if getattr(new_pt, "handle_in", None):
            new_pt.handle_in = _reflect_point(new_pt.handle_in[0], new_pt.handle_in[1], ax, ay, bx, by)
        if getattr(new_pt, "handle_out", None):
            new_pt.handle_out = _reflect_point(new_pt.handle_out[0], new_pt.handle_out[1], ax, ay, bx, by)
        if hasattr(new_pt, "handle_in") and hasattr(new_pt, "handle_out"):
            new_pt.handle_in, new_pt.handle_out = new_pt.handle_out, new_pt.handle_in

        reflected.append(new_pt)

    full_pts = ordered + reflected if f_idx >= 0 else ordered
    cleaned = list()
    for pt in full_pts:
        if not cleaned or math.hypot(pt.x - cleaned[-1].x, pt.y - cleaned[-1].y) > 0.05:
            cleaned.append(pt)
    if len(cleaned) >= 2 and math.hypot(cleaned[0].x - cleaned[-1].x, cleaned[0].y - cleaned[-1].y) <= 0.05:
        cleaned.pop()

    # Mirror internal lines cleanly with curve controls reflected
    new_ilines = list()
    for il in list(getattr(piece, "internal_lines", None) or list()):
        if getattr(il, "line_type", "") in ("symmetry_fold", "fold"):
            continue
        new_ilines.append(il)
        rx1, ry1 = _reflect_point(il.x1, il.y1, ax, ay, bx, by)
        rx2, ry2 = _reflect_point(il.x2, il.y2, ax, ay, bx, by)
        il_cp = copy.deepcopy(il)
        il_cp.x1, il_cp.y1, il_cp.x2, il_cp.y2 = rx1, ry1, rx2, ry2

        c1x = getattr(il, "ctrl_x", None)
        c1y = getattr(il, "ctrl_y", None)
        c2x = getattr(il, "ctrl2_x", None)
        c2y = getattr(il, "ctrl2_y", None)
        if c1x is not None and c1y is not None:
            il_cp.ctrl_x, il_cp.ctrl_y = _reflect_point(float(c1x), float(c1y), ax, ay, bx, by)
        if c2x is not None and c2y is not None:
            il_cp.ctrl2_x, il_cp.ctrl2_y = _reflect_point(float(c2x), float(c2y), ax, ay, bx, by)
        new_ilines.append(il_cp)

    new_ilines.append(InternalLine(ax, ay, bx, by, "fold"))

    piece.points = cleaned
    piece.internal_lines = new_ilines
    piece.is_symmetrical_fold = False
    piece.fold_edge_idx = -1
    return True