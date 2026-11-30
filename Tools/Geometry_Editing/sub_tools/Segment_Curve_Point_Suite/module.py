import math

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import (
    QDoubleSpinBox,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from core.shape_ops import distance_mm, find_nearest_edge_info
from core.units import from_mm, to_mm
from models.project import InternalLine, PatternPiece, PatternPoint


def insert_point_on_piece_edge(piece: PatternPiece, local_xy: tuple) -> int:
    e_idx, dist, proj_pt, _ = find_nearest_edge_info(piece.points, local_xy)
    if e_idx < 0 or dist > 22.0:
        return -1
    px, py = proj_pt
    piece.points.insert(e_idx + 1, PatternPoint(round(px, 2), round(py, 2), "corner", True))
    return e_idx + 1

def convert_selected_edge_to_curve(piece: PatternPiece, edge_idx: int, bulge_mm: float = 18.0) -> bool:
    pts = list(piece.points)
    n = len(pts)
    if edge_idx < 0 or edge_idx >= n or n < 3:
        return False
    ordered = pts[edge_idx:] + pts[:edge_idx]
    it = iter(ordered)
    a = next(it)
    b = next(it)
    dx, dy = b.x - a.x, b.y - a.y
    ln = math.hypot(dx, dy)
    if ln < 2.0:
        return False
    nx, ny = -dy / ln, dx / ln
    area = 0.0
    for i in range(n):
        p1, p2 = pts[i], pts[(i + 1) % n]
        area += p1.x * p2.y - p2.x * p1.y
    sign = 1.0 if area > 0 else -1.0
    mx = (a.x + b.x) / 2.0 + sign * nx * bulge_mm
    my = (a.y + b.y) / 2.0 + sign * ny * bulge_mm
    sub_pts = list()
    steps = 8
    for s in range(1, steps):
        t = s / float(steps)
        mt = 1.0 - t
        qx = (mt * mt) * a.x + 2.0 * mt * t * mx + (t * t) * b.x
        qy = (mt * mt) * a.y + 2.0 * mt * t * my + (t * t) * b.y
        sub_pts.append(PatternPoint(round(qx, 2), round(qy, 2), "curve", (s == steps // 2)))
    for offset, sp in enumerate(sub_pts):
        piece.points.insert(edge_idx + 1 + offset, sp)
    return True

def convert_curve_segment_to_line(piece: PatternPiece, edge_idx: int) -> bool:
    pts = list(piece.points)
    n = len(pts)
    if edge_idx < 0 or edge_idx >= n or n < 4:
        return False
    start_c = edge_idx
    while start_c > 0 and pts[start_c].point_type == "curve":
        start_c -= 1
    end_c = (edge_idx + 1) % n
    guard = 0
    while end_c != start_c and pts[end_c].point_type == "curve" and guard < n:
        end_c = (end_c + 1) % n
        guard += 1
    if start_c == end_c:
        return False
    new_pts = list()
    if start_c < end_c:
        for i, p in enumerate(pts):
            if i <= start_c or i >= end_c:
                new_pts.append(p)
    else:
        for i in range(end_c, start_c + 1):
            new_pts.append(pts[i])
    if len(new_pts) < 3:
        return False
    piece.points = new_pts
    return True

def divide_edge_into_n_parts(piece: PatternPiece, edge_idx: int, parts: int) -> bool:
    pts = list(piece.points)
    n = len(pts)
    if edge_idx < 0 or edge_idx >= n or parts < 2:
        return False
    ordered = pts[edge_idx:] + pts[:edge_idx]
    it = iter(ordered)
    a = next(it)
    b = next(it)
    new_mid = list()
    for k in range(1, parts):
        t = k / float(parts)
        nx = round(a.x + (b.x - a.x) * t, 2)
        ny = round(a.y + (b.y - a.y) * t, 2)
        new_mid.append(PatternPoint(nx, ny, "corner", True))
    for off, mp in enumerate(new_mid):
        piece.points.insert(edge_idx + 1 + off, mp)
    return True

def modify_edge_length_mm(piece: PatternPiece, edge_idx: int, target_len_mm: float) -> bool:
    pts = list(piece.points)
    n = len(pts)
    if edge_idx < 0 or edge_idx >= n or target_len_mm <= 1.0:
        return False
    ordered = pts[edge_idx:] + pts[:edge_idx]
    it = iter(ordered)
    a = next(it)
    b = next(it)
    cur_len = distance_mm((a.x, a.y), (b.x, b.y))
    if cur_len < 1e-4:
        return False
    scale = target_len_mm / cur_len
    b.x = round(a.x + (b.x - a.x) * scale, 2)
    b.y = round(a.y + (b.y - a.y) * scale, 2)
    return True

def symmetrize_piece_by_two_points(piece: PatternPiece, p1_idx: int, p2_idx: int) -> bool:
    pts = list(piece.points)
    n = len(pts)
    if p1_idx == p2_idx or not (0 <= p1_idx < n) or not (0 <= p2_idx < n):
        return False
    a, b = pts[p1_idx], pts[p2_idx]
    dx, dy = b.x - a.x, b.y - a.y
    ln = math.hypot(dx, dy)
    if ln < 2.0:
        return False
    ux, uy = dx / ln, dy / ln

    def mirror_xy(px, py):
        vx, vy = px - a.x, py - a.y
        proj = vx * ux + vy * uy
        fx, fy = a.x + proj * ux, a.y + proj * uy
        return round(2.0 * fx - px, 2), round(2.0 * fy - py, 2)

    # Walk the longer boundary chain between p1 and p2 so the ENTIRE original piece shape is preserved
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
        return False

    # Build forward half (chain[0] .. chain[m-1]) preserving forward edge curve handles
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

# Build mirrored return half (chain[m-2] down to chain)
    for k in range(m - 2, -1, -1):
        p = chain[k]
        prev_orig = chain[k + 1]
        mx, my = mirror_xy(p.x, p.y)
        mp = PatternPoint(mx, my, p.point_type, p.is_grade_point)
        # Edge from mirror(chain[k+1]) -> mirror(chain[k]) mirrors original chain[k] -> chain[k+1]
        c1x = getattr(p, "ctrl_x", None)
        c1y = getattr(p, "ctrl_y", None)
        c2x = getattr(p, "ctrl2_x", None)
        c2y = getattr(p, "ctrl2_y", None)
        if c1x is not None and c1y is not None:
            prev_mp = new_pts[-1]
            if c2x is not None and c2y is not None:
                prev_mp.ctrl_x, prev_mp.ctrl_y = mirror_xy(c2x, c2y)
                prev_mp.ctrl2_x, prev_mp.ctrl2_y = mirror_xy(c1x, c1y)
            else:
                prev_mp.ctrl_x, prev_mp.ctrl_y = mirror_xy(c1x, c1y)
        if k > 0:
            new_pts.append(mp)
        else:
            # Closing edge from last_mp back to chain[0]
            if c1x is not None and c1y is not None:
                last_mp = new_pts[-1]
                if c2x is not None and c2y is not None:
                    last_mp.ctrl_x, last_mp.ctrl_y = mirror_xy(c2x, c2y)
                    last_mp.ctrl2_x, last_mp.ctrl2_y = mirror_xy(c1x, c1y)
                else:
                    last_mp.ctrl_x, last_mp.ctrl_y = mirror_xy(c1x, c1y)
    # Save exact original half-piece backup inside piece so Fold/Unfold restores 100% original shape
    piece._saved_half_points = list()
    for src_p in pts:
        cp = PatternPoint(src_p.x, src_p.y, src_p.point_type, src_p.is_grade_point)
        cp.ctrl_x = getattr(src_p, "ctrl_x", None)
        cp.ctrl_y = getattr(src_p, "ctrl_y", None)
        cp.ctrl2_x = getattr(src_p, "ctrl2_x", None)
        cp.ctrl2_y = getattr(src_p, "ctrl2_y", None)
        piece._saved_half_points.append(cp)

    piece.internal_lines = [il for il in getattr(piece, "internal_lines", list()) if getattr(il, "line_type", "") != "symmetry_fold"]
    fl = InternalLine(a.x, a.y, b.x, b.y, "symmetry_fold")
    fl.label = "SYMMETRY AXIS"
    piece.internal_lines.append(fl)
    piece.points = new_pts
    piece._is_unfolded = True
    return True
class GeometrySegmentController(QObject):
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.canvas = main_win.canvas
        self.add_pt_active = False
        self.sym_pt_mode = False
        self.sym_first_pt = -1
        self.sel_edge_idx = -1
        self.red_overlay = None

        self._clean_and_setup_toolbar()

        self.box = QGroupBox("Shape Tool — Red Segment Editor")
        bl = QVBoxLayout(self.box)
        self.lbl_info = QLabel("Click any boundary edge to select Red")
        self.lbl_info.setStyleSheet("font-weight: bold; color: #DC2626;")
        bl.addWidget(self.lbl_info)

        r_bulge = QHBoxLayout()
        self.bulge_spin = QDoubleSpinBox()
        self.bulge_spin.setRange(-200.0, 200.0); self.bulge_spin.setValue(2.0); self.bulge_spin.setDecimals(2)
        self.bulge_spin.setSuffix(f" {main_win.current_unit.value}")
        r_bulge.addWidget(QLabel("Curve Depth:")); r_bulge.addWidget(self.bulge_spin)
        bl.addLayout(r_bulge)

        r_btns = QHBoxLayout()
        b_l2c = QPushButton("Line -> Curve")
        b_l2c.setStyleSheet("background:#0F766E;color:white;font-weight:bold;padding:5px;")
        b_l2c.clicked.connect(self.do_line_to_curve)

        b_c2l = QPushButton("Curve -> Line")
        b_c2l.setStyleSheet("background:#1D4ED8;color:white;font-weight:bold;padding:5px;")
        b_c2l.clicked.connect(self.do_curve_to_line)
        r_btns.addWidget(b_l2c); r_btns.addWidget(b_c2l)
        bl.addLayout(r_btns)

        r_btns2 = QHBoxLayout()
        b_div = QPushButton("Divide Segment")
        b_div.clicked.connect(self.do_divide_segment)
        b_len = QPushButton("Change Length")
        b_len.clicked.connect(self.do_modify_length)
        r_btns2.addWidget(b_div); r_btns2.addWidget(b_len)
        bl.addLayout(r_btns2)
        self.box.setVisible(False)

        try:
            grp = main_win.right_panel.findChild(QGroupBox)
            if grp and grp.parentWidget() and grp.parentWidget().layout():
                grp.parentWidget().layout().insertWidget(0, self.box)
        except Exception:
            pass

        self.canvas.viewport().installEventFilter(self)

    def _clean_and_setup_toolbar(self):
        # Remove unwanted "Add Point from Selected" and ensure clean Shape Tool actions
        for tb in self.mw.findChildren(type(self.mw.unit_tb)):
            for act in list(tb.actions()):
                if "Add Point from Selected" in act.text():
                    tb.removeAction(act)

    def _clear_red_overlay(self):
        if self.red_overlay is not None:
            try: self.canvas.scene.removeItem(self.red_overlay)
            except Exception: pass
            self.red_overlay = None

    def _draw_red_edge(self, piece: PatternPiece, e_idx: int):
        self._clear_red_overlay()
        pts = list(piece.points)
        n = len(pts)
        if e_idx < 0 or e_idx >= n:
            return
        px, py = piece.position
        ordered = pts[e_idx:] + pts[:e_idx]
        it = iter(ordered)
        a = next(it)
        b = next(it)
        pen = QPen(QColor("#DC2626"), 3.0)
        pen.setCosmetic(True)
        self.red_overlay = self.canvas.scene.addLine(a.x + px, a.y + py, b.x + px, b.y + py, pen)
        self.red_overlay.setZValue(9995)
        ln = distance_mm((a.x, a.y), (b.x, b.y))
        self.lbl_info.setText(f"Red Segment #{e_idx + 1} | Len: {from_mm(ln, self.mw.current_unit):.2f} {self.mw.current_unit.value}")
        self.box.setVisible(True)

    def start_add_point(self):
        self.add_pt_active = True; self.sym_pt_mode = False
        self.canvas.viewport().setCursor(Qt.CursorShape.CrossCursor)
        self.mw.statusBar().showMessage("Add Point on Edge: Click on any pattern line/curve to insert a point.", 8000)

    def start_symmetrize_2pt(self):
        self.sym_pt_mode = True; self.sym_first_pt = -1; self.add_pt_active = False
        self.canvas.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        self.mw.statusBar().showMessage("Define Segment & Symmetrize: Click FIRST endpoint of symmetry axis.", 8000)

    def do_line_to_curve(self):
        p = getattr(self.mw, "selected_piece", None)
        il_idx = getattr(self.canvas, "selected_il_idx", -1)
        if p and il_idx >= 0:
            scm = getattr(self.mw, "_single_curve_mgr", None)
            if scm is not None and scm.convert_selected_line(il_idx):
                self._clear_red_overlay()
                self.box.setVisible(False)
                self.mw.statusBar().showMessage("90? Curve created! Drag the blue-white shape handle on the curve to adjust shape.", 6000)
                return
        if not p or self.sel_edge_idx < 0:
            QMessageBox.information(self.mw, "Line to Curve", "Click any boundary or internal line first so it turns RED.")
            return
        self.mw.undo_stack.push_state("Transform Line to Curve", self.mw.project)
        pts = list(p.points)
        n = len(pts)
        a, b = pts[self.sel_edge_idx], pts[(self.sel_edge_idx + 1) % n]
        dx, dy = b.x - a.x, b.y - a.y
        seg_len = max(1e-4, math.hypot(dx, dy))
        nx, ny = -dy / seg_len, dx / seg_len
        b_mm = to_mm(self.bulge_spin.value(), self.mw.current_unit)
        if abs(b_mm) < 5.0:
            b_mm = round(seg_len * 0.22, 2)
        mx, my = (a.x + b.x) * 0.5 + nx * b_mm, (a.y + b.y) * 0.5 + ny * b_mm
        a.ctrl_x, a.ctrl_y = round(mx, 3), round(my, 3)
        a.ctrl2_x, a.ctrl2_y = round(mx, 3), round(my, 3)
        self.canvas.show_curve_handles = True
        self._clear_red_overlay(); self.sel_edge_idx = -1; self.box.setVisible(False)
        self.canvas.render_project(self.mw.project)
        self.mw.statusBar().showMessage("90? Curve created! Drag the blue curve handle to adjust shape.", 6000)

    def do_curve_to_line(self):
        p = getattr(self.mw, "selected_piece", None)
        scm = getattr(self.mw, "_single_curve_mgr", None)
        if scm is not None and getattr(scm, "tag", None):
            if scm.straighten_selected_curve():
                self._clear_red_overlay()
                self.box.setVisible(False)
                self.mw.statusBar().showMessage("Curve straightened back to straight line cleanly.", 4000)
                return
        if not p or self.sel_edge_idx < 0:
            QMessageBox.information(self.mw, "Curve to Line", "Click any curve line first so it turns RED.")
            return
        self.mw.undo_stack.push_state("Transform Curve to Line", self.mw.project)
        if convert_curve_segment_to_line(p, self.sel_edge_idx):
            self._clear_red_overlay(); self.sel_edge_idx = -1; self.box.setVisible(False)
            self.canvas.render_project(self.mw.project)

    def do_divide_segment(self):
        p = getattr(self.mw, "selected_piece", None)
        if not p or self.sel_edge_idx < 0:
            QMessageBox.information(self.mw, "Divide Segment", "Click a boundary edge first so it highlights in Red.")
            return
        parts, ok = QInputDialog.getInt(self.mw, "Segment Division", "Number of equal parts:", 2, 2, 50)
        if ok:
            self.mw.undo_stack.push_state("Divide Segment", self.mw.project)
            if divide_edge_into_n_parts(p, self.sel_edge_idx, parts):
                self._clear_red_overlay(); self.sel_edge_idx = -1; self.box.setVisible(False)
                self.canvas.render_project(self.mw.project)

    def do_modify_length(self):
        p = getattr(self.mw, "selected_piece", None)
        if not p or self.sel_edge_idx < 0:
            QMessageBox.information(self.mw, "Modify Curve / Edge Length", "Click a boundary edge first so it highlights in Red.")
            return
        pts = list(p.points)
        ordered = pts[self.sel_edge_idx:] + pts[:self.sel_edge_idx]
        it = iter(ordered); a = next(it); b = next(it)
        old_u = from_mm(distance_mm((a.x, a.y), (b.x, b.y)), self.mw.current_unit)
        u = self.mw.current_unit.value
        new_u, ok = QInputDialog.getDouble(self.mw, "Modify Line / Curve Length", f"Old Length: {old_u:.2f} {u} | Enter New Length ({u}):", round(old_u, 2), 0.1, 5000.0, 2)
        if ok:
            self.mw.undo_stack.push_state("Modify Segment Length", self.mw.project)
            if modify_edge_length_mm(p, self.sel_edge_idx, to_mm(new_u, self.mw.current_unit)):
                self._clear_red_overlay(); self.sel_edge_idx = -1; self.box.setVisible(False)
                self.canvas.render_project(self.mw.project)


    def _hit_test_edge_or_internal(self, scene_pt, tol_mm: float = 14.0):
        from canvas.cad_canvas import PieceGraphicsItem
        best = None  # (dist, "EDGE"|"IL", piece, idx)
        for it in self.canvas.scene.items():
            if isinstance(it, PieceGraphicsItem):
                p = it.piece
                px, py = p.position
                lx, ly = scene_pt.x() - px, scene_pt.y() - py
                e_idx, dist, _, _ = find_nearest_edge_info(p.points, (lx, ly))
                if e_idx >= 0 and dist <= tol_mm:
                    if best is None or dist < best.__getitem__(0):
                        best = (dist, "EDGE", p, e_idx)
                for il_i, il in enumerate(getattr(p, "internal_lines", list())):
                    dx, dy = il.x2 - il.x1, il.y2 - il.y1
                    l2 = dx * dx + dy * dy
                    t = 0.0 if l2 <= 1e-8 else max(0.0, min(1.0, ((lx - il.x1) * dx + (ly - il.y1) * dy) / l2))
                    d_il = math.hypot(lx - (il.x1 + t * dx), ly - (il.y1 + t * dy))
                    if d_il <= tol_mm:
                        if best is None or d_il < best.__getitem__(0):
                            best = (d_il, "IL", p, il_i)
        return best

    def _draw_red_target(self, kind: str, piece, idx: int, is_hover: bool = False):
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QColor, QPainterPath, QPen
        if is_hover:
            self._clear_hover_red()
        else:
            self._clear_red_overlay()
        px, py = piece.position
        path = QPainterPath()
        if kind == "EDGE":
            pts = list(getattr(piece, "points", list()))
            n = len(pts)
            if not (0 <= idx < n): return
            a, b = pts[idx], pts[(idx + 1) % n]
            path.moveTo(QPointF(a.x + px, a.y + py))
            if a.ctrl_x is not None and a.ctrl_y is not None:
                c1x, c1y = a.ctrl_x + px, a.ctrl_y + py
                c2x = (a.ctrl2_x + px) if a.ctrl2_x is not None else c1x
                c2y = (a.ctrl2_y + py) if a.ctrl2_y is not None else c1y
                path.cubicTo(QPointF(c1x, c1y), QPointF(c2x, c2y), QPointF(b.x + px, b.y + py))
            else:
                path.lineTo(QPointF(b.x + px, b.y + py))
        else:
            ils = list(getattr(piece, "internal_lines", list()))
            if not (0 <= idx < len(ils)): return
            il = ils[idx]
            sc_tag = getattr(il, "_sc_tag", "")
            if sc_tag:
                for seg_c in ils:
                    if getattr(seg_c, "_sc_tag", "") == sc_tag:
                        path.moveTo(QPointF(seg_c.x1 + px, seg_c.y1 + py))
                        path.lineTo(QPointF(seg_c.x2 + px, seg_c.y2 + py))
                if not is_hover:
                    scm = getattr(self.mw, "_single_curve_mgr", None)
                    if scm is not None:
                        try: scm.activate_existing_curve_by_tag(piece, sc_tag)
                        except Exception: pass
            else:
                path.moveTo(QPointF(il.x1 + px, il.y1 + py))
                path.lineTo(QPointF(il.x2 + px, il.y2 + py))
        pen = QPen(QColor("#EF4444" if is_hover else "#DC2626"), 2.6 if is_hover else 3.4)
        pen.setCosmetic(True)
        it = self.canvas.scene.addPath(path, pen)
        it.setZValue(99993 if is_hover else 99994)
        if is_hover:
            self._hover_red_item = it
            self.hovered_geometry_id = (kind, piece.id, idx)
        else:
            self._red_overlay = it
            self.sel_target_kind = kind
            self.sel_edge_idx = idx if kind == "EDGE" else -1
            self.sel_il_idx = idx if kind == "IL" else -1

    def _clear_hover_red(self):
        hv = getattr(self, "_hover_red_item", None)
        if hv is not None:
            try: self.canvas.scene.removeItem(hv)
            except Exception: pass
            self._hover_red_item = None
        self.hovered_geometry_id = None

    def _draw_hover_red(self, piece, edge_idx: int):
        self._clear_hover_red()
        pts = list(getattr(piece, "points", list()))
        n = len(pts)
        if not (0 <= edge_idx < n):
            return
        px, py = piece.position
        a, b = pts[edge_idx], pts[(edge_idx + 1) % n]
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QColor, QPainterPath, QPen
        path = QPainterPath(QPointF(a.x + px, a.y + py))
        if a.ctrl_x is not None and a.ctrl_y is not None:
            c1x, c1y = a.ctrl_x + px, a.ctrl_y + py
            c2x = (a.ctrl2_x + px) if a.ctrl2_x is not None else c1x
            c2y = (a.ctrl2_y + py) if a.ctrl2_y is not None else c1y
            path.cubicTo(QPointF(c1x, c1y), QPointF(c2x, c2y), QPointF(b.x + px, b.y + py))
        else:
            path.lineTo(QPointF(b.x + px, b.y + py))
        pen = QPen(QColor("#EF4444"), 2.6)
        pen.setCosmetic(True)
        it = self.canvas.scene.addPath(path, pen)
        it.setZValue(99992)
        self._hover_red_item = it
        self.hovered_geometry_id = (piece.id, edge_idx)

    def eventFilter(self, obj, event):
        if obj is not self.canvas.viewport():
            return False
        if getattr(self.canvas, "interaction_mode", "") != "POINT_EDIT" and getattr(self.mw, "active_command", "") not in ("Select & Drag Point", "Add Point on Edge", "Line to Curve", "Curve to Line", "Divide Segment", "Set Segment Length"):
            self._clear_hover_red()
            return False
        self._clean_and_setup_toolbar()
        if event.type() == QEvent.Type.MouseMove:
            pos_pt = event.position().toPoint() if hasattr(event, "position") else event.pos()
            pt = self.canvas.mapToScene(pos_pt)
            hit = self._hit_test_edge_or_internal(pt, 14.0)
            if hit is not None:
                _, kind, p_obj, idx = hit
                if self.hovered_geometry_id != (kind, p_obj.id, idx):
                    self._draw_red_target(kind, p_obj, idx, is_hover=True)
            else:
                self._clear_hover_red()
            return False
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self.add_pt_active = False; self.sym_pt_mode = False; self.sym_first_pt = -1
            self._clear_red_overlay(); self.sel_edge_idx = -1; self.box.setVisible(False)
            self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
            return False

        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            pt = self.canvas.mapToScene(event.position().toPoint())
            from canvas.cad_canvas import PieceGraphicsItem

            # 1. Symmetrize by 2 points (Video 02:07 - 03:00)
            if self.sym_pt_mode:
                for it in self.canvas.scene.items():
                    if isinstance(it, PieceGraphicsItem):
                        px, py = it.piece.position
                        best_i, best_d = -1, 18.0
                        for idx_p, v in enumerate(it.piece.points):
                            d = math.hypot((pt.x() - px) - v.x, (pt.y() - py) - v.y)
                            if d < best_d: best_d, best_i = d, idx_p
                        if best_i >= 0:
                            self.mw.selected_piece = it.piece; self.canvas.selected_piece_id = it.piece.id
                            if self.sym_first_pt < 0:
                                self.sym_first_pt = best_i
                                self.mw.statusBar().showMessage("Define Segment & Symmetrize: Now click SECOND endpoint of symmetry axis.", 8000)
                                return True
                            else:
                                self.mw.undo_stack.push_state("Symmetrize Piece", self.mw.project)
                                symmetrize_piece_by_two_points(it.piece, self.sym_first_pt, best_i)
                                self.sym_pt_mode = False; self.sym_first_pt = -1
                                self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
                                self.canvas.render_project(self.mw.project)
                                return True
                return False

            # 2. Add Point on Edge
            if self.add_pt_active:
                for it in self.canvas.scene.items():
                    if isinstance(it, PieceGraphicsItem):
                        px, py = it.piece.position
                        new_i = insert_point_on_piece_edge(it.piece, (pt.x() - px, pt.y() - py))
                        if new_i >= 0:
                            self.mw.selected_piece = it.piece; self.canvas.selected_piece_id = it.piece.id
                            self.mw.undo_stack.push_state("Add Point on Edge", self.mw.project)
                            self.add_pt_active = False; self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
                            self.canvas.render_project(self.mw.project)
                            return True
                return False

            # 3. Click near any boundary edge OR internal line -> Highlight RED persistently
            hit = self._hit_test_edge_or_internal(pt, 14.0)
            if hit is not None:
                _, kind, p_obj, idx = hit
                self.mw.selected_piece = p_obj
                self.canvas.selected_piece_id = p_obj.id
                if kind == "EDGE":
                    self.canvas.selected_seg_idx = idx
                    self.canvas.selected_il_idx = -1
                else:
                    self.canvas.selected_il_idx = idx
                    self.canvas.selected_seg_idx = -1
                self._draw_red_target(kind, p_obj, idx, is_hover=False)
                return True
        return False

def attach_geom_segment_suite(main_win):
    ctrl = GeometrySegmentController(main_win)
    main_win._geom_seg_ctrl = ctrl
    main_win.canvas.viewport().setMouseTracking(True)
    main_win.canvas.viewport().installEventFilter(ctrl)
    orig_sub = main_win._on_subtool_triggered
    def hooked_sub(name: str):
        if name == "Add Point on Edge":
            ctrl.start_add_point(); return
        if name in ("Line to Curve", "Convert line to curve"):
            if getattr(ctrl, "sel_target_kind", "") == "IL" and getattr(ctrl, "sel_il_idx", -1) >= 0:
                scm = getattr(main_win, "_single_curve_mgr", None)
                if scm is not None and scm.convert_selected_line(ctrl.sel_il_idx):
                    ctrl._clear_red_overlay(); ctrl.sel_il_idx = -1; ctrl.sel_target_kind = ""
                    return
            ctrl.do_line_to_curve(); return
        if name in ("Curve to Line", "Convert curve to line"):
            ctrl.do_curve_to_line(); return
        if name == "Divide Segment":
            ctrl.do_divide_segment(); return
        if name in ("Set Segment Length", "Modify Curve Length"):
            ctrl.do_modify_length(); return
        if name in ("Define Symmetry Axis", "Symmetrize Piece"):
            ctrl.start_symmetrize_2pt(); return
        return orig_sub(name)
    main_win._on_subtool_triggered = hooked_sub







