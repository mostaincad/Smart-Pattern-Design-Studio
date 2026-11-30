import math
from PySide6.QtCore import QObject, QEvent, Qt, QPointF
from PySide6.QtGui import QPen, QColor, QBrush, QPainterPath
from PySide6.QtWidgets import QApplication, QToolButton, QPushButton, QMessageBox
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
        self.handle_pos_scene = None
        QApplication.instance().installEventFilter(self)

    def _clear_overlays(self):
        for it in self.overlay_items:
            try: self.canvas.scene.removeItem(it)
            except Exception: pass
        self.overlay_items.clear()

    def _get_edge_pair(self, piece, ei: int):
        pts = list(piece.points)
        n = len(pts)
        if not (0 <= ei < n):
            return None, None
        ordered = pts[ei:] + pts[:ei]
        it = iter(ordered)
        return next(it), next(it)

    def _render_selection_and_handle(self):
        self._clear_overlays()
        p = self.selected_piece
        ei = self.selected_edge_idx
        a, b = self._get_edge_pair(p, ei) if p else (None, None)
        if not a or not b:
            return
        px, py = p.position
        h = getattr(a, "out_handle", None)

        # Draw highlight matching exact shape (curve if curved, straight line if straight — NO duplicate line!)
        red_pen = QPen(QColor("#DC2626"), 3.0)
        red_pen.setCosmetic(True)
        path = QPainterPath(QPointF(a.x + px, a.y + py))
        if h is not None:
            hx, hy = h
            path.cubicTo(QPointF(hx + px, hy + py), QPointF(hx + px, hy + py), QPointF(b.x + px, b.y + py))
        else:
            path.lineTo(QPointF(b.x + px, b.y + py))
        hl_item = self.canvas.scene.addPath(path, red_pen)
        hl_item.setZValue(9990)
        self.overlay_items.append(hl_item)

        if h is not None:
            hx, hy = h
            self.handle_pos_scene = QPointF(hx + px, hy + py)
            dash_pen = QPen(QColor("#2563EB"), 1.3, Qt.PenStyle.DashLine)
            dash_pen.setCosmetic(True)
            d1 = self.canvas.scene.addLine(a.x + px, a.y + py, hx + px, hy + py, dash_pen)
            d2 = self.canvas.scene.addLine(b.x + px, b.y + py, hx + px, hy + py, dash_pen)
            d1.setZValue(9991); d2.setZValue(9991)
            self.overlay_items.extend([d1, d2])

            h_dot = self.canvas.scene.addEllipse(-6.0, -6.0, 12.0, 12.0, QPen(QColor("#1D4ED8"), 2.0), QBrush(QColor("#38BDF8")))
            h_dot.setPos(hx + px, hy + py)
            h_dot.setZValue(9999)
            self.overlay_items.append(h_dot)
        else:
            self.handle_pos_scene = None

    def convert_red_line_to_curve(self):
        p = self.selected_piece
        ei = self.selected_edge_idx
        a, b = self._get_edge_pair(p, ei) if p else (None, None)
        if not a or not b:
            QMessageBox.information(self.mw, "Line to Curve", "Click any boundary line first so it turns RED.")
            return
        dx, dy = b.x - a.x, b.y - a.y
        ln = math.hypot(dx, dy)
        if ln < 2.0:
            return

        pts = list(p.points)
        n = len(pts)
        area = sum(pts[i].x * pts[(i + 1) % n].y - pts[(i + 1) % n].x * pts[i].y for i in range(n))
        sign = 1.0 if area > 0 else -1.0
        nx, ny = -dy / ln, dx / ln
        bulge = max(45.0, ln * 0.50)
        hx = round((a.x + b.x) / 2.0 + sign * nx * bulge, 2)
        hy = round((a.y + b.y) / 2.0 + sign * ny * bulge, 2)

        self.mw.undo_stack.push_state("90 Deg Curve", self.mw.project)
        a.out_handle = (hx, hy)
        b.in_handle = (hx, hy)
        self.canvas.show_handles = True
        self.canvas.render_project(self.mw.project)
        self._render_selection_and_handle()

    def convert_red_curve_to_line(self):
        p = self.selected_piece
        ei = self.selected_edge_idx
        a, b = self._get_edge_pair(p, ei) if p else (None, None)
        if not a or not b:
            QMessageBox.information(self.mw, "Curve to Line", "Click any curve segment first so it turns RED.")
            return
        self.mw.undo_stack.push_state("Curve to Line", self.mw.project)
        # Clear ALL curve handles & control attributes completely
        a.out_handle = None
        b.in_handle = None
        a.ctrl_x = None; a.ctrl_y = None
        b.ctrl_x = None; b.ctrl_y = None
        if getattr(a, "point_type", "") == "curve": a.point_type = "corner"
        if getattr(b, "point_type", "") == "curve": b.point_type = "corner"
        self.handle_pos_scene = None
        self._clear_overlays()
        self.canvas.render_project(self.mw.project)
        self._render_selection_and_handle()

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
                if txt and txt not in ("Curve Handles", "Measurements"):
                    self._clear_overlays()
                    self.selected_edge_idx = -1
                    self.handle_pos_scene = None

        vp = self.canvas.viewport()
        if obj is not vp and obj is not self.canvas:
            return False

        if self.dragging_handle and event.type() == QEvent.Type.MouseMove:
            sc_pt = self.canvas.mapToScene(event.position().toPoint())
            px, py = self.selected_piece.position
            a, b = self._get_edge_pair(self.selected_piece, self.selected_edge_idx)
            if a and b:
                nhx, nhy = round(sc_pt.x() - px, 2), round(sc_pt.y() - py, 2)
                a.out_handle = (nhx, nhy)
                b.in_handle = (nhx, nhy)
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
                        self._render_selection_and_handle()
                        return False
        return False

def attach_modern_2026_curve_engine(main_win):
    main_win._modern_curve_engine = Modern2026CurveAndEdgeEngine(main_win)


