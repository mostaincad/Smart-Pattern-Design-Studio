import math
from PySide6.QtCore import QObject, QEvent, Qt, QPointF
from PySide6.QtGui import QPen, QColor, QBrush
from PySide6.QtWidgets import QApplication, QToolButton, QPushButton, QMessageBox
from models.project import PatternPoint
from core.shape_ops import find_nearest_edge_info
from core.modaris_drafting import find_nearest_internal_line

class Modern2026CurveAndEdgeEngine(QObject):
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.canvas = main_win.canvas
        self.selected_piece = None
        self.selected_edge_idx = -1
        self.overlay_items = list()
        self.dragging_handle = False
        self.curve_anchor_a = -1
        self.curve_anchor_b = -1
        self.curve_mid_indices = list()
        self.handle_pos_scene = None
        QApplication.instance().installEventFilter(self)

    def _clear_overlays(self):
        for it in self.overlay_items:
            try: self.canvas.scene.removeItem(it)
            except Exception: pass
        self.overlay_items.clear()

    def _render_selection_and_handle(self):
        self._clear_overlays()
        p = self.selected_piece
        ei = self.selected_edge_idx
        if not p or ei < 0 or ei >= len(p.points):
            return
        px, py = p.position
        pts = list(p.points)
        n = len(pts)

        ordered = pts[ei:] + pts[:ei]
        it = iter(ordered)
        a = next(it); b = next(it)
        red_pen = QPen(QColor("#DC2626"), 3.2)
        red_pen.setCosmetic(True)
        ln_item = self.canvas.scene.addLine(a.x + px, a.y + py, b.x + px, b.y + py, red_pen)
        ln_item.setZValue(9990)
        self.overlay_items.append(ln_item)

        if self.curve_mid_indices and 0 <= self.curve_anchor_a < n and 0 <= self.curve_anchor_b < n:
            pa = pts[self.curve_anchor_a]
            pb = pts[self.curve_anchor_b]
            mid_i = self.curve_mid_indices[len(self.curve_mid_indices) // 2]
            pm = pts[mid_i]
            hx = getattr(pm, "ctrl_x", None)
            hy = getattr(pm, "ctrl_y", None)
            if hx is None or hy is None:
                hx = round(2.0 * pm.x - 0.5 * (pa.x + pb.x), 2)
                hy = round(2.0 * pm.y - 0.5 * (pa.y + pb.y), 2)
                pm.ctrl_x, pm.ctrl_y = hx, hy
            self.handle_pos_scene = QPointF(hx + px, hy + py)

            dash_pen = QPen(QColor("#2563EB"), 1.3, Qt.PenStyle.DashLine)
            dash_pen.setCosmetic(True)
            d1 = self.canvas.scene.addLine(pa.x + px, pa.y + py, hx + px, hy + py, dash_pen)
            d2 = self.canvas.scene.addLine(pb.x + px, pb.y + py, hx + px, hy + py, dash_pen)
            d1.setZValue(9991); d2.setZValue(9991)
            self.overlay_items.extend([d1, d2])

            h_dot = self.canvas.scene.addEllipse(-6.0, -6.0, 12.0, 12.0, QPen(QColor("#1D4ED8"), 2.0), QBrush(QColor("#38BDF8")))
            h_dot.setPos(hx + px, hy + py)
            h_dot.setZValue(9999)
            self.overlay_items.append(h_dot)

    def _detect_curve_span(self, piece, edge_idx: int):
        pts = list(piece.points)
        n = len(pts)
        self.curve_mid_indices.clear()
        self.curve_anchor_a = -1
        self.curve_anchor_b = -1
        self.handle_pos_scene = None
        if not (0 <= edge_idx < n): return

        p_curr = pts[edge_idx]
        p_next = pts[(edge_idx + 1) % n]
        if getattr(p_curr, "point_type", "") != "curve" and getattr(p_next, "point_type", "") != "curve":
            return

        a_idx = edge_idx
        guard = 0
        while getattr(pts[a_idx], "point_type", "") == "curve" and guard < n:
            a_idx = (a_idx - 1) % n
            guard += 1

        mids = list()
        cur = (a_idx + 1) % n
        guard = 0
        while getattr(pts[cur], "point_type", "") == "curve" and guard < n:
            mids.append(cur)
            cur = (cur + 1) % n
            guard += 1

        if mids:
            self.curve_anchor_a = a_idx
            self.curve_anchor_b = cur
            self.curve_mid_indices = mids

    def convert_red_line_to_curve(self):
        p = self.selected_piece
        ei = self.selected_edge_idx
        if not p or ei < 0 or ei >= len(p.points):
            QMessageBox.information(self.mw, "Line to Curve", "Click any boundary line first so it turns RED.")
            return
        pts = list(p.points)
        n = len(pts)
        ordered = pts[ei:] + pts[:ei]
        it = iter(ordered)
        a = next(it); b = next(it)
        dx, dy = b.x - a.x, b.y - a.y
        ln = math.hypot(dx, dy)
        if ln < 2.0: return

        # Calculate clean 90-degree apex control handle without breaking into 10 tiny segments!
        area = sum(pts[i].x * pts[(i + 1) % n].y - pts[(i + 1) % n].x * pts[i].y for i in range(n))
        sign = 1.0 if area > 0 else -1.0
        nx, ny = -dy / ln, dx / ln
        bulge = max(22.0, ln * 0.22)
        hx = round((a.x + b.x) / 2.0 + sign * nx * bulge, 2)
        hy = round((a.y + b.y) / 2.0 + sign * ny * bulge, 2)

        mx = round(0.25 * a.x + 0.5 * hx + 0.25 * b.x, 2)
        my = round(0.25 * a.y + 0.5 * hy + 0.25 * b.y, 2)

        self.mw.undo_stack.push_state("90 Deg Curve", self.mw.project)
        cp = PatternPoint(mx, my, "curve", True)
        cp.ctrl_x = hx
        cp.ctrl_y = hy
        p.points.insert(ei + 1, cp)

        self.selected_edge_idx = ei
        self.canvas.render_project(self.mw.project)
        self._detect_curve_span(p, self.selected_edge_idx)
        self._render_selection_and_handle()

    def convert_red_curve_to_line(self):
        p = self.selected_piece
        ei = self.selected_edge_idx
        if not p or ei < 0 or ei >= len(p.points):
            QMessageBox.information(self.mw, "Curve to Line", "Click any curve segment first so it turns RED.")
            return
        self._detect_curve_span(p, ei)
        if not self.curve_mid_indices:
            return
        self.mw.undo_stack.push_state("Curve to Line", self.mw.project)
        keep = [pt for idx, pt in enumerate(p.points) if idx not in self.curve_mid_indices]
        if len(keep) >= 3:
            p.points = keep
            self.selected_edge_idx = -1
            self._clear_overlays()
            self.canvas.render_project(self.mw.project)

    def _update_curve_from_handle(self, new_hx: float, new_hy: float):
        p = self.selected_piece
        if not p or not self.curve_mid_indices: return
        pts = p.points
        pa = pts[self.curve_anchor_a]
        pb = pts[self.curve_anchor_b]
        total = len(self.curve_mid_indices) + 1
        for k, m_idx in enumerate(self.curve_mid_indices, 1):
            t = k / float(total)
            mt = 1.0 - t
            pts[m_idx].x = round((mt * mt) * pa.x + 2.0 * mt * t * new_hx + (t * t) * pb.x, 2)
            pts[m_idx].y = round((mt * mt) * pa.y + 2.0 * mt * t * new_hy + (t * t) * pb.y, 2)
            pts[m_idx].ctrl_x = round(new_hx, 2)
            pts[m_idx].ctrl_y = round(new_hy, 2)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Delete:
            p = getattr(self.mw, "selected_piece", None)
            sel_il = getattr(self.canvas, "selected_il_idx", -1)
            ils = getattr(p, "internal_lines", list()) if p else list()
            if p and 0 <= sel_il < len(ils):
                self.mw.undo_stack.push_state("Delete Drawn Line", self.mw.project)
                ils.pop(sel_il)
                self.canvas.selected_il_idx = -1
                self._clear_overlays()
                self.canvas.render_project(self.mw.project)
                return True

        # Intercept Tangent 90 deg, Line to Curve, Convert line to curve directly WITHOUT popup dialog!
        if event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            if isinstance(obj, (QToolButton, QPushButton)):
                txt = obj.text().strip()
                if not txt and hasattr(obj, "defaultAction") and obj.defaultAction():
                    txt = obj.defaultAction().text().strip()
                if txt in ("Tangent 90 deg", "Line to Curve", "Line -> Curve", "Convert line to curve"):
                    self.convert_red_line_to_curve()
                    return True
                if txt in ("Curve to Line", "Curve -> Line", "Convert curve to line"):
                    self.convert_red_curve_to_line()
                    return True

        vp = self.canvas.viewport()
        if obj is not vp and obj is not self.canvas:
            return False

        if self.dragging_handle and event.type() == QEvent.Type.MouseMove:
            sc_pt = self.canvas.mapToScene(event.position().toPoint())
            px, py = self.selected_piece.position
            self._update_curve_from_handle(sc_pt.x() - px, sc_pt.y() - py)
            self.canvas.render_project(self.mw.project)
            self._render_selection_and_handle()
            return True

        if self.dragging_handle and event.type() == QEvent.Type.MouseButtonRelease:
            self.dragging_handle = False
            return True

        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            sc_pt = self.canvas.mapToScene(event.position().toPoint())
            if self.handle_pos_scene is not None:
                if math.hypot(sc_pt.x() - self.handle_pos_scene.x(), sc_pt.y() - self.handle_pos_scene.y()) <= 15.0:
                    self.mw.undo_stack.push_state("Reshape Curve Handle", self.mw.project)
                    self.dragging_handle = True
                    return True

            gc_ctrl = getattr(self.mw, "_master_gc_interceptor", None)
            if getattr(gc_ctrl, "active_tool", None):
                return False

            from canvas.cad_canvas import PieceGraphicsItem
            for it in self.canvas.scene.items():
                if isinstance(it, PieceGraphicsItem):
                    px, py = it.piece.position
                    il_i = find_nearest_internal_line(it.piece, (sc_pt.x() - px, sc_pt.y() - py), 10.0)
                    if il_i >= 0:
                        self.selected_piece = it.piece
                        self.selected_edge_idx = -1
                        self.mw.selected_piece = it.piece
                        self.canvas.selected_piece_id = it.piece.id
                        self.canvas.selected_il_idx = il_i
                        self._clear_overlays()
                        self.canvas.render_project(self.mw.project)
                        return False

            for it in self.canvas.scene.items():
                if isinstance(it, PieceGraphicsItem):
                    px, py = it.piece.position
                    ei, dist, _, _ = find_nearest_edge_info(it.piece.points, (sc_pt.x() - px, sc_pt.y() - py))
                    if ei >= 0 and dist <= 12.0:
                        self.selected_piece = it.piece
                        self.selected_edge_idx = ei
                        self.canvas.selected_il_idx = -1
                        self.mw.selected_piece = it.piece
                        self.canvas.selected_piece_id = it.piece.id
                        self._detect_curve_span(it.piece, ei)
                        self._render_selection_and_handle()
                        return False
        return False

def attach_modern_2026_curve_engine(main_win):
    main_win._modern_curve_engine = Modern2026CurveAndEdgeEngine(main_win)
