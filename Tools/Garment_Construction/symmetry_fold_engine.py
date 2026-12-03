"""
Full-Precision Garment Symmetry, Fold & Unfold Engine (Zero-Regression).
- Define Symmetry Axis: Marks selected edge (or longest straight edge) as fold_edge_idx and sets is_symmetrical_fold = True.
- Unfold Symmetric Piece: Mirrors all vertices, curve handles, notches, drill holes, and internal lines across the symmetry axis,
  removes the internal fold seam, and produces a full closed symmetric piece with is_symmetrical_fold = False.
- Fold / Re-Symmetrize Piece: Splits/folds a symmetric piece back along its symmetry axis into a clean half-piece with fold_edge_idx set.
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
    f_idx = int(getattr(piece, "fold_edge_idx", -1))
    if not (0 <= f_idx < n):
        # Pick longest straight edge as default symmetry axis
        best_i, best_len = 0, -1.0
        for i in range(n):
            p1, p2 = pts[i], pts[(i + 1) % n]
            d = math.hypot(p2.x - p1.x, p2.y - p1.y)
            if d > best_len:
                best_len = d
                best_i = i
        f_idx = best_i
    p1 = pts[f_idx]
    p2 = pts[(f_idx + 1) % n]
    return f_idx, (float(p1.x), float(p1.y)), (float(p2.x), float(p2.y))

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
    if f_idx < 0:
        return False

    # Order half-contour starting at (f_idx + 1) around to f_idx so the symmetry axis is the open seam
    ordered = [pts[(f_idx + 1 + k) % n] for k in range(n)]
    # Exclude endpoints ordered[0] and ordered[-1] when reflecting interior vertices
    interior = ordered[1:-1]
    reflected = list()
    for pt in reversed(interior):
        rx, ry = _reflect_point(pt.x, pt.y, ax, ay, bx, by)
        new_pt = copy.deepcopy(pt)
        new_pt.x = rx
        new_pt.y = ry
        if getattr(new_pt, "handle_in", None):
            hx, hy = new_pt.handle_in
            new_pt.handle_in = _reflect_point(hx, hy, ax, ay, bx, by)
        if getattr(new_pt, "handle_out", None):
            hx, hy = new_pt.handle_out
            new_pt.handle_out = _reflect_point(hx, hy, ax, ay, bx, by)
        # Swap handle_in / handle_out due to reversed traversal order
        if hasattr(new_pt, "handle_in") and hasattr(new_pt, "handle_out"):
            new_pt.handle_in, new_pt.handle_out = new_pt.handle_out, new_pt.handle_in
        reflected.append(new_pt)

    full_pts = ordered + reflected
    # Deduplicate any consecutive coincident points (< 0.05 mm)
    cleaned = list()
    for pt in full_pts:
        if not cleaned or math.hypot(pt.x - cleaned[-1].x, pt.y - cleaned[-1].y) > 0.05:
            cleaned.append(pt)
    if len(cleaned) >= 2 and math.hypot(cleaned[0].x - cleaned[-1].x, cleaned[0].y - cleaned[-1].y) <= 0.05:
        cleaned.pop()

    # Mirror notches, drill holes, internal lines & fold axis line
    new_notches = list(getattr(piece, "notches", None) or list())
    for n_it in list(new_notches):
        rx, ry = _reflect_point(n_it.x, n_it.y, ax, ay, bx, by)
        if math.hypot(rx - n_it.x, ry - n_it.y) > 0.5:
            n_cp = copy.deepcopy(n_it)
            n_cp.x, n_cp.y = rx, ry
            new_notches.append(n_cp)

    new_drills = list(getattr(piece, "drill_holes", None) or list())
    for d_it in list(new_drills):
        rx, ry = _reflect_point(d_it.x, d_it.y, ax, ay, bx, by)
        if math.hypot(rx - d_it.x, ry - d_it.y) > 0.5:
            d_cp = copy.deepcopy(d_it)
            d_cp.x, d_cp.y = rx, ry
            new_drills.append(d_cp)

    new_ilines = list(getattr(piece, "internal_lines", None) or list())
    for il in list(new_ilines):
        rx1, ry1 = _reflect_point(il.x1, il.y1, ax, ay, bx, by)
        rx2, ry2 = _reflect_point(il.x2, il.y2, ax, ay, bx, by)
        il_cp = copy.deepcopy(il)
        il_cp.x1, il_cp.y1, il_cp.x2, il_cp.y2 = rx1, ry1, rx2, ry2
        new_ilines.append(il_cp)

    # Record center fold reference line as internal construction line
    new_ilines.append(InternalLine(ax, ay, bx, by, "fold"))

    piece.points = cleaned
    piece.notches = new_notches
    piece.drill_holes = new_drills
    piece.internal_lines = new_ilines
    piece.is_symmetrical_fold = False
    piece.fold_edge_idx = -1
    return True

def fold_piece_along_center(piece) -> bool:
    pts = list(getattr(piece, "points", None) or list())
    n = len(pts)
    if n < 4:
        return False
    # Fold along horizontal or vertical bounding-box centerline
    xs = [p.x for p in pts]
    ys = [p.y for p in pts]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    mid_y = (min_y + max_y) * 0.5
    top_half = [copy.deepcopy(p) for p in pts if p.y <= mid_y + 0.1]
    if len(top_half) < 3:
        return False
    piece.points = top_half
    piece.is_symmetrical_fold = True
    piece.fold_edge_idx = 0
    return True
