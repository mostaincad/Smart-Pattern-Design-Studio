from Tools.Garment_Construction.symmetry_fold_engine import define_symmetry_axis, delete_symmetry_axis, fold_symmetric_piece, unfold_symmetric_piece
import math

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QRadioButton,
    QScrollArea,
    QSpinBox,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from core.units import LengthUnit, from_mm, to_mm
from models.project import PatternPiece


class RightPropertiesPanel(QWidget):
    piece_updated = Signal(object)
    point_updated = Signal(object, int)
    origin_requested = Signal()
    select_all_points_requested = Signal()
    piece_info_requested = Signal()
    piece_table_requested = Signal()
    layer_toggled = Signal(str, bool)
    notch_updated = Signal(object, object)
    notch_to_point_requested = Signal(object, object)
    notch_delete_requested = Signal(object, object)
    # 2026-12 (stage 2): emitted BEFORE the panel changes the document, so the main window can
    # record the undo snapshot of the unchanged state (previously the snapshot was taken after
    # the change, so Undo could not revert panel edits).
    edit_started = Signal(str)
    validation_failed = Signal(str)

    def __init__(self):
        super().__init__()
        self.setFixedWidth(295)
        self._current_piece = None
        self._current_pt_idx = -1
        self._selected_indices = set()
        self._current_notch = None
        self._unit = LengthUnit.CM
        layout = QVBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 4)

        self.stack = QStackedWidget()
        layout.addWidget(self.stack)

        # Page 0: Gemini X9 Exact Piece Properties Sidebar
        scroll = QScrollArea(); scroll.setWidgetResizable(True)
        piece_page = QWidget()
        p_lay = QVBoxLayout(piece_page); p_lay.setContentsMargins(4, 4, 4, 4); p_lay.setSpacing(4)

        des_row = QHBoxLayout()
        self.btn_add_des = QPushButton("Add design"); self.btn_del_des = QPushButton("Delete design")
        des_row.addWidget(self.btn_add_des); des_row.addWidget(self.btn_del_des)
        p_lay.addLayout(des_row)

        form = QFormLayout(); form.setSpacing(3)
        self.name_edit = QLineEdit()
        self.code_edit = QLineEdit()
        self.material_combo = QComboBox(); self.material_combo.setEditable(True)
        self.material_combo.addItems(["Self Fabric", "Main Knit", "Sleeve", "Rib", "Lining", "Fusing"])
        self.rot_rest_combo = QComboBox(); self.rot_rest_combo.addItems(["No rotation", "180 deg", "90 deg", "Free"])
        self.rot_type_combo = QComboBox(); self.rot_type_combo.addItems(["Independent", "Linked", "Fixed"])
        self.flip_rest_combo = QComboBox(); self.flip_rest_combo.addItems(["None", "Allow X", "Allow Y", "Allow XY"])
        self.flip_type_combo = QComboBox(); self.flip_type_combo.addItems(["Independent", "Paired", "Opposite"])
        self.flip_match_combo = QComboBox(); self.flip_match_combo.addItems(["Only X", "Only Y", "Both XY", "None"])

        for lbl, w in [
            ("Piece name:", self.name_edit), ("Piece code:", self.code_edit),
            ("Fabric type:", self.material_combo), ("Rotation restriction:", self.rot_rest_combo),
            ("Rotation type:", self.rot_type_combo), ("Flip restrictions:", self.flip_rest_combo),
            ("Flip type:", self.flip_type_combo), ("Flip matching:", self.flip_match_combo)
        ]:
            form.addRow(lbl, w)
        p_lay.addLayout(form)

        # Quantity Matrix: S, Fx, Fy, Fxy
        q_grid = QGridLayout(); q_grid.setSpacing(3)
        self.sp_s = QSpinBox(); self.sp_s.setRange(0, 99); self.sp_s.setValue(1)
        self.sp_fx = QSpinBox(); self.sp_fx.setRange(0, 99)
        self.sp_fy = QSpinBox(); self.sp_fy.setRange(0, 99); self.sp_fy.setValue(1)
        self.sp_fxy = QSpinBox(); self.sp_fxy.setRange(0, 99)
        for c, (t, sp) in enumerate([("S:", self.sp_s), ("Fx:", self.sp_fx), ("Fy:", self.sp_fy), ("Fxy:", self.sp_fxy)]):
            q_grid.addWidget(QLabel(t), 0, c); q_grid.addWidget(sp, 1, c)
        p_lay.addLayout(q_grid)

        # Checkboxes: Symmetric (half), Seam piece, Cut piece, Auxiliary piece
        self.cb_sym = QCheckBox("Symmetric (half)")
        self.cb_sym.toggled.connect(self._on_sym_checkbox_toggled)
        self.cb_seam = QCheckBox("Seam piece"); self.cb_seam.setChecked(True)
        self.cb_cut = QCheckBox("Cut piece"); self.cb_cut.setChecked(True)
        self.cb_aux = QCheckBox("Auxiliary piece")
        for cb in (self.cb_sym, self.cb_seam, self.cb_cut, self.cb_aux):
            p_lay.addWidget(cb)

        # Seam Allowance, Corner Finish, Rotation, Layers
        f2 = QFormLayout(); f2.setSpacing(3)
        self.sa_spin = QDoubleSpinBox(); self.sa_spin.setRange(0.0, 500.0); self.sa_spin.setDecimals(2); self.sa_spin.setSuffix(" cm")
        self.corner_combo = QComboBox(); self.corner_combo.addItems(["mitre", "bevel", "round"])
        self.mitre_spin = QDoubleSpinBox(); self.mitre_spin.setRange(1.0, 10.0); self.mitre_spin.setValue(2.5)
        self.rot_spin = QDoubleSpinBox(); self.rot_spin.setRange(-360.0, 360.0); self.rot_spin.setSuffix(" deg")
        self.cut_layer_spin = QSpinBox(); self.cut_layer_spin.setRange(0, 9); self.cut_layer_spin.setValue(1)
        self.seam_layer_spin = QSpinBox(); self.seam_layer_spin.setRange(0, 9); self.seam_layer_spin.setValue(3)
        for lbl, w in [
            ("Seam Allowance:", self.sa_spin), ("Corner Finish:", self.corner_combo),
            ("Rotation:", self.rot_spin), ("Cut line layer (0-9):", self.cut_layer_spin),
            ("Seam line layer (0-9):", self.seam_layer_spin)
        ]:
            f2.addRow(lbl, w)
        p_lay.addLayout(f2)

        self.apply_btn = QPushButton("Apply Piece Changes")
        self.apply_btn.setStyleSheet("background: #2563EB; color: white; font-weight: bold; padding: 5px;")
        self.apply_btn.clicked.connect(self._apply_changes)
        self.btn_piece_info = QPushButton("Piece information")
        self.btn_piece_info.clicked.connect(self.piece_info_requested.emit)
        self.btn_piece_tbl = QPushButton("Piece properties table")
        self.btn_piece_tbl.clicked.connect(self.piece_table_requested.emit)
        p_lay.addWidget(self.apply_btn)
        p_lay.addWidget(self.btn_piece_info)
        p_lay.addWidget(self.btn_piece_tbl)
        scroll.setWidget(piece_page)
        self.stack.addWidget(scroll)

        # Page 1: Gemini X9 Exact Point Inspector
        shape_page = QWidget()
        s_lay = QVBoxLayout(shape_page); s_lay.setContentsMargins(2, 2, 2, 2)
        pt_type_box = QGroupBox("Point type"); pt_t_lay = QVBoxLayout(pt_type_box)
        self.rb_main = QRadioButton("main point"); self.rb_geom = QRadioButton("geom point"); self.rb_curve = QRadioButton("curve point")
        self._loading_point = False
        for rb in (self.rb_main, self.rb_geom, self.rb_curve):
            pt_t_lay.addWidget(rb)
            # Choosing a point type now changes the point immediately (was only applied as a
            # side effect of "Move point to / by").
            rb.toggled.connect(lambda checked, _rb=rb: checked and self._apply_point_type())
        s_lay.addWidget(pt_type_box)

        pos_box = QGroupBox("Modify points position"); g = QGridLayout(pos_box)
        self.btn_move_to = QPushButton("Apply: Move point to"); self.btn_move_to.setStyleSheet("background: #0F766E; color: white; font-weight: bold; padding: 4px;"); self.btn_move_to.clicked.connect(self._apply_move_to)
        g.addWidget(self.btn_move_to, 0, 0, 1, 4)
        self.pt_x_edit = QLineEdit(); self.pt_x_edit.returnPressed.connect(self._apply_move_to); self.pt_x_edit.setPlaceholderText("0")
        self.pt_y_edit = QLineEdit(); self.pt_y_edit.returnPressed.connect(self._apply_move_to); self.pt_y_edit.setPlaceholderText("0")
        g.addWidget(QLabel("X ="), 1, 0); g.addWidget(self.pt_x_edit, 1, 1)
        g.addWidget(QLabel("Y ="), 1, 2); g.addWidget(self.pt_y_edit, 1, 3)

        self.btn_move_by = QPushButton("Apply: Move point by")
        self.btn_move_by.setStyleSheet("background: #1E6BB8; color: white; font-weight: bold;")
        self.btn_move_by.clicked.connect(self._apply_move_by)
        g.addWidget(self.btn_move_by, 2, 0, 1, 4)
        self.pt_dx_edit = QLineEdit(); self.pt_dx_edit.returnPressed.connect(self._apply_move_by); self.pt_dx_edit.setPlaceholderText("0")
        self.pt_dy_edit = QLineEdit(); self.pt_dy_edit.returnPressed.connect(self._apply_move_by); self.pt_dy_edit.setPlaceholderText("0")
        self.pt_dl_edit = QLineEdit(); self.pt_dl_edit.returnPressed.connect(self._apply_move_by); self.pt_dl_edit.setPlaceholderText("0")
        self.lbl_unit_tag = QLabel("cm")
        g.addWidget(QLabel("dX ="), 3, 0); g.addWidget(self.pt_dx_edit, 3, 1)
        g.addWidget(QLabel("dY ="), 3, 2); g.addWidget(self.pt_dy_edit, 3, 3)
        g.addWidget(QLabel("dL ="), 4, 0); g.addWidget(self.pt_dl_edit, 4, 1); g.addWidget(self.lbl_unit_tag, 4, 2)
        s_lay.addWidget(pos_box)

        prop_pt_box = QGroupBox("Properties"); pf = QFormLayout(prop_pt_box)
        self.pt_name_edit = QLineEdit(); self.pt_name_edit.setReadOnly(True)
        self.sec_len_edit = QLineEdit()
        self.sec_len_edit.setToolTip("Length of the section from this point to the next point (arc length for curves). Type a value and press Enter to change it.")
        self.sec_len_edit.returnPressed.connect(self._apply_section_length)
        self.tan_ang_edit = QLineEdit(); self.tan_ang_edit.setReadOnly(True)
        self.tan_ang_edit.setToolTip("Incoming / outgoing tangent directions at the point (uses the Bezier handles on curves).")
        self.lbl_geom_info = QLabel("")
        self.lbl_geom_info.setWordWrap(True)
        self.lbl_geom_info.setStyleSheet("color: #334155; font-size: 10px;")
        pf.addRow("Name:", self.pt_name_edit); pf.addRow("Section length:", self.sec_len_edit); pf.addRow("Tangent angles:", self.tan_ang_edit)
        pf.addRow(self.lbl_geom_info)
        self.btn_set_origin = QPushButton("Set origin"); self.btn_set_origin.clicked.connect(self.origin_requested.emit)
        self.btn_sel_all = QPushButton("Select all geom"); self.btn_sel_all.clicked.connect(self.select_all_points_requested.emit)
        pf.addRow(self.btn_set_origin); pf.addRow(self.btn_sel_all)
        s_lay.addWidget(prop_pt_box)
        self.stack.addWidget(shape_page)
        # Page 2: Gemini Manual Exact Notch Properties Docker
        notch_page = QWidget()
        n_lay = QVBoxLayout(notch_page); n_lay.setContentsMargins(4, 4, 4, 4)
        n_box = QGroupBox("Notch Properties")
        nf = QFormLayout(n_box)
        self.nt_xy_lbl = QLabel("X: 0.00   Y: 0.00")
        self.nt_type_combo = QComboBox()
        self.nt_type_combo.addItems(["I Notch", "V Outside", "V Inside", "U Outside", "U Inside"])
        self.nt_dist_edit = QLineEdit("0")
        self.nt_pct_edit = QLineEdit("50")
        self.nt_len_edit = QLineEdit("0.8")
        self.nt_wid_edit = QLineEdit("0.3")
        self.nt_ang_edit = QLineEdit("90")
        self.rb_nt_cw = QRadioButton("Clockwise")
        self.rb_nt_ccw = QRadioButton("Counter clockwise"); self.rb_nt_ccw.setChecked(True)
        self.cb_nt_is_notch = QCheckBox("Notch"); self.cb_nt_is_notch.setChecked(True)
        self.cb_nt_cnc = QCheckBox("Cut on CNC machine"); self.cb_nt_cnc.setChecked(True)

        nf.addRow("Coordinates:", self.nt_xy_lbl)
        nf.addRow("Type:", self.nt_type_combo)
        nf.addRow("Distance:", self.nt_dist_edit)
        nf.addRow("Percent (%):", self.nt_pct_edit)
        nf.addRow("Length:", self.nt_len_edit)
        nf.addRow("Width:", self.nt_wid_edit)
        nf.addRow("Angle (deg):", self.nt_ang_edit)
        nf.addRow(self.rb_nt_cw); nf.addRow(self.rb_nt_ccw)
        nf.addRow(self.cb_nt_is_notch); nf.addRow(self.cb_nt_cnc)

        self.btn_nt_apply = QPushButton("Apply")
        self.btn_nt_apply.setStyleSheet("background: #1E6BB8; color: white; font-weight: bold;")
        self.btn_nt_apply.clicked.connect(self._apply_notch_props)
        nf.addRow(self.btn_nt_apply)
        n_lay.addWidget(n_box)

        op_box = QGroupBox("Operations")
        op_lay = QVBoxLayout(op_box)
        btn_conv_pt = QPushButton("Convert notch to point")
        btn_conv_pt.clicked.connect(lambda: self.notch_to_point_requested.emit(self._current_piece, self._current_notch))
        btn_del_nt = QPushButton("Delete notch")
        btn_del_nt.clicked.connect(lambda: self.notch_delete_requested.emit(self._current_piece, self._current_notch))
        op_lay.addWidget(btn_conv_pt); op_lay.addWidget(btn_del_nt)
        n_lay.addWidget(op_box); n_lay.addStretch()
        self.stack.addWidget(notch_page)

        layer_group = QGroupBox("Layers Visibility")
        l_layout = QVBoxLayout(layer_group); l_layout.setSpacing(2)
        self.layer_checks = {}
        # "Seam Allowance" added (the canvas already honoured a "seam_allowance" layer key but
        # no control existed for it).
        for key, title in [("seam_allowance", "Seam Allowance"), ("cut_line", "External Cut Line"), ("seam_line", "Internal Seam Line"),
                           ("notches", "Notches"), ("grain_line", "Grain Axis"), ("points", "Grade / Curve Points")]:
            cb = QCheckBox(title); cb.setChecked(True)
            cb.toggled.connect(lambda checked, k=key: self.layer_toggled.emit(k, checked))
            l_layout.addWidget(cb)
            self.layer_checks[key] = cb
        layout.addWidget(layer_group)
        self.set_piece(None)

    def set_selected_notch(self, piece: PatternPiece | None, notch):
        self._current_piece, self._current_notch = piece, notch
        if not piece or not notch: return
        self.stack.setCurrentIndex(2)
        self.nt_xy_lbl.setText(f"X: {from_mm(notch.x, self._unit):.2f}   Y: {from_mm(notch.y, self._unit):.2f} {self._unit.value}")
        self.nt_type_combo.setCurrentText(notch.notch_type)
        self.nt_dist_edit.setText(f"{from_mm(notch.distance_mm, self._unit):.2f}")
        self.nt_pct_edit.setText(f"{notch.percent_val:.2f}")
        self.nt_len_edit.setText(f"{from_mm(notch.depth_mm, self._unit):.2f}")
        self.nt_wid_edit.setText(f"{from_mm(notch.width_mm, self._unit):.2f}")
        self.nt_ang_edit.setText(f"{notch.angle_deg:.1f}")
        self.rb_nt_cw.setChecked(notch.clockwise)
        self.rb_nt_ccw.setChecked(not notch.clockwise)
        self.cb_nt_is_notch.setChecked(notch.is_notch)
        self.cb_nt_cnc.setChecked(notch.cut_cnc)

    def _apply_notch_props(self):
        if not self._current_piece or not self._current_notch: return
        self.edit_started.emit("Edit Notch")
        nt = self._current_notch
        nt.notch_type = self.nt_type_combo.currentText()
        nt.distance_mm = round(to_mm(self._parse_val(self.nt_dist_edit), self._unit), 2)
        nt.percent_val = self._parse_val(self.nt_pct_edit)
        nt.depth_mm = max(1.0, round(to_mm(self._parse_val(self.nt_len_edit), self._unit), 2))
        nt.width_mm = max(0.5, round(to_mm(self._parse_val(self.nt_wid_edit), self._unit), 2))
        nt.angle_deg = self._parse_val(self.nt_ang_edit)
        nt.clockwise = self.rb_nt_cw.isChecked()
        nt.is_notch = self.cb_nt_is_notch.isChecked()
        nt.cut_cnc = self.cb_nt_cnc.isChecked()
        self.notch_updated.emit(self._current_piece, nt)
    def show_shape_mode(self, active: bool):
        self.stack.setCurrentIndex(1 if active else 0)

    def set_unit(self, unit: LengthUnit):
        self._unit = unit
        self.sa_spin.setSuffix(f" {unit.value}")
        self.lbl_unit_tag.setText(unit.value)
        if self._current_piece:
            self.set_piece(self._current_piece)
            if self._current_pt_idx >= 0:
                self.set_selected_point(self._current_piece, self._current_pt_idx, self._selected_indices)

    def set_piece(self, piece: PatternPiece | None):
        self._current_piece = piece
        en = piece is not None
        for w in [self.name_edit, self.code_edit, self.material_combo, self.rot_rest_combo, self.rot_type_combo,
                  self.flip_rest_combo, self.flip_type_combo, self.flip_match_combo, self.sp_s, self.sp_fx,
                  self.sp_fy, self.sp_fxy, self.cb_sym, self.cb_seam, self.cb_cut, self.cb_aux,
                  self.sa_spin, self.corner_combo, self.rot_spin, self.apply_btn]:
            w.setEnabled(en)
        if not piece:
            self.name_edit.setText("No piece selected"); return
        self.name_edit.setText(piece.name); self.code_edit.setText(piece.code)
        self.material_combo.setCurrentText(piece.material)
        self.rot_rest_combo.setCurrentText(getattr(piece, "rotation_rule", "No rotation"))
        self.rot_type_combo.setCurrentText(getattr(piece, "rotation_type", "Independent"))
        self.flip_rest_combo.setCurrentText(getattr(piece, "flip_rule", "None"))
        self.flip_type_combo.setCurrentText(getattr(piece, "flip_type", "Independent"))
        self.sp_s.setValue(getattr(piece, "qty_s", 1)); self.sp_fx.setValue(getattr(piece, "qty_fx", 0))
        self.sp_fy.setValue(getattr(piece, "qty_fy", 1)); self.sp_fxy.setValue(getattr(piece, "qty_fxy", 0))
        self._loading_piece = True
        try:
            self.cb_sym.setChecked(piece.is_symmetrical_fold)
        finally:
            self._loading_piece = False
        self.cb_seam.setChecked(getattr(piece, "show_seam_line", True))
        self.cb_cut.setChecked(getattr(piece, "show_cut_line", True))
        self.cb_aux.setChecked(getattr(piece, "is_auxiliary", False))
        self.sa_spin.setSuffix(f" {self._unit.value}")
        self.sa_spin.setValue(round(from_mm(piece.seam_allowance_mm, self._unit), 3))
        self.corner_combo.setCurrentText(piece.join_style); self.rot_spin.setValue(piece.rotation_deg)

    def set_selected_point(self, piece: PatternPiece | None, pt_idx, selected_indices: set | None = None):
        self._current_piece, self._current_pt_idx = piece, pt_idx
        self._selected_indices = set(selected_indices) if selected_indices else ({pt_idx} if pt_idx >= 0 else set())
        if isinstance(pt_idx, list): pt_idx = pt_idx[0] if pt_idx else -1
        self._current_pt_idx = pt_idx
        valid = piece is not None and 0 <= pt_idx < len(piece.points)
        for w in (self.rb_main, self.rb_geom, self.rb_curve, self.pt_x_edit, self.pt_y_edit, self.pt_dx_edit, self.pt_dy_edit, self.pt_dl_edit, self.btn_move_to, self.btn_move_by, self.btn_set_origin):
            w.setEnabled(valid)
        self.sec_len_edit.setEnabled(valid)
        if not valid:
            self.pt_name_edit.clear(); self.sec_len_edit.clear(); self.tan_ang_edit.clear(); self.lbl_geom_info.clear(); return
        n = len(piece.points); pt = piece.points[pt_idx]
        prv = piece.points[(pt_idx - 1) % n]; nxt = piece.points[(pt_idx + 1) % n]
        self._loading_point = True
        try:
            if pt.point_type == "curve": self.rb_curve.setChecked(True)
            elif pt.is_grade_point: self.rb_main.setChecked(True)
            else: self.rb_geom.setChecked(True)
        finally:
            self._loading_point = False
        for ed in (self.pt_x_edit, self.pt_y_edit, self.sec_len_edit):
            ed.setStyleSheet("")
        self.pt_x_edit.setText(f"{from_mm(pt.x, self._unit):.2f}")
        self.pt_y_edit.setText(f"{-(-(-from_mm(pt.y, self._unit))):.2f}")
        self.pt_dx_edit.clear(); self.pt_dy_edit.clear(); self.pt_dl_edit.clear()
        self.pt_name_edit.setText(f"{100 + pt_idx}")
        # Section length = true length of the section to the next point (arc length on curves;
        # the chord was shown before).
        from core.shape_ops import compute_segment_arc_length_mm
        sec_mm = compute_segment_arc_length_mm(pt, nxt)
        self.sec_len_edit.setText(f"{round(from_mm(sec_mm, self._unit), 2):g}")
        # Tangent directions use the Bezier handles when the adjacent section is a curve.
        if prv.ctrl2_x is not None and prv.ctrl2_y is not None and (abs(prv.ctrl2_x - pt.x) > 1e-9 or abs(prv.ctrl2_y - pt.y) > 1e-9):
            in_dx, in_dy = prv.ctrl2_x - pt.x, prv.ctrl2_y - pt.y
        else:
            in_dx, in_dy = prv.x - pt.x, prv.y - pt.y
        if pt.ctrl_x is not None and pt.ctrl_y is not None and (abs(pt.ctrl_x - pt.x) > 1e-9 or abs(pt.ctrl_y - pt.y) > 1e-9):
            out_dx, out_dy = pt.ctrl_x - pt.x, pt.ctrl_y - pt.y
        else:
            out_dx, out_dy = nxt.x - pt.x, nxt.y - pt.y
        ang1 = math.degrees(math.atan2(-in_dy, in_dx)) % 360
        ang2 = math.degrees(math.atan2(-out_dy, out_dx)) % 360
        self.tan_ang_edit.setText(f"{ang1:.1f}° / {ang2:.1f}°")
        seg_kind = "curve (Bezier)" if pt.ctrl_x is not None else "line"
        kind = "curve point" if pt.point_type == "curve" else ("main point (graded)" if pt.is_grade_point else "geom point")
        perim = sum(compute_segment_arc_length_mm(piece.points[i], piece.points[(i + 1) % n]) for i in range(n))
        sel_n = len(self._selected_indices)
        self.lbl_geom_info.setText(
            f"Point {pt_idx + 1} of {n} \u00b7 {kind}\nSection {pt_idx + 1}\u2192{(pt_idx + 1) % n + 1}: {seg_kind}\n"
            f"Piece perimeter: {from_mm(perim, self._unit):.2f} {self._unit.value}"
            + (f" \u00b7 {sel_n} points selected" if sel_n > 1 else ""))

    def _parse_val(self, edit: QLineEdit) -> float:
        try: return float(edit.text().strip().replace(",", "."))
        except ValueError: return 0.0

    MAX_ABS_MM = 100000.0   # 100 m: anything larger is a typing error, not a pattern coordinate

    def _parse_strict(self, edit: QLineEdit, empty_ok: bool, label: str):
        """Return (value, ok). Invalid text no longer silently becomes 0 (which moved the point
        to the origin); the field is marked red and nothing is changed."""
        txt = edit.text().strip().replace(",", ".")
        if txt == "":
            if empty_ok:
                edit.setStyleSheet("")
                return 0.0, True
            edit.setStyleSheet("border: 1px solid #DC2626; background: #FEF2F2;")
            self.validation_failed.emit(f"{label}: enter a number.")
            return 0.0, False
        try:
            val = float(txt)
            if not math.isfinite(val) or abs(to_mm(val, self._unit)) > self.MAX_ABS_MM:
                raise ValueError(txt)
        except ValueError:
            edit.setStyleSheet("border: 1px solid #DC2626; background: #FEF2F2;")
            self.validation_failed.emit(f"{label}: '{edit.text()}' is not a valid number.")
            return 0.0, False
        edit.setStyleSheet("")
        return val, True

    def _apply_point_type(self):
        if self._loading_point or not self._current_piece or self._current_pt_idx < 0:
            return
        pts = self._current_piece.points
        targets = [i for i in (self._selected_indices or {self._current_pt_idx}) if 0 <= i < len(pts)]
        new_type = "curve" if self.rb_curve.isChecked() else "corner"
        new_grade = self.rb_main.isChecked()
        if all(pts[i].point_type == new_type and bool(pts[i].is_grade_point) == new_grade for i in targets):
            return
        self.edit_started.emit("Point Type")
        for i in targets:
            pts[i].point_type = new_type
            pts[i].is_grade_point = new_grade
        self.point_updated.emit(self._current_piece, self._current_pt_idx)

    def _apply_section_length(self):
        if not self._current_piece or self._current_pt_idx < 0: return
        val, ok = self._parse_strict(self.sec_len_edit, False, "Section length")
        if not ok: return
        target_mm = to_mm(val, self._unit)
        if target_mm <= 0.05:
            self.sec_len_edit.setStyleSheet("border: 1px solid #DC2626; background: #FEF2F2;")
            self.validation_failed.emit("Section length must be greater than 0.")
            return
        p, idx = self._current_piece, self._current_pt_idx
        a = p.points[idx]
        self.edit_started.emit("Section Length")
        if a.ctrl_x is not None:
            from Tools.Geometry_Editing.gemini_15_geometry_engine import modify_curve_length_exact
            modify_curve_length_exact(p, idx, target_mm, "shrinkage")
        else:
            from core.shape_ops import set_segment_length
            set_segment_length(p.points, idx, target_mm)
        self.point_updated.emit(p, idx)

    def _apply_move_to(self):
        if not self._current_piece or self._current_pt_idx < 0: return
        from core.shape_ops import move_points_with_handles
        vx, okx = self._parse_strict(self.pt_x_edit, False, "X")
        vy, oky = self._parse_strict(self.pt_y_edit, False, "Y")
        if not (okx and oky): return
        self.edit_started.emit("Move Point To")
        pt = self._current_piece.points[self._current_pt_idx]
        pt.point_type = "curve" if self.rb_curve.isChecked() else "corner"
        pt.is_grade_point = self.rb_main.isChecked()
        tx = round(to_mm(vx, self._unit), 2)
        ty = -round(to_mm(vy, self._unit), 2)
        move_points_with_handles(self._current_piece.points, {self._current_pt_idx}, tx - pt.x, ty - pt.y)
        self.point_updated.emit(self._current_piece, self._current_pt_idx)

    def _apply_move_by(self):
        if not self._current_piece or self._current_pt_idx < 0: return
        from core.shape_ops import move_points_with_handles
        vdx, ok1 = self._parse_strict(self.pt_dx_edit, True, "dX")
        vdy, ok2 = self._parse_strict(self.pt_dy_edit, True, "dY")
        vdl, ok3 = self._parse_strict(self.pt_dl_edit, True, "dL")
        if not (ok1 and ok2 and ok3): return
        if abs(vdx) < 1e-12 and abs(vdy) < 1e-12 and abs(vdl) < 1e-12: return
        self.edit_started.emit("Move Point By")
        dx = round(to_mm(vdx, self._unit), 2)
        dy = -round(to_mm(vdy, self._unit), 2)
        dl = to_mm(vdl, self._unit)
        if abs(dl) > 1e-6:
            n = len(self._current_piece.points)
            a, b = self._current_piece.points[self._current_pt_idx], self._current_piece.points[(self._current_pt_idx + 1) % n]
            seg_len = math.hypot(b.x - a.x, b.y - a.y)
            if seg_len > 1e-6:
                dx = round(dx + (b.x - a.x) / seg_len * dl, 2)
                dy = round(dy + (b.y - a.y) / seg_len * dl, 2)
        targets = set(self._selected_indices) if getattr(self, "_selected_indices", None) else {self._current_pt_idx}
        if len(targets) == 1:
            for idx in targets:
                if 0 <= idx < len(self._current_piece.points):
                    self._current_piece.points[idx].point_type = "curve" if self.rb_curve.isChecked() else "corner"
                    self._current_piece.points[idx].is_grade_point = self.rb_main.isChecked()
        move_points_with_handles(self._current_piece.points, targets, dx, dy)
        self.point_updated.emit(self._current_piece, self._current_pt_idx)

    def _on_sym_checkbox_toggled(self, checked: bool):
        p = getattr(self, "_current_piece", None)
        if p is None or getattr(self, "_loading_piece", False):
            # set_piece() only reflects the document; it must not fold / unfold the piece
            return
        self.edit_started.emit("Symmetric (half)")
        if checked:
            fold_symmetric_piece(p)
        else:
            unfold_symmetric_piece(p)
        self.set_piece(p)
        if hasattr(self, "piece_updated"):
            self.piece_updated.emit(p)

    def _on_make_sym_btn(self):
        p = getattr(self, "_current_piece", None)
        if p is None:
            return
        define_symmetry_axis(p)
        self.set_piece(p)
        if hasattr(self, "piece_updated"):
            self.piece_updated.emit(p)

    def _on_del_sym_btn(self):
        p = getattr(self, "_current_piece", None)
        if p is None:
            return
        delete_symmetry_axis(p)
        self.set_piece(p)
        if hasattr(self, "piece_updated"):
            self.piece_updated.emit(p)

    def _apply_changes(self):
        if not self._current_piece: return
        self.edit_started.emit("Edit Piece Properties")
        p = self._current_piece
        p.name = self.name_edit.text().strip() or p.name
        p.code = self.code_edit.text().strip()
        p.material = self.material_combo.currentText().strip()
        p.rotation_rule = self.rot_rest_combo.currentText()
        p.rotation_type = self.rot_type_combo.currentText()
        p.flip_rule = self.flip_rest_combo.currentText()
        p.flip_type = self.flip_type_combo.currentText()
        p.qty_s, p.qty_fx, p.qty_fy, p.qty_fxy = self.sp_s.value(), self.sp_fx.value(), self.sp_fy.value(), self.sp_fxy.value()
        p.quantity = max(1, p.qty_s + p.qty_fx + p.qty_fy + p.qty_fxy)
        p.is_symmetrical_fold = self.cb_sym.isChecked()
        p.show_seam_line = self.cb_seam.isChecked()
        p.show_cut_line = self.cb_cut.isChecked()
        p.is_auxiliary = self.cb_aux.isChecked()
        p.seam_allowance_mm = round(to_mm(self.sa_spin.value(), self._unit), 4)
        p.join_style = self.corner_combo.currentText()
        p.rotation_deg = self.rot_spin.value()
        self.piece_updated.emit(p)










