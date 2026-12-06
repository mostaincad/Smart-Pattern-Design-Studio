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

def rebuild_symmetric_from_half(piece) -> bool:
    """Rebuilds full symmetric piece from active half while preserving all Bezier curves (0 extra curve dots)."""
    axis = getattr(piece, "_gemini_sym_axis", None)
    if not axis or len(piece.points) < 3:
        return False
    (ax1, ay1), (ax2, ay2) = axis

    # Keep only the active edited side + points lying on the green symmetry axis
    sides = [_signed_side(p.x, p.y, ax1, ay1, ax2, ay2) for p in piece.points]
    keep_sign = getattr(piece, "_gemini_keep_sign", None)
    if keep_sign is None:
        pos_c = sum(1 for s in sides if s > 0.5)
        neg_c = sum(1 for s in sides if s < -0.5)
        keep_sign = 1.0 if pos_c >= neg_c else -1.0
        piece._gemini_keep_sign = keep_sign

    half = []
    for p in piece.points:
        s = _signed_side(p.x, p.y, ax1, ay1, ax2, ay2)
        if abs(s) <= 0.6 or (s * keep_sign) > 0:
            half.append(copy.deepcopy(p))
    if len(half) < 2:
        return False

    mirrored = []
    for idx in range(len(half) - 1, -1, -1):
        src = half[idx]
        s = _signed_side(src.x, src.y, ax1, ay1, ax2, ay2)
        if abs(s) <= 0.6:
            continue
        nx, ny = _reflect_xy(src.x, src.y, ax1, ay1, ax2, ay2)
        mp = PatternPoint(nx, ny, "corner", src.is_grade_point)
        # Mirror Bezier control handles onto the preceding segment so reversed side keeps exact curve!
        prev_src = half[idx - 1] if idx > 0 else None
        if prev_src is not None and prev_src.ctrl_x is not None and prev_src.ctrl_y is not None:
            if prev_src.ctrl2_x is not None and prev_src.ctrl2_y is not None:
                mp.ctrl_x, mp.ctrl_y = _reflect_xy(prev_src.ctrl2_x, prev_src.ctrl2_y, ax1, ay1, ax2, ay2)
                mp.ctrl2_x, mp.ctrl2_y = _reflect_xy(prev_src.ctrl_x, prev_src.ctrl_y, ax1, ay1, ax2, ay2)
            else:
                mp.ctrl_x, mp.ctrl_y = _reflect_xy(prev_src.ctrl_x, prev_src.ctrl_y, ax1, ay1, ax2, ay2)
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
        if str(getattr(il, "line_type", "")).lower() not in ("fold", "symmetry", "symmetry_axis")
    ]
    piece.internal_lines.append(InternalLine(ax1, ay1, ax2, ay2, "symmetry_axis"))
    return True

def toggle_gemini_style_fold_unfold(piece, axis_p1, axis_p2) -> str:
    ax1, ay1 = float(axis_p1[0]), float(axis_p1[1])
    ax2, ay2 = float(axis_p2[0]), float(axis_p2[1])
    piece._gemini_sym_axis = ((ax1, ay1), (ax2, ay2))
    if getattr(piece, "_gemini_is_unfolded", False):
        # Fold back to active half side only (with green symmetry axis)
        keep_sign = getattr(piece, "_gemini_keep_sign", 1.0)
        half = [
            copy.deepcopy(p) for p in piece.points
            if abs(_signed_side(p.x, p.y, ax1, ay1, ax2, ay2)) <= 0.6
            or (_signed_side(p.x, p.y, ax1, ay1, ax2, ay2) * keep_sign) > 0
        ]
        if len(half) >= 3:
            piece.points = half
        piece._gemini_is_unfolded = False
        piece.internal_lines = [
            il for il in getattr(piece, "internal_lines", [])
            if str(getattr(il, "line_type", "")).lower() not in ("fold", "symmetry", "symmetry_axis")
        ]
        piece.internal_lines.append(InternalLine(ax1, ay1, ax2, ay2, "symmetry_axis"))
        return "Folded to Half Piece (Green Symmetry Axis Active)"
    else:
        piece._gemini_keep_sign = None
        rebuild_symmetric_from_half(piece)
        piece._gemini_is_unfolded = True
        return "Symmetric Piece Created (Curves Preserved, Green Axis)"
