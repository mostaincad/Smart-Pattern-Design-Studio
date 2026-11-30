import math

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton, QToolButton

from core.modaris_drafting import find_nearest_internal_line
from core.shape_ops import find_nearest_edge_info


class Modern2026CurveAndEdgeEngine(QObject):
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.canvas = main_win.canvas
        self.selected_piece = None
        self.selected_edge_idx = -1
        QApplication.instance().installEventFilter(self)

    def _get_edge_pair(self, piece, ei: int):
        pts = list(piece.points)
        n = len(pts)
        if not (0 <= ei < n):
            return None, None
        ordered = pts[ei:] + pts[:ei]
        it = iter(ordered)
        return next(it), next(it)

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

        # Exact geometric 90-degree quarter-circle Cubic Bezier (kappa = 0.55228475)
        # Tangents at A and B are strictly perpendicular (90 degrees to each other)
        radius = ln / math.sqrt(2.0)
        kappa = 0.55228475 * radius
        ux, uy = dx / ln, dy / ln
        inv_s2 = 1.0 / math.sqrt(2.0)

        # Tangent at A goes 45 deg outward/inward, tangent at B goes 90 deg perpendicular to A
        t1x = (ux + sign * nx) * inv_s2
        t1y = (uy + sign * ny) * inv_s2
        t2x = (-ux + sign * nx) * inv_s2
        t2y = (-uy + sign * ny) * inv_s2

        c1x = round(a.x + t1x * kappa, 2)
        c1y = round(a.y + t1y * kappa, 2)
        c2x = round(b.x + t2x * kappa, 2)
        c2y = round(b.y + t2y * kappa, 2)

        self.mw.undo_stack.push_state("True 90 Deg Curve", self.mw.project)
        a.is_grade_point = True
        a.ctrl_x = c1x
        a.ctrl_y = c1y
        a.ctrl2_x = c2x
        a.ctrl2_y = c2y
        self.canvas.selected_seg_idx = ei
        self.canvas.show_handles = True
        self.canvas.render_project(self.mw.project)

    def convert_red_curve_to_line(self):
        p = self.selected_piece
        ei = self.selected_edge_idx
        a, b = self._get_edge_pair(p, ei) if p else (None, None)
        if not a or not b:
            QMessageBox.information(self.mw, "Curve to Line", "Click any curve segment first so it turns RED.")
            return
        self.mw.undo_stack.push_state("Curve to Line", self.mw.project)
        a.ctrl_x = None
        a.ctrl_y = None
        a.ctrl2_x = None
        a.ctrl2_y = None
        a.out_handle = None
        b.in_handle = None
        if getattr(a, "point_type", "") == "curve":
            a.point_type = "corner"
        self.canvas.selected_seg_idx = ei
        self.canvas.render_project(self.mw.project)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Delete:
            p = getattr(self.mw, "selected_piece", None)
            sel_il = getattr(self.canvas, "selected_il_idx", -1)
            ils = getattr(p, "internal_lines", list()) if p else list()
            if p and 0 <= sel_il < len(ils):
                self.mw.undo_stack.push_state("Delete Drawn Line", self.mw.project)
                ils.pop(sel_il)
                self.canvas.selected_il_idx = -1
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

        vp = self.canvas.viewport()
        if obj is not vp and obj is not self.canvas:
            return False

        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            gc_ctrl = getattr(self.mw, "_master_gc_interceptor", None)
            if getattr(gc_ctrl, "active_tool", None):
                return False

            sc_pt = self.canvas.mapToScene(event.position().toPoint())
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
                        self.canvas.selected_seg_idx = -1
                        self.canvas.render_project(self.mw.project)
                        return False

            for it in self.canvas.scene.items():
                if isinstance(it, PieceGraphicsItem):
                    px, py = it.piece.position
                    ei, dist, _, _ = find_nearest_edge_info(it.piece.points, (sc_pt.x() - px, sc_pt.y() - py))
                    if ei >= 0 and dist <= 12.0:
                        self.selected_piece = it.piece
                        self.selected_edge_idx = ei
                        self.mw.selected_piece = it.piece
                        self.canvas.selected_piece_id = it.piece.id
                        self.canvas.selected_il_idx = -1
                        self.canvas.selected_seg_idx = ei
                        self.canvas.render_project(self.mw.project)
                        return False
        return False

def attach_modern_2026_curve_engine(main_win):
    main_win._modern_curve_engine = Modern2026CurveAndEdgeEngine(main_win)

