# -*- coding: utf-8 -*-
import math, copy
from models.project import PatternPoint, InternalLine

def _reflect_vec(gx: float, gy: float, ux: float, uy: float) -> tuple[float, float]:
    dot = gx * ux + gy * uy
    return round(2.0 * dot * ux - gx, 4), round(2.0 * dot * uy - gy, 4)

def _copy_and_reflect_grading(src_pt, dst_pt, ax: float, ay: float, bx: float, by: float, is_on_axis: bool = False) -> None:
    dst_pt.is_grade_point = bool(getattr(src_pt, "is_grade_point", True))
    dx, dy = bx - ax, by - ay
    L = math.hypot(dx, dy)
    ux, uy = (dx / L, dy / L) if L >= 1e-12 else (1.0, 0.0)

    gd = getattr(src_pt, "x9_grade", None)
    if isinstance(gd, dict):
        out = {}
        for sz, pair in gd.items():
            if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                gx, gy = float(pair[0]), float(pair[1])
                if is_on_axis:
                    out[sz] = (round(gx, 4), round(gy, 4))
                else:
                    out[sz] = _reflect_vec(gx, gy, ux, uy)
            else:
                out[sz] = copy.deepcopy(pair)
        dst_pt.x9_grade = out

    if hasattr(src_pt, "_x9_assigned_sizes"):
        dst_pt._x9_assigned_sizes = set(getattr(src_pt, "_x9_assigned_sizes") or set())

    for attr in ("grade_rules", "grading", "deltas"):
        val = getattr(src_pt, attr, None)
        if isinstance(val, dict):
            out_r = {}
            for sz, pair in val.items():
                if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                    gx, gy = float(pair[0]), float(pair[1])
                    out_r[sz] = (round(gx, 4), round(gy, 4)) if is_on_axis else _reflect_vec(gx, gy, ux, uy)
                else:
                    out_r[sz] = copy.deepcopy(pair)
            setattr(dst_pt, attr, out_r)

def _reflect_point(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> tuple[float, float]:
    dx, dy = bx - ax, by - ay
    d2 = dx * dx + dy * dy
    if d2 < 1e-12:
        return (float(px), float(py))
    t = ((px - ax) * dx + (py - ay) * dy) / d2
    return (round(2.0 * (ax + t * dx) - px, 4), round(2.0 * (ay + t * dy) - py, 4))

def _on_line(px: float, py: float, ax: float, ay: float, bx: float, by: float, tol: float = 1.5) -> bool:
    dx, dy = bx - ax, by - ay
    d = math.hypot(dx, dy)
    if d < 1e-9:
        return math.hypot(px - ax, py - ay) <= tol
    return abs(dx * (py - ay) - dy * (px - ax)) / d <= tol

def get_symmetry_axis_points(piece) -> tuple[int, tuple[float, float], tuple[float, float]]:
    pts = list(getattr(piece, "points", None) or [])
    n = len(pts)
    if n < 2:
        return -1, (0.0, 0.0), (0.0, 0.0)

    for il in reversed(getattr(piece, "internal_lines", None) or []):
        lt = str(getattr(il, "line_type", "")).lower()
        lbl = str(getattr(il, "label", "")).upper()
        if any(k in lt for k in ("sym", "fold")) or any(k in lbl for k in ("SYM", "FOLD")):
            ax, ay, bx, by = float(il.x1), float(il.y1), float(il.x2), float(il.y2)
            if math.hypot(bx - ax, by - ay) >= 1e-4:
                return -1, (ax, ay), (bx, by)

    ap = getattr(piece, "symmetry_axis_pts", None)
    if ap and len(ap) == 2:
        (ax, ay), (bx, by) = ap
        if math.hypot(bx - ax, by - ay) >= 1e-4:
            return -1, (float(ax), float(ay)), (float(bx), float(by))

    for attr in ("symmetry_edge_idx", "fold_edge_idx"):
        raw = getattr(piece, attr, None)
        if raw is not None and 0 <= int(raw) < n:
            i = int(raw)
            return i, (float(pts[i].x), float(pts[i].y)), (float(pts[(i + 1) % n].x), float(pts[(i + 1) % n].y))

    best_i, best_len = 0, -1.0
    for i in range(n):
        p1, p2 = pts[i], pts[(i + 1) % n]
        if getattr(p1, "ctrl_x", None) is None and getattr(p1, "ctrl2_x", None) is None:
            seg_len = math.hypot(p2.x - p1.x, p2.y - p1.y)
            if seg_len > best_len:
                best_len, best_i = seg_len, i
    return best_i, (float(pts[best_i].x), float(pts[best_i].y)), (float(pts[(best_i + 1) % n].x), float(pts[(best_i + 1) % n].y))

def define_symmetry_axis(piece, edge_idx: int = -1, p1=None, p2=None) -> bool:
    pts = list(getattr(piece, "points", None) or [])
    if len(pts) < 3:
        return False
    if p1 and p2:
        piece.symmetry_axis_pts = ((float(p1[0]), float(p1[1])), (float(p2[0]), float(p2[1])))
    f_idx = int(edge_idx) if 0 <= int(edge_idx) < len(pts) else get_symmetry_axis_points(piece)[0]
    piece.fold_edge_idx = f_idx
    piece.symmetry_edge_idx = f_idx
    piece.is_symmetrical_fold = True
    return True

def _extract_half_with_collinear_axis(pts: list, ax: float, ay: float, bx: float, by: float):
    n = len(pts)
    dx, dy = bx - ax, by - ay
    on = [_on_line(p.x, p.y, ax, ay, bx, by, 1.5) for p in pts]
    sd = [dx * (p.y - ay) - dy * (p.x - ax) for p in pts]

    pos = [i for i in range(n) if not on[i] and sd[i] > 0]
    neg = [i for i in range(n) if not on[i] and sd[i] < 0]
    if not pos and not neg:
        return None
    pc = sum(1 for i in pos if getattr(pts[i], "ctrl_x", None) is not None)
    nc = sum(1 for i in neg if getattr(pts[i], "ctrl_x", None) is not None)
    want = 1.0 if (pos and not neg) or (pc > nc) or (pc == nc and len(pos) >= len(neg)) else -1.0

    # Find first vertex on axis whose NEXT vertex leaves the axis into the active half
    # (Even if 1, 2, or 10 collinear points exist along the axis before it!)
    start_idx = None
    for i in range(n):
        nxt = (i + 1) % n
        if on[i] and not on[nxt] and (sd[nxt] * want > 0):
            start_idx = i
            break
    if start_idx is None:
        return None

    chain = [copy.deepcopy(pts[start_idx])]
    cur = (start_idx + 1) % n
    for _ in range(n):
        chain.append(copy.deepcopy(pts[cur]))
        if on[cur] and cur != start_idx:
            break
        cur = (cur + 1) % n

    if len(chain) < 3:
        return None
    for ep_idx, neighbor_idx in ((0, 1), (-1, -2)):
        ep = chain[ep_idx]
        rx, ry = _reflect_point(ep.x, ep.y, ax, ay, bx, by)
        ep.x, ep.y = round(0.5 * (ep.x + rx), 4), round(0.5 * (ep.y + ry), 4)
        ep.is_grade_point = True
        gd = getattr(ep, "x9_grade", None)
        has_nonzero = isinstance(gd, dict) and any(
            isinstance(v, (list, tuple)) and len(v) >= 2 and (abs(float(v[0])) > 1e-5 or abs(float(v[1])) > 1e-5)
            for v in gd.values()
        )
        if not has_nonzero and len(chain) >= 3:
            nb = chain[neighbor_idx]
            _copy_and_reflect_grading(nb, ep, ax, ay, bx, by, is_on_axis=True)
    chain[-1].ctrl_x = chain[-1].ctrl_y = None
    if hasattr(chain[-1], "ctrl2_x"):
        chain[-1].ctrl2_x = chain[-1].ctrl2_y = None
    return chain

def unfold_symmetric_piece(piece) -> bool:
    pts = list(getattr(piece, "points", None) or [])
    n = len(pts)
    if n < 3:
        return False
    _, (ax, ay), (bx, by) = get_symmetry_axis_points(piece)
    dx, dy = bx - ax, by - ay
    if math.hypot(dx, dy) < 1e-4:
        return False

    sides = [dx * (pt.y - ay) - dy * (pt.x - ax) for pt in pts if not _on_line(pt.x, pt.y, ax, ay, bx, by, 1.5)]
    if any(s > 0 for s in sides) and any(s < 0 for s in sides):
        return False

    chain = _extract_half_with_collinear_axis(pts, ax, ay, bx, by)
    if not chain:
        return False

    m = len(chain) - 1
    mir = []
    for k in range(m + 1):
        src_k = chain[k]
        if k in (0, m):
            mp = PatternPoint(src_k.x, src_k.y, getattr(src_k, "point_type", "corner"), getattr(src_k, "is_grade_point", True))
            _copy_and_reflect_grading(src_k, mp, ax, ay, bx, by, is_on_axis=True)
        else:
            mp = PatternPoint(*_reflect_point(src_k.x, src_k.y, ax, ay, bx, by), getattr(src_k, "point_type", "corner"), getattr(src_k, "is_grade_point", True))
            _copy_and_reflect_grading(src_k, mp, ax, ay, bx, by, is_on_axis=False)
        mir.append(mp)

    full = []
    for k in range(m):
        cp_k = copy.deepcopy(chain[k])
        cp_k.is_grade_point = True
        full.append(cp_k)
    for k in range(m - 1, -1, -1):
        src, dst = chain[k], mir[k + 1]
        c1x, c1y = getattr(src, "ctrl_x", None), getattr(src, "ctrl_y", None)
        c2x, c2y = getattr(src, "ctrl2_x", None), getattr(src, "ctrl2_y", None)
        if c1x is not None and c1y is not None and c2x is not None and c2y is not None:
            dst.ctrl_x, dst.ctrl_y = _reflect_point(float(c2x), float(c2y), ax, ay, bx, by)
            if hasattr(dst, "ctrl2_x"):
                dst.ctrl2_x, dst.ctrl2_y = _reflect_point(float(c1x), float(c1y), ax, ay, bx, by)
        elif c1x is not None and c1y is not None:
            dst.ctrl_x, dst.ctrl_y = _reflect_point(float(c1x), float(c1y), ax, ay, bx, by)
        full.append(dst)

    cleaned = []
    for pt in full:
        if cleaned and math.hypot(pt.x - cleaned[-1].x, pt.y - cleaned[-1].y) <= 0.05:
            if isinstance(getattr(pt, "x9_grade", None), dict) and pt.x9_grade:
                cleaned[-1].x9_grade = copy.deepcopy(pt.x9_grade)
            if hasattr(pt, "_x9_assigned_sizes") and getattr(pt, "_x9_assigned_sizes"):
                cleaned[-1]._x9_assigned_sizes = set(pt._x9_assigned_sizes)
            if getattr(pt, "ctrl_x", None) is not None:
                cleaned[-1].ctrl_x, cleaned[-1].ctrl_y = pt.ctrl_x, pt.ctrl_y
                if hasattr(pt, "ctrl2_x"):
                    cleaned[-1].ctrl2_x, cleaned[-1].ctrl2_y = pt.ctrl2_x, pt.ctrl2_y
        else:
            cleaned.append(pt)
    if len(cleaned) >= 2 and math.hypot(cleaned[0].x - cleaned[-1].x, cleaned[0].y - cleaned[-1].y) <= 0.05:
        cleaned.pop()

    # Keep symmetry axis line spanning the full outer endpoints (chain[0] -> chain[m])
    ax_full, ay_full = float(chain[0].x), float(chain[0].y)
    bx_full, by_full = float(chain[-1].x), float(chain[-1].y)
    piece.points = cleaned
    piece.internal_lines = [
        il for il in getattr(piece, "internal_lines", [])
        if not any(k in str(getattr(il, "line_type", "")).lower() for k in ("sym", "fold"))
    ]
    fl = InternalLine(ax_full, ay_full, bx_full, by_full, "symmetry_fold")
    fl.label = "SYMMETRY AXIS"
    fl.color = "#16A34A"
    piece.internal_lines.append(fl)
    piece.symmetry_axis_pts = ((ax_full, ay_full), (bx_full, by_full))
    piece.is_symmetrical_fold = False
    piece.fold_edge_idx = piece.symmetry_edge_idx = -1
    return True

def fold_symmetric_piece(piece) -> bool:
    pts = list(getattr(piece, "points", None) or [])
    n = len(pts)
    if n < 4:
        return False
    _, (ax, ay), (bx, by) = get_symmetry_axis_points(piece)
    dx, dy = bx - ax, by - ay
    if math.hypot(dx, dy) < 1e-4:
        return False

    sides = [dx * (pt.y - ay) - dy * (pt.x - ax) for pt in pts if not _on_line(pt.x, pt.y, ax, ay, bx, by, 1.5)]
    if not (any(s > 0 for s in sides) and any(s < 0 for s in sides)):
        return False

    chain = _extract_half_with_collinear_axis(pts, ax, ay, bx, by)
    if not chain:
        return False

    piece.points = chain
    piece.is_symmetrical_fold = True
    piece.fold_edge_idx = piece.symmetry_edge_idx = len(chain) - 1
    return True


def delete_symmetry_axis(piece) -> bool:
    if piece is None:
        return False
    piece.fold_edge_idx = -1
    piece.symmetry_edge_idx = -1
    piece.symmetry_axis_pts = None
    piece.is_symmetrical_fold = False
    piece.internal_lines = [
        il for il in getattr(piece, "internal_lines", [])
        if not any(k in str(getattr(il, "line_type", "")).lower() for k in ("sym", "fold"))
    ]
    return True
