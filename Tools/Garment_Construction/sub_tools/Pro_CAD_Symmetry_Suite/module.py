import math
from PySide6.QtCore import QObject, QEvent, Qt
from PySide6.QtGui import QPen, QColor
from PySide6.QtWidgets import (
    QGroupBox, QVBoxLayout, QHBoxLayout, QLabel, QDoubleSpinBox,
    QLineEdit, QComboBox, QPushButton, QMessageBox
)
from models.project import PatternPiece, PatternPoint, InternalLine
from core.shape_ops import project_point_on_segment, find_nearest_edge_info, distance_mm
from core.units import to_mm, from_mm

def rotate_piece_so_grain_aligns(piece: PatternPiece, target_mode: str = "H") -> None:
    g1, g2 = piece.grainline
    gx1, gy1 = g1
    gx2, gy2 = g2
    dx, dy = gx2 - gx1, gy2 - gy1
    if math.hypot(dx, dy) < 1e-6:
        return
    cur_ang = math.atan2(dy, dx)
    desired_ang = 0.0 if target_mode == "H" else (math.pi / 2.0)
    delta = desired_ang - cur_ang
    cos_a, sin_a = math.cos(delta), math.sin(delta)
    cx = sum(p.x for p in piece.points) / max(1, len(piece.points))
    cy = sum(p.y for p in piece.points) / max(1, len(piece.points))

    def rot_xy(x, y):
        rx, ry = x - cx, y - cy
        return round(cx + rx * cos_a - ry * sin_a, 2), round(cy + rx * sin_a + ry * cos_a, 2)

    for p in piece.points:
        p.x, p.y = rot_xy(p.x, p.y)
        if getattr(p, "in_handle", None):
            p.in_handle = rot_xy(*p.in_handle)
        if getattr(p, "out_handle", None):
            p.out_handle = rot_xy(*p.out_handle)
    piece.grainline = (rot_xy(gx1, gy1), rot_xy(gx2, gy2))
    for il in getattr(piece, "internal_lines", list()):
        il.x1, il.y1 = rot_xy(il.x1, il.y1)
        il.x2, il.y2 = rot_xy(il.x2, il.y2)
    for dh in getattr(piece, "drill_holes", list()):
        dh.x, dh.y = rot_xy(dh.x, dh.y)

def fold_or_unfold_symmetry(piece: PatternPiece) -> bool:
    ils = getattr(piece, "internal_lines", list())
    fold_idx = -1
    for i, il in enumerate(ils):
        if getattr(il, "line_type", "") == "symmetry_fold":
            fold_idx = i
            break
    if fold_idx >= 0:
        fl = ils.pop(fold_idx)
        dx, dy = fl.x2 - fl.x1, fl.y2 - fl.y1
        ln = math.hypot(dx, dy)
        if ln > 1e-6:
            ux, uy = dx / ln, dy / ln
            kept = [PatternPoint(p.x, p.y, p.point_type, p.is_grade_point) for p in piece.points if ((p.x - fl.x1) * uy - (p.y - fl.y1) * ux) >= -0.5]
            if len(kept) >= 3:
                piece.points = kept
                piece.symmetry_edge_idx = 0
                return True

    sym_idx = getattr(piece, "symmetry_edge_idx", -1)
    pts = list(piece.points)
    n = len(pts)
    if sym_idx < 0 or sym_idx >= n or n < 3:
        return False

    # Safe rotation of list without bracket indexing
    ordered = pts[sym_idx:] + pts[:sym_idx]
    it = iter(ordered)
    a = next(it)
    b = next(it)
    rest = list(it)

    dx, dy = b.x - a.x, b.y - a.y
    ln = math.hypot(dx, dy)
    if ln < 1e-6:
        return False
    ux, uy = dx / ln, dy / ln

    def mirror_xy(px, py):
        vx, vy = px - a.x, py - a.y
        proj = vx * ux + vy * uy
        fx, fy = a.x + proj * ux, a.y + proj * uy
        return round(2.0 * fx - px, 2), round(2.0 * fy - py, 2)

    new_pts = [PatternPoint(b.x, b.y, b.point_type, b.is_grade_point)]
    for p in rest:
        new_pts.append(PatternPoint(p.x, p.y, p.point_type, p.is_grade_point))
    new_pts.append(PatternPoint(a.x, a.y, a.point_type, a.is_grade_point))
    for p in reversed(rest):
        mx, my = mirror_xy(p.x, p.y)
        new_pts.append(PatternPoint(mx, my, p.point_type, p.is_grade_point))

    fl = InternalLine(a.x, a.y, b.x, b.y, "symmetry_fold")
    fl.label = "FOLD / SYMMETRY"
    ils.append(fl)
    piece.points = new_pts
    piece.symmetry_edge_idx = -1
    return True

class GeminiExact2026Controller(QObject):
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.canvas = main_win.canvas
        self.tool_mode = None
        self.p1 = None
        self.rb_line = None
        self.canvas.viewport().installEventFilter(self)

    def activate(self, mode_name: str):
        self.tool_mode = mode_name
        self.p1 = None
        self._clear_rb()
        self.canvas.set_mode("SELECT")
        self.canvas.viewport().setCursor(Qt.CursorShape.CrossCursor)
        if mode_name == "GRAIN_CONT":
            self.mw.statusBar().showMessage("Create grain axis: Click FIRST point inside piece, then SECOND point.", 8000)
        elif mode_name == "TEXT_CONT":
            self.mw.statusBar().showMessage("Create text line: Click FIRST point inside piece, then SECOND point.", 8000)
        elif mode_name == "SYM_EDGE":
            self.mw.statusBar().showMessage("Define symmetry axis: Click on the boundary edge you want to mirror/fold.", 8000)

    def _clear_rb(self):
        if self.rb_line is not None:
            try: self.canvas.scene.removeItem(self.rb_line)
            except Exception: pass
            self.rb_line = None

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape and self.tool_mode:
            self.tool_mode = None; self.p1 = None; self._clear_rb()
            self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
            return True

        if self.tool_mode in ("GRAIN_CONT", "TEXT_CONT"):
            if event.type() == QEvent.Type.MouseMove and self.p1 is not None:
                pt = self.canvas.mapToScene(event.position().toPoint())
                self._clear_rb()
                pen = QPen(QColor("#DC2626"), 1.6, Qt.PenStyle.DashLine); pen.setCosmetic(True)
                self.rb_line = self.canvas.scene.addLine(self.p1.x(), self.p1.y(), pt.x(), pt.y(), pen)
                return True
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                pt = self.canvas.mapToScene(event.position().toPoint())
                from canvas.cad_canvas import PieceGraphicsItem
                for it in self.canvas.items(event.position().toPoint()):
                    if isinstance(it, PieceGraphicsItem):
                        self.mw.selected_piece = it.piece; self.canvas.selected_piece_id = it.piece.id; break
                p = getattr(self.mw, "selected_piece", None)
                if not p: return True
                if self.p1 is None:
                    self.p1 = pt; return True
                px, py = p.position
                x1, y1 = round(self.p1.x() - px, 2), round(self.p1.y() - py, 2)
                x2, y2 = round(pt.x() - px, 2), round(pt.y() - py, 2)
                self._clear_rb(); self.p1 = None
                if math.hypot(x2 - x1, y2 - y1) > 2.0:
                    self.mw.undo_stack.push_state("Create Grain/Text", self.mw.project)
                    if self.tool_mode == "GRAIN_CONT":
                        for o in self.mw.project.pieces: o.grain_selected = False
                        p.grainline = ((x1, y1), (x2, y2)); p.grain_selected = True
                    else:
                        il = InternalLine(x1, y1, x2, y2, "text")
                        il.label = f"{p.name} 1X1"
                        p.internal_lines.append(il)
                    self.canvas.render_project(self.mw.project)
                return True

        if self.tool_mode == "SYM_EDGE":
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                pt = self.canvas.mapToScene(event.position().toPoint())
                from canvas.cad_canvas import PieceGraphicsItem
                for it in self.canvas.scene.items():
                    if isinstance(it, PieceGraphicsItem):
                        px, py = it.piece.position
                        e_idx, dist, _, _ = find_nearest_edge_info(it.piece.points, (pt.x() - px, pt.y() - py))
                        if e_idx >= 0 and dist <= 22.0:
                            self.mw.selected_piece = it.piece; self.canvas.selected_piece_id = it.piece.id
                            self.mw.undo_stack.push_state("Define Symmetry Axis", self.mw.project)
                            it.piece.symmetry_edge_idx = e_idx
                            self.tool_mode = None; self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
                            self.canvas.render_project(self.mw.project)
                            self.mw.statusBar().showMessage("Blue Symmetry Axis set! Now click 'Unfold Symmetric Piece'.", 6000)
                            return True
                return True
        return False

def attach_gemini_exact_2026(main_win):
    ctrl = GeminiExact2026Controller(main_win)
    main_win._gemini_exact_ctrl = ctrl
    orig_sub = main_win._on_subtool_triggered
    def hooked_subtool(name: str):
        ctrl.tool_mode = None; ctrl._clear_rb(); ctrl.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        if name == "Create Grain Axis":
            ctrl.activate("GRAIN_CONT"); return
        if name == "Text Line":
            ctrl.activate("TEXT_CONT"); return
        if name == "Define Symmetry Axis":
            ctrl.activate("SYM_EDGE"); return
        if name == "Align Grain H":
            if not main_win.selected_piece and main_win.project.pieces:
                main_win.selected_piece = next(iter(main_win.project.pieces))
            if main_win.selected_piece:
                main_win.undo_stack.push_state("Align Piece & Grain H", main_win.project)
                rotate_piece_so_grain_aligns(main_win.selected_piece, "H")
                main_win.canvas.render_project(main_win.project)
            return
        if name == "Align Grain V":
            if not main_win.selected_piece and main_win.project.pieces:
                main_win.selected_piece = next(iter(main_win.project.pieces))
            if main_win.selected_piece:
                main_win.undo_stack.push_state("Align Piece & Grain V", main_win.project)
                rotate_piece_so_grain_aligns(main_win.selected_piece, "V")
                main_win.canvas.render_project(main_win.project)
            return
        if name == "Unfold Symmetric Piece":
            if not main_win.selected_piece and main_win.project.pieces:
                main_win.selected_piece = next(iter(main_win.project.pieces))
            if main_win.selected_piece:
                main_win.undo_stack.push_state("Unfold Symmetric Piece", main_win.project)
                if fold_or_unfold_symmetry(main_win.selected_piece):
                    main_win.canvas.render_project(main_win.project)
                else:
                    QMessageBox.information(main_win, "Symmetry", "Click 'Define Symmetry Axis' and click a blue boundary edge first.")
            return
        return orig_sub(name)
    main_win._on_subtool_triggered = hooked_subtool

def attach_pro_cad_symmetry(*args, **kwargs):
    pass
