import math

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
)

from core.shape_ops import distance_mm, find_nearest_edge_info, project_point_on_segment
from core.units import from_mm, to_mm
from models.project import InternalLine, PatternPiece, PatternPoint


def rotate_vector_exact(dx: float, dy: float, cos_a: float, sin_a: float) -> tuple:
    return (dx * cos_a - dy * sin_a, dx * sin_a + dy * cos_a)

def rotate_piece_to_target_grain_angle(piece: PatternPiece, target_deg: float) -> bool:
    if not piece or not getattr(piece, "points", None):
        return False

    (gx1, gy1), (gx2, gy2) = getattr(piece, "grainline", ((0.0, 0.0), (100.0, 0.0)))
    # Arrow direction is from (gx2, gy2) -> (gx1, gy1)
    vx = float(gx1) - float(gx2)
    vy = float(gy1) - float(gy2)
    if math.hypot(vx, vy) < 1e-12:
        vx, vy = 100.0, 0.0

    cur_rad = math.atan2(-vy, vx)
    tgt_rad = math.radians(float(target_deg))
    rot_rad = -(tgt_rad - cur_rad)

    if abs(rot_rad) < 1e-12:
        return True

    cos_a = math.cos(rot_rad)
    sin_a = math.sin(rot_rad)

    cx = (float(gx1) + float(gx2)) * 0.5
    cy = (float(gy1) + float(gy2)) * 0.5

    def rot_pt(x: float, y: float) -> tuple:
        rx, ry = rotate_vector_exact(float(x) - cx, float(y) - cy, cos_a, sin_a)
        return (cx + rx, cy + ry)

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
                    ndx, ndy = rotate_vector_exact(float(pair[0]), float(pair[1]), cos_a, sin_a)
                    gd[sz] = [ndx, ndy]

    piece.grainline = (rot_pt(gx1, gy1), rot_pt(gx2, gy2))

    for il in getattr(piece, "internal_lines", list()):
        il.x1, il.y1 = rot_pt(il.x1, il.y1)
        il.x2, il.y2 = rot_pt(il.x2, il.y2)

    for nt in getattr(piece, "notches", list()):
        nt.x, nt.y = rot_pt(nt.x, nt.y)

    for dh in getattr(piece, "drill_holes", list()):
        dh.x, dh.y = rot_pt(dh.x, dh.y)

    xs = [float(p.x) for p in piece.points]
    ys = [float(p.y) for p in piece.points]
    if xs and ys:
        min_x, min_y = min(xs), min(ys)
        px, py = getattr(piece, "position", (50.0, 50.0))
        piece.position = (float(px) + min_x, float(py) + min_y)
        for pt in piece.points:
            pt.x = float(pt.x) - min_x
            pt.y = float(pt.y) - min_y
            if getattr(pt, "ctrl_x", None) is not None:
                pt.ctrl_x = float(pt.ctrl_x) - min_x
                pt.ctrl_y = float(pt.ctrl_y) - min_y
            if getattr(pt, "ctrl2_x", None) is not None:
                pt.ctrl2_x = float(pt.ctrl2_x) - min_x
                pt.ctrl2_y = float(pt.ctrl2_y) - min_y
        (g1x, g1y), (g2x, g2y) = piece.grainline
        piece.grainline = ((float(g1x) - min_x, float(g1y) - min_y), (float(g2x) - min_x, float(g2y) - min_y))
        for il in getattr(piece, "internal_lines", list()):
            il.x1 = float(il.x1) - min_x; il.y1 = float(il.y1) - min_y
            il.x2 = float(il.x2) - min_x; il.y2 = float(il.y2) - min_y
        for nt in getattr(piece, "notches", list()):
            nt.x = float(nt.x) - min_x; nt.y = float(nt.y) - min_y
        for dh in getattr(piece, "drill_holes", list()):
            dh.x = float(dh.x) - min_x; dh.y = float(dh.y) - min_y

    return True

def unfold_piece_along_symmetry(piece: PatternPiece) -> bool:
    sym_idx = getattr(piece, "symmetry_edge_idx", -1)
    pts = piece.points
    n = len(pts)
    if sym_idx < 0 or sym_idx >= n or n < 3:
        return False
    a, b = pts[sym_idx], pts[(sym_idx + 1) % n]
    dx, dy = float(b.x) - float(a.x), float(b.y) - float(a.y)
    ln = math.hypot(dx, dy)
    if ln < 1e-12:
        return False
    ux, uy = dx / ln, dy / ln

    def mirror_pt(px, py):
        vx, vy = float(px) - float(a.x), float(py) - float(a.y)
        proj = vx * ux + vy * uy
        fx, fy = float(a.x) + proj * ux, float(a.y) + proj * uy
        return (2.0 * fx - float(px), 2.0 * fy - float(py))

    def mirror_vec(gx, gy):
        proj = float(gx) * ux + float(gy) * uy
        return (2.0 * proj * ux - float(gx), 2.0 * proj * uy - float(gy))

    chain = [pts[(sym_idx + k) % n] for k in range(1, n)]
    new_pts = list()
    for p in chain:
        cp_gd = {k: list(v) for k, v in (getattr(p, "x9_grade", None) or {}).items()}
        new_pts.append(PatternPoint(p.x, p.y, p.point_type, p.is_grade_point, x9_grade=cp_gd))
    for p in reversed(chain[1:-1]):
        mx, my = mirror_pt(p.x, p.y)
        mir_gd = {}
        for k, v in (getattr(p, "x9_grade", None) or {}).items():
            if isinstance(v, (list, tuple)) and len(v) >= 2:
                mgx, mgy = mirror_vec(v, v)
                mir_gd[k] = [mgx, mgy]
        new_pts.append(PatternPoint(mx, my, p.point_type, p.is_grade_point, x9_grade=mir_gd))

    fold_il = InternalLine(a.x, a.y, b.x, b.y, "symmetry_fold")
    fold_il.label = "FOLD / SYMMETRY"
    piece.internal_lines.append(fold_il)
    piece.points = new_pts
    piece.symmetry_edge_idx = -1
    piece.is_symmetrical_fold = True
    return True

class GrainAndSymmetryRightBox(QGroupBox):
    def __init__(self, main_win):
        super().__init__("Grain axis")
        self.mw = main_win
        self.setStyleSheet("QGroupBox { font-weight: bold; border: 1px solid #94A3B8; border-radius: 4px; margin-top: 6px; padding-top: 10px; background: #F8FAFC; } QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 4px; color: #0F172A; }")
        lay = QVBoxLayout(self)
        lay.setSpacing(5)

        # Properties Grid matching Gemini CAD X9 Grain Axis Dock
        grid_p = QGridLayout()
        grid_p.setSpacing(4)

        self.ang_spin = QDoubleSpinBox()
        self.ang_spin.setRange(-360.0, 360.0); self.ang_spin.setDecimals(2); self.ang_spin.setSuffix(" deg")
        grid_p.addWidget(QLabel("Angle:"), 0, 0)
        grid_p.addWidget(self.ang_spin, 0, 1)

        self.len_spin = QDoubleSpinBox()
        self.len_spin.setRange(0.1, 10000.0); self.len_spin.setDecimals(2)
        grid_p.addWidget(QLabel("Length:"), 1, 0)
        grid_p.addWidget(self.len_spin, 1, 1)

        grid_p.addWidget(QLabel("Entry point coordinates:"), 2, 0, 1, 2)
        self.x_spin = QDoubleSpinBox()
        self.x_spin.setRange(-10000.0, 10000.0); self.x_spin.setDecimals(2)
        grid_p.addWidget(QLabel("X:"), 3, 0)
        grid_p.addWidget(self.x_spin, 3, 1)

        self.y_spin = QDoubleSpinBox()
        self.y_spin.setRange(-10000.0, 10000.0); self.y_spin.setDecimals(2)
        grid_p.addWidget(QLabel("Y:"), 4, 0)
        grid_p.addWidget(self.y_spin, 4, 1)

        self.layer_spin = QSpinBox()
        self.layer_spin.setRange(0, 9); self.layer_spin.setValue(3)
        grid_p.addWidget(QLabel("Layer CUT / PLT (0-9):"), 5, 0)
        grid_p.addWidget(self.layer_spin, 5, 1)

        lay.addLayout(grid_p)

        btn_apply = QPushButton("Apply")
        btn_apply.setStyleSheet("background:#2563EB;color:white;font-weight:bold;padding:4px;border-radius:3px;")
        btn_apply.clicked.connect(self._apply_all_props)
        lay.addWidget(btn_apply)

        # Operations Section
        lay.addWidget(QLabel("Operations:"))
        grid_op = QGridLayout()
        grid_op.setSpacing(4)
        b_h = QPushButton("Align H (0°)")
        b_h.clicked.connect(lambda: self.align_piece_by_grain("H"))
        b_h_inv = QPushButton("Align H Inv (180°)")
        b_h_inv.clicked.connect(lambda: self.align_piece_by_grain("H_INV"))
        b_v = QPushButton("Align V (90°)")
        b_v.clicked.connect(lambda: self.align_piece_by_grain("V"))
        b_v_inv = QPushButton("Align V Inv (-90°)")
        b_v_inv.clicked.connect(lambda: self.align_piece_by_grain("V_INV"))

        grid_op.addWidget(b_h, 0, 0)
        grid_op.addWidget(b_h_inv, 0, 1)
        grid_op.addWidget(b_v, 1, 0)
        grid_op.addWidget(b_v_inv, 1, 1)
        lay.addLayout(grid_op)

        r3 = QHBoxLayout()
        b_fl = QPushButton("Flip Direction")
        b_fl.clicked.connect(self._flip_grain)
        b_del = QPushButton("Delete the grain axis")
        b_del.setStyleSheet("color:#B91C1C;")
        b_del.clicked.connect(self._reset_default_grain)
        r3.addWidget(b_fl); r3.addWidget(b_del)
        lay.addLayout(r3)

        self.setVisible(False)

    def show_grain(self, piece: PatternPiece):
        if not piece:
            self.setVisible(False); return
        (x1, y1), (x2, y2) = piece.grainline
        ang = math.degrees(math.atan2(-(float(y1) - float(y2)), float(x1) - float(x2)))
        if ang < 0:
            ang += 360.0
        self.ang_spin.setValue(round(ang, 2))
        ln_mm = distance_mm((x1, y1), (x2, y2))
        u_str = self.mw.current_unit.value
        for sp in (self.len_spin, self.x_spin, self.y_spin):
            sp.setSuffix(f" {u_str}")
        self.len_spin.setValue(round(from_mm(ln_mm, self.mw.current_unit), 2))
        self.x_spin.setValue(round(from_mm(float(x1), self.mw.current_unit), 2))
        self.y_spin.setValue(round(from_mm(float(y1), self.mw.current_unit), 2))
        self.layer_spin.setValue(int(getattr(piece, "grain_layer", 3)))
        self.setVisible(True)
        self.show()
        self.raise_()

    def _apply_all_props(self):
        p = self.mw.selected_piece
        if not p: return
        self.mw.undo_stack.push_state("Edit Grain Axis Properties", self.mw.project)
        x1_mm = to_mm(self.x_spin.value(), self.mw.current_unit)
        y1_mm = to_mm(self.y_spin.value(), self.mw.current_unit)
        ln_mm = max(5.0, to_mm(self.len_spin.value(), self.mw.current_unit))
        ang_rad = math.radians(self.ang_spin.value())
        # Arrow points toward (x1, y1) at angle ang_rad
        x2_mm = x1_mm - math.cos(ang_rad) * ln_mm
        y2_mm = y1_mm + math.sin(ang_rad) * ln_mm
        p.grainline = ((x1_mm, y1_mm), (x2_mm, y2_mm))
        p.grain_layer = int(self.layer_spin.value())
        p.grain_selected = True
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
        self.mw.undo_stack.push_state("Flip Grain Direction", self.mw.project)
        p.grainline = (p.grainline, p.grainline)
        self.show_grain(p)
        self.mw.canvas.render_project(self.mw.project)

    def _reset_default_grain(self):
        p = self.mw.selected_piece
        if not p: return
        self.mw.undo_stack.push_state("Reset Grain Axis", self.mw.project)
        xs = [float(pt.x) for pt in p.points]
        ys = [float(pt.y) for pt in p.points]
        if xs and ys:
            cy = (min(ys) + max(ys)) * 0.5
            p.grainline = ((min(xs) + 20.0, cy), (max(xs) - 20.0, cy))
        p.grain_selected = False
        self.setVisible(False)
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

        # Mount reliably at the very top of the visible right-hand panel container
        mounted = False
        rp = getattr(main_win, "right_panel", None)
        if rp is not None:
            for sa in rp.findChildren(QScrollArea):
                if sa.widget() and sa.widget().layout():
                    sa.widget().layout().insertWidget(0, self.right_box)
                    mounted = True
                    break
            if not mounted and rp.layout() is not None:
                rp.layout().insertWidget(0, self.right_box)
                mounted = True
        if not mounted:
            for grp in main_win.findChildren(QGroupBox):
                t = (grp.title() or "").lower()
                if "piece" in t or "layers" in t or "point type" in t:
                    pw = grp.parentWidget()
                    if pw and pw.layout():
                        pw.layout().insertWidget(0, self.right_box)
                        break

        self.canvas.viewport().installEventFilter(self)

    def start_grain(self):
        self.mode = "GRAIN_2PT"; self.p1 = None; self._clear_prev()
        self.canvas.set_mode("SELECT")
        self.canvas.viewport().setCursor(Qt.CursorShape.CrossCursor)
        self.mw.statusBar().showMessage("Create Grain Axis: Click FIRST point (Arrow Head) inside the piece.", 8000)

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

    def _idle_selection_allowed(self) -> bool:
        mgr = getattr(self.mw, "tool_lifecycle", None)
        if mgr is None:
            return True
        return mgr.get_active_tool() in ("Select Pattern", "Select & Drag Point", None)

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
                    self.mw.statusBar().showMessage("Create Grain Axis: Click SECOND point (Feather Tail) inside the piece.", 8000)
                    return True
                px, py = p.position
                gx1, gy1 = float(self.p1.x()) - float(px), float(self.p1.y()) - float(py)
                gx2, gy2 = float(pt.x()) - float(px), float(pt.y()) - float(py)
                if math.hypot(gx2 - gx1, gy2 - gy1) > 1.0:
                    self.mw.undo_stack.push_state("Create Grain Axis", self.mw.project)
                    for o_pc in getattr(self.mw.project, "pieces", list()):
                        o_pc.grain_selected = False
                    p.grain_hidden = False
                    p.grainline = ((gx1, gy1), (gx2, gy2))
                    p.grain_selected = True
                    self.right_box.show_grain(p)
                    self.canvas.render_project(self.mw.project)
                    self.mw.statusBar().showMessage("1 Grain axis selected", 5000)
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
                            self.mw.undo_stack.push_state("Symmetry Mirror & Unfold", self.mw.project)
                            it.piece.symmetry_edge_idx = e_idx
                            unfold_piece_along_symmetry(it.piece)
                            self.mode = None
                            if hasattr(self.mw, "_master_gc_interceptor"):
                                self.mw._master_gc_interceptor.reset_all()
                            self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
                            self.canvas.render_project(self.mw.project)
                            self.mw.statusBar().showMessage("Symmetry Axis applied: Pattern mirrored into full piece!", 6000)
                            return True
                return True

        # Click any Grain Line or Internal Line -> turns RED & opens Right Panel Properties Window
        # Only while a neutral selection tool is active: otherwise this idle selection
        # swallowed the clicks that belong to the active tool (e.g. Line Symmetry, measuring).
        if self.mode is None and event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton and self._idle_selection_allowed():
            pt = self.canvas.mapToScene(event.position().toPoint())
            from canvas.cad_canvas import PieceGraphicsItem
            hit_any = False
            for it in self.canvas.scene.items():
                if isinstance(it, PieceGraphicsItem):
                    px, py = it.piece.position
                    lx, ly = pt.x() - px, pt.y() - py
                    (gx1, gy1), (gx2, gy2) = it.piece.grainline
                    _, d_grain = project_point_on_segment((lx, ly), (gx1, gy1), (gx2, gy2))
                    if d_grain <= 16.0:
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
                        self.mw.statusBar().showMessage("1 Grain axis selected", 4000)
                        hit_any = True
                        break
                    ils = list(getattr(it.piece, "internal_lines", list()))
                    best_il, best_d_il = -1, 14.0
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
    if getattr(main_win, "_grain_sym_ctrl", None) is None:
        main_win._grain_sym_ctrl = GeminiGrainSymController(main_win)
    ctrl = main_win._grain_sym_ctrl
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

def fold_or_unfold_symmetry(piece) -> bool:
    if piece is None: return False
    import math
    from Tools.Garment_Construction.symmetry_fold_engine import get_symmetry_axis_points, fold_symmetric_piece, unfold_symmetric_piece
    _, (ax, ay), (bx, by) = get_symmetry_axis_points(piece)
    dx, dy = bx - ax, by - ay
    sides = [dx * (pt.y - ay) - dy * (pt.x - ax) for pt in getattr(piece, "points", [])]
    if any(s > 3.0 for s in sides) and any(s < -3.0 for s in sides):
        return fold_symmetric_piece(piece)
    return unfold_symmetric_piece(piece)
