import math
from models.project import InternalLine, PatternPoint

def _reflect_pt(px, py, ax1, ay1, ax2, ay2):
    dx, dy = ax2 - ax1, ay2 - ay1
    l2 = dx * dx + dy * dy
    if l2 <= 1e-9: return (px, py)
    t = ((px - ax1) * dx + (py - ay1) * dy) / l2
    return (round(2.0 * (ax1 + t * dx) - px, 3), round(2.0 * (ay1 + t * dy) - py, 3))

def _find_axis(pc):
    for il in getattr(pc, "internal_lines", []):
        if getattr(il, "line_type", "") == "symmetry_axis":
            return (float(il.x1), float(il.y1)), (float(il.x2), float(il.y2))
    sa = getattr(pc, "symmetry_axis", None)
    if sa and len(sa) == 2:
        return (float(sa[0][0]), float(sa[0][1])), (float(sa[1][0]), float(sa[1][1]))
    pts = list(getattr(pc, "points", []))
    best_e, best_l = None, -1.0
    for i, a in enumerate(pts):
        b = pts[(i + 1) % len(pts)]
        if getattr(a, "ctrl_x", None) is not None: continue
        dx, dy = abs(b.x - a.x), abs(b.y - a.y)
        ln = math.hypot(dx, dy)
        if ln > 25.0 and (dx < 1.5 or dy < 1.5) and ln > best_l:
            best_l, best_e = ln, ((float(a.x), float(a.y)), (float(b.x), float(b.y)))
    return best_e

def clean_fold_or_unfold(mw, force_mode="TOGGLE"):
    pc = getattr(mw, "selected_piece", None)
    if pc is None: return
    pc.internal_lines = [l for l in getattr(pc, "internal_lines", []) if getattr(l, "label", "") != "STARBURST" and math.hypot(l.x2 - l.x1, l.y2 - l.y1) >= 0.5]
    is_unf = bool(getattr(pc, "_is_unfolded_2026", False))
    if (force_mode == "FOLD" or (force_mode == "TOGGLE" and is_unf)) and getattr(pc, "_half_backup_2026", None):
        mw.undo_stack.push_state("Fold Symmetric Piece", mw.project)
        s_pts, s_ils, _ = pc._half_backup_2026
        pc.points = [PatternPoint(p.x, p.y, p.point_type, p.is_grade_point, p.ctrl_x, p.ctrl_y, p.ctrl2_x, p.ctrl2_y) for p in s_pts]
        pc.internal_lines = [InternalLine(l.x1, l.y1, l.x2, l.y2, l.line_type, l.ctrl_x, l.ctrl_y, l.ctrl2_x, l.ctrl2_y) for l in s_ils]
        pc._is_unfolded_2026 = False
        mw.canvas.render_project(mw.project)
        mw.statusBar().showMessage(f"Folded '{pc.name}' cleanly back to Half-Piece.", 4000)
        return
    axis = _find_axis(pc)
    if axis is None:
        mw.statusBar().showMessage("Set Symmetry Axis first, then click Unfold!", 5000)
        return
    (ax1, ay1), (ax2, ay2) = axis
    pts = list(getattr(pc, "points", [])); n = len(pts)
    fi = next((i for i in range(n) if (math.hypot(pts[i].x-ax1, pts[i].y-ay1)<2 and math.hypot(pts[(i+1)%n].x-ax2, pts[(i+1)%n].y-ay2)<2) or (math.hypot(pts[i].x-ax2, pts[i].y-ay2)<2 and math.hypot(pts[(i+1)%n].x-ax1, pts[(i+1)%n].y-ay1)<2)), -1)
    if fi < 0: return
    mw.undo_stack.push_state("Unfold Symmetric Piece", mw.project)
    clean_ils = [InternalLine(l.x1, l.y1, l.x2, l.y2, l.line_type, l.ctrl_x, l.ctrl_y, l.ctrl2_x, l.ctrl2_y) for l in pc.internal_lines if getattr(l, "line_type", "") != "symmetry_axis"]
    pc._half_backup_2026 = ([PatternPoint(p.x, p.y, p.point_type, p.is_grade_point, p.ctrl_x, p.ctrl_y, p.ctrl2_x, p.ctrl2_y) for p in pts], clean_ils, axis)
    ordered = [pts[(fi + 1 + k) % n] for k in range(n)]
    full_pts = []
    for k in range(n):
        p = ordered[k]
        if k == n - 1:
            prv = ordered[n - 2]; c1x = c1y = c2x = c2y = None
            if getattr(prv, "ctrl_x", None) is not None:
                rc2 = _reflect_pt(prv.ctrl_x, prv.ctrl_y, ax1, ay1, ax2, ay2)
                rc1 = _reflect_pt(prv.ctrl2_x if prv.ctrl2_x is not None else prv.ctrl_x, prv.ctrl2_y if prv.ctrl2_y is not None else prv.ctrl_y, ax1, ay1, ax2, ay2)
                c1x, c1y, c2x, c2y = rc1[0], rc1[1], rc2[0], rc2[1]
            full_pts.append(PatternPoint(p.x, p.y, p.point_type, p.is_grade_point, c1x, c1y, c2x, c2y))
        else:
            full_pts.append(PatternPoint(p.x, p.y, p.point_type, p.is_grade_point, p.ctrl_x, p.ctrl_y, p.ctrl2_x, p.ctrl2_y))
    for k in range(n - 2, 0, -1):
        cp, prv = ordered[k], ordered[k - 1]
        mx, my = _reflect_pt(cp.x, cp.y, ax1, ay1, ax2, ay2)
        c1x = c1y = c2x = c2y = None
        if getattr(prv, "ctrl_x", None) is not None:
            rc2 = _reflect_pt(prv.ctrl_x, prv.ctrl_y, ax1, ay1, ax2, ay2)
            rc1 = _reflect_pt(prv.ctrl2_x if prv.ctrl2_x is not None else prv.ctrl_x, prv.ctrl2_y if prv.ctrl2_y is not None else prv.ctrl_y, ax1, ay1, ax2, ay2)
            c1x, c1y, c2x, c2y = rc1[0], rc1[1], rc2[0], rc2[1]
        full_pts.append(PatternPoint(mx, my, cp.point_type, cp.is_grade_point, c1x, c1y, c2x, c2y))
    min_x, min_y = min(p.x for p in full_pts), min(p.y for p in full_pts)
    for p in full_pts:
        p.x, p.y = round(p.x - min_x, 3), round(p.y - min_y, 3)
        if p.ctrl_x is not None: p.ctrl_x = round(p.ctrl_x - min_x, 3)
        if p.ctrl_y is not None: p.ctrl_y = round(p.ctrl_y - min_y, 3)
        if p.ctrl2_x is not None: p.ctrl2_x = round(p.ctrl2_x - min_x, 3)
        if p.ctrl2_y is not None: p.ctrl2_y = round(p.ctrl2_y - min_y, 3)
    new_ils = []
    for l in clean_ils:
        new_ils.append(InternalLine(round(l.x1-min_x,3), round(l.y1-min_y,3), round(l.x2-min_x,3), round(l.y2-min_y,3), l.line_type, round(l.ctrl_x-min_x,3) if l.ctrl_x is not None else None, round(l.ctrl_y-min_y,3) if l.ctrl_y is not None else None, round(l.ctrl2_x-min_x,3) if l.ctrl2_x is not None else None, round(l.ctrl2_y-min_y,3) if l.ctrl2_y is not None else None))
        m1, m2 = _reflect_pt(l.x1, l.y1, ax1, ay1, ax2, ay2), _reflect_pt(l.x2, l.y2, ax1, ay1, ax2, ay2)
        if math.hypot(m1[0]-l.x1, m1[1]-l.y1) > 1.0 or math.hypot(m2[0]-l.x2, m2[1]-l.y2) > 1.0:
            mc1 = _reflect_pt(l.ctrl_x, l.ctrl_y, ax1, ay1, ax2, ay2) if l.ctrl_x is not None else (None, None)
            mc2 = _reflect_pt(l.ctrl2_x, l.ctrl2_y, ax1, ay1, ax2, ay2) if l.ctrl2_x is not None else (None, None)
            new_ils.append(InternalLine(round(m1[0]-min_x,3), round(m1[1]-min_y,3), round(m2[0]-min_x,3), round(m2[1]-min_y,3), l.line_type, round(mc1[0]-min_x,3) if mc1[0] is not None else None, round(mc1[1]-min_y,3) if mc1[1] is not None else None, round(mc2[0]-min_x,3) if mc2[0] is not None else None, round(mc2[1]-min_y,3) if mc2[1] is not None else None))
    new_ils.append(InternalLine(round(ax1-min_x,3), round(ay1-min_y,3), round(ax2-min_x,3), round(ay2-min_y,3), "symmetry_axis"))
    px, py = getattr(pc, "position", (0.0, 0.0)) or (0.0, 0.0)
    pc.position, pc.points, pc.internal_lines, pc._is_unfolded_2026 = (round(px+min_x,2), round(py+min_y,2)), full_pts, new_ils, True
    mw.canvas.render_project(mw.project)
    mw.statusBar().showMessage(f"Unfolded '{pc.name}' cleanly with single center fold line!", 4500)
