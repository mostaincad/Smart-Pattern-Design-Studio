import math
from PySide6.QtCore import QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QToolBar, QMessageBox, QAbstractButton, QListWidget

def auto_classify_star_and_dot_points(piece, corner_deg: float = 24.0):
    """Classify sharp corners & manual graded anchors as '*' (is_grade_point=True) and smooth curve vertices as '.' (is_grade_point=False)."""
    pts = list(getattr(piece, "points", list()))
    n = len(pts)
    if n <= 4:
        for pt in pts:
            pt.point_type = "corner"
            pt.is_grade_point = True
        return
    # Only auto-classify if all points are currently marked corner/grade (e.g. legacy imported pieces)
    if any(not getattr(pt, "is_grade_point", True) for pt in pts):
        return
    for i in range(n):
        pt = pts[i]
        p_prev, p_next = pts[(i - 1) % n], pts[(i + 1) % n]
        v1x, v1y = pt.x - p_prev.x, pt.y - p_prev.y
        v2x, v2y = p_next.x - pt.x, p_next.y - pt.y
        l1, l2 = math.hypot(v1x, v1y), math.hypot(v2x, v2y)
        turn = 0.0
        if l1 > 1e-4 and l2 > 1e-4:
            cos_a = max(-1.0, min(1.0, (v1x * v2x + v1y * v2y) / (l1 * l2)))
            turn = math.degrees(math.acos(cos_a))
        is_sharp_corner = (i == 0) or (turn >= corner_deg)
        pt.point_type = "corner" if is_sharp_corner else "curve"
        pt.is_grade_point = bool(is_sharp_corner)
        if not is_sharp_corner and hasattr(pt, "_x9_assigned_sizes") and isinstance(pt._x9_assigned_sizes, set):
            pt._x9_assigned_sizes.clear()

def interpolate_curve_points_grading(piece, size_names: list) -> int:
    """Keep grading attached ONLY to '*' Grade/Main Points while smoothly bending intermediate '.' Curve Points."""
    auto_classify_star_and_dot_points(piece)
    pts = list(getattr(piece, "points", list()))
    n = len(pts)
    if n < 3 or not size_names:
        return 0
    main_indices = [i for i, pt in enumerate(pts) if getattr(pt, "is_grade_point", False)]
    if len(main_indices) < 2:
        return 0
    updated = 0
    m = len(main_indices)
    for k in range(m):
        i_start, i_end = main_indices[k], main_indices[(k + 1) % m]
        span = list()
        cur = i_start
        while True:
            span.append(cur)
            if cur == i_end: break
            cur = (cur + 1) % n
        if len(span) <= 2: continue
        cum_dist = list((0.0,))
        for s_i in range(1, len(span)):
            pa, pb = pts[span[s_i - 1]], pts[span[s_i]]
            cum_dist.append(cum_dist[-1] + math.hypot(pb.x - pa.x, pb.y - pa.y))
        total_len = cum_dist[-1]
        if total_len <= 1e-6: continue
        pt_a, pt_b = pts[i_start], pts[i_end]
        gd_a, gd_b = getattr(pt_a, "x9_grade", None), getattr(pt_b, "x9_grade", None)
        if not isinstance(gd_a, dict) or not isinstance(gd_b, dict): continue
        for s_i in range(1, len(span) - 1):
            mid_pt = pts[span[s_i]]
            if getattr(mid_pt, "is_grade_point", False): continue
            mid_pt.point_type = "curve"
            mid_pt.is_grade_point = False
            if hasattr(mid_pt, "_x9_assigned_sizes") and isinstance(mid_pt._x9_assigned_sizes, set):
                mid_pt._x9_assigned_sizes.clear()
            t = cum_dist[s_i] / total_len
            if not isinstance(getattr(mid_pt, "x9_grade", None), dict):
                mid_pt.x9_grade = dict()
            for sz in size_names:
                va = gd_a.get(sz, list((0.0, 0.0)))
                vb = gd_b.get(sz, list((0.0, 0.0)))
                dxa = float(va.__getitem__(0)) if isinstance(va, (list, tuple)) and len(va) >= 2 else 0.0
                dya = float(va.__getitem__(1)) if isinstance(va, (list, tuple)) and len(va) >= 2 else 0.0
                dxb = float(vb.__getitem__(0)) if isinstance(vb, (list, tuple)) and len(vb) >= 2 else 0.0
                dyb = float(vb.__getitem__(1)) if isinstance(vb, (list, tuple)) and len(vb) >= 2 else 0.0
                mid_pt.x9_grade[sz] = list((round(dxa + t * (dxb - dxa), 3), round(dya + t * (dyb - dya), 3)))
            updated += 1
    return updated

def attach_pro_curve_and_grade_point_engine(main_win):
    orig_render = main_win.canvas.render_project
    def _clean_curve_grade_render(project):
        ss = getattr(project, "x9_size_set", None)
        sizes = ss.get("sizes", list()) if isinstance(ss, dict) else list()
        for pc in getattr(project, "pieces", list()):
            auto_classify_star_and_dot_points(pc)
            if sizes:
                interpolate_curve_points_grading(pc, sizes)
        return orig_render(project)
    main_win.canvas.render_project = _clean_curve_grade_render

    def _apply_category_point_visibility(cat_name: str):
        show_dots = any(k in cat_name for k in ("Geometry", "Drafting", "Shape"))
        main_win.canvas._show_curve_points_mode = show_dots
        if hasattr(main_win, "project") and main_win.project is not None:
            main_win.canvas.render_project(main_win.project)

    def _convert_selected_point_role(make_grade_star: bool):
        sel = getattr(main_win.canvas, "selected_points", None) or list()
        if not sel:
            QMessageBox.information(main_win, "Point Type", "Please select one or more points on a pattern piece first.")
            return
        main_win.undo_stack.push_state("Convert Point Type", main_win.project)
        for item in sel:
            pt = item if hasattr(item, "x") else (item.__getitem__(1) if isinstance(item, (tuple, list)) and len(item) >= 2 else None)
            if pt is not None and hasattr(pt, "point_type"):
                pt.point_type = "corner" if make_grade_star else "curve"
                pt.is_grade_point = bool(make_grade_star)
                if not make_grade_star and hasattr(pt, "_x9_assigned_sizes") and isinstance(pt._x9_assigned_sizes, set):
                    pt._x9_assigned_sizes.clear()
        main_win.canvas.render_project(main_win.project)

    def _inject_and_bind_all():
        for tb in main_win.findChildren(QToolBar):
            texts = [a.text() for a in tb.actions()]
            if any("Add Point" in t or "Split" in t or "Smooth" in t or "Optimize Curve" in t for t in texts):
                if "To Grade Point (*)" not in texts:
                    tb.addSeparator()
                    act_star = QAction("To Grade Point (*)", main_win)
                    act_star.triggered.connect(lambda: _convert_selected_point_role(True))
                    tb.addAction(act_star)
                    act_dot = QAction("To Curve Point (.)", main_win)
                    act_dot.triggered.connect(lambda: _convert_selected_point_role(False))
                    tb.addAction(act_dot)

        for btn in main_win.findChildren(QAbstractButton):
            txt = btn.text().strip()
            if any(k in txt for k in ("Pattern Management", "Geometry Editing", "Drafting Tools", "Garment Construction", "Pattern Grading", "Measurement Verification", "Shape Generator")):
                if not getattr(btn, "_spd_cg_mode_bound", False):
                    btn.clicked.connect(lambda _=False, t=txt: _apply_category_point_visibility(t))
                    btn._spd_cg_mode_bound = True

        for lw in main_win.findChildren(QListWidget):
            if not getattr(lw, "_spd_cg_lw_bound", False):
                lw.currentTextChanged.connect(lambda t: _apply_category_point_visibility(t))
                lw._spd_cg_lw_bound = True

        mb = main_win.menuBar()
        if mb:
            for act in mb.actions():
                t = act.text().replace("&", "").strip()
                if any(k in t for k in ("Pattern Management", "Geometry Editing", "Drafting Tools", "Garment Construction", "Pattern Grading", "Measurement Verification", "Shape Generator")):
                    if not getattr(act, "_spd_cg_menu_bound", False):
                        act.triggered.connect(lambda _=False, label=t: _apply_category_point_visibility(label))
                        act._spd_cg_menu_bound = True

    orig_cat = main_win._update_toolbar
    def wrapped_cat(cat_name: str):
        res = orig_cat(cat_name)
        _apply_category_point_visibility(cat_name)
        QTimer.singleShot(25, _inject_and_bind_all)
        return res
    main_win._update_toolbar = wrapped_cat
    QTimer.singleShot(250, _inject_and_bind_all)
