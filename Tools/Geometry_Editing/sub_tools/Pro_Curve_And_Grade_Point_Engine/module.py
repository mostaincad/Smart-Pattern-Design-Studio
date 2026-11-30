import math

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QAction, QBrush, QColor, QPen
from PySide6.QtWidgets import QMessageBox, QToolBar


def classify_star_and_dot_without_deleting(piece, corner_deg: float = 28.0):
    """Classify sharp corners & manual graded anchors as '*' (is_grade_point=True) and smooth curve vertices as '.' (is_grade_point=False) WITHOUT deleting any vertex."""
    pts = list(getattr(piece, "points", list()))
    n = len(pts)
    if n <= 4:
        for pt in pts:
            pt.point_type = "corner"
            pt.is_grade_point = True
        return
    if any(not getattr(pt, "is_grade_point", True) for pt in pts):
        return
    for i in range(n):
        pt = pts[i]
        gd = getattr(pt, "x9_grade", None)
        asg = getattr(pt, "_x9_assigned_sizes", None)
        has_manual_grade = bool(asg) and isinstance(gd, dict) and any(
            isinstance(v, (list, tuple)) and len(v) >= 2 and (abs(float(v.__getitem__(0))) > 1e-4 or abs(float(v.__getitem__(1))) > 1e-4)
            for k, v in gd.items() if k in asg
        )
        p_prev, p_next = pts[(i - 1) % n], pts[(i + 1) % n]
        v1x, v1y = pt.x - p_prev.x, pt.y - p_prev.y
        v2x, v2y = p_next.x - pt.x, p_next.y - pt.y
        l1, l2 = math.hypot(v1x, v1y), math.hypot(v2x, v2y)
        turn = 0.0
        if l1 > 1e-4 and l2 > 1e-4:
            cos_a = max(-1.0, min(1.0, (v1x * v2x + v1y * v2y) / (l1 * l2)))
            turn = math.degrees(math.acos(cos_a))
        is_star = (i == 0) or has_manual_grade or (turn >= corner_deg)
        pt.point_type = "corner" if is_star else "curve"
        pt.is_grade_point = bool(is_star)
        if not is_star and isinstance(asg, set):
            asg.clear()

def interpolate_curve_points_grading(piece, size_names: list) -> int:
    """Keep manual grading ONLY on '*' Grade Points while smoothly interpolating intermediate '.' Curve Points for spike-free graded nesting."""
    classify_star_and_dot_without_deleting(piece)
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

class _PriorityPointBoxSelectFilter(QObject):
    """Top-priority viewport eventFilter ensuring free mouse drag-box point selection works reliably in POINT_EDIT mode."""
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.cv = main_win.canvas
        self._dragging_box = False
        self._start_sc = None
        self._rect_item = None

    def eventFilter(self, obj, event):
        if obj is not self.cv.viewport():
            return False
        if getattr(self.cv, "interaction_mode", "") != "POINT_EDIT":
            return False

        from canvas.cad_canvas import (
            CurveControlHandle,
            DraggablePointHandle,
            PieceGraphicsItem,
        )
        et = event.type()

        if et == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            pos_pt = event.position().toPoint() if hasattr(event, "position") else event.pos()
            from ui.cad_event_fix import SingleCurveApexHandle
            if any(isinstance(it, (DraggablePointHandle, CurveControlHandle, SingleCurveApexHandle)) for it in self.cv.items(pos_pt)):
                self._start_sc = None
                return False
            self._start_sc = self.cv.mapToScene(pos_pt)
            self._dragging_box = False
            return False

        elif et == QEvent.Type.MouseMove and self._start_sc is not None and (event.buttons() & Qt.MouseButton.LeftButton):
            pos_pt = event.position().toPoint() if hasattr(event, "position") else event.pos()
            cur_sc = self.cv.mapToScene(pos_pt)
            if not self._dragging_box:
                if math.hypot(cur_sc.x() - self._start_sc.x(), cur_sc.y() - self._start_sc.y()) < 4.0:
                    return False
                self._dragging_box = True
                pen = QPen(QColor("#2563EB"), 1.6, Qt.PenStyle.DashLine)
                pen.setCosmetic(True)
                self._rect_item = self.cv.scene.addRect(QRectF(self._start_sc, cur_sc), pen, QBrush(QColor(37, 99, 235, 45)))
                self._rect_item.setZValue(99999)
            self.cv.cursor_moved.emit(cur_sc.x(), cur_sc.y())
            if self._rect_item is not None:
                self._rect_item.setRect(QRectF(self._start_sc, cur_sc).normalized())
            return True

        elif et == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            if not self._dragging_box or self._start_sc is None:
                self._start_sc = None
                return False
            pos_pt = event.position().toPoint() if hasattr(event, "position") else event.pos()
            end_sc = self.cv.mapToScene(pos_pt)
            self._dragging_box = False
            box = QRectF(self._start_sc, end_sc).normalized()
            self._start_sc = None
            if self._rect_item is not None:
                try: self.cv.scene.removeItem(self._rect_item)
                except Exception: pass
                self._rect_item = None

            if box.width() > 2.0 or box.height() > 2.0:
                piece_items = [it for it in self.cv.scene.items() if isinstance(it, PieceGraphicsItem)]
                piece_items.sort(key=lambda it: 0 if it.piece.id == self.cv.selected_piece_id else 1)
                for item in piece_items:
                    p_obj = item.piece
                    hits = [i for i, v in enumerate(p_obj.points) if box.adjusted(-8, -8, 8, 8).contains(item.mapToScene(QPointF(v.x, v.y)))]
                    if hits:
                        self.mw.selected_piece = p_obj
                        self.cv.selected_piece_id = p_obj.id
                        self.cv.selected_pt_indices = set(hits)
                        self.cv.selected_pts = set(hits)
                        self.cv.selected_pt_idx = hits.__getitem__(0)
                        self.cv.selected_seg_idx = -1
                        self.cv.multi_points_selected.emit(p_obj, hits)
                        item.selected_pts = set(hits)
                        item.rebuild_geometry()
                        if hasattr(self.mw, "_x9_refresh_all_grading_ui"):
                            try: self.mw._x9_refresh_all_grading_ui()
                            except Exception: pass
                        break
            else:
                self.cv.selected_pt_indices.clear()
                if hasattr(self.cv, "selected_pts"):
                    self.cv.selected_pts.clear()
                self.cv.selected_pt_idx = -1
                for item in self.cv.scene.items():
                    if isinstance(item, PieceGraphicsItem) and item.selected_pts:
                        item.selected_pts = set()
                        item.rebuild_geometry()
            return True

        return False

def attach_pro_curve_and_grade_point_engine(main_win):
    orig_render = main_win.canvas.render_project
    def _smooth_curve_grade_render(project):
        ss = getattr(project, "x9_size_set", None)
        sizes = ss.get("sizes", list()) if isinstance(ss, dict) else list()
        for pc in getattr(project, "pieces", list()):
            classify_star_and_dot_without_deleting(pc)
            if sizes:
                interpolate_curve_points_grading(pc, sizes)
        return orig_render(project)
    main_win.canvas.render_project = _smooth_curve_grade_render

    box_filter = _PriorityPointBoxSelectFilter(main_win)
    main_win._spd_priority_box_filter = box_filter

    def _install_top_priority_filter():
        vp = main_win.canvas.viewport()
        vp.removeEventFilter(box_filter)
        vp.installEventFilter(box_filter)

    def _get_selected_piece_and_indices():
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

    def _convert_selected_point_role(make_grade_star: bool):
        pc, idxs = _get_selected_piece_and_indices()
        if pc is None or not idxs:
            QMessageBox.information(main_win, "Point Type", "Please click or drag-box select one or more points first.")
            return
        main_win.undo_stack.push_state("Convert Point Type", main_win.project)
        for i in idxs:
            pt = pc.points[i]
            pt.point_type = "corner" if make_grade_star else "curve"
            pt.is_grade_point = bool(make_grade_star)
            if not make_grade_star and hasattr(pt, "_x9_assigned_sizes") and isinstance(pt._x9_assigned_sizes, set):
                pt._x9_assigned_sizes.clear()
        main_win.canvas.render_project(main_win.project)
        if hasattr(main_win, "_on_multi_points_selected"):
            try: main_win._on_multi_points_selected(pc, idxs)
            except Exception: pass

    def _inject_toolbar_actions():
        _install_top_priority_filter()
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

    orig_ut = main_win._update_toolbar
    def _wrapped_update_toolbar(grp: str):
        res = orig_ut(grp)
        if grp == "Geometry Editing":
            main_win.canvas.set_mode("POINT_EDIT")
            main_win.canvas.render_project(main_win.project)
            QTimer.singleShot(25, _inject_toolbar_actions)
        return res
    main_win._update_toolbar = _wrapped_update_toolbar
    QTimer.singleShot(300, _inject_toolbar_actions)
    QTimer.singleShot(1200, _install_top_priority_filter)
