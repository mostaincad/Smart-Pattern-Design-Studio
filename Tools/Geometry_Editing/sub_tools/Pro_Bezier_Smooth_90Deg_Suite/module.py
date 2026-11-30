import math
from PySide6.QtCore import QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QToolBar, QMessageBox

def apply_set_points_smooth(piece, point_indices: list) -> int:
    pts = list(getattr(piece, "points", list()))
    n = len(pts)
    if n < 3 or not point_indices:
        return 0
    updated = 0
    for idx in point_indices:
        if not (0 <= idx < n):
            continue
        p_prev, p_curr, p_next = pts[(idx - 1) % n], pts[idx], pts[(idx + 1) % n]
        tx, ty = p_next.x - p_prev.x, p_next.y - p_prev.y
        t_len = math.hypot(tx, ty)
        if t_len <= 1e-5:
            continue
        ux, uy = tx / t_len, ty / t_len
        d_in = math.hypot(p_curr.x - p_prev.x, p_curr.y - p_prev.y)
        d_out = math.hypot(p_next.x - p_curr.x, p_next.y - p_curr.y)
        p_curr.ctrl_x = round(p_curr.x + ux * (d_out * 0.333), 3)
        p_curr.ctrl_y = round(p_curr.y + uy * (d_out * 0.333), 3)
        if getattr(p_curr, "ctrl2_x", None) is None:
            p_curr.ctrl2_x = round(p_next.x - ux * (d_out * 0.333), 3)
            p_curr.ctrl2_y = round(p_next.y - uy * (d_out * 0.333), 3)
        if getattr(p_prev, "ctrl_x", None) is None:
            p_prev.ctrl_x = round(p_prev.x + ux * (d_in * 0.333), 3)
            p_prev.ctrl_y = round(p_prev.y + uy * (d_in * 0.333), 3)
        p_prev.ctrl2_x = round(p_curr.x - ux * (d_in * 0.333), 3)
        p_prev.ctrl2_y = round(p_curr.y - uy * (d_in * 0.333), 3)
        updated += 1
    return updated

def apply_set_point_90_degrees(piece, point_indices: list) -> int:
    pts = list(getattr(piece, "points", list()))
    n = len(pts)
    if n < 3 or not point_indices:
        return 0
    updated = 0
    for idx in point_indices:
        if not (0 <= idx < n):
            continue
        p_prev, p_curr, p_next = pts[(idx - 1) % n], pts[idx], pts[(idx + 1) % n]
        p_curr.point_type = "corner"
        p_curr.is_grade_point = True
        v1x, v1y = p_prev.x - p_curr.x, p_prev.y - p_curr.y
        l1 = math.hypot(v1x, v1y)
        v2x, v2y = p_next.x - p_curr.x, p_next.y - p_curr.y
        l2 = math.hypot(v2x, v2y)
        if l1 <= 1e-5 or l2 <= 1e-5:
            continue
        u1x, u1y = v1x / l1, v1y / l1
        perp_a, perp_b = (-u1y, u1x), (u1y, -u1x)
        dot_a = perp_a.__getitem__(0) * v2x + perp_a.__getitem__(1) * v2y
        dot_b = perp_b.__getitem__(0) * v2x + perp_b.__getitem__(1) * v2y
        px_dir, py_dir = perp_a if dot_a >= dot_b else perp_b
        arm_len = max(l2 * 0.333, math.hypot((p_curr.ctrl_x or p_curr.x) - p_curr.x, (p_curr.ctrl_y or p_curr.y) - p_curr.y))
        p_curr.ctrl_x = round(p_curr.x + px_dir * arm_len, 3)
        p_curr.ctrl_y = round(p_curr.y + py_dir * arm_len, 3)
        if getattr(p_curr, "ctrl2_x", None) is None:
            p_curr.ctrl2_x = round(p_next.x - (v2x / l2) * (l2 * 0.333), 3)
            p_curr.ctrl2_y = round(p_next.y - (v2y / l2) * (l2 * 0.333), 3)
        updated += 1
    return updated

def attach_pro_bezier_smooth_90deg_suite(main_win):
    def _get_sel_points():
        c = main_win.canvas
        pid = getattr(c, "selected_piece_id", None)
        pc = next((p for p in getattr(main_win.project, "pieces", list()) if p.id == pid), getattr(main_win, "selected_piece", None))
        if pc is None:
            return None, list()
        idxs = sorted(i for i in getattr(c, "selected_pt_indices", set()) if 0 <= i < len(pc.points))
        if not idxs:
            si = getattr(c, "selected_pt_idx", -1)
            if 0 <= si < len(pc.points):
                idxs = list((si,))
        return pc, idxs

    def _run_smooth_r():
        pc, idxs = _get_sel_points()
        if pc is None or not idxs:
            QMessageBox.information(main_win, "Set Points Smooth (R)", "Select one or more points first.")
            return
        main_win.undo_stack.push_state("Set Points Smooth (R)", main_win.project)
        cnt = apply_set_points_smooth(pc, idxs)
        if cnt > 0:
            main_win.canvas.show_handles = True
            main_win.canvas.render_project(main_win.project)
            main_win.statusBar().showMessage(f"Set Points Smooth (R): Smoothed {cnt} point(s).", 4000)

    def _run_90_deg_star():
        pc, idxs = _get_sel_points()
        if pc is None or not idxs:
            QMessageBox.information(main_win, "Set Point as 90? (*)", "Select one or more points first.")
            return
        main_win.undo_stack.push_state("Set Point 90 deg (*)", main_win.project)
        cnt = apply_set_point_90_degrees(pc, idxs)
        if cnt > 0:
            main_win.canvas.show_handles = True
            main_win.canvas.render_project(main_win.project)
            main_win.statusBar().showMessage(f"Set Point 90? (*): Applied 90-degree constraint to {cnt} point(s).", 4000)

    orig_ut = main_win._update_toolbar
    def _wrapped_ut(grp: str):
        res = orig_ut(grp)
        if hasattr(main_win, "canvas"):
            main_win.canvas.show_handles = (grp == "Geometry Editing")
            if getattr(main_win, "project", None) is not None:
                main_win.canvas.render_project(main_win.project)
        QTimer.singleShot(30, _inject_actions)
        return res
    main_win._update_toolbar = _wrapped_ut

    def _inject_actions():
        target_tbs = [getattr(main_win, "ctx_tb2", None)]
        for tb in target_tbs:
            if tb is None: continue
            texts = [a.text() for a in tb.actions()]
            if any("Smooth Bezier Curve" in t for t in texts):
                if "Set Points Smooth (R)" not in texts:
                    act_sm = QAction("Set Points Smooth (R)", main_win)
                    act_sm.triggered.connect(_run_smooth_r)
                    tb.addAction(act_sm)
                if "Set Point 90? (*)" not in texts:
                    act_90 = QAction("Set Point 90? (*)", main_win)
                    act_90.triggered.connect(_run_90_deg_star)
                    tb.addAction(act_90)

    QTimer.singleShot(350, _inject_actions)
