import math

from PySide6.QtWidgets import (
    QCheckBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)
from shapely.geometry import LineString, Polygon
from shapely.ops import split

from core.shape_ops import (
    distance_mm,
    find_nearest_edge_info,
    insert_point_at_edge_distance,
)
from core.units import to_mm
from models.project import InternalLine, PatternPiece, PatternPoint


def split_piece_clean(piece: PatternPiece, il_idx: int) -> list:
    ils = list(getattr(piece, "internal_lines", list()))
    if il_idx < 0 or il_idx >= len(ils) or len(piece.points) < 3: return list()
    il = ils[il_idx]
    poly = Polygon([(p.x, p.y) for p in piece.points])
    if not poly.is_valid: poly = poly.buffer(0)
    dx, dy = il.x2 - il.x1, il.y2 - il.y1
    ln = math.hypot(dx, dy)
    if ln < 1e-6: return list()
    ux, uy = dx / ln, dy / ln
    cutter = LineString([(il.x1 - ux * 2000.0, il.y1 - uy * 2000.0), (il.x2 + ux * 2000.0, il.y2 + uy * 2000.0)])
    try: res = split(poly, cutter)
    except Exception: return list()
    polys = [g for g in res.geoms if g.geom_type == "Polygon" and g.area > 50.0]
    if len(polys) < 2: return list()
    out = list(); px, py = piece.position
    for idx, sp in enumerate(polys):
        coords = list(sp.exterior.coords)[:-1]
        xs = [c[0] for c in coords]; ys = [c[1] for c in coords]
        mx, my, xx, xy = min(xs), min(ys), max(xs), max(ys)
        pts = [PatternPoint(round(cx - mx, 2), round(cy - my, 2), "corner", True) for cx, cy in coords]
        kept_ils = list()
        for j, other_il in enumerate(ils):
            if j == il_idx: continue
            clipped = sp.buffer(0.5).intersection(LineString([(other_il.x1, other_il.y1), (other_il.x2, other_il.y2)]))
            if not clipped.is_empty and clipped.length > 1.0:
                segs = [clipped] if clipped.geom_type == "LineString" else [g for g in getattr(clipped, "geoms", list()) if g.geom_type == "LineString"]
                for sg in segs:
                    sc = list(sg.coords)
                    if len(sc) >= 2:
                        ax, ay = next(iter(sc))
                        bx, by = sc[-1]
                        kept_ils.append(InternalLine(round(ax - mx, 2), round(ay - my, 2), round(bx - mx, 2), round(by - my, 2), other_il.line_type))
        new_p = PatternPiece(f"{piece.name}-Part{idx+1}", f"{piece.code}-P{idx+1}", points=pts, internal_lines=kept_ils, seam_allowance_mm=piece.seam_allowance_mm, grainline=((round((xx-mx)*0.2,2), round((xy-my)*0.5,2)), (round((xx-mx)*0.8,2), round((xy-my)*0.5,2))), position=(round(px+mx+idx*20.0,2), round(py+my+idx*20.0,2)))
        out.append(new_p)
    return out

class InterlineRightBox(QGroupBox):
    def __init__(self, main_win):
        super().__init__("Interline / Parallel Properties")
        self.mw = main_win; self.il_idx = -1
        lay = QVBoxLayout(self)
        self.lbl = QLabel("Selected Line"); self.lbl.setStyleSheet("font-weight: bold; color: #DC2626;")
        lay.addWidget(self.lbl)
        r1 = QHBoxLayout()
        self.ed_x = QLineEdit("0.00"); self.ed_y = QLineEdit("0.00")
        r1.addWidget(QLabel("X:")); r1.addWidget(self.ed_x); r1.addWidget(QLabel("Y:")); r1.addWidget(self.ed_y)
        lay.addLayout(r1)
        r2 = QHBoxLayout()
        self.ed_t = QLineEdit(); self.ed_t.setPlaceholderText("Text / Pattern Name")
        r2.addWidget(QLabel("Text:")); r2.addWidget(self.ed_t)
        lay.addLayout(r2)
        b_app = QPushButton("Apply"); b_app.setStyleSheet("background:#0F766E;color:white;font-weight:bold;padding:5px;")
        b_app.clicked.connect(self._on_apply); lay.addWidget(b_app)
        b_nm = QPushButton("Set Text Line for Pattern Name"); b_nm.setStyleSheet("background:#1D4ED8;color:white;font-weight:bold;padding:4px;")
        b_nm.clicked.connect(self._on_set_name_line); lay.addWidget(b_nm)
        r3 = QHBoxLayout()
        b_cut = QPushButton("Cut / Split"); b_cut.setStyleSheet("background:#B45309;color:white;font-weight:bold;padding:5px;")
        b_cut.clicked.connect(self._on_cut)
        b_del = QPushButton("Delete"); b_del.setStyleSheet("background:#DC2626;color:white;font-weight:bold;padding:5px;")
        b_del.clicked.connect(self._on_del)
        r3.addWidget(b_cut); r3.addWidget(b_del); lay.addLayout(r3)
        # Gemini Pattern Editor Style Symmetry Axis Section
        self.sym_box = QGroupBox("Symmetry axis")
        slay = QVBoxLayout(self.sym_box)
        self.chk_sym_fold = QCheckBox("Symmetrical fold")
        self.chk_sym_fold.toggled.connect(self._on_sym_fold_toggled)
        slay.addWidget(self.chk_sym_fold)
        b_mk_sym = QPushButton("Make symmetry axis")
        b_mk_sym.setStyleSheet("background:#16A34A;color:white;font-weight:bold;padding:4px;")
        b_mk_sym.clicked.connect(self._on_make_sym_axis)
        b_del_sym = QPushButton("Delete symmetry axis")
        b_del_sym.setStyleSheet("background:#DC2626;color:white;font-weight:bold;padding:4px;")
        b_del_sym.clicked.connect(self._on_del_sym_axis)
        slay.addWidget(b_mk_sym)
        slay.addWidget(b_del_sym)
        lay.addWidget(self.sym_box)
        b_done = QPushButton("Done / Back to General Properties"); b_done.clicked.connect(self.hide_and_restore)
        lay.addWidget(b_done)
        self.hide()

    def _toggle_general_boxes(self, show_general: bool):
        for gb in self.mw.right_panel.findChildren(QGroupBox):
            if gb is not self:
                gb.setVisible(show_general)

    def show_line(self, idx: int):
        p = self.mw.selected_piece
        ils = list(getattr(p, "internal_lines", list())) if p else list()
        if not p or idx < 0 or idx >= len(ils):
            self.hide_and_restore(); return
        self.il_idx = idx
        self.mw.canvas.selected_il_idx = idx
        self._toggle_general_boxes(False)
        self.show()
        il = ils[idx]
        is_sym = any(k in str(getattr(il, "line_type", "")).lower() for k in ("sym", "fold"))
        self.setTitle("Symmetry axis" if is_sym else "Interline / Parallel Properties")
        self.lbl.setStyleSheet("font-weight: bold; color: #16A34A;" if is_sym else "font-weight: bold; color: #DC2626;")
        self.lbl.setText(f"{'Symmetry Axis' if is_sym else 'Active Red Line'} #{idx + 1} [{il.line_type}]")
        self.chk_sym_fold.blockSignals(True)
        self.chk_sym_fold.setChecked(bool(getattr(p, "is_symmetrical_fold", False)))
        self.chk_sym_fold.blockSignals(False)
        self.ed_x.setText("0.00"); self.ed_y.setText("0.00")
        self.ed_t.setText(getattr(il, "label", ""))
        self.mw.canvas.render_project(self.mw.project)

    def hide_and_restore(self):
        self.il_idx = -1
        self.mw.canvas.selected_il_idx = -1
        self.hide()
        self._toggle_general_boxes(True)
        if self.mw.selected_piece:
            self.mw.right_panel.set_piece(self.mw.selected_piece)
        self.mw.canvas.render_project(self.mw.project)

    def _on_apply(self):
        p = self.mw.selected_piece; ils = list(getattr(p, "internal_lines", list())) if p else list()
        if not p or self.il_idx < 0 or self.il_idx >= len(ils): return
        try: dx = to_mm(float(self.ed_x.text()), self.mw.current_unit)
        except Exception: dx = 0.0
        try: dy = -to_mm(float(self.ed_y.text()), self.mw.current_unit)
        except Exception: dy = 0.0
        self.mw.undo_stack.push_state("Move Interline", self.mw.project)
        il = ils[self.il_idx]
        old_p1, old_p2 = (il.x1, il.y1), (il.x2, il.y2)
        il.x1 = round(il.x1 + dx, 2); il.x2 = round(il.x2 + dx, 2)
        il.y1 = round(il.y1 + dy, 2); il.y2 = round(il.y2 + dy, 2)
        for op, np in ((old_p1, (il.x1, il.y1)), (old_p2, (il.x2, il.y2))):
            for k in range(len(p.points) - 1, -1, -1):
                if len(p.points) > 4 and distance_mm((p.points[k].x, p.points[k].y), op) < 1.5:
                    p.points.pop(k); break
            e_i, d_e, _, d_a = find_nearest_edge_info(p.points, np)
            if e_i >= 0 and d_e < 2.5 and d_a > 1.0:
                insert_point_at_edge_distance(p.points, e_i, d_a, True)
        txt = self.ed_t.text().strip()
        if txt: il.label = txt
        self.hide_and_restore()

    def _on_set_name_line(self):
        p = self.mw.selected_piece; ils = list(getattr(p, "internal_lines", list())) if p else list()
        if not p or self.il_idx < 0 or self.il_idx >= len(ils): return
        self.mw.undo_stack.push_state("Set Pattern Name Line", self.mw.project)
        il = ils[self.il_idx]
        txt = self.ed_t.text().strip()
        if txt: p.name = txt
        il.label = f"{p.name} [{p.code}]"
        p.grainline = ((il.x1, il.y1), (il.x2, il.y2))
        self.hide_and_restore()

    def _on_del(self):
        p = self.mw.selected_piece; ils = getattr(p, "internal_lines", list()) if p else list()
        if not p or self.il_idx < 0 or self.il_idx >= len(ils): return
        self.mw.undo_stack.push_state("Delete Interline", self.mw.project)
        il = ils.pop(self.il_idx)
        for op in ((il.x1, il.y1), (il.x2, il.y2)):
            for k in range(len(p.points) - 1, -1, -1):
                if len(p.points) > 4 and distance_mm((p.points[k].x, p.points[k].y), op) < 1.5:
                    p.points.pop(k); break
        self.hide_and_restore()

    def _on_cut(self):
        p = self.mw.selected_piece
        if not p or self.il_idx < 0: return
        parts = split_piece_clean(p, self.il_idx)
        if len(parts) < 2:
            QMessageBox.warning(self.mw, "Cut / Split", "Line must cross both edges of the pattern piece to cut it into 2 pieces."); return
        self.mw.undo_stack.push_state("Cut / Split Piece", self.mw.project)
        self.mw.project.pieces.remove(p); self.mw.project.pieces.extend(parts)
        self.mw.selected_piece = parts[-1]; self.mw.canvas.selected_piece_id = self.mw.selected_piece.id
        self.hide_and_restore()


    def _on_sym_fold_toggled(self, checked: bool):
        p = self.mw.selected_piece
        if not p:
            return
        from Tools.Garment_Construction.symmetry_fold_engine import fold_symmetric_piece, unfold_symmetric_piece
        self.mw.undo_stack.push_state("Symmetrical Fold Toggle", self.mw.project)
        ok = fold_symmetric_piece(p) if checked else unfold_symmetric_piece(p)
        if not ok:
            self.chk_sym_fold.blockSignals(True)
            self.chk_sym_fold.setChecked(not checked)
            self.chk_sym_fold.blockSignals(False)
            QMessageBox.information(self.mw, "Symmetry axis", "The object you selected to symmetrize doesn't have a valid symmetry axis!")
            return
        self.mw.right_panel.set_piece(p)
        self.mw.canvas.render_project(self.mw.project)

    def _on_make_sym_axis(self):
        p = self.mw.selected_piece
        ils = list(getattr(p, "internal_lines", list())) if p else list()
        if not p or self.il_idx < 0 or self.il_idx >= len(ils):
            return
        from Tools.Garment_Construction.symmetry_fold_engine import define_symmetry_axis
        self.mw.undo_stack.push_state("Make Symmetry Axis", self.mw.project)
        il = ils[self.il_idx]
        il.line_type = "symmetry_fold"
        il.label = "SYMMETRY AXIS"
        il.color = "#16A34A"
        define_symmetry_axis(p, -1, (il.x1, il.y1), (il.x2, il.y2))
        self.show_line(self.il_idx)

    def _on_del_sym_axis(self):
        p = self.mw.selected_piece
        if not p:
            return
        from Tools.Garment_Construction.symmetry_fold_engine import delete_symmetry_axis
        self.mw.undo_stack.push_state("Delete Symmetry Axis", self.mw.project)
        delete_symmetry_axis(p)
        self.hide_and_restore()
