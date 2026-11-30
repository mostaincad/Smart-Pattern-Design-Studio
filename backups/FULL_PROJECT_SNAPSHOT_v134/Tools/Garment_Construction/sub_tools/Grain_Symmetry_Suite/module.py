import math
from PySide6.QtCore import QObject, QEvent, Qt, QPointF
from PySide6.QtGui import QPen, QColor, QBrush, QPolygonF
from PySide6.QtWidgets import (
    QGroupBox, QVBoxLayout, QHBoxLayout, QLabel, QDoubleSpinBox,
    QPushButton, QMessageBox
)
from models.project import PatternPiece, PatternPoint, InternalLine
from core.shape_ops import project_point_on_segment, find_nearest_edge_info, distance_mm
from core.units import from_mm

def unfold_piece_along_symmetry(piece: PatternPiece) -> bool:
    sym_idx = getattr(piece, "symmetry_edge_idx", -1)
    pts = piece.points
    n = len(pts)
    if sym_idx < 0 or sym_idx >= n or n < 3:
        return False
    a, b = pts[sym_idx], pts[(sym_idx + 1) % n]
    dx, dy = b.x - a.x, b.y - a.y
    ln = math.hypot(dx, dy)
    if ln < 1e-6:
        return False
    ux, uy = dx / ln, dy / ln

    def mirror_pt(px, py):
        vx, vy = px - a.x, py - a.y
        proj = vx * ux + vy * uy
        fx, fy = a.x + proj * ux, a.y + proj * uy
        return round(2.0 * fx - px, 2), round(2.0 * fy - py, 2)

    # Order vertices starting at b and ending at a along original chain
    chain = list()
    for k in range(1, n):
        chain.append(pts[(sym_idx + k) % n])
    # chain[0] is b, chain[-1] is a
    new_pts = list()
    for p in chain:
        new_pts.append(PatternPoint(p.x, p.y, p.point_type, p.is_grade_point))
    # Mirror interior vertices in reverse order (excluding b and a)
    for p in reversed(chain[1:-1]):
        mx, my = mirror_pt(p.x, p.y)
        new_pts.append(PatternPoint(mx, my, p.point_type, p.is_grade_point))

    # Add dashed fold line along (a -> b)
    fold_il = InternalLine(a.x, a.y, b.x, b.y, "symmetry_fold")
    fold_il.label = "FOLD / SYMMETRY"
    piece.internal_lines.append(fold_il)
    piece.points = new_pts
    piece.symmetry_edge_idx = -1
    return True

class GrainAndSymmetryRightBox(QGroupBox):
    def __init__(self, main_win):
        super().__init__("Grain & Symmetry Axis (2026 CAD)")
        self.mw = main_win
        lay = QVBoxLayout(self)
        self.lbl = QLabel("Grain Axis Selected (Red)")
        self.lbl.setStyleSheet("font-weight: bold; color: #DC2626;")
        lay.addWidget(self.lbl)

        r1 = QHBoxLayout()
        self.ang_spin = QDoubleSpinBox()
        self.ang_spin.setRange(-360.0, 360.0); self.ang_spin.setDecimals(1); self.ang_spin.setSuffix(" deg")
        btn_ang = QPushButton("Set Angle")
        btn_ang.setStyleSheet("background:#0F766E;color:white;font-weight:bold;padding:4px;")
        btn_ang.clicked.connect(self._apply_angle)
        r1.addWidget(QLabel("Angle:")); r1.addWidget(self.ang_spin); r1.addWidget(btn_ang)
        lay.addLayout(r1)

        r2 = QHBoxLayout()
        b_h = QPushButton("Align H"); b_h.clicked.connect(lambda: self._align("H"))
        b_v = QPushButton("Align V"); b_v.clicked.connect(lambda: self._align("V"))
        b_fl = QPushButton("Flip Arrow"); b_fl.clicked.connect(self._flip_grain)
        r2.addWidget(b_h); r2.addWidget(b_v); r2.addWidget(b_fl)
        lay.addLayout(r2)

        r3 = QHBoxLayout()
        b_unf = QPushButton("Unfold / Mirror Symmetry")
        b_unf.setStyleSheet("background:#1D4ED8;color:white;font-weight:bold;padding:5px;")
        b_unf.clicked.connect(self._do_unfold)
        b_del = QPushButton("Reset Grain")
        b_del.setStyleSheet("background:#DC2626;color:white;font-weight:bold;padding:5px;")
        b_del.clicked.connect(self._reset_grain)
        r3.addWidget(b_unf); r3.addWidget(b_del)
        lay.addLayout(r3)
        self.setVisible(False)

    def show_grain(self, piece: PatternPiece):
        if not piece:
            self.setVisible(False); return
        (x1, y1), (x2, y2) = piece.grainline
        ang = math.degrees(math.atan2(-(y2 - y1), x2 - x1))
        self.ang_spin.setValue(round(ang, 1))
        ln = distance_mm((x1, y1), (x2, y2))
        self.lbl.setText(f"Grain Axis: {from_mm(ln, self.mw.current_unit):.2f} {self.mw.current_unit.value} (Selected)")
        self.setVisible(True)

    def _apply_angle(self):
        p = self.mw.selected_piece
        if not p: return
        (x1, y1), (x2, y2) = p.grainline
        cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
        half = max(15.0, distance_mm((x1, y1), (x2, y2)) / 2.0)
        rad = math.radians(self.ang_spin.value())
        dx, dy = math.cos(rad) * half, -math.sin(rad) * half
        self.mw.undo_stack.push_state("Grain Angle", self.mw.project)
        p.grainline = ((round(cx - dx, 2), round(cy - dy, 2)), (round(cx + dx, 2), round(cy + dy, 2)))
        self.mw.canvas.render_project(self.mw.project)

    def _align(self, mode: str):
        p = self.mw.selected_piece
        if not p: return
        from core.grading_engine import align_grainline_axis
        self.mw.undo_stack.push_state(f"Align Grain {mode}", self.mw.project)
        align_grainline_axis(p, mode)
        self.show_grain(p)
        self.mw.canvas.render_project(self.mw.project)

    def _flip_grain(self):
        p = self.mw.selected_piece
        if not p: return
        self.mw.undo_stack.push_state("Flip Grain", self.mw.project)
        p.grainline = (p.grainline, p.grainline)
        self.show_grain(p)
        self.mw.canvas.render_project(self.mw.project)

    def _reset_grain(self):
        self._align("H")

    def _do_unfold(self):
        p = self.mw.selected_piece
        if not p: return
        if getattr(p, "symmetry_edge_idx", -1) < 0:
            QMessageBox.information(self.mw, "Symmetry", "Click 'Define Symmetry Axis' and select a boundary edge first.")
            return
        self.mw.undo_stack.push_state("Unfold Symmetric Piece", self.mw.project)
        if unfold_piece_along_symmetry(p):
            self.mw.canvas.render_project(self.mw.project)

class GeminiGrainSymController(QObject):
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.canvas = main_win.canvas
        self.mode = None  # "GRAIN_2PT" or "SYM_EDGE"
        self.p1 = None
        self.preview_line = None
        self.right_box = GrainAndSymmetryRightBox(main_win)
        try:
            grp = main_win.right_panel.findChild(QGroupBox)
            if grp and grp.parentWidget() and grp.parentWidget().layout():
                grp.parentWidget().layout().insertWidget(0, self.right_box)
        except Exception:
            pass
        self.canvas.viewport().installEventFilter(self)

    def start_grain(self):
        self.mode = "GRAIN_2PT"; self.p1 = None; self._clear_prev()
        self.canvas.set_mode("SELECT")
        self.canvas.viewport().setCursor(Qt.CursorShape.CrossCursor)
        self.mw.statusBar().showMessage("Create Grain Axis: Click FIRST point inside the piece.", 8000)

    def start_symmetry(self):
        self.mode = "SYM_EDGE"; self.p1 = None; self._clear_prev()
        self.canvas.set_mode("SELECT")
        self.canvas.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        self.mw.statusBar().showMessage("Define Symmetry Axis: Click on the center/fold boundary edge of the half piece.", 8000)

    def _clear_prev(self):
        if self.preview_line is not None:
            try: self.canvas.scene.removeItem(self.preview_line)
            except Exception: pass
            self.preview_line = None

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape and self.mode:
            self.mode = None; self._clear_prev()
            self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
            return True

        if self.mode == "GRAIN_2PT":
            if event.type() == QEvent.Type.MouseMove and self.p1 is not None:
                pt = self.canvas.mapToScene(event.position().toPoint())
                self._clear_prev()
                pen = QPen(QColor("#DC2626"), 1.8, Qt.PenStyle.DashLine); pen.setCosmetic(True)
                self.preview_line = self.canvas.scene.addLine(self.p1.x(), self.p1.y(), pt.x(), pt.y(), pen)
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
                    self.mw.statusBar().showMessage("Create Grain Axis: Click SECOND point inside the piece.", 8000)
                    return True
                px, py = p.position
                gx1, gy1 = round(self.p1.x() - px, 2), round(self.p1.y() - py, 2)
                gx2, gy2 = round(pt.x() - px, 2), round(pt.y() - py, 2)
                if math.hypot(gx2 - gx1, gy2 - gy1) > 2.0:
                    self.mw.undo_stack.push_state("Create Grain Axis", self.mw.project)
                    p.grainline = ((gx1, gy1), (gx2, gy2))
                    p.grain_selected = True
                    self.right_box.show_grain(p)
                    self.canvas.render_project(self.mw.project)
                self._clear_prev(); self.p1 = None; self.mode = None
                self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
                return True

        if self.mode == "SYM_EDGE":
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
                            self.mode = None
                            self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
                            self.right_box.show_grain(it.piece)
                            self.canvas.render_project(self.mw.project)
                            self.mw.statusBar().showMessage("Symmetry Axis defined! Click 'Unfold Symmetric Piece' to mirror into full piece.", 6000)
                            return True
                return True

        # Click on existing grainline in SELECT mode -> turn RED & open right panel properties
        if self.mode is None and event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            pt = self.canvas.mapToScene(event.position().toPoint())
            from canvas.cad_canvas import PieceGraphicsItem
            hit_any = False
            for it in self.canvas.scene.items():
                if isinstance(it, PieceGraphicsItem):
                    px, py = it.piece.position
                    (gx1, gy1), (gx2, gy2) = it.piece.grainline
                    _, d = project_point_on_segment((pt.x() - px, pt.y() - py), (gx1, gy1), (gx2, gy2))
                    if d <= 10.0:
                        it.piece.grain_selected = True
                        self.mw.selected_piece = it.piece; self.canvas.selected_piece_id = it.piece.id
                        self.right_box.show_grain(it.piece)
                        hit_any = True
                    else:
                        if getattr(it.piece, "grain_selected", False):
                            it.piece.grain_selected = False
            if hit_any:
                self.canvas.render_project(self.mw.project)
        return False

def attach_grain_symmetry_2026(main_win):
    ctrl = GeminiGrainSymController(main_win)
    main_win._grain_sym_ctrl = ctrl
    orig_run = main_win._run_cmd
    def wrapped_run(name: str):
        if name == "Create Grain Axis":
            ctrl.start_grain(); return
        if name == "Define Symmetry Axis":
            ctrl.start_symmetry(); return
        if name == "Unfold Symmetric Piece":
            ctrl._do_unfold(); return
        return orig_run(name)
    main_win._run_cmd = wrapped_run
