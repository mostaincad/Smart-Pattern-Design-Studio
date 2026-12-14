from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QColorDialog,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.units import LengthUnit, from_mm, to_mm


class PiecePropertiesTableDialog(QDialog):
    def __init__(self, parent, project, unit: LengthUnit, on_apply_cb):
        super().__init__(parent)
        self.setWindowTitle("Pieces properties")
        self.resize(1180, 480)
        self.project, self.unit, self.on_apply_cb = project, unit, on_apply_cb
        lay = QVBoxLayout(self)

        sr_bar = QHBoxLayout()
        sr_bar.addWidget(QLabel("Search by piece name:"))
        self.search_edit = QLineEdit(); self.search_edit.setFixedWidth(180)
        self.search_edit.textChanged.connect(self._filter_rows)
        sr_bar.addWidget(self.search_edit)
        btn_search = QPushButton("Search"); btn_search.clicked.connect(lambda: self._filter_rows(self.search_edit.text()))
        sr_bar.addWidget(btn_search)
        self.replace_edit = QLineEdit(); self.replace_edit.setFixedWidth(180)
        sr_bar.addWidget(self.replace_edit)
        btn_rep = QPushButton("Replace"); btn_rep.clicked.connect(self._replace_names)
        sr_bar.addWidget(btn_rep)
        sr_bar.addStretch()
        for act_lbl, fn in [("Move Up", lambda: self._move_row(-1)), ("Move Down", lambda: self._move_row(1)), ("Reset Shrinkage", self._reset_shrink)]:
            b = QPushButton(act_lbl); b.clicked.connect(fn); sr_bar.addWidget(b)
        lay.addLayout(sr_bar)

        self.cols = [
            "No.", "Name", "Grading", "Sym", "Design", "S", "Fx", "Fy", "Fxy", "SL", "CL",
            "Fabric", "Auxiliary", "Rotation type", "Rotation", "Flip type", "Flip",
            "Shade type", "Shade", "Tilt (°)", "Init Ang (°)", "Init flip",
            "Block V (cm)", "Block H (cm)", "Gap (cm)", "Hshrink (%)", "Vshrink (%)",
            "H align group", "V align group"
        ]
        self.tbl = QTableWidget(len(project.pieces), len(self.cols))
        self.tbl.setHorizontalHeaderLabels(self.cols)
        self._populate()
        lay.addWidget(self.tbl)

        bot = QHBoxLayout()
        btn_print = QPushButton("Print")
        btn_print.clicked.connect(self._print_summary)
        self.cb_group_fab = QCheckBox("Group patterns by fabric")
        self.cb_group_fab.toggled.connect(self._group_by_fabric)
        bot.addWidget(btn_print); bot.addWidget(self.cb_group_fab); bot.addStretch()
        btns = QDialogButtonBox()
        b_app = btns.addButton("Apply", QDialogButtonBox.ButtonRole.ApplyRole)
        btns.addButton("Accept", QDialogButtonBox.ButtonRole.AcceptRole)
        btns.addButton("Cancel", QDialogButtonBox.ButtonRole.RejectRole)
        b_app.clicked.connect(self._apply); btns.accepted.connect(self._accept); btns.rejected.connect(self.reject)
        bot.addWidget(btns)
        lay.addLayout(bot)

    def _populate(self):
        self.tbl.setRowCount(len(self.project.pieces))
        for r, p in enumerate(self.project.pieces):
            vals = [
                str(r + 1), p.name, getattr(p, "grading_table", "Common grad"),
                "Yes" if p.is_symmetrical_fold else "No", getattr(p, "design_name", "Default"),
                str(getattr(p, "qty_s", 1)), str(getattr(p, "qty_fx", 0)), str(getattr(p, "qty_fy", 1)), str(getattr(p, "qty_fxy", 0)),
                "Yes" if getattr(p, "show_seam_line", True) else "No", "Yes" if getattr(p, "show_cut_line", True) else "No",
                p.material, "Yes" if getattr(p, "is_auxiliary", False) else "No",
                getattr(p, "rotation_type", "Independent"), getattr(p, "rotation_rule", "None"),
                getattr(p, "flip_type", "Independent"), getattr(p, "flip_rule", "None"),
                getattr(p, "shade_type", "Independent"), getattr(p, "shade_rule", "None"),
                f"{getattr(p, 'tilt_deg', 0.0):g}", f"{getattr(p, 'init_ang_deg', 0.0):g}", getattr(p, "init_flip", "None"),
                f"{getattr(p, 'block_v_cm', 0.0):g}", f"{getattr(p, 'block_h_cm', 0.0):g}", f"{getattr(p, 'gap_cm', 0.0):g}",
                f"{getattr(p, 'h_shrink_pct', 0.0):g}", f"{getattr(p, 'v_shrink_pct', 0.0):g}",
                getattr(p, "h_align_group", "Independent"), getattr(p, "v_align_group", "Independent")
            ]
            for c, v in enumerate(vals):
                self.tbl.setItem(r, c, QTableWidgetItem(v))
        self.tbl.resizeColumnsToContents()

    def _filter_rows(self, txt: str):
        t = txt.lower().strip()
        for r in range(self.tbl.rowCount()):
            self.tbl.setRowHidden(r, bool(t) and (t not in self.tbl.item(r, 1).text().lower()))

    def _replace_names(self):
        s, rep = self.search_edit.text(), self.replace_edit.text()
        if not s: return
        for r in range(self.tbl.rowCount()):
            it = self.tbl.item(r, 1); it.setText(it.text().replace(s, rep))

    def _move_row(self, delta: int):
        r = self.tbl.currentRow()
        nr = r + delta
        if 0 <= r < len(self.project.pieces) and 0 <= nr < len(self.project.pieces):
            self.project.pieces[r], self.project.pieces[nr] = self.project.pieces[nr], self.project.pieces[r]
            self._populate(); self.tbl.selectRow(nr)

    def _reset_shrink(self):
        for r in range(self.tbl.rowCount()):
            self.tbl.item(r, 25).setText("0"); self.tbl.item(r, 26).setText("0")

    def _group_by_fabric(self, checked: bool):
        if checked:
            self.project.pieces.sort(key=lambda x: x.material.lower())
            self._populate()

    def _print_summary(self):
        from PySide6.QtWidgets import QMessageBox
        lines = [f"{i+1}. {p.name} | Fabric: {p.material} | Qty(S/Fx/Fy/Fxy): {p.qty_s}/{p.qty_fx}/{p.qty_fy}/{p.qty_fxy}" for i, p in enumerate(self.project.pieces)]
        QMessageBox.information(self, "Piece Properties Report", "\n".join(lines) if lines else "No pieces.")

    def _apply(self):
        from core.shape_ops import apply_shrinkage_to_points
        def is_yes(col_idx, row_idx): return self.tbl.item(row_idx, col_idx).text().strip().lower() in ("yes", "true", "1", "y")
        for r, p in enumerate(self.project.pieces):
            p.name = self.tbl.item(r, 1).text().strip() or p.name
            p.grading_table = self.tbl.item(r, 2).text().strip()
            p.is_symmetrical_fold = is_yes(3, r)
            p.design_name = self.tbl.item(r, 4).text().strip()
            try:
                p.qty_s = int(float(self.tbl.item(r, 5).text()))
                p.qty_fx = int(float(self.tbl.item(r, 6).text()))
                p.qty_fy = int(float(self.tbl.item(r, 7).text()))
                p.qty_fxy = int(float(self.tbl.item(r, 8).text()))
                p.quantity = max(1, p.qty_s + p.qty_fx + p.qty_fy + p.qty_fxy)
            except ValueError: pass
            p.show_seam_line = is_yes(9, r)
            p.show_cut_line = is_yes(10, r)
            p.material = self.tbl.item(r, 11).text().strip()
            p.is_auxiliary = is_yes(12, r)
            p.rotation_type = self.tbl.item(r, 13).text().strip()
            p.rotation_rule = self.tbl.item(r, 14).text().strip()
            p.flip_type = self.tbl.item(r, 15).text().strip()
            p.flip_rule = self.tbl.item(r, 16).text().strip()
            p.shade_type = self.tbl.item(r, 17).text().strip()
            p.shade_rule = self.tbl.item(r, 18).text().strip()
            try:
                p.tilt_deg = float(self.tbl.item(r, 19).text())
                p.init_ang_deg = float(self.tbl.item(r, 20).text())
                p.init_flip = self.tbl.item(r, 21).text().strip()
                p.block_v_cm = float(self.tbl.item(r, 22).text())
                p.block_h_cm = float(self.tbl.item(r, 23).text())
                p.gap_cm = float(self.tbl.item(r, 24).text())
                nsx = float(self.tbl.item(r, 25).text())
                nsy = float(self.tbl.item(r, 26).text())
                dsx, dsy = nsx - getattr(p, "h_shrink_pct", 0.0), nsy - getattr(p, "v_shrink_pct", 0.0)
                if abs(dsx) > 1e-4 or abs(dsy) > 1e-4:
                    apply_shrinkage_to_points(p.points, dsx, dsy)
                p.h_shrink_pct, p.v_shrink_pct = nsx, nsy
            except ValueError: pass
            p.h_align_group = self.tbl.item(r, 27).text().strip()
            p.v_align_group = self.tbl.item(r, 28).text().strip()
        self.on_apply_cb()

    def _accept(self):
        self._apply(); self.accept()

class EditorSettingsDialog(QDialog):
    """Editor settings. 2026-12 stage 2: every field is loaded from and stored to the
    persistent settings (core/app_settings.py), validated before it is applied, and takes
    effect in the running editor. Accept = apply + save + close, Apply = apply + save,
    Cancel = discard, Reset to Defaults = refill the fields with the default values (applied
    only with Accept / Apply)."""

    def __init__(self, parent, main_win):
        super().__init__(parent)
        from core.app_settings import get_settings
        self.setWindowTitle("Smart Pattern Piece Editor Settings")
        self.resize(680, 500)
        self.mw = main_win
        self.settings = get_settings(main_win)
        s = self.settings
        lay = QVBoxLayout(self)
        tabs = QTabWidget()
        self.tabs = tabs

        # Tab 1: Path
        t_path = QWidget(); fp = QFormLayout(t_path)
        self.cb_auto = QCheckBox("Create automatic backup copy every (min):")
        self.sp_auto = QSpinBox(); self.sp_auto.setRange(1, 120)
        self.path_proj = QLineEdit()
        self.path_proj.setToolTip("Folder used by Open / Save dialogs; automatic backups go to its 'autosave' sub-folder.")
        btn_browse = QPushButton("Browse...")
        btn_browse.clicked.connect(self._browse_folder)
        row_path = QHBoxLayout(); row_path.addWidget(self.path_proj, 1); row_path.addWidget(btn_browse)
        fp.addRow(self.cb_auto, self.sp_auto)
        fp.addRow("Default project folder:", row_path)
        tabs.addTab(t_path, "Path")

        # Tab 2: Units
        t_unit = QWidget(); fu = QFormLayout(t_unit)
        self.cb_unit = QComboBox(); self.cb_unit.addItems(["cm", "mm", "inch"])
        self.sp_grid = QDoubleSpinBox(); self.sp_grid.setRange(1.0, 200.0); self.sp_grid.setSuffix(" mm")
        self.cb_grid = QCheckBox("Show grid")
        self.sp_pick = QSpinBox(); self.sp_pick.setRange(50, 300); self.sp_pick.setSuffix(" %")
        self.sp_pick.setToolTip("Scales the pick / snap distance of points, sections and lines (100 % = standard).")
        fu.addRow("Measurement unit:", self.cb_unit)
        fu.addRow("Grid step size:", self.sp_grid)
        fu.addRow("", self.cb_grid)
        fu.addRow("Pick / snap tolerance:", self.sp_pick)
        tabs.addTab(t_unit, "Units")

        # Tab 3: Defaults
        t_def = QWidget(); fd = QFormLayout(t_def)
        self.sp_sa = QDoubleSpinBox(); self.sp_sa.setRange(0.0, 100.0); self.sp_sa.setDecimals(2); self.sp_sa.setSuffix(" cm")
        self.sp_notch = QDoubleSpinBox(); self.sp_notch.setRange(1.0, 30.0); self.sp_notch.setDecimals(1); self.sp_notch.setSuffix(" mm")
        self.cb_corner = QComboBox(); self.cb_corner.addItems(["mitre", "bevel", "round"])
        fd.addRow("Default seam allowance:", self.sp_sa)
        fd.addRow("Default notch depth:", self.sp_notch)
        fd.addRow("Default corner finish:", self.cb_corner)
        fd.addRow(QLabel("Used for pieces created with Draw Rectangle / Draw Line-Polygon / Draft Block / Trace\n"
                         "and for notches created with the notch tools. Existing pieces are not changed."))
        tabs.addTab(t_def, "Defaults")

        # Tab 4: Colors
        t_col = QWidget(); fc = QFormLayout(t_col)
        self.bg_hex = "#FFFFFF"
        self.btn_bg = QPushButton("Choose Workspace Background Color")
        self.btn_bg.clicked.connect(self._pick_bg)
        fc.addRow("Canvas Background:", self.btn_bg)
        tabs.addTab(t_col, "Colors")

        # Tab 5: Import / Export
        t_ie = QWidget(); fie = QFormLayout(t_ie)
        self.cb_dxf_format = QComboBox(); self.cb_dxf_format.addItems(["AAMA / ASTM DXF", "Standard R12 DXF"])
        self.cb_dxf_format.setEnabled(False)
        self.cb_dxf_format.setToolTip("The format is chosen in File > Export; this build has no separate default.")
        self.cb_exp_name = QCheckBox("Export piece name & code")
        self.cb_exp_grain = QCheckBox("Export grainline & notches")
        fie.addRow("DXF Format:", self.cb_dxf_format)
        fie.addRow(self.cb_exp_name); fie.addRow(self.cb_exp_grain)
        fie.addRow(QLabel("Applies to the 'Export AAMA DXF' command."))
        tabs.addTab(t_ie, "Import / Export")

        # Tab 6: Layers Settings
        t_lay = QWidget(); fl = QFormLayout(t_lay)
        # DXF layer numbers written by the AAMA exporter (fixed by the exporter - shown, not editable).
        self.layer_number_spins = {}
        for lbl, val in [("External Cut Line:", 1), ("Internal Seam Line:", 8), ("Notches:", 4), ("Grainline:", 7), ("Piece Text:", 8)]:
            sp = QSpinBox(); sp.setRange(0, 255); sp.setValue(val)
            sp.setReadOnly(True); sp.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
            sp.setToolTip("DXF layer written by the AAMA exporter (fixed).")
            fl.addRow(lbl, sp)
            self.layer_number_spins[lbl] = sp
        fl.addRow(QLabel("Layers visibility on the canvas (saved, restored at start-up):"))
        from core.app_settings import LAYER_KEYS
        titles = {"seam_allowance": "Seam Allowance", "cut_line": "External Cut Line", "seam_line": "Internal Seam Line",
                  "notches": "Notches", "grain_line": "Grain Axis", "points": "Grade / Curve Points"}
        self.cb_layers = {}
        for k in LAYER_KEYS:
            cb = QCheckBox(titles[k]); fl.addRow(cb); self.cb_layers[k] = cb
        tabs.addTab(t_lay, "Layers Settings")

        # Tab 7: Keyboard Shortcuts (read-only list of the shortcuts that exist)
        t_kb = QWidget(); vkb = QVBoxLayout(t_kb)
        rows = [("New Sample", "Ctrl+N"), ("Open .SPD", "Ctrl+O"), ("Save .SPD", "Ctrl+S"), ("Save .SPD As", "Ctrl+Shift+S"),
                ("Undo (99 Steps)", "Ctrl+Z"), ("Redo", "Ctrl+Y"), ("Delete Selected", "Del"),
                ("Cancel active tool", "Esc"), ("Zoom out", "F3"), ("Zoom to selected piece", "F4"), ("Zoom to all pieces", "F5")]
        kt = QTableWidget(len(rows), 2); kt.setHorizontalHeaderLabels(["Command", "Shortcut"])
        kt.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        for r, (c, sc) in enumerate(rows):
            kt.setItem(r, 0, QTableWidgetItem(c)); kt.setItem(r, 1, QTableWidgetItem(sc))
        self.kb_table = kt
        vkb.addWidget(kt)
        tabs.addTab(t_kb, "Keyboard Shortcuts")

        # Tab 8: Project Info
        t_prj = QWidget(); fprj = QFormLayout(t_prj)
        self.ed_buyer = QLineEdit(self.mw.project.buyer)
        self.ed_style = QLineEdit(self.mw.project.style_code)
        fprj.addRow("Company / Buyer:", self.ed_buyer)
        fprj.addRow("Style Code:", self.ed_style)
        tabs.addTab(t_prj, "Project Info")

        lay.addWidget(tabs)
        self.lbl_err = QLabel(""); self.lbl_err.setStyleSheet("color: #DC2626;")
        lay.addWidget(self.lbl_err)
        btns = QDialogButtonBox()
        btns.addButton("Accept", QDialogButtonBox.ButtonRole.AcceptRole)
        self.btn_apply = btns.addButton("Apply", QDialogButtonBox.ButtonRole.ApplyRole)
        self.btn_reset = btns.addButton("Reset to Defaults", QDialogButtonBox.ButtonRole.ResetRole)
        btns.addButton("Cancel", QDialogButtonBox.ButtonRole.RejectRole)
        btns.accepted.connect(self._save_settings); btns.rejected.connect(self.reject)
        self.btn_apply.clicked.connect(self._apply)
        self.btn_reset.clicked.connect(self._reset_fields)
        lay.addWidget(btns)
        self._load_fields(s.values)
        # live values that may differ from the store
        self.cb_unit.setCurrentText(self.mw.current_unit.value)
        self.sp_grid.setValue(float(getattr(self.mw.canvas, "grid_step_mm", s.get("grid_step_mm"))))
        self.cb_grid.setChecked(bool(getattr(self.mw.canvas, "show_grid", s.get("show_grid"))))
        for k, cb in self.cb_layers.items():
            cb.setChecked(bool(self.mw.canvas.layer_visibility.get(k, True)))

    # ---------------------------------------------------------------- fields <-> values
    def _load_fields(self, v):
        self.cb_auto.setChecked(bool(v["auto_backup"])); self.sp_auto.setValue(int(v["auto_backup_min"]))
        self.path_proj.setText(str(v["project_folder"]))
        self.cb_unit.setCurrentText(v["unit"]); self.sp_grid.setValue(float(v["grid_step_mm"]))
        self.cb_grid.setChecked(bool(v["show_grid"])); self.sp_pick.setValue(int(v["pick_tolerance_pct"]))
        self.sp_sa.setValue(float(v["default_sa_mm"]) / 10.0); self.sp_notch.setValue(float(v["default_notch_depth_mm"]))
        self.cb_corner.setCurrentText(v["default_corner"])
        self._set_bg(v["background"])
        self.cb_exp_name.setChecked(bool(v["dxf_export_name"])); self.cb_exp_grain.setChecked(bool(v["dxf_export_grain_notches"]))
        for k, cb in getattr(self, "cb_layers", {}).items():
            cb.setChecked(bool(v[f"layer/{k}"]))

    def _collect(self) -> dict:
        out = {
            "auto_backup": self.cb_auto.isChecked(), "auto_backup_min": self.sp_auto.value(),
            "project_folder": self.path_proj.text().strip(),
            "unit": self.cb_unit.currentText(), "grid_step_mm": self.sp_grid.value(), "show_grid": self.cb_grid.isChecked(),
            "pick_tolerance_pct": self.sp_pick.value(),
            "default_sa_mm": round(self.sp_sa.value() * 10.0, 4), "default_notch_depth_mm": self.sp_notch.value(),
            "default_corner": self.cb_corner.currentText(), "background": self.bg_hex,
            "dxf_export_name": self.cb_exp_name.isChecked(), "dxf_export_grain_notches": self.cb_exp_grain.isChecked(),
        }
        for k, cb in self.cb_layers.items():
            out[f"layer/{k}"] = cb.isChecked()
        return out

    def _set_bg(self, hexv):
        self.bg_hex = str(hexv).upper()
        self.btn_bg.setStyleSheet(f"background: {self.bg_hex}; border: 1px solid #94A3B8; padding: 4px;")

    def _pick_bg(self):
        c = QColorDialog.getColor(QColor(self.bg_hex), self)
        if c.isValid(): self._set_bg(c.name())

    def _browse_folder(self):
        from PySide6.QtWidgets import QFileDialog
        d = QFileDialog.getExistingDirectory(self, "Default project folder", self.path_proj.text())
        if d: self.path_proj.setText(d)

    def _reset_fields(self):
        from core.app_settings import AppSettings
        tmp = AppSettings(self.settings.path)
        tmp.reset_defaults()
        self._load_fields(tmp.values)
        self.lbl_err.setText("Defaults loaded - press Apply or Accept to use them.")

    def _validate_folder(self, folder: str) -> str:
        import os
        if not folder:
            return "Default project folder: enter a folder."
        if os.path.exists(folder) and not os.path.isdir(folder):
            return "Default project folder: the path is a file, not a folder."
        return ""

    def _apply(self) -> bool:
        from core.app_settings import apply_to_window
        vals = self._collect()
        err = self._validate_folder(vals["project_folder"])
        bad = [] if err else self.settings.update(vals)
        if err or bad:
            self.lbl_err.setText(err or ("Invalid value: " + ", ".join(bad) + " - nothing was changed."))
            return False
        self.lbl_err.setText("")
        if not self.settings.save():
            self.lbl_err.setText(f"Settings could not be written to {self.settings.path}.")
        apply_to_window(self.mw)
        self.mw.project.buyer = self.ed_buyer.text().strip()
        self.mw.project.style_code = self.ed_style.text().strip()
        self.mw.canvas.viewport().update()
        return True

    def _save_settings(self):
        if self._apply():
            self.accept()

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QBrush, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QGraphicsScene, QGraphicsView

from core.shape_generator import generate_shape_piece

SHAPE_GEN_PRESETS = {
    "Basic Shape Generator": ["Rectangle Block", "Square Block", "Trapezoid / A-Line Panel"],
    "Geometric Shape Generator": ["Circle", "Ellipse / Oval", "Regular Polygon", "Arc Sector"],
    "Garment Shape Generator": ["Bodice Front Block (Half)", "Sleeve Block", "Collar Band", "Patch Pocket"],
    "Measurement-Based Shape Generator": ["Parametric Torso Panel (Chest/Waist/Length)"],
    "Curve & Contour Generator": ["Curved Top Panel (Dual-Handle Bezier)"],
    "Custom Shape Generator": ["Yoke / Shield Symmetric Contour"],
    "Shape Library": ["Standard 75x25 cm Block", "Standard 50x40 cm Panel"],
}

class ShapeGeneratorDialog(QDialog):
    def __init__(self, parent, default_category: str, active_unit: LengthUnit, on_accept_piece_cb):
        super().__init__(parent)
        self.setWindowTitle("Shape Generator — Live CAD Preview")
        self.resize(780, 480)
        self.on_accept_piece_cb = on_accept_piece_cb
        self.generated_piece = None

        root_lay = QHBoxLayout(self)
        left_form = QFormLayout()

        self.cat_combo = QComboBox()
        self.cat_combo.addItems(list(SHAPE_GEN_PRESETS.keys()))
        if default_category in SHAPE_GEN_PRESETS:
            self.cat_combo.setCurrentText(default_category)

        self.type_combo = QComboBox()
        self.unit_combo = QComboBox()
        self.unit_combo.addItems(["cm", "mm", "inch"])
        self.unit_combo.setCurrentText(active_unit.value)

        self.name_edit = QLineEdit()
        self.name_edit.setPlaceholderText("Auto piece name")

        self.w_spin = QDoubleSpinBox(); self.w_spin.setRange(0.1, 5000.0); self.w_spin.setDecimals(2); self.w_spin.setValue(round(from_mm(500.0, active_unit), 2))
        self.h_spin = QDoubleSpinBox(); self.h_spin.setRange(0.1, 5000.0); self.h_spin.setDecimals(2); self.h_spin.setValue(round(from_mm(300.0, active_unit), 2))
        self.p_spin = QDoubleSpinBox(); self.p_spin.setRange(-2000.0, 2000.0); self.p_spin.setDecimals(2); self.p_spin.setValue(round(from_mm(120.0, active_unit), 2))
        self.cnt_spin = QSpinBox(); self.cnt_spin.setRange(3, 36); self.cnt_spin.setValue(6)

        self.lbl_status = QLabel("Status: VALID")
        self.lbl_status.setStyleSheet("color: #15803D; font-weight: bold;")

        for lbl, w in [
            ("Generator Category:", self.cat_combo),
            ("Shape Template:", self.type_combo),
            ("Working Unit:", self.unit_combo),
            ("Piece Name:", self.name_edit),
            ("Width / Chest / Dia:", self.w_spin),
            ("Height / Length:", self.h_spin),
            ("Secondary Param / Curve:", self.p_spin),
            ("Polygon Sides:", self.cnt_spin),
        ]:
            left_form.addRow(lbl, w)
        left_form.addRow(self.lbl_status)

        btns = QDialogButtonBox()
        self.btn_apply = btns.addButton("Apply", QDialogButtonBox.ButtonRole.AcceptRole)
        btns.addButton("Cancel", QDialogButtonBox.ButtonRole.RejectRole)
        btns.accepted.connect(self._on_apply)
        btns.rejected.connect(self.reject)
        left_form.addRow(btns)

        left_box = QWidget(); left_box.setLayout(left_form); left_box.setFixedWidth(330)
        root_lay.addWidget(left_box)

        # Live Geometry Preview Canvas
        self.prev_scene = QGraphicsScene()
        self.prev_view = QGraphicsView(self.prev_scene)
        self.prev_view.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.prev_view.setBackgroundBrush(QBrush(QColor("#F8FAFC")))
        root_lay.addWidget(self.prev_view, 1)

        self.cat_combo.currentTextChanged.connect(self._on_cat_changed)
        for w in (self.type_combo, self.unit_combo, self.name_edit, self.w_spin, self.h_spin, self.p_spin, self.cnt_spin):
            if hasattr(w, "currentTextChanged"): w.currentTextChanged.connect(self._update_preview)
            elif hasattr(w, "valueChanged"): w.valueChanged.connect(self._update_preview)
            elif hasattr(w, "textChanged"): w.textChanged.connect(self._update_preview)

        self._on_cat_changed(self.cat_combo.currentText())

    def _on_cat_changed(self, cat: str):
        self.type_combo.blockSignals(True)
        self.type_combo.clear()
        self.type_combo.addItems(SHAPE_GEN_PRESETS.get(cat, ["Rectangle Block"]))
        self.type_combo.blockSignals(False)
        self._update_preview()

    def _update_preview(self):
        from core.units import parse_unit
        u = parse_unit(self.unit_combo.currentText())
        w_mm = to_mm(self.w_spin.value(), u)
        h_mm = to_mm(self.h_spin.value(), u)
        p_mm = to_mm(self.p_spin.value(), u)
        piece, msg = generate_shape_piece(self.cat_combo.currentText(), self.type_combo.currentText(), w_mm, h_mm, p_mm, self.cnt_spin.value(), self.name_edit.text())
        self.prev_scene.clear()
        if piece is None:
            self.generated_piece = None
            self.lbl_status.setText(f"Error: {msg}")
            self.lbl_status.setStyleSheet("color: #DC2626; font-weight: bold;")
            self.btn_apply.setEnabled(False)
            return
        self.generated_piece = piece
        self.lbl_status.setText(f"Geometry: {msg} ({len(piece.points)} pts)")
        self.lbl_status.setStyleSheet("color: #15803D; font-weight: bold;")
        self.btn_apply.setEnabled(True)

        seam = piece.get_seam_coords()
        cut, _, _ = piece.get_cut_coords()
        if len(cut) >= 3:
            self.prev_scene.addPolygon(QPolygonF([QPointF(x, y) for x, y in cut]), QPen(QColor("#0F172A"), 1.5), QBrush(QColor("#FDE68A")))
        if len(seam) >= 3:
            sp = QPen(QColor("#1D4ED8"), 1.2, Qt.PenStyle.DashLine)
            self.prev_scene.addPolygon(QPolygonF([QPointF(x, y) for x, y in seam]), sp)
        self.prev_view.fitInView(self.prev_scene.itemsBoundingRect().adjusted(-20, -20, 20, 20), Qt.AspectRatioMode.KeepAspectRatio)

    def _on_apply(self):
        if self.generated_piece is not None:
            self.on_accept_piece_cb(self.generated_piece)
            self.accept()
