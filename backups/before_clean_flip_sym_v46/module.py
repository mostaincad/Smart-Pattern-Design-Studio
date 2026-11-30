import math, copy
from PySide6.QtCore import QObject, QEvent, Qt, QPointF, QTimer
from PySide6.QtWidgets import QApplication, QToolButton, QPushButton, QToolBar, QMessageBox
from PySide6.QtGui import QAction
from models.project import PatternPiece, PatternPoint, InternalLine

def _build_mirrored_points(piece: PatternPiece, p1_idx: int, p2_idx: int):
    pts = list(piece.points)
    n = len(pts)
    if p1_idx == p2_idx or not (0 <= p1_idx < n) or not (0 <= p2_idx < n):
        return None
    a, b = pts[p1_idx], pts[p2_idx]
    dx, dy = b.x - a.x, b.y - a.y
    ln = math.hypot(dx, dy)
    if ln < 2.0:
        return None
    ux, uy = dx / ln, dy / ln

    def mirror_xy(px, py):
        vx, vy = px - a.x, py - a.y
        proj = vx * ux + vy * uy
        fx, fy = a.x + proj * ux, a.y + proj * uy
        return round(2.0 * fx - px, 2), round(2.0 * fy - py, 2)

    c1 = list()
    idx = p1_idx
    for _ in range(n + 1):
        c1.append(pts[idx])
        if idx == p2_idx: break
        idx = (idx + 1) % n

    c2 = list()
    idx = p1_idx
    for _ in range(n + 1):
        c2.append(pts[idx])
        if idx == p2_idx: break
        idx = (idx - 1) % n

    chain = c1 if len(c1) >= len(c2) else c2
    m = len(chain)
    if m < 3:
        return None

    new_pts = list()
    for i in range(m):
        p = chain[i]
        np = PatternPoint(p.x, p.y, p.point_type, p.is_grade_point)
        if i < m - 1:
            if getattr(p, "ctrl_x", None) is not None:
                np.ctrl_x, np.ctrl_y = p.ctrl_x, p.ctrl_y
            if getattr(p, "ctrl2_x", None) is not None:
                np.ctrl2_x, np.ctrl2_y = p.ctrl2_x, p.ctrl2_y
        new_pts.append(np)

    for k in range(m - 2, -1, -1):
        p = chain[k]
        mx, my = mirror_xy(p.x, p.y)
        mp = PatternPoint(mx, my, p.point_type, p.is_grade_point)
        c1x = getattr(p, "ctrl_x", None); c1y = getattr(p, "ctrl_y", None)
        c2x = getattr(p, "ctrl2_x", None); c2y = getattr(p, "ctrl2_y", None)
        if c1x is not None and c1y is not None:
            prev_mp = new_pts[-1]
            if c2x is not None and c2y is not None:
                prev_mp.ctrl_x, prev_mp.ctrl_y = mirror_xy(c2x, c2y)
                prev_mp.ctrl2_x, prev_mp.ctrl2_y = mirror_xy(c1x, c1y)
            else:
                prev_mp.ctrl_x, prev_mp.ctrl_y = mirror_xy(c1x, c1y)
        if k > 0:
            new_pts.append(mp)

    return new_pts, (a.x, a.y, b.x, b.y)

class ProCADSymmetryController(QObject):
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.canvas = main_win.canvas
        self.axis_pick_mode = False
        self.v1 = -1
        QApplication.instance().installEventFilter(self)
        self._ensure_toolbar_button()

    def _ensure_toolbar_button(self):
        for tb in self.mw.findChildren(QToolBar):
            names = [a.text() for a in tb.actions()]
            if "Unfold Symmetric Piece" in names and "Create New Symmetric Piece" not in names:
                act = QAction("Create New Symmetric Piece", self.mw)
                act.triggered.connect(self.create_new_symmetric_piece)
                tb.addAction(act)

    def start_define_axis(self):
        self.axis_pick_mode = True
        self.v1 = -1
        self.mw.statusBar().showMessage("Define Symmetry Axis: Click 1st endpoint on piece boundary.", 8000)

    def toggle_fold_unfold(self):
        p = getattr(self.mw, "selected_piece", None)
        if not p:
            return
        if getattr(p, "_sym_is_unfolded", False) and getattr(p, "_sym_half_pts", None):
            # Fold back to temporary half-piece
            p._sym_full_pts = copy.deepcopy(p.points)
            p.points = copy.deepcopy(p._sym_half_pts)
            p._sym_is_unfolded = False
            self.mw.statusBar().showMessage("Symmetry Folded (Temporary Half Piece).", 4000)
            self.canvas.render_project(self.mw.project)
        elif not getattr(p, "_sym_is_unfolded", False) and getattr(p, "_sym_full_pts", None):
            # Unfold back to full symmetric view
            p.points = copy.deepcopy(p._sym_full_pts)
            p._sym_is_unfolded = True
            self.mw.statusBar().showMessage("Symmetry Unfolded (Full Symmetric View).", 4000)
            self.canvas.render_project(self.mw.project)
        else:
            QMessageBox.information(self.mw, "Fold / Unfold Symmetry", "Define a Symmetry Axis on this piece first using 'Define Symmetry Axis'.")

    def create_new_symmetric_piece(self):
        p = getattr(self.mw, "selected_piece", None)
        if not p:
            return
        full_pts = getattr(p, "_sym_full_pts", None)
        if not full_pts:
            QMessageBox.information(self.mw, "Create New Symmetric Piece", "Define a Symmetry Axis on the half-piece first.")
            return
        self.mw.undo_stack.push_state("Create New Symmetric Piece", self.mw.project)
        new_p = copy.deepcopy(p)
        new_p.id = f"{p.id}_sym_{len(self.mw.project.pieces)+1}"
        new_p.name = f"{p.name} (Symmetric)"
        new_p.code = f"{p.code}-SYM"
        new_p.points = copy.deepcopy(full_pts)
        # Keep original half-piece folded/intact and place new full piece neatly below/beside it
        if getattr(p, "_sym_half_pts", None):
            p.points = copy.deepcopy(p._sym_half_pts)
            p._sym_is_unfolded = False
        new_p.position = (p.position[0] + 40.0, p.position[1] + 180.0)
        new_p._sym_is_unfolded = False
        new_p._sym_half_pts = None
        new_p._sym_full_pts = None
        self.mw.project.pieces.append(new_p)
        self.mw.selected_piece = new_p
        self.canvas.selected_piece_id = new_p.id
        self.canvas.render_project(self.mw.project)
        self.mw.statusBar().showMessage(f"Created new independent piece: {new_p.name} (Original half-piece preserved!).", 6000)

    def eventFilter(self, obj, event):
        self._ensure_toolbar_button()
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self.axis_pick_mode = False
            self.v1 = -1
            return False

        if event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease) and event.button() == Qt.MouseButton.LeftButton:
            if isinstance(obj, (QToolButton, QPushButton)):
                txt = obj.text().strip()
                if not txt and hasattr(obj, "defaultAction") and obj.defaultAction():
                    txt = obj.defaultAction().text().strip()
                if txt == "Define Symmetry Axis":
                    if event.type() == QEvent.Type.MouseButtonRelease:
                        self.start_define_axis()
                    return True
                if txt in ("Unfold Symmetric Piece", "Symmetric Piece (Fold)"):
                    if event.type() == QEvent.Type.MouseButtonRelease:
                        self.toggle_fold_unfold()
                    return True
                if txt == "Create New Symmetric Piece":
                    if event.type() == QEvent.Type.MouseButtonRelease:
                        self.create_new_symmetric_piece()
                    return True

        if self.axis_pick_mode and event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            vp = self.canvas.viewport()
            if obj is vp or obj is self.canvas:
                sc_pt = self.canvas.mapToScene(event.position().toPoint())
                from canvas.cad_canvas import PieceGraphicsItem
                for it in self.canvas.scene.items():
                    if isinstance(it, PieceGraphicsItem):
                        px, py = it.piece.position
                        best_i, best_d = -1, 20.0
                        for vi, v in enumerate(it.piece.points):
                            d = math.hypot((sc_pt.x() - px) - v.x, (sc_pt.y() - py) - v.y)
                            if d < best_d:
                                best_d, best_i = d, vi
                        if best_i >= 0:
                            self.mw.selected_piece = it.piece
                            self.canvas.selected_piece_id = it.piece.id
                            if self.v1 < 0:
                                self.v1 = best_i
                                self.mw.statusBar().showMessage("Define Symmetry Axis: Now click 2nd endpoint on piece boundary.", 8000)
                            else:
                                res = _build_mirrored_points(it.piece, self.v1, best_i)
                                if res:
                                    full_pts, (ax, ay, bx, by) = res
                                    self.mw.undo_stack.push_state("Define Temporary Symmetry", self.mw.project)
                                    it.piece._sym_half_pts = copy.deepcopy(it.piece.points)
                                    it.piece._sym_full_pts = full_pts
                                    it.piece.points = copy.deepcopy(full_pts)
                                    it.piece._sym_is_unfolded = True
                                    it.piece.internal_lines = [il for il in getattr(it.piece, "internal_lines", list()) if getattr(il, "line_type", "") != "symmetry_fold"]
                                    fl = InternalLine(ax, ay, bx, by, "symmetry_fold")
                                    fl.label = "SYMMETRY AXIS"
                                    it.piece.internal_lines.append(fl)
                                    self.canvas.render_project(self.mw.project)
                                    self.mw.statusBar().showMessage("Temporary Symmetry Unfolded! Use 'Unfold Symmetric Piece' to Fold/Unfold or 'Create New Symmetric Piece' to extract.", 8000)
                                self.axis_pick_mode = False
                                self.v1 = -1
                            return True
        return False

def attach_pro_cad_symmetry(main_win):
    main_win._pro_cad_sym_ctrl = ProCADSymmetryController(main_win)



