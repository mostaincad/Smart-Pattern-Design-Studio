import os, json, copy
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QListWidget, QListWidgetItem, QComboBox, QDoubleSpinBox, QGroupBox,
    QMessageBox, QFileDialog, QToolBar, QRadioButton
)
from core.units import to_mm, from_mm

LIB_FOLDER = r"C:\Users\Mostain\SmartPatternDesignStudio\grading_rules_library"

def _get_size_set(project) -> dict:
    from Tools.Grading.sub_tools.Gemini_X9_Exact_Grading.module import ensure_size_set
    return ensure_size_set(project)

def _get_point_grade(pt, ss: dict) -> dict:
    from Tools.Grading.sub_tools.Gemini_X9_Exact_Grading.module import ensure_point_grading
    return ensure_point_grading(pt, ss)

def _get_selected_piece_and_points(mw):
    p = getattr(mw, "selected_piece", None)
    if not p and getattr(mw.project, "pieces", None):
        p = next(iter(mw.project.pieces))
        mw.selected_piece = p
    if not p or not p.points:
        return None, list()
    sel = sorted(list(getattr(mw.canvas, "selected_pts", set())))
    if not sel:
        sel = list((0,))
    return p, [i for i in sel if 0 <= i < len(p.points)]

def _ensure_builtin_rules():
    os.makedirs(LIB_FOLDER, exist_ok=True)
    default_file = os.path.join(LIB_FOLDER, "Industrial_Standard_Rules.json")
    if not os.path.exists(default_file):
        presets = {
            "Chest_Width_10mm_Step": {
                "description": "Standard +/- 10mm (1.0cm) X-axis width step around Base Size",
                "step_dx_mm": 10.0,
                "step_dy_mm": 0.0,
            },
            "Body_Length_15mm_Step": {
                "description": "Standard +/- 15mm (1.5cm) Y-axis length step around Base Size",
                "step_dx_mm": 0.0,
                "step_dy_mm": 15.0,
            },
            "Shoulder_Slope_5x3mm": {
                "description": "Shoulder tip +5mm X, -3mm Y per size",
                "step_dx_mm": 5.0,
                "step_dy_mm": -3.0,
            },
            "Sleeve_Length_12mm_Step": {
                "description": "Sleeve hem +12mm per size",
                "step_dx_mm": 12.0,
                "step_dy_mm": 0.0,
            },
        }
        with open(default_file, "w", encoding="utf-8") as f:
            json.dump(presets, f, indent=2)
    return default_file

class GradingRuleLibraryDialog(QDialog):
    """Save, Load, Manage & Apply Reusable Grading Rules (.json / .rul)"""
    def __init__(self, parent, main_win):
        super().__init__(parent)
        self.mw = main_win
        self.setWindowTitle("Grading Rule Library (Save, Load & Apply Rules)")
        self.resize(560, 420)
        self.lib_path = _ensure_builtin_rules()
        self.rules = self._load_rules_dict()

        lay = QVBoxLayout(self)

        # Save current selected point's grading as a reusable rule
        gb_save = QGroupBox("Save Selected Point Grading as Reusable Rule")
        s_row = QHBoxLayout(gb_save)
        self.ed_rule_name = QLineEdit()
        self.ed_rule_name.setPlaceholderText("Rule name (e.g. Neck_Width_4mm)")
        btn_save = QPushButton("Save Rule")
        btn_save.setStyleSheet("background:#0F766E; color:white; font-weight:bold; padding:4px 12px;")
        btn_save.clicked.connect(self._save_current_point_rule)
        s_row.addWidget(self.ed_rule_name, 1)
        s_row.addWidget(btn_save)
        lay.addWidget(gb_save)

        # Rule list
        lay.addWidget(QLabel("Available Grading Rules:"))
        self.rule_list = QListWidget()
        self.rule_list.currentItemChanged.connect(self._on_rule_selected)
        lay.addWidget(self.rule_list, 1)

        self.lbl_detail = QLabel("Select a rule to view details.")
        self.lbl_detail.setStyleSheet("color:#374151; font-size:11px;")
        lay.addWidget(self.lbl_detail)

        # Bottom action buttons
        bot = QHBoxLayout()
        btn_apply = QPushButton("Apply Rule to Selected Point(s)")
        btn_apply.setStyleSheet("background:#1D4ED8; color:white; font-weight:bold; padding:6px 14px;")
        btn_del = QPushButton("Delete Rule")
        btn_imp = QPushButton("Import .json/.rul")
        btn_exp = QPushButton("Export .json/.rul")
        btn_close = QPushButton("Close")

        btn_apply.clicked.connect(self._apply_selected_rule)
        btn_del.clicked.connect(self._delete_rule)
        btn_imp.clicked.connect(self._import_rules)
        btn_exp.clicked.connect(self._export_rules)
        btn_close.clicked.connect(self.accept)

        bot.addWidget(btn_apply)
        bot.addWidget(btn_del)
        bot.addWidget(btn_imp)
        bot.addWidget(btn_exp)
        bot.addStretch()
        bot.addWidget(btn_close)
        lay.addLayout(bot)

        self._refresh_list()

    def _load_rules_dict(self) -> dict:
        try:
            with open(self.lib_path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            return dict()

    def _persist_rules(self):
        with open(self.lib_path, "w", encoding="utf-8") as f:
            json.dump(self.rules, f, indent=2)

    def _refresh_list(self):
        self.rule_list.clear()
        for rname in sorted(self.rules.keys()):
            self.rule_list.addItem(QListWidgetItem(rname))

    def _on_rule_selected(self, cur, prev):
        if not cur:
            return
        rname = cur.text()
        rdata = self.rules.get(rname, dict())
        if "grades_mm" in rdata:
            summary = ", ".join(f"{sz}:({v.__getitem__(0):.1f},{v.__getitem__(1):.1f})" for sz, v in rdata["grades_mm"].items())
            self.lbl_detail.setText(f"Exact Size Table (mm): {summary}")
        else:
            self.lbl_detail.setText(f"{rdata.get('description', '')} | Step dX={rdata.get('step_dx_mm', 0)}mm, dY={rdata.get('step_dy_mm', 0)}mm")

    def _save_current_point_rule(self):
        rname = self.ed_rule_name.text().strip()
        if not rname:
            QMessageBox.warning(self, "Rule Name", "Enter a name for the grading rule.")
            return
        p, sel_pts = _get_selected_piece_and_points(self.mw)
        if not p or not sel_pts:
            QMessageBox.warning(self, "No Point", "Select a graded point on the canvas first.")
            return
        ss = _get_size_set(self.mw.project)
        gd = _get_point_grade(p.points[next(iter(sel_pts))], ss)
        self.rules[rname] = {
            "description": f"Saved from {p.name} Pt #{next(iter(sel_pts))+1}",
            "grades_mm": copy.deepcopy(gd),
        }
        self._persist_rules()
        self.ed_rule_name.clear()
        self._refresh_list()

    def _apply_selected_rule(self):
        cur = self.rule_list.currentItem()
        if not cur:
            return
        p, sel_pts = _get_selected_piece_and_points(self.mw)
        if not p or not sel_pts:
            QMessageBox.information(self.mw, "Apply Rule", "Select at least one point on a pattern piece first.")
            return
        ss = _get_size_set(self.mw.project)
        sizes, base_sz = ss["sizes"], ss["base_size"]
        base_idx = sizes.index(base_sz) if base_sz in sizes else 0
        rdata = self.rules.get(cur.text(), dict())

        self.mw.undo_stack.push_state(f"Apply Rule: {cur.text()}", self.mw.project)
        for pi in sel_pts:
            gd = _get_point_grade(p.points[pi], ss)
            if "grades_mm" in rdata:
                for sz in sizes:
                    if sz == base_sz:
                        gd[sz] = list((0.0, 0.0))
                    elif sz in rdata["grades_mm"]:
                        pair = rdata["grades_mm"][sz]
                        gd[sz] = list((float(pair.__getitem__(0)), float(pair.__getitem__(1))))
            else:
                sdx = float(rdata.get("step_dx_mm", 0.0))
                sdy = float(rdata.get("step_dy_mm", 0.0))
                for idx, sz in enumerate(sizes):
                    off = idx - base_idx
                    gd[sz] = list((round(off * sdx, 3), round(off * sdy, 3)))

        self.mw.canvas.render_project(self.mw.project)
        if hasattr(self.mw, "_x9_grading_table_dlg"):
            self.mw._x9_grading_table_dlg.refresh_from_selection()
        self.mw.statusBar().showMessage(f"Applied grading rule '{cur.text()}' to {len(sel_pts)} point(s).", 5000)

    def _delete_rule(self):
        cur = self.rule_list.currentItem()
        if cur and cur.text() in self.rules:
            del self.rules[cur.text()]
            self._persist_rules()
            self._refresh_list()

    def _import_rules(self):
        path, _ = QFileDialog.getOpenFileName(self, "Import Grading Rules", LIB_FOLDER, "Rule Files (*.json *.rul)")
        if not path:
            return
        with open(path, "r", encoding="utf-8") as f:
            imported = json.load(f)
        if isinstance(imported, dict):
            self.rules.update(imported)
            self._persist_rules()
            self._refresh_list()

    def _export_rules(self):
        path, _ = QFileDialog.getSaveFileName(self, "Export Grading Rules", os.path.join(LIB_FOLDER, "Exported_Rules.json"), "Rule Files (*.json *.rul)")
        if not path:
            return
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.rules, f, indent=2)
        QMessageBox.information(self, "Exported", f"Grading rules exported to:\n{path}")

class SingleSizeEditDialog(QDialog):
    """Modify ONE selected size on selected point(s) without affecting any other size"""
    def __init__(self, parent, main_win):
        super().__init__(parent)
        self.mw = main_win
        self.unit = main_win.current_unit
        self.ss = _get_size_set(main_win.project)
        self.setWindowTitle(f"Single-Size Modification ({self.unit.value})")
        self.resize(380, 220)

        lay = QVBoxLayout(self)
        row_sz = QHBoxLayout()
        row_sz.addWidget(QLabel("Target Size (Other sizes unchanged):"))
        self.cb_size = QComboBox()
        non_base = [s for s in self.ss["sizes"] if s != self.ss["base_size"]]
        self.cb_size.addItems(non_base or self.ss["sizes"])
        self.cb_size.currentTextChanged.connect(self._load_current_vals)
        row_sz.addWidget(self.cb_size)
        lay.addLayout(row_sz)

        row_xy = QHBoxLayout()
        row_xy.addWidget(QLabel(f"dX ({self.unit.value}):"))
        self.sp_dx = QDoubleSpinBox(); self.sp_dx.setRange(-500.0, 500.0); self.sp_dx.setDecimals(2)
        row_xy.addWidget(self.sp_dx)

        row_xy.addWidget(QLabel(f"dY ({self.unit.value}):"))
        self.sp_dy = QDoubleSpinBox(); self.sp_dy.setRange(-500.0, 500.0); self.sp_dy.setDecimals(2)
        row_xy.addWidget(self.sp_dy)
        lay.addLayout(row_xy)

        bot = QHBoxLayout()
        btn_apply = QPushButton("Apply to Single Size")
        btn_apply.setStyleSheet("background:#0F766E; color:white; font-weight:bold; padding:6px 14px;")
        btn_close = QPushButton("Close")
        btn_apply.clicked.connect(self._apply)
        btn_close.clicked.connect(self.accept)
        bot.addStretch(); bot.addWidget(btn_apply); bot.addWidget(btn_close)
        lay.addLayout(bot)

        self._load_current_vals(self.cb_size.currentText())

    def _load_current_vals(self, sz: str):
        p, sel_pts = _get_selected_piece_and_points(self.mw)
        if not p or not sel_pts:
            return
        gd = _get_point_grade(p.points[next(iter(sel_pts))], self.ss)
        pair = gd.get(sz, list((0.0, 0.0)))
        self.sp_dx.setValue(round(from_mm(pair.__getitem__(0), self.unit), 2))
        self.sp_dy.setValue(round(from_mm(pair.__getitem__(1), self.unit), 2))

    def _apply(self):
        p, sel_pts = _get_selected_piece_and_points(self.mw)
        if not p or not sel_pts:
            return
        sz = self.cb_size.currentText()
        if sz == self.ss["base_size"]:
            QMessageBox.information(self, "Base Size", "Base size cannot be offset.")
            return
        self.mw.undo_stack.push_state(f"Single-Size Edit ({sz})", self.mw.project)
        dx_mm = round(to_mm(self.sp_dx.value(), self.unit), 3)
        dy_mm = round(to_mm(self.sp_dy.value(), self.unit), 3)
        for pi in sel_pts:
            gd = _get_point_grade(p.points[pi], self.ss)
            gd[sz] = list((dx_mm, dy_mm))
        self.mw.canvas.render_project(self.mw.project)
        if hasattr(self.mw, "_x9_grading_table_dlg"):
            self.mw._x9_grading_table_dlg.refresh_from_selection()

class AlignGradedSizesDialog(QDialog):
    """Align all graded size nests relative to the selected reference point (Align X / Align Y / Align XY)"""
    def __init__(self, parent, main_win):
        super().__init__(parent)
        self.mw = main_win
        self.setWindowTitle("Align Graded Sizes to Reference Point")
        self.resize(360, 190)

        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Align all size outlines so the selected point stays stacked:"))
        self.rb_ax = QRadioButton("Align X Only (Vertical Axis / Center Line Stacked)")
        self.rb_ay = QRadioButton("Align Y Only (Horizontal Axis / Hem or Chest Line Stacked)")
        self.rb_axy = QRadioButton("Align XY (Pin Selected Reference Point Across All Sizes)")
        self.rb_axy.setChecked(True)
        lay.addWidget(self.rb_ax); lay.addWidget(self.rb_ay); lay.addWidget(self.rb_axy)

        bot = QHBoxLayout()
        btn_ok = QPushButton("Align Now")
        btn_ok.setStyleSheet("background:#1D4ED8; color:white; font-weight:bold; padding:6px 14px;")
        btn_cancel = QPushButton("Cancel")
        btn_ok.clicked.connect(self._do_align)
        btn_cancel.clicked.connect(self.reject)
        bot.addStretch(); bot.addWidget(btn_ok); bot.addWidget(btn_cancel)
        lay.addLayout(bot)

    def _do_align(self):
        p, sel_pts = _get_selected_piece_and_points(self.mw)
        if not p or not sel_pts:
            return
        ref_idx = next(iter(sel_pts))
        ss = _get_size_set(self.mw.project)
        ref_gd = copy.deepcopy(_get_point_grade(p.points[ref_idx], ss))

        align_x = self.rb_ax.isChecked() or self.rb_axy.isChecked()
        align_y = self.rb_ay.isChecked() or self.rb_axy.isChecked()

        self.mw.undo_stack.push_state("Align Graded Sizes", self.mw.project)
        for pt in p.points:
            gd = _get_point_grade(pt, ss)
            for sz in ss["sizes"]:
                if sz == ss["base_size"]:
                    continue
                ox, oy = gd[sz].__getitem__(0), gd[sz].__getitem__(1)
                rx, ry = ref_gd[sz].__getitem__(0), ref_gd[sz].__getitem__(1)
                nx = round(ox - rx, 3) if align_x else ox
                ny = round(oy - ry, 3) if align_y else oy
                gd[sz] = list((nx, ny))

        self.mw.canvas.render_project(self.mw.project)
        if hasattr(self.mw, "_x9_grading_table_dlg"):
            self.mw._x9_grading_table_dlg.refresh_from_selection()
        self.accept()

def attach_grading_rules_and_alignment(main_win):
    def _inject_step2_buttons():
        for tb in main_win.findChildren(QToolBar):
            texts = [a.text() for a in tb.actions()]
            if any("Edit size set" in t or "Edit grading table" in t for t in texts):
                if not any("Grading Rule Library" in t for t in texts):
                    tb.addSeparator()
                    for label, fn in [
                        ("Grading Rule Library", lambda: GradingRuleLibraryDialog(main_win, main_win).exec()),
                        ("Single-Size Edit", lambda: SingleSizeEditDialog(main_win, main_win).exec()),
                        ("Align Graded Sizes", lambda: AlignGradedSizesDialog(main_win, main_win).exec()),
                    ]:
                        act = QAction(label, main_win)
                        act.triggered.connect(fn)
                        tb.addAction(act)

    orig_cat = main_win._update_toolbar
    def wrapped_cat(cat_name: str):
        res = orig_cat(cat_name)
        if cat_name == "Pattern Grading":
            QTimer.singleShot(35, _inject_step2_buttons)
        return res
    main_win._update_toolbar = wrapped_cat
