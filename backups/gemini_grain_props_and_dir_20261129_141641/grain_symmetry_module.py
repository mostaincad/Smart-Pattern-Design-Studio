import math
from PySide6.QtCore import QObject, QEvent, Qt, QPointF
from PySide6.QtGui import QPen, QColor, QBrush, QPolygonF
from PySide6.QtWidgets import (
    QGroupBox, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QDoubleSpinBox,
    QPushButton, QMessageBox
)
from models.project import PatternPiece, PatternPoint, InternalLine
from core.shape_ops import project_point_on_segment, find_nearest_edge_info, distance_mm
from core.units import from_mm, to_mm

def rotate_vector(dx: float, dy: float, cos_a: float, sin_a: float) -> tuple:
    return (dx * cos_a - dy * sin_a, dx * sin_a + dy * cos_a)

def rotate_piece_to_target_grain_angle(piece: PatternPiece, target_deg: float) -> bool:
    if not piece or not getattr(piece, "points", None):
        return False
    (gx1, gy1), (gx2, gy2) = getattr(piece, "grainline", ((0.0, 0.0), (100.0, 0.0)))
    vx, vy = float(gx2) - float(gx1), float(gy2) - float(gy1)
    if math.hypot(vx, vy) < 1e-6:
        vx, vy = 100.0, 0.0

    cur_rad = math.atan2(-vy, vx)
    tgt_rad = math.radians(target_deg)
    rot_rad = -(tgt_rad - cur_rad)
    cos_a = math.cos(rot_rad)
    sin_a = math.sin(rot_rad)

    cx = (float(gx1) + float(gx2)) * 0.5
    cy = (float(gy1) + float(gy2)) * 0.5

    def rot_pt(x: float, y: float) -> tuple:
        rx, ry = rotate_vector(float(x) - cx, float(y) - cy, cos_a, sin_a)
        return round(cx + rx, 3), round(cy + ry, 3)

    for pt in piece.points:
        pt.x, pt.y = rot_pt(pt.x, pt.y)
        if getattr(pt, "ctrl_x", None) is not None and getattr(pt, "ctrl_y", None) is not None:
            pt.ctrl_x, pt.ctrl_y = rot_pt(pt.ctrl_x, pt.ctrl_y)
        if getattr(pt, "ctrl2_x", None) is not None and getattr(pt, "ctrl2_y", None) is not None:
            pt.ctrl2_x, pt.ctrl2_y = rot_pt(pt.ctrl2_x, pt.ctrl2_y)

        gd = getattr(pt, "x9_grade", None)
        if isinstance(gd, dict):
            for sz, pair in list(gd.items()):
                if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                    ndx, ndy = rotate_vector(float(pair[0]), float(pair[1]), cos_a, sin_a)
                    gd[sz] = [round(ndx, 3), round(ndy, 3)]

    ng1 = rot_pt(gx1, gy1)
    ng2 = rot_pt(gx2, gy2)
    piece.grainline = (ng1, ng2)

    for il in getattr(piece, "internal_lines", list()):
        il.x1, il.y1 = rot_pt(il.x1, il.y1)
        il.x2, il.y2 = rot_pt(il.x2, il.y2)

    for nt in getattr(piece, "notches", list()):
        nt.x, nt.y = rot_pt(nt.x, nt.y)

    for dh in getattr(piece, "drill_holes", list()):
        dh.x, dh.y = rot_pt(dh.x, dh.y)

    xs = [p.x for p in piece.points]
    ys = [p.y for p in piece.points]
    if xs and ys:
        min_x, min_y = min(xs), min(ys)
        px, py = getattr(piece, "position", (50.0, 50.0))
        piece.position = (round(px + min_x, 2), round(py + min_y, 2))
        for pt in piece.points:
            pt.x = round(pt.x - min_x, 3)
            pt.y = round(pt.y - min_y, 3)
            if getattr(pt, "ctrl_x", None) is not None:
                pt.ctrl_x = round(pt.ctrl_x - min_x, 3)
                pt.ctrl_y = round(pt.ctrl_y - min_y, 3)
            if getattr(pt, "ctrl2_x", None) is not None:
                pt.ctrl2_x = round(pt.ctrl2_x - min_x, 3)
                pt.ctrl2_y = round(pt.ctrl2_y - min_y, 3)
        (g1x, g1y), (g2x, g2y) = piece.grainline
        piece.grainline = ((round(g1x - min_x, 3), round(g1y - min_y, 3)), (round(g2x - min_x, 3), round(g2y - min_y, 3)))
        for il in getattr(piece, "internal_lines", list()):
            il.x1 = round(il.x1 - min_x, 3); il.y1 = round(il.y1 - min_y, 3)
            il.x2 = round(il.x2 - min_x, 3); il.y2 = round(il.y2 - min_y, 3)
        for nt in getattr(piece, "notches", list()):
            nt.x = round(nt.x - min_x, 3); nt.y = round(nt.y - min_y, 3)
        for dh in getattr(piece, "drill_holes", list()):
            dh.x = round(dh.x - min_x, 3); dh.y = round(dh.y - min_y, 3)

    return True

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

    chain = [pts[(sym_idx + k) % n] for k in range(1, n)]
    new_pts = [PatternPoint(p.x, p.y, p.point_type, p.is_grade_point) for p in chain]
    for p in reversed(chain[1:-1]):
        mx, my = mirror_pt(p.x, p.y)
        new_pts.append(PatternPoint(mx, my, p.point_type, p.is_grade_point))

    fold_il = InternalLine(a.x, a.y, b.x, b.y, "symmetry_fold")
    fold_il.label = "FOLD / SYMMETRY"
    piece.internal_lines.append(fold_il)
    piece.points = new_pts
    piece.symmetry_edge_idx = -1
    return True

class GrainAndSymmetryRightBox(QGroupBox):
    def __init__(self, main_win):
        super().__init__("Grain axis (Gemini X9 Align)")
        self.mw = main_win
        lay = QVBoxLayout(self)
        self.lbl = QLabel("Grain Axis Selected")
        self.lbl.setStyleSheet("font-weight: bold; color: #DC2626;")
        lay.addWidget(self.lbl)

        r1 = QHBoxLayout()
        self.ang_spin = QDoubleSpinBox()
        self.ang_spin.setRange(-360.0, 360.0); self.ang_spin.setDecimals(1); self.ang_spin.setSuffix(" deg")
        btn_ang = QPushButton("Rotate to Angle")
        btn_ang.setStyleSheet("background:#0F766E;color:white;font-weight:bold;padding:4px;")
        btn_ang.clicked.connect(self._apply_angle)
        r1.addWidget(QLabel("Angle:")); r1.addWidget(self.ang_spin); r1.addWidget(btn_ang)
        lay.addLayout(r1)

        r_len = QHBoxLayout()
        self.len_spin = QDoubleSpinBox()
        self.len_spin.setRange(0.5, 5000.0); self.len_spin.setDecimals(2)
        btn_len = QPushButton("Set Length")
        btn_len.clicked.connect(self._apply_length)
        r_len.addWidget(QLabel("Length:")); r_len.addWidget(self.len_spin); r_len.addWidget(btn_len)
        lay.addLayout(r_len)

        grid_align = QGridLayout()
        b_h = QPushButton("Align H (0 deg)")
        b_h.clicked.connect(lambda: self.align_piece_by_grain("H"))
        b_h_inv = QPushButton("Align H Inv (180 deg)")
        b_h_inv.clicked.connect(lambda: self.align_piece_by_grain("H_INV"))
        b_v = QPushButton("Align V (90 deg)")
        b_v.clicked.connect(lambda: self.align_piece_by_grain("V"))
        b_v_inv = QPushButton("Align V Inv (-90 deg)")
        b_v_inv.clicked.connect(lambda: self.align_piece_by_grain("V_INV"))

        grid_align.addWidget(b_h, 0, 0)
        grid_align.addWidget(b_h_inv, 0, 1)
        grid_align.addWidget(b_v, 1, 0)
        grid_align.addWidget(b_v_inv, 1, 1)
        lay.addLayout(grid_align)

        r3 = QHBoxLayout()
        b_fl = QPushButton("Flip Arrow")
        b_fl.clicked.connect(self._flip_grain)
        b_unf = QPushButton("Unfold Symmetry")
        b_unf.setStyleSheet("background:#1D4ED8;color:white;font-weight:bold;padding:4px;")
        b_unf.clicked.connect(self._do_unfold)
        r3.addWidget(b_fl); r3.addWidget(b_unf)
        lay.addLayout(r3)
        self.setVisible(False)

    def show_grain(self, piece: PatternPiece):
        if not piece:
            self.setVisible(False); return
        (x1, y1), (x2, y2) = piece.grainline
        ang = math.degrees(math.atan2(-(y2 - y1), x2 - x1))
        self.ang_spin.setValue(round(ang, 1))
        ln_mm = distance_mm((x1, y1), (x2, y2))
        u_str = self.mw.current_unit.value
        self.len_spin.setSuffix(f" {u_str}")
        self.len_spin.setValue(round(from_mm(ln_mm, self.mw.current_unit), 2))
        self.lbl.setText(f"Grain Axis: {from_mm(ln_mm, self.mw.current_unit):.2f} {u_str} | {ang:.1f} deg")
        self.setVisible(True)
        self.show()
        self.raise_()

    def _apply_angle(self):
        p = self.mw.selected_piece
        if not p: return
        self.mw.undo_stack.push_state("Rotate Piece by Grain Angle", self.mw.project)
        rotate_piece_to_target_grain_angle(p, self.ang_spin.value())
        self.show_grain(p)
        self.mw.canvas.render_project(self.mw.project)

    def _apply_length(self):
        p = self.mw.selected_piece
        if not p: return
        (x1, y1), (x2, y2) = p.grainline
        cx, cy = (x1 + x2) / 2.0, (y1 + y2) / 2.0
        ang = math.atan2(y2 - y1, x2 - x1)
        half = max(5.0, to_mm(self.len_spin.value(), self.mw.current_unit) / 2.0)
        self.mw.undo_stack.push_state("Set Grain Length", self.mw.project)
        p.grainline = (
            (round(cx - math.cos(ang) * half, 2), round(cy - math.sin(ang) * half, 2)),
            (round(cx + math.cos(ang) * half, 2), round(cy + math.sin(ang) * half, 2))
        )
        self.show_grain(p)
        self.mw.canvas.render_project(self.mw.project)

    def align_piece_by_grain(self, mode: str):
        p = self.mw.selected_piece
        if not p and getattr(self.mw.project, "pieces", None):
            p = next(iter(self.mw.project.pieces))
            self.mw.selected_piece = p
        if not p:
            return
        angle_map = {"H": 0.0, "H_INV": 180.0, "V": 90.0, "V_INV": -90.0}
        tgt_deg = angle_map.get(mode, 0.0)
        self.mw.undo_stack.push_state(f"Align Grain {mode}", self.mw.project)
        rotate_piece_to_target_grain_angle(p, tgt_deg)
        self.show_grain(p)
        self.mw.canvas.render_project(self.mw.project)
        self.mw.statusBar().showMessage(f"Aligned pattern piece & grading along Grain Axis ({mode}: {tgt_deg} deg).", 4000)

    def _flip_grain(self):
        p = self.mw.selected_piece
        if not p: return
        self.mw.undo_stack.push_state("Flip Grain Arrow", self.mw.project)
        p.grainline = (p.grainline[1], p.grainline[0])
        self.show_grain(p)
        self.mw.canvas.render_project(self.mw.project)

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
        self.mode = None
        self.p1 = None
        self.preview_line = None
        self.right_box = GrainAndSymmetryRightBox(main_win)
        mounted = False
        for grp in main_win.findChildren(QGroupBox):
            title = (grp.title() or "").lower()
            if "piece" in title or "layers" in title or "point type" in title:
                pw = grp.parentWidget()
                if pw and pw.layout():
                    pw.layout().insertWidget(0, self.right_box)
                    mounted = True
                    break
        if not mounted:
            self.right_box.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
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
                pen = QPen(QColor("#DC2626"), 2.0, Qt.PenStyle.DashLine); pen.setCosmetic(True)
                self.preview_line = self.canvas.scene.addLine(self.p1.x(), self.p1.y(), pt.x(), pt.y(), pen)
                return True
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                pt = self.canvas.mapToScene(event.position().toPoint())
                from canvas.cad_canvas import PieceGraphicsItem
                for it in self.canvas.scene.items():
                    if isinstance(it, PieceGraphicsItem) and it.contains(it.mapFromScene(pt)):
                        self.mw.selected_piece = it.piece
                        self.canvas.selected_piece_id = it.piece.id
                        break
                p = getattr(self.mw, "selected_piece", None)
                if not p and getattr(self.mw.project, "pieces", None):
                    p = next(iter(self.mw.project.pieces))
                    self.mw.selected_piece = p
                    self.canvas.selected_piece_id = p.id
                if not p:
                    return True
                if self.p1 is None:
                    self.p1 = pt
                    self.mw.statusBar().showMessage("Create Grain Axis: Click SECOND point inside the piece.", 8000)
                    return True
                px, py = p.position
                gx1, gy1 = float(self.p1.x()) - float(px), float(self.p1.y()) - float(py)
                gx2, gy2 = float(pt.x()) - float(px), float(pt.y()) - float(py)
                if math.hypot(gx2 - gx1, gy2 - gy1) > 1.0:
                    self.mw.undo_stack.push_state("Create Grain Axis", self.mw.project)
                    for o_pc in getattr(self.mw.project, "pieces", list()):
                        o_pc.grain_selected = False
                    p.grainline = ((gx1, gy1), (gx2, gy2))
                    p.grain_selected = True
                    self.right_box.show_grain(p)
                    self.right_box.show()
                    self.canvas.render_project(self.mw.project)
                    self.mw.statusBar().showMessage("New Grain Axis created & selected!", 5000)
                self._clear_prev()
                self.p1 = None
                self.mode = None
                if hasattr(self.mw, "_master_gc_interceptor"):
                    self.mw._master_gc_interceptor.reset_all()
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

        if self.mode is None and event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            pt = self.canvas.mapToScene(event.position().toPoint())
            from canvas.cad_canvas import PieceGraphicsItem
            hit_any = False
            for it in self.canvas.scene.items():
                if isinstance(it, PieceGraphicsItem):
                    px, py = it.piece.position
                    lx, ly = pt.x() - px, pt.y() - py
                    # A. Check Grain Line hit
                    (gx1, gy1), (gx2, gy2) = it.piece.grainline
                    _, d_grain = project_point_on_segment((lx, ly), (gx1, gy1), (gx2, gy2))
                    if d_grain <= 14.0:
                        for o_it in self.canvas.scene.items():
                            if isinstance(o_it, PieceGraphicsItem):
                                o_it.piece.grain_selected = False
                        it.piece.grain_selected = True
                        self.mw.selected_piece = it.piece
                        self.canvas.selected_piece_id = it.piece.id
                        self.canvas.selected_il_idx = -1
                        if hasattr(self.mw, "il_box"):
                            self.mw.il_box.setVisible(False)
                        self.right_box.show_grain(it.piece)
                        self.right_box.setVisible(True)
                        self.right_box.show()
                        hit_any = True
                        break
                    # B. Check Internal Line hit (selects in RED & opens Right Properties Box)
                    ils = list(getattr(it.piece, "internal_lines", list()))
                    best_il, best_d_il = -1, 12.0
                    for idx_il, il in enumerate(ils):
                        _, d_il = project_point_on_segment((lx, ly), (il.x1, il.y1), (il.x2, il.y2))
                        if d_il < best_d_il:
                            best_d_il, best_il = d_il, idx_il
                    if best_il >= 0:
                        for o_it in self.canvas.scene.items():
                            if isinstance(o_it, PieceGraphicsItem):
                                o_it.piece.grain_selected = False
                        self.mw.selected_piece = it.piece
                        self.canvas.selected_piece_id = it.piece.id
                        self.canvas.selected_il_idx = best_il
                        self.right_box.setVisible(False)
                        if hasattr(self.mw, "il_box"):
                            self.mw.il_box.show_line(best_il)
                            self.mw.il_box.setVisible(True)
                            self.mw.il_box.show()
                        hit_any = True
                        break
            if hit_any:
                self.canvas.render_project(self.mw.project)
                return True
        return False

def attach_grain_symmetry_2026(main_win):
    ctrl = GeminiGrainSymController(main_win)
    main_win._grain_sym_ctrl = ctrl
    orig_run = main_win._run_cmd
    def wrapped_run(name: str):
        if name == "Create Grain Axis":
            ctrl.start_grain(); return
        if name == "Align Grain H":
            ctrl.right_box.align_piece_by_grain("H"); return
        if name == "Align Grain V":
            ctrl.right_box.align_piece_by_grain("V"); return
        if name == "Define Symmetry Axis":
            ctrl.start_symmetry(); return
        if name == "Unfold Symmetric Piece":
            ctrl._do_unfold(); return
        return orig_run(name)
    main_win._run_cmd = wrapped_run
