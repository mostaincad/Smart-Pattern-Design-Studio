import copy
import math
from models.project import InternalLine, PatternPoint

def _reflect_xy(x: float, y: float, ax1: float, ay1: float, ax2: float, ay2: float):
    dx, dy = ax2 - ax1, ay2 - ay1
    d2 = dx * dx + dy * dy
    if d2 < 1e-9:
        return x, y
    t = ((x - ax1) * dx + (y - ay1) * dy) / d2
    px, py = ax1 + t * dx, ay1 + t * dy
    return round(2.0 * px - x, 3), round(2.0 * py - y, 3)

def _signed_side(x: float, y: float, ax1: float, ay1: float, ax2: float, ay2: float) -> float:
    return (ax2 - ax1) * (y - ay1) - (ay2 - ay1) * (x - ax1)

def _get_defined_symmetry_axis(piece):
    """Bug #1 Fix: Prioritize explicit internal_lines symmetry_axis set by Define Symmetry Axis."""
    for il in reversed(getattr(piece, "internal_lines", [])):
        lt = str(getattr(il, "line_type", "")).lower()
        if any(k in lt for k in ("sym", "fold")):
            if math.hypot(il.x2 - il.x1, il.y2 - il.y1) > 1.0:
                return ((float(il.x1), float(il.y1)), (float(il.x2), float(il.y2)))

    pts = getattr(piece, "points", [])
    for attr in ("symmetry_edge_idx", "fold_edge_idx"):
        eidx = getattr(piece, attr, None)
        if isinstance(eidx, int) and 0 <= eidx < len(pts):
            p1, p2 = pts[eidx], pts[(eidx + 1) % len(pts)]
            if math.hypot(p2.x - p1.x, p2.y - p1.y) > 1.0:
                return ((float(p1.x), float(p1.y)), (float(p2.x), float(p2.y)))

    return getattr(piece, "_gemini_sym_axis", None)

def rebuild_symmetric_from_half(piece) -> bool:
    axis = _get_defined_symmetry_axis(piece)
    if not axis or len(piece.points) < 3:
        return False
    (ax1, ay1), (ax2, ay2) = axis
    piece._gemini_sym_axis = axis

    # Bug #2 Fix: Save exact original half-piece backup so Fold restores 100% identical geometry
    piece._gemini_half_backup = copy.deepcopy(piece.points)

    pts = piece.points
    n_tot = len(pts)
    start_idx = 0
    for i, p in enumerate(pts):
        if math.hypot(p.x - ax1, p.y - ay1) < 2.0 or math.hypot(p.x - ax2, p.y - ay2) < 2.0:
            nxt = pts[(i + 1) % n_tot]
            if abs(_signed_side(nxt.x, nxt.y, ax1, ay1, ax2, ay2)) > 1.5:
                start_idx = i
                break

    ordered = [copy.deepcopy(pts[(start_idx + k) % n_tot]) for k in range(n_tot)]
    sides = [_signed_side(p.x, p.y, ax1, ay1, ax2, ay2) for p in ordered]
    keep_sign = 1.0 if sum(1 for s in sides if s > 0.5) >= sum(1 for s in sides if s < -0.5) else -1.0
    piece._gemini_keep_sign = keep_sign

    half = [p for p, s in zip(ordered, sides) if abs(s) <= 1.2 or (s * keep_sign) > 0]
    if len(half) < 3:
        return False

    # Bug #3 Fix: Mirror every vertex and its Bezier control handle cleanly onto reversed segments
    mirrored = []
    for k in range(len(half) - 1, -1, -1):
        src = half[k]
        s = _signed_side(src.x, src.y, ax1, ay1, ax2, ay2)
        if abs(s) <= 1.2:
            continue
        nx, ny = _reflect_xy(src.x, src.y, ax1, ay1, ax2, ay2)
        mp = PatternPoint(nx, ny, "corner", src.is_grade_point)
        seg_owner = half[k - 1] if k > 0 else None
        if seg_owner is not None and seg_owner.ctrl_x is not None and seg_owner.ctrl_y is not None:
            if seg_owner.ctrl2_x is not None and seg_owner.ctrl2_y is not None:
                mp.ctrl_x, mp.ctrl_y = _reflect_xy(seg_owner.ctrl2_x, seg_owner.ctrl2_y, ax1, ay1, ax2, ay2)
                mp.ctrl2_x, mp.ctrl2_y = _reflect_xy(seg_owner.ctrl_x, seg_owner.ctrl_y, ax1, ay1, ax2, ay2)
            else:
                mp.ctrl_x, mp.ctrl_y = _reflect_xy(seg_owner.ctrl_x, seg_owner.ctrl_y, ax1, ay1, ax2, ay2)
        mirrored.append(mp)

    combined = []
    for pt in half + mirrored:
        if not combined or math.hypot(pt.x - combined[-1].x, pt.y - combined[-1].y) > 0.25:
            combined.append(pt)
    if len(combined) > 2 and math.hypot(combined[0].x - combined[-1].x, combined[0].y - combined[-1].y) <= 0.25:
        combined.pop()

    piece.points = combined
    piece.internal_lines = [
        il for il in getattr(piece, "internal_lines", [])
        if not any(k in str(getattr(il, "line_type", "")).lower() for k in ("sym", "fold"))
    ]
    piece.internal_lines.append(InternalLine(ax1, ay1, ax2, ay2, "symmetry_axis"))
    return True

def toggle_gemini_style_fold_unfold(piece, axis_p1=None, axis_p2=None) -> str:
    if axis_p1 is None or axis_p2 is None:
        axis = _get_defined_symmetry_axis(piece)
        if not axis:
            return "Please click Define Symmetry Axis first to select the center line!"
        axis_p1, axis_p2 = axis

    ax1, ay1 = float(axis_p1[0]), float(axis_p1[1])
    ax2, ay2 = float(axis_p2[0]), float(axis_p2[1])
    piece._gemini_sym_axis = ((ax1, ay1), (ax2, ay2))

    sides = [_signed_side(p.x, p.y, ax1, ay1, ax2, ay2) for p in piece.points]
    has_both_sides = any(s > 1.5 for s in sides) and any(s < -1.5 for s in sides)

    if getattr(piece, "_gemini_is_unfolded", False) or has_both_sides:
        if getattr(piece, "_gemini_half_backup", None) and len(piece._gemini_half_backup) >= 3:
            piece.points = copy.deepcopy(piece._gemini_half_backup)
        piece._gemini_is_unfolded = False
        piece.internal_lines = [
            il for il in getattr(piece, "internal_lines", [])
            if not any(k in str(getattr(il, "line_type", "")).lower() for k in ("sym", "fold"))
        ]
        piece.internal_lines.append(InternalLine(ax1, ay1, ax2, ay2, "symmetry_axis"))
        return "Folded to Exact Half Piece (Green Symmetry Axis)"
    else:
        if rebuild_symmetric_from_half(piece):
            piece._gemini_is_unfolded = True
            return "Unfolded to Full Symmetric Piece (Both Curves Preserved)"
        return "Unable to unfold across selected axis"
