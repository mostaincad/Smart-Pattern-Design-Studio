from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
)

from core.units import from_mm, to_mm


def reset_all_active_subtools(mw, keep_group: str = None):
    """Cleanly disable and reset ALL active sub-tool modes, previews, and temporary panels."""
    # 1. Reset Grain & Symmetry controller
    gs = getattr(mw, "_grain_sym_ctrl", None)
    if gs is not None:
        gs.mode = None
        gs.p1 = None
        if hasattr(gs, "_clear_prev"):
            gs._clear_prev()
        if hasattr(gs, "right_box"):
            gs.right_box.setVisible(False)
            gs.right_box.hide()

    # 2. Reset Master GC Interceptor
    mgc = getattr(mw, "_master_gc_interceptor", None)
    if mgc is not None and hasattr(mgc, "reset_all"):
        try:
            mgc.reset_all()
        except Exception:
            pass

    # 3. Reset CAD Tool Filter (Draw Poly / Parallel Drag previews)
    flt = getattr(mw, "_cad_tool_filter", None)
    if flt is not None:
        flt.draw_pts.clear()
        if hasattr(flt, "_clear_draw"):
            flt._clear_draw()
        flt.par_ref = None
        for attr in ("par_line", "par_txt"):
            it = getattr(flt, attr, None)
            if it is not None:
                try:
                    mw.canvas.scene.removeItem(it)
                except Exception:
                    pass
                setattr(flt, attr, None)

    # 4. Reset Single Curve Bezier Handles
    scm = getattr(mw, "_single_curve_mgr", None)
    if scm is not None and hasattr(scm, "clear"):
        try:
            scm.clear()
        except Exception:
            pass

    # 5. Hide Internal Line & SubTool Temporary Boxes
    if hasattr(mw, "il_box") and mw.il_box is not None:
        mw.il_box.setVisible(False)
        mw.il_box.hide()
    if hasattr(mw, "subtool_temp_box") and mw.subtool_temp_box is not None:
        mw.subtool_temp_box.setVisible(False)
        mw.subtool_temp_box.hide()

    # 6. Clear temporary canvas points & grain selection highlight
    if hasattr(mw, "measure_pts"):
        mw.measure_pts.clear()
    if hasattr(mw, "canvas") and mw.canvas is not None:
        if hasattr(mw.canvas, "temp_points"):
            mw.canvas.temp_points.clear()
        if hasattr(mw.canvas, "set_cursor_badge"):
            try:
                mw.canvas.set_cursor_badge("")
            except Exception:
                pass
        grp = keep_group or getattr(mw, "_active_tool_group", "Pattern Management")
        mw.canvas.set_mode("POINT_EDIT" if grp == "Geometry Editing" else "SELECT")

    # 7. Clear grain_selected highlight on pieces
    if getattr(mw, "project", None) is not None:
        for pc in getattr(mw.project, "pieces", list()):
            if getattr(pc, "grain_selected", False):
                pc.grain_selected = False


class SubToolTemporaryPropertiesBox(QGroupBox):
    """Dynamic Temporary Properties Window shown on the right panel whenever any sub-tool is active."""
    def __init__(self, main_win):
        super().__init__("Sub-Tool Properties (Temporary)")
        self.mw = main_win
        self.current_tool = ""
        self.setStyleSheet(
            "QGroupBox { font-weight: bold; border: 1.5px solid #0284C7; border-radius: 5px; "
            "margin-top: 6px; padding-top: 10px; background: #F0F9FF; } "
            "QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 4px; color: #0369A1; }"
        )
        self.main_lay = QVBoxLayout(self)
        self.main_lay.setSpacing(5)

        self.lbl_hint = QLabel("Tool active")
        self.lbl_hint.setWordWrap(True)
        self.lbl_hint.setStyleSheet("font-weight: normal; color: #334155; font-size: 11px;")
        self.main_lay.addWidget(self.lbl_hint)

        self.form = QFormLayout()
        self.form.setSpacing(4)
        self.main_lay.addLayout(self.form)

        self.spin_a = QDoubleSpinBox()
        self.spin_a.setRange(-5000.0, 5000.0); self.spin_a.setDecimals(2)
        self.spin_b = QDoubleSpinBox()
        self.spin_b.setRange(-5000.0, 5000.0); self.spin_b.setDecimals(2)
        self.int_spin = QSpinBox()
        self.int_spin.setRange(1, 100); self.int_spin.setValue(2)
        self.combo_opt = QComboBox()

        self.lbl_a = QLabel("Value 1:")
        self.lbl_b = QLabel("Value 2:")
        self.lbl_int = QLabel("Count:")
        self.lbl_cmb = QLabel("Option:")

        self.form.addRow(self.lbl_a, self.spin_a)
        self.form.addRow(self.lbl_b, self.spin_b)
        self.form.addRow(self.lbl_int, self.int_spin)
        self.form.addRow(self.lbl_cmb, self.combo_opt)

        btn_row = QHBoxLayout()
        self.btn_apply = QPushButton("Apply")
        self.btn_apply.setStyleSheet("background:#0284C7;color:white;font-weight:bold;padding:4px 8px;border-radius:3px;")
        self.btn_apply.clicked.connect(self._on_apply)

        self.btn_close = QPushButton("Exit Tool (ESC)")
        self.btn_close.setStyleSheet("background:#E2E8F0;color:#1E293B;padding:4px 8px;border-radius:3px;")
        self.btn_close.clicked.connect(self._on_exit_tool)

        btn_row.addWidget(self.btn_apply)
        btn_row.addWidget(self.btn_close)
        self.main_lay.addLayout(btn_row)
        self.setVisible(False)

    def mount_to_right_panel(self):
        rp = getattr(self.mw, "right_panel", None)
        if rp is None:
            return
        for sa in rp.findChildren(QScrollArea):
            if sa.widget() and sa.widget().layout():
                sa.widget().layout().insertWidget(0, self)
                return
        if rp.layout() is not None:
            rp.layout().insertWidget(0, self)

    def _set_fields(self, hint: str, show_a=False, la="", va=0.0, suf_a="",
                    show_b=False, lb="", vb=0.0, suf_b="",
                    show_int=False, lint="", vint=2,
                    show_cmb=False, lcmb="", items=None, show_apply=True):
        self.lbl_hint.setText(hint)
        for w, vis in ((self.lbl_a, show_a), (self.spin_a, show_a),
                       (self.lbl_b, show_b), (self.spin_b, show_b),
                       (self.lbl_int, show_int), (self.int_spin, show_int),
                       (self.lbl_cmb, show_cmb), (self.combo_opt, show_cmb)):
            w.setVisible(vis)
        if show_a:
            self.lbl_a.setText(la); self.spin_a.setSuffix(suf_a); self.spin_a.setValue(va)
        if show_b:
            self.lbl_b.setText(lb); self.spin_b.setSuffix(suf_b); self.spin_b.setValue(vb)
        if show_int:
            self.lbl_int.setText(lint); self.int_spin.setValue(vint)
        if show_cmb:
            self.lbl_cmb.setText(lcmb)
            self.combo_opt.clear()
            if items:
                self.combo_opt.addItems(items)
        self.btn_apply.setVisible(show_apply)

    def show_for_subtool(self, tool_name: str):
        # Neutral idle tools hide the temporary box
        if tool_name in ("Select Pattern", "Select & Drag Point", "Create Grain Axis", "Align Grain H", "Align Grain V", "Unfold Symmetric Piece"):
            self.setVisible(False)
            self.hide()
            return

        self.current_tool = tool_name
        self.setTitle(f"{tool_name} (Temporary)")
        u = self.mw.current_unit.value
        p = getattr(self.mw, "selected_piece", None)

        if tool_name in ("Uniform Seam Allowance", "Edit Seam Allowance", "Edge Seam Allowance"):
            cur_sa = round(from_mm(getattr(p, "seam_allowance_mm", 10.0), self.mw.current_unit), 2) if p else 1.0
            self._set_fields("Set seam allowance value and click Apply.", True, f"Allowance ({u}):", cur_sa, f" {u}",
                             show_cmb=True, lcmb="Corner:", items=["mitre", "bevel", "round"])
        elif tool_name in ("Add Dart", "Create Dart"):
            self._set_fields("Select boundary edge and set dart dimensions.", True, f"Width ({u}):", round(from_mm(25.0, self.mw.current_unit), 2), f" {u}",
                             True, f"Length ({u}):", round(from_mm(90.0, self.mw.current_unit), 2), f" {u}")
        elif tool_name == "Add Pleat (Knife/Box)":
            self._set_fields("Select edge and set pleat depth & style.", True, f"Depth ({u}):", round(from_mm(30.0, self.mw.current_unit), 2), f" {u}",
                             show_cmb=True, lcmb="Style:", items=["Knife", "Box"])
        elif tool_name == "Add Hem Allowance":
            self._set_fields("Select edge and set hem turn-up depth.", True, f"Hem ({u}):", round(from_mm(25.0, self.mw.current_unit), 2), f" {u}")
        elif tool_name in ("Create Distance Notch", "Create Percent Notch", "Corner Notch", "Add Multiple Notches"):
            self._set_fields("Click on pattern edge to place notch or apply offset.", True, f"Offset ({u}):", round(from_mm(15.0, self.mw.current_unit), 2), f" {u}",
                             True, f"Depth ({u}):", round(from_mm(5.0, self.mw.current_unit), 2), f" {u}",
                             show_cmb=True, lcmb="Type:", items=["I Notch", "V Notch", "T Notch"])
        elif tool_name == "Divide Segment":
            self._set_fields("Select segment and specify equal parts.", show_int=True, lint="Equal Parts:", vint=2)
        elif tool_name == "Set Segment Length":
            self._set_fields("Select segment and enter target length.", True, f"Length ({u}):", 10.0, f" {u}")
        elif tool_name == "Curve Offset":
            self._set_fields("Select curve segment and enter offset distance.", True, f"Offset ({u}):", 0.5, f" {u}")
        elif tool_name == "Round Selected Corner":
            self._set_fields("Select corner point and enter fillet radius.", True, f"Radius ({u}):", round(from_mm(10.0, self.mw.current_unit), 2), f" {u}")
        elif tool_name == "Rotate Piece (deg)":
            self._set_fields("Enter rotation angle in degrees.", True, "Angle:", 45.0, " deg")
        elif tool_name == "Piece Shrinkage (%)":
            self._set_fields("Enter X and Y shrinkage percentages.", True, "Shrink X:", 0.0, " %", True, "Shrink Y:", 0.0, " %")
        elif tool_name == "Parallel":
            self._set_fields("Drag any line on canvas, or enter offset distance here.", True, f"Distance ({u}):", 2.0, f" {u}")
        elif tool_name in ("Draw Rectangle", "Draft Block (Rect)"):
            self._set_fields("Enter rectangle dimensions or click Apply.", True, f"Width ({u}):", round(from_mm(250.0, self.mw.current_unit), 2), f" {u}",
                             True, f"Height ({u}):", round(from_mm(400.0, self.mw.current_unit), 2), f" {u}")
        elif tool_name in ("Draw Circle", "Draw Arc"):
            self._set_fields("Enter radius and sweep angle.", True, f"Radius ({u}):", round(from_mm(60.0, self.mw.current_unit), 2), f" {u}",
                             tool_name == "Draw Arc", "Angle:", 90.0, " deg")
        else:
            self._set_fields(f"Active tool: {tool_name}. Click on canvas to perform action, or press ESC to exit.", show_apply=False)

        self.refresh_from_selection()
        self.setVisible(True)
        self.show()

    def _selected_edge_idx(self) -> int:
        cv = self.mw.canvas
        if getattr(cv, "selected_seg_idx", -1) >= 0:
            return int(cv.selected_seg_idx)
        if getattr(cv, "selected_pt_idx", -1) >= 0:
            return int(cv.selected_pt_idx)
        return -1

    def refresh_from_selection(self):
        """2026-12 stage 2: values that describe the selected object follow the selection
        (previously fixed defaults such as 10 for Set Segment Length or 45 deg for Rotate were
        shown). Only display values are changed; nothing is written to the document."""
        tool = getattr(self, "current_tool", "")
        p = getattr(self.mw, "selected_piece", None)
        if not tool or p is None or self.isHidden():
            return
        u = self.mw.current_unit
        idx = self._selected_edge_idx()
        n = len(getattr(p, "points", []))
        try:
            if tool == "Set Segment Length" and 0 <= idx < n:
                from core.shape_ops import compute_segment_arc_length_mm
                self.spin_a.setValue(round(from_mm(compute_segment_arc_length_mm(p.points[idx], p.points[(idx + 1) % n]), u), 2))
            elif tool == "Edge Seam Allowance":
                cur = p.edge_sa_overrides.get(str(idx), p.seam_allowance_mm) if idx >= 0 else p.seam_allowance_mm
                self.spin_a.setValue(round(from_mm(float(cur), u), 2))
            elif tool in ("Uniform Seam Allowance", "Edit Seam Allowance"):
                self.spin_a.setValue(round(from_mm(p.seam_allowance_mm, u), 2))
                self.combo_opt.setCurrentText(p.join_style)
            elif tool == "Rotate Piece (deg)":
                self.spin_a.setValue(float(p.rotation_deg))
            elif tool == "Piece Shrinkage (%)":
                self.spin_a.setValue(float(getattr(p, "h_shrink_pct", 0.0) or 0.0))
                self.spin_b.setValue(float(getattr(p, "v_shrink_pct", 0.0) or 0.0))
        except (TypeError, ValueError, IndexError):
            pass
        self.raise_()

    def _on_apply(self):
        t = self.current_tool
        p = getattr(self.mw, "selected_piece", None)
        u_cur = self.mw.current_unit
        if t in ("Uniform Seam Allowance", "Edit Seam Allowance") and p:
            self.mw.undo_stack.push_state("Set Seam Allowance", self.mw.project)
            p.seam_allowance_mm = round(to_mm(self.spin_a.value(), u_cur), 4)
            p.join_style = self.combo_opt.currentText()
            self.mw.right_panel.set_piece(p)
            self.mw.canvas.render_project(self.mw.project)
        elif t == "Edge Seam Allowance" and p:
            idx = max(0, getattr(self.mw.canvas, "selected_seg_idx", 0))
            self.mw.undo_stack.push_state("Edge SA", self.mw.project)
            p.edge_sa_overrides[str(idx)] = round(to_mm(self.spin_a.value(), u_cur), 4)
            self.mw.canvas.render_project(self.mw.project)
        elif t in ("Add Dart", "Create Dart") and p:
            from core.garment_ops import add_dart_on_edge
            idx = max(0, getattr(self.mw.canvas, "selected_seg_idx", 0))
            self.mw.undo_stack.push_state("Add Dart", self.mw.project)
            add_dart_on_edge(p, idx, to_mm(self.spin_a.value(), u_cur), to_mm(self.spin_b.value(), u_cur))
            self.mw.canvas.render_project(self.mw.project)
        elif t == "Add Pleat (Knife/Box)" and p:
            from core.garment_ops import add_pleat_on_edge
            idx = max(0, getattr(self.mw.canvas, "selected_seg_idx", 0))
            self.mw.undo_stack.push_state("Add Pleat", self.mw.project)
            add_pleat_on_edge(p, idx, to_mm(self.spin_a.value(), u_cur), self.combo_opt.currentText())
            self.mw.canvas.render_project(self.mw.project)
        elif t == "Add Hem Allowance" and p:
            from core.garment_ops import add_hem_turnup_on_edge
            idx = max(0, getattr(self.mw.canvas, "selected_seg_idx", 0))
            self.mw.undo_stack.push_state("Add Hem", self.mw.project)
            add_hem_turnup_on_edge(p, idx, to_mm(self.spin_a.value(), u_cur))
            self.mw.canvas.render_project(self.mw.project)
        elif t in ("Create Distance Notch", "Add Multiple Notches") and p:
            from core.garment_ops import add_typed_notch_on_edge
            idx = max(0, getattr(self.mw.canvas, "selected_seg_idx", 0))
            self.mw.undo_stack.push_state("Add Notch", self.mw.project)
            add_typed_notch_on_edge(p, idx, to_mm(self.spin_a.value(), u_cur), (self.combo_opt.currentText().split() or ["I"])[0], to_mm(self.spin_b.value(), u_cur))
            self.mw.canvas.render_project(self.mw.project)
        elif t == "Divide Segment" and p:
            from core.shape_ops import divide_segment_equal
            idx = max(0, getattr(self.mw.canvas, "selected_seg_idx", 0))
            self.mw.undo_stack.push_state("Divide Segment", self.mw.project)
            p.points = divide_segment_equal(p.points, idx, self.int_spin.value())
            self.mw.canvas.render_project(self.mw.project)
        elif t == "Set Segment Length" and p:
            from core.shape_ops import set_segment_length
            idx = max(0, getattr(self.mw.canvas, "selected_seg_idx", 0))
            self.mw.undo_stack.push_state("Set Segment Length", self.mw.project)
            set_segment_length(p.points, idx, to_mm(self.spin_a.value(), u_cur))
            self.mw.canvas.render_project(self.mw.project)
        elif t == "Curve Offset" and p:
            from core.shape_ops import offset_curve_segment
            idx = max(0, getattr(self.mw.canvas, "selected_seg_idx", 0))
            self.mw.undo_stack.push_state("Curve Offset", self.mw.project)
            offset_curve_segment(p.points, idx, to_mm(self.spin_a.value(), u_cur))
            self.mw.canvas.render_project(self.mw.project)
        elif t == "Round Selected Corner" and p:
            from core.shape_ops import round_single_corner
            idx = max(0, getattr(self.mw.canvas, "selected_pt_idx", 0))
            self.mw.undo_stack.push_state("Round Corner", self.mw.project)
            p.points = round_single_corner(p.points, idx, to_mm(self.spin_a.value(), u_cur))
            self.mw.canvas.render_project(self.mw.project)
        elif t == "Rotate Piece (deg)" and p:
            self.mw.undo_stack.push_state("Rotate Piece", self.mw.project)
            p.rotation_deg = self.spin_a.value()
            self.mw.right_panel.set_piece(p)
            self.mw.canvas.render_project(self.mw.project)
        elif t == "Piece Shrinkage (%)" and p:
            from core.shape_ops import apply_shrinkage_to_points
            self.mw.undo_stack.push_state("Shrinkage", self.mw.project)
            apply_shrinkage_to_points(p.points, self.spin_a.value(), self.spin_b.value())
            self.mw.canvas.render_project(self.mw.project)
        elif t == "Parallel" and p:
            import math

            from models.project import InternalLine
            pts = getattr(p, "points", list())
            if len(pts) >= 2:
                idx = max(0, getattr(self.mw.canvas, "selected_seg_idx", 0)) % len(pts)
                a, b = pts[idx], pts[(idx + 1) % len(pts)]
                dx, dy = float(b.x) - float(a.x), float(b.y) - float(a.y)
                ln = math.hypot(dx, dy)
                if ln > 1e-6:
                    nx, ny = -dy / ln, dx / ln
                    dist_mm = to_mm(self.spin_a.value(), u_cur)
                    self.mw.undo_stack.push_state("Parallel Line", self.mw.project)
                    il = InternalLine(float(a.x) + nx * dist_mm, float(a.y) + ny * dist_mm,
                                      float(b.x) + nx * dist_mm, float(b.y) + ny * dist_mm, "parallel")
                    il.label = f"PAR {self.spin_a.value():.2f}{u_cur.value}"
                    p.internal_lines.append(il)
                    self.mw.canvas.render_project(self.mw.project)
                    self.mw.statusBar().showMessage(f"Parallel line created at {self.spin_a.value():.2f} {u_cur.value}", 4000)
        elif t in ("Draw Rectangle", "Draft Block (Rect)"):
            w_m, h_m = to_mm(self.spin_a.value(), u_cur), to_mm(self.spin_b.value(), u_cur)
            self.mw._on_polygon_finished([(100.0, 100.0), (100.0, 100.0 + h_m), (100.0 + w_m, 100.0 + h_m), (100.0 + w_m, 100.0)])

    def _on_exit_tool(self):
        reset_all_active_subtools(self.mw)
        grp = getattr(self.mw, "_active_tool_group", "Pattern Management")
        default_tool = "Select & Drag Point" if grp == "Geometry Editing" else "Select Pattern"
        if hasattr(self.mw, "sub_actions"):
            for t_name, act in self.mw.sub_actions.items():
                act.setChecked(t_name == default_tool)
        self.mw.active_command = default_tool
        self.mw.canvas.render_project(self.mw.project)
        self.mw.statusBar().showMessage("Sub-tool exited.", 3000)

