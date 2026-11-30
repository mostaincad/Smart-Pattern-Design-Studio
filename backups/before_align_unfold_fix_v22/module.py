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
    (gx1, gy1), (gx2, gy2) = piece.grainline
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
            fold_idx = i; break
    if fold_idx >= 0:
        fl = ils[fold_idx]
        dx, dy = fl.x2 - fl.x1, fl.y2 - fl.y1
        ln = math.hypot(dx, dy)
        if ln > 1e-6:
            ux, uy = dx / ln, dy / ln
            kept = [PatternPoint(p.x, p.y, p.point_type, p.is_grade_point) for p in piece.points if ((p.x - fl.x1) * uy - (p.y - fl.y1) * ux) >= -0.5]
            if len(kept) >= 3:
                piece.points = kept; ils.pop(fold_idx); piece.symmetry_edge_idx = 0; return True

    sym_idx = getattr(piece, "symmetry_edge_idx", -1)
    pts = piece.points; n = len(pts)
    if sym_idx < 0 or sym_idx >= n or n < 3: return False
    a, b = pts[sym_idx], pts[(sym_idx + 1) % n]
    dx, dy = b.x - a.x, b.y - a.y; ln = math.hypot(dx, dy)
    if ln < 1e-6: return False
    ux, uy = dx / ln, dy / ln
    def mirror_xy(px, py):
        vx, vy = px - a.x, py - a.y; proj = vx * ux + vy * uy
        fx, fy = a.x + proj * ux, a.y + proj * uy
        return round(2.0 * fx - px, 2), round(2.0 * fy - py, 2)

    chain = [pts[(sym_idx + k) % n] for k in range(1, n)]
    new_pts = [PatternPoint(p.x, p.y, p.point_type, p.is_grade_point) for p in chain]
    for p in reversed(chain[1:-1]):
        mx, my = mirror_xy(p.x, p.y)
        new_pts.append(PatternPoint(mx, my, p.point_type, p.is_grade_point))
    fl = InternalLine(a.x, a.y, b.x, b.y, "symmetry_fold"); fl.label = "FOLD"
    piece.internal_lines.append(fl); piece.points = new_pts; piece.symmetry_edge_idx = -1
    return True
class Gemini2026RightInspector(QGroupBox):
    def __init__(self, main_win):
        super().__init__("Grain & Text Line Properties")
        self.mw = main_win
        self.active_il_idx = -1
        lay = QVBoxLayout(self)

        self.header_lbl = QLabel("Grain Axis Selected")
        self.header_lbl.setStyleSheet("font-weight: bold; color: #DC2626;")
        lay.addWidget(self.header_lbl)

        # Grain controls
        self.grain_widget = QGroupBox("Grain Axis")
        gl = QVBoxLayout(self.grain_widget)
        r_ang = QHBoxLayout()
        self.ang_spin = QDoubleSpinBox(); self.ang_spin.setRange(-360, 360); self.ang_spin.setDecimals(1); self.ang_spin.setSuffix(" deg")
        self.len_lbl = QLabel("0.00")
        r_ang.addWidget(QLabel("Angle:")); r_ang.addWidget(self.ang_spin); r_ang.addWidget(QLabel("Len:")); r_ang.addWidget(self.len_lbl)
        gl.addLayout(r_ang)

        r_dir = QHBoxLayout()
        self.dir_combo = QComboBox()
        self.dir_combo.addItems(["Both (<--->)", "Forward (--->)", "Reverse (<---)"])
        b_g_app = QPushButton("Apply"); b_g_app.setStyleSheet("background:#0F766E;color:white;font-weight:bold;padding:4px;")
        b_g_app.clicked.connect(self._apply_grain)
        r_dir.addWidget(QLabel("Dir:")); r_dir.addWidget(self.dir_combo); r_dir.addWidget(b_g_app)
        gl.addLayout(r_dir)

        r_g2 = QHBoxLayout()
        b_ah = QPushButton("Align H"); b_ah.clicked.connect(lambda: self._align_piece("H"))
        b_av = QPushButton("Align V"); b_av.clicked.connect(lambda: self._align_piece("V"))
        b_gdel = QPushButton("Delete Grain"); b_gdel.setStyleSheet("background:#DC2626;color:white;")
        b_gdel.clicked.connect(self._reset_grain)
        r_g2.addWidget(b_ah); r_g2.addWidget(b_av); r_g2.addWidget(b_gdel)
        gl.addLayout(r_g2)
        lay.addWidget(self.grain_widget)

        # Internal Text controls
        self.txt_widget = QGroupBox("Internal Text")
        tl = QVBoxLayout(self.txt_widget)
        rt1 = QHBoxLayout()
        self.txt_ed = QLineEdit()
        rt1.addWidget(QLabel("Text:")); rt1.addWidget(self.txt_ed)
        tl.addLayout(rt1)

        rt2 = QHBoxLayout()
        self.txt_h = QDoubleSpinBox(); self.txt_h.setRange(0.2, 10.0); self.txt_h.setValue(1.0); self.txt_h.setDecimals(2)
        self.txt_pos = QComboBox(); self.txt_pos.addItems(["Center", "Left", "Right"])
        b_t_app = QPushButton("Apply"); b_t_app.setStyleSheet("background:#1D4ED8;color:white;font-weight:bold;padding:4px;")
        b_t_app.clicked.connect(self._apply_text)
        b_t_del = QPushButton("Delete"); b_t_del.setStyleSheet("background:#DC2626;color:white;")
        b_t_del.clicked.connect(self._del_text)
        rt2.addWidget(QLabel("H:")); rt2.addWidget(self.txt_h); rt2.addWidget(self.txt_pos); rt2.addWidget(b_t_app); rt2.addWidget(b_t_del)
        tl.addLayout(rt2)
        lay.addWidget(self.txt_widget)

        self.setVisible(False)

    def show_grain_panel(self, piece: PatternPiece):
        if not piece:
            self.setVisible(False); return
        (x1, y1), (x2, y2) = piece.grainline
        ang = math.degrees(math.atan2(-(y2 - y1), x2 - x1))
        self.ang_spin.setValue(round(ang, 1))
        ln = distance_mm((x1, y1), (x2, y2))
        self.len_lbl.setText(f"{from_mm(ln, self.mw.current_unit):.2f}")
        self.header_lbl.setText(f"Grain Axis [{piece.name}]")
        self.grain_widget.setVisible(True)
        self.txt_widget.setVisible(False)
        self.setVisible(True)

    def show_text_panel(self, piece: PatternPiece, il_idx: int):
        ils = list(getattr(piece, "internal_lines", list())) if piece else list()
        if not piece or il_idx < 0 or il_idx >= len(ils):
            self.setVisible(False); return
        self.active_il_idx = il_idx
        il = ils[il_idx]
        self.txt_ed.setText(getattr(il, "label", f"{piece.name} 1X1"))
        self.header_lbl.setText(f"Internal Text [{piece.name}]")
        self.grain_widget.setVisible(False)
        self.txt_widget.setVisible(True)
        self.setVisible(True)

    def _apply_grain(self):
        p = self.mw.selected_piece
        if not p: return
        (x1, y1), (x2, y2) = p.grainline
        cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
        half = max(15.0, distance_mm((x1, y1), (x2, y2)) / 2.0)
        rad = math.radians(self.ang_spin.value())
        dx, dy = math.cos(rad) * half, -math.sin(rad) * half
        self.mw.undo_stack.push_state("Edit Grain Axis", self.mw.project)
        p.grainline = ((round(cx - dx, 2), round(cy - dy, 2)), (round(cx + dx, 2), round(cy + dy, 2)))
        p.grain_dir = self.dir_combo.currentText()
        self.mw.canvas.render_project(self.mw.project)

    def _align_piece(self, mode: str):
        p = self.mw.selected_piece
        if not p: return
        self.mw.undo_stack.push_state(f"Align Piece & Grain {mode}", self.mw.project)
        rotate_piece_so_grain_aligns(p, mode)
        self.show_grain_panel(p)
        self.mw.canvas.render_project(self.mw.project)

    def _reset_grain(self):
        p = self.mw.selected_piece
        if not p: return
        self.mw.undo_stack.push_state("Reset Grain", self.mw.project)
        xs = [pt.x for pt in p.points]; ys = [pt.y for pt in p.points]
        cx, cy = (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0
        p.grainline = ((round(cx - 25.0, 2), round(cy, 2)), (round(cx + 25.0, 2), round(cy, 2)))
        self.show_grain_panel(p)
        self.mw.canvas.render_project(self.mw.project)

    def _apply_text(self):
        p = self.mw.selected_piece
        ils = list(getattr(p, "internal_lines", list())) if p else list()
        if not p or self.active_il_idx < 0 or self.active_il_idx >= len(ils): return
        self.mw.undo_stack.push_state("Edit Text Line", self.mw.project)
        ils[self.active_il_idx].label = self.txt_ed.text().strip()
        ils[self.active_il_idx].text_height_mm = to_mm(self.txt_h.value(), self.mw.current_unit)
        ils[self.active_il_idx].text_align = self.txt_pos.currentText()
        self.mw.canvas.render_project(self.mw.project)

    def _del_text(self):
        p = self.mw.selected_piece
        ils = getattr(p, "internal_lines", list()) if p else list()
        if not p or self.active_il_idx < 0 or self.active_il_idx >= len(ils): return
        self.mw.undo_stack.push_state("Delete Text Line", self.mw.project)
        ils.pop(self.active_il_idx)
        self.setVisible(False)
        self.mw.canvas.render_project(self.mw.project)

class GeminiExact2026Controller(QObject):
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.canvas = main_win.canvas
        self.tool_mode = None  # "GRAIN_CONT", "TEXT_CONT", "SYM_EDGE"
        self.p1 = None
        self.rb_line = None
        self.inspector = Gemini2026RightInspector(main_win)
        try:
            grp = main_win.right_panel.findChild(QGroupBox)
            if grp and grp.parentWidget() and grp.parentWidget().layout():
                grp.parentWidget().layout().insertWidget(0, self.inspector)
        except Exception:
            pass
        self.canvas.viewport().installEventFilter(self)

    def activate(self, mode_name: str):
        self.tool_mode = mode_name
        self.p1 = None
        self._clear_rb()
        self.canvas.set_mode("SELECT")
        self.canvas.viewport().setCursor(Qt.CursorShape.CrossCursor)
        if mode_name == "GRAIN_CONT":
            self.mw.statusBar().showMessage("Create grain axis: Click inside the piece, on the first point defining grain axis. (Esc to exit)", 8000)
        elif mode_name == "TEXT_CONT":
            self.mw.statusBar().showMessage("Create text line: Click inside the piece, on the first point defining text line. (Esc to exit)", 8000)
        elif mode_name == "SYM_EDGE":
            self.mw.statusBar().showMessage("Define symmetry axis: Click on the symmetry / fold line of the piece.", 8000)

    def _clear_rb(self):
        if self.rb_line is not None:
            try: self.canvas.scene.removeItem(self.rb_line)
            except Exception: pass
            self.rb_line = None

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape and self.tool_mode:
            self.tool_mode = None; self.p1 = None; self._clear_rb()
            self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
            self.mw.statusBar().showMessage("Tool exited.", 3000)
            return True

        if self.tool_mode in ("GRAIN_CONT", "TEXT_CONT"):
            if event.type() == QEvent.Type.MouseMove and self.p1 is not None:
                pt = self.canvas.mapToScene(event.position().toPoint())
                self._clear_rb()
                pen = QPen(QColor("#DC2626" if self.tool_mode == "GRAIN_CONT" else "#1D4ED8"), 1.6, Qt.PenStyle.DashLine)
                pen.setCosmetic(True)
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
                    self.p1 = pt
                    msg = "second point defining grain axis." if self.tool_mode == "GRAIN_CONT" else "second point defining text line."
                    self.mw.statusBar().showMessage(f"Click on the {msg}", 8000)
                    return True
                px, py = p.position
                x1, y1 = round(self.p1.x() - px, 2), round(self.p1.y() - py, 2)
                x2, y2 = round(pt.x() - px, 2), round(pt.y() - py, 2)
                self._clear_rb(); self.p1 = None
                if math.hypot(x2 - x1, y2 - y1) > 2.0:
                    if self.tool_mode == "GRAIN_CONT":
                        self.mw.undo_stack.push_state("Create Grain Axis", self.mw.project)
                        for other in self.mw.project.pieces: other.grain_selected = False
                        p.grainline = ((x1, y1), (x2, y2))
                        p.grain_selected = True
                        self.inspector.show_grain_panel(p)
                        self.canvas.render_project(self.mw.project)
                        self.mw.statusBar().showMessage("Grain axis created! Click next piece to create another, or press Esc.", 6000)
                    else:
                        self.mw.undo_stack.push_state("Create Text Line", self.mw.project)
                        il = InternalLine(x1, y1, x2, y2, "text")
                        il.label = f"{p.name} 1X1"
                        p.internal_lines.append(il)
                        self.inspector.show_text_panel(p, len(p.internal_lines) - 1)
                        self.canvas.render_project(self.mw.project)
                        self.mw.statusBar().showMessage("Text line created! Edit text on right panel, or click next piece.", 6000)
                return True

        if self.tool_mode == "SYM_EDGE":
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                pt = self.canvas.mapToScene(event.position().toPoint())
                from canvas.cad_canvas import PieceGraphicsItem
                for it in self.canvas.scene.items():
                    if isinstance(it, PieceGraphicsItem):
                        px, py = it.piece.position
                        e_idx, dist, _, _ = find_nearest_edge_info(it.piece.points, (pt.x() - px, pt.y() - py))
                        if e_idx >= 0 and dist <= 18.0:
                            self.mw.selected_piece = it.piece; self.canvas.selected_piece_id = it.piece.id
                            self.mw.undo_stack.push_state("Define Symmetry Axis", self.mw.project)
                            it.piece.symmetry_edge_idx = e_idx
                            self.tool_mode = None; self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
                            self.canvas.render_project(self.mw.project)
                            self.mw.statusBar().showMessage("Symmetry Axis defined! Click 'Unfold Symmetric Piece' to mirror/fold.", 6000)
                            return True
                return True

        # Standard SELECT click: detect grainline or text line
        if self.tool_mode is None and event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            pt = self.canvas.mapToScene(event.position().toPoint())
            from canvas.cad_canvas import PieceGraphicsItem
            for it in self.canvas.scene.items():
                if isinstance(it, PieceGraphicsItem):
                    px, py = it.piece.position
                    (gx1, gy1), (gx2, gy2) = it.piece.grainline
                    _, dg = project_point_on_segment((pt.x() - px, pt.y() - py), (gx1, gy1), (gx2, gy2))
                    if dg <= 10.0:
                        for o in self.mw.project.pieces: o.grain_selected = False
                        it.piece.grain_selected = True
                        self.mw.selected_piece = it.piece; self.canvas.selected_piece_id = it.piece.id
                        self.inspector.show_grain_panel(it.piece)
                        self.canvas.render_project(self.mw.project)
                        return False
                    for idx_il, il in enumerate(getattr(it.piece, "internal_lines", list())):
                        if il.line_type == "text":
                            _, dt = project_point_on_segment((pt.x() - px, pt.y() - py), (il.x1, il.y1), (il.x2, il.y2))
                            if dt <= 12.0:
                                self.mw.selected_piece = it.piece; self.canvas.selected_piece_id = it.piece.id
                                self.inspector.show_text_panel(it.piece, idx_il)
                                return False
        return False

def attach_gemini_exact_2026(main_win):
    ctrl = GeminiExact2026Controller(main_win)
    main_win._gemini_exact_ctrl = ctrl
    orig_run = main_win._run_cmd
    def wrapped_run(name: str):`r`n        ctrl.tool_mode = None; ctrl._clear_rb(); ctrl.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        if name == "Create Grain Axis":
            ctrl.activate("GRAIN_CONT"); return
        if name == "Text Line":
            ctrl.activate("TEXT_CONT"); return
        if name == "Define Symmetry Axis":
            ctrl.activate("SYM_EDGE"); return
        if name == "Align Grain H" and main_win._require_piece():
            main_win.undo_stack.push_state("Align Piece & Grain H", main_win.project)
            rotate_piece_so_grain_aligns(main_win.selected_piece, "H")
            main_win.canvas.render_project(main_win.project); return
        if name == "Align Grain V" and main_win._require_piece():
            main_win.undo_stack.push_state("Align Piece & Grain V", main_win.project)
            rotate_piece_so_grain_aligns(main_win.selected_piece, "V")
            main_win.canvas.render_project(main_win.project); return
        if name == "Unfold Symmetric Piece" and main_win._require_piece():
            main_win.undo_stack.push_state("Fold / Unfold Symmetry", main_win.project)
            if fold_or_unfold_symmetry(main_win.selected_piece):
                main_win.canvas.render_project(main_win.project)
            else:
                QMessageBox.information(main_win, "Symmetry", "Click 'Define Symmetry Axis' and click a boundary edge first.")
            return
        return orig_run(name)
    main_win._run_cmd = wrapped_run

