import os, json, copy, math
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QListWidget, QListWidgetItem, QComboBox, QDoubleSpinBox, QGroupBox,
    QMessageBox, QFileDialog, QToolBar, QRadioButton, QTableWidget, QTableWidgetItem, QHeaderView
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

class RotateGradingDialog(QDialog):
    """Rotate selected grading vectors by angle theta around base point"""
    def __init__(self, parent, main_win):
        super().__init__(parent)
        self.mw = main_win
        self.setWindowTitle("Rotate Grading Vectors")
        self.resize(340, 160)
        lay = QVBoxLayout(self)
        row = QHBoxLayout()
        row.addWidget(QLabel("Rotation Angle (degrees):"))
        self.sp_ang = QDoubleSpinBox()
        self.sp_ang.setRange(-360.0, 360.0); self.sp_ang.setDecimals(2); self.sp_ang.setValue(15.0)
        row.addWidget(self.sp_ang)
        lay.addLayout(row)

        bot = QHBoxLayout()
        btn_ok = QPushButton("Apply Rotation")
        btn_ok.setStyleSheet("background:#0F766E; color:white; font-weight:bold; padding:5px 14px;")
        btn_cancel = QPushButton("Cancel")
        btn_ok.clicked.connect(self._apply_rot)
        btn_cancel.clicked.connect(self.reject)
        bot.addStretch(); bot.addWidget(btn_ok); bot.addWidget(btn_cancel)
        lay.addLayout(bot)

    def _apply_rot(self):
        p, sel_pts = _get_selected_piece_and_points(self.mw)
        if not p or not sel_pts:
            return
        ss = _get_size_set(self.mw.project)
        rad = math.radians(self.sp_ang.value())
        ca, sa = math.cos(rad), math.sin(rad)
        self.mw.undo_stack.push_state("Rotate Grading", self.mw.project)
        for pi in sel_pts:
            gd = _get_point_grade(p.points[pi], ss)
            for sz in ss["sizes"]:
                if sz == ss["base_size"]:
                    continue
                ox, oy = gd[sz].__getitem__(0), gd[sz].__getitem__(1)
                nx = round(ox * ca - oy * sa, 4)
                ny = round(ox * sa + oy * ca, 4)
                gd[sz] = list((nx, ny))
        self.mw.canvas.render_project(self.mw.project)
        if hasattr(self.mw, "_x9_grading_table_dlg"):
            self.mw._x9_grading_table_dlg.refresh_from_selection()
        self.accept()

class UpdateSizeIndexesDialog(QDialog):
    """Rename size labels without losing existing point grading data"""
    def __init__(self, parent, main_win):
        super().__init__(parent)
        self.mw = main_win
        self.ss = _get_size_set(main_win.project)
        self.setWindowTitle("Update Size Indexes (Preserve Grading Data)")
        self.resize(360, 300)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Edit size names below (grading values remain linked by index):"))
        self.tbl = QTableWidget(len(self.ss["sizes"]), 2)
        self.tbl.setHorizontalHeaderLabels(["Current Size", "New Size Name"])
        self.tbl.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for r, sz in enumerate(self.ss["sizes"]):
            it0 = QTableWidgetItem(sz); it0.setFlags(it0.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.tbl.setItem(r, 0, it0)
            self.tbl.setItem(r, 1, QTableWidgetItem(sz))
        lay.addWidget(self.tbl)

        bot = QHBoxLayout()
        btn_ok = QPushButton("Update Indexes")
        btn_ok.setStyleSheet("background:#1D4ED8; color:white; font-weight:bold; padding:5px 14px;")
        btn_cancel = QPushButton("Cancel")
        btn_ok.clicked.connect(self._commit)
        btn_cancel.clicked.connect(self.reject)
        bot.addStretch(); bot.addWidget(btn_ok); bot.addWidget(btn_cancel)
        lay.addLayout(bot)

    def _commit(self):
        old_sizes = list(self.ss["sizes"])
        new_sizes = [self.tbl.item(r, 1).text().strip() or old_sizes.__getitem__(r) for r in range(len(old_sizes))]
        if len(set(new_sizes)) != len(new_sizes):
            QMessageBox.warning(self, "Duplicate Names", "Size names must be unique.")
            return
        mapping = {old_sizes.__getitem__(i): new_sizes.__getitem__(i) for i in range(len(old_sizes))}
        self.mw.undo_stack.push_state("Update Size Indexes", self.mw.project)
        self.ss["sizes"] = new_sizes
        self.ss["base_size"] = mapping.get(self.ss["base_size"], next(iter(new_sizes)))
        self.ss["colors"] = {mapping.get(k, k): v for k, v in self.ss["colors"].items()}
        self.ss["visible_sizes"] = {mapping.get(k, k): v for k, v in self.ss.get("visible_sizes", dict()).items()}
        for p in getattr(self.mw.project, "pieces", list()):
            for pt in p.points:
                gd = _get_point_grade(pt, {"sizes": old_sizes, "base_size": self.ss["base_size"]})
                pt.x9_grade = {mapping.get(k, k): v for k, v in gd.items()}
        self.mw.canvas.render_project(self.mw.project)
        if hasattr(self.mw, "_x9_grading_props_dock"):
            self.mw._x9_grading_props_dock.refresh_panel()
        if hasattr(self.mw, "_x9_grading_table_dlg"):
            self.mw._x9_grading_table_dlg.refresh_from_selection()
        self.accept()

class ModifyOneSizeDialog(QDialog):
    """Toggle Interactive 'Modify One Size' Canvas Drag & Arrow-Key Mode"""
    def __init__(self, parent, main_win):
        super().__init__(parent)
        self.mw = main_win
        self.ss = _get_size_set(main_win.project)
        self.setWindowTitle("Modify One Size (Interactive Canvas Drag & Arrow Keys)")
        self.resize(410, 210)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Select ONE size to modify on canvas (other sizes stay locked):"))
        self.cb_sz = QComboBox()
        non_base = [s for s in self.ss["sizes"] if s != self.ss["base_size"]]
        self.cb_sz.addItems(non_base or self.ss["sizes"])
        cur_active = getattr(self.mw, "_x9_modify_one_size", None)
        if cur_active in non_base:
            self.cb_sz.setCurrentText(cur_active)
        lay.addWidget(self.cb_sz)
        lay.addWidget(QLabel("Tip: Once active, drag any point of that size on canvas or use Arrow Keys (Shift+Arrow = 5mm)."))

        bot = QHBoxLayout()
        btn_on = QPushButton("Activate Modify One Size")
        btn_on.setStyleSheet("background:#0F766E; color:white; font-weight:bold; padding:6px 12px;")
        btn_off = QPushButton("Exit Mode (Normal Grading)")
        btn_on.clicked.connect(self._activate)
        btn_off.clicked.connect(self._deactivate)
        bot.addWidget(btn_on); bot.addWidget(btn_off)
        lay.addLayout(bot)

    def _activate(self):
        sz = self.cb_sz.currentText()
        self.mw._x9_modify_one_size = sz
        self.mw.statusBar().showMessage(f"MODIFY ONE SIZE ACTIVE [{sz}]: Drag {sz} outline point on canvas or use Arrow Keys. Other sizes locked.", 8000)
        self.accept()

    def _deactivate(self):
        self.mw._x9_modify_one_size = None
        self.mw.statusBar().showMessage("Exited Modify One Size mode — Normal multi-size grading active.", 4000)
        self.accept()

class PermanentAndTemporaryAlignmentDialog(QDialog):
    def __init__(self, parent, main_win):
        super().__init__(parent)
        self.mw = main_win
        self.setWindowTitle("Alignment of Graded Sizes (Permanent & Temporary)")
        self.resize(430, 260)
        lay = QVBoxLayout(self)
        gb_mode = QGroupBox("Alignment Mode")
        m_lay = QVBoxLayout(gb_mode)
        self.rb_temp = QRadioButton("Temporary Alignment (Visual check only — keeps original dX/dY intact)")
        self.rb_perm = QRadioButton("Permanent Alignment (Commits dX/dY changes permanently)")
        self.rb_temp.setChecked(True)
        m_lay.addWidget(self.rb_temp); m_lay.addWidget(self.rb_perm)
        lay.addWidget(gb_mode)

        gb_axis = QGroupBox("Stack / Line Reference")
        a_lay = QVBoxLayout(gb_axis)
        self.rb_ax = QRadioButton("Stack on Vertical Line (Align X)")
        self.rb_ay = QRadioButton("Stack on Horizontal Line (Align Y)")
        self.rb_axy = QRadioButton("Stack on Selected Reference Point (Align XY)")
        self.rb_axy.setChecked(True)
        a_lay.addWidget(self.rb_ax); a_lay.addWidget(self.rb_ay); a_lay.addWidget(self.rb_axy)
        lay.addWidget(gb_axis)

        bot = QHBoxLayout()
        btn_apply = QPushButton("Apply Alignment")
        btn_apply.setStyleSheet("background:#1D4ED8; color:white; font-weight:bold; padding:6px 14px;")
        btn_reset = QPushButton("Reset Temporary Alignment")
        btn_close = QPushButton("Close")
        btn_apply.clicked.connect(self._apply_alignment)
        btn_reset.clicked.connect(self._reset_temp_alignment)
        btn_close.clicked.connect(self.accept)
        bot.addWidget(btn_apply); bot.addWidget(btn_reset); bot.addStretch(); bot.addWidget(btn_close)
        lay.addLayout(bot)

    def _apply_alignment(self):
        p, sel_pts = _get_selected_piece_and_points(self.mw)
        if not p or not sel_pts: return
        ref_idx = next(iter(sel_pts))
        ss = _get_size_set(self.mw.project)
        ref_gd = copy.deepcopy(_get_point_grade(p.points[ref_idx], ss))
        align_x = self.rb_ax.isChecked() or self.rb_axy.isChecked()
        align_y = self.rb_ay.isChecked() or self.rb_axy.isChecked()

        if self.rb_temp.isChecked():
            shifts = dict()
            for sz in ss["sizes"]:
                if sz == ss["base_size"]: shifts[sz] = (0.0, 0.0)
                else:
                    rx, ry = ref_gd[sz].__getitem__(0), ref_gd[sz].__getitem__(1)
                    shifts[sz] = (round(-rx, 3) if align_x else 0.0, round(-ry, 3) if align_y else 0.0)
            p._x9_temp_align_shift = shifts
            self.mw.canvas.render_project(self.mw.project)
        else:
            p._x9_temp_align_shift = dict()
            self.mw.undo_stack.push_state("Permanent Grading Alignment", self.mw.project)
            for pt in p.points:
                gd = _get_point_grade(pt, ss)
                for sz in ss["sizes"]:
                    if sz == ss["base_size"]: continue
                    ox, oy = gd[sz].__getitem__(0), gd[sz].__getitem__(1)
                    rx, ry = ref_gd[sz].__getitem__(0), ref_gd[sz].__getitem__(1)
                    gd[sz] = list((round(ox - rx, 3) if align_x else ox, round(oy - ry, 3) if align_y else oy))
            self.mw.canvas.render_project(self.mw.project)
            if hasattr(self.mw, "_x9_grading_table_dlg"): self.mw._x9_grading_table_dlg.refresh_from_selection()

    def _reset_temp_alignment(self):
        for p in getattr(self.mw.project, "pieces", list()):
            p._x9_temp_align_shift = dict()
        self.mw.canvas.render_project(self.mw.project)

def _auto_interpolate_nearby_points(main_win):
    """Axis-Locked Orthogonal Copy/Auto-Grade: copies ONLY Length-wise (dX) or Width-wise (dY) without skewing corners!"""
    ss = _get_size_set(main_win.project)
    src_pair = getattr(main_win, "_x9_last_graded_src", None)
    p, sel_pts = _get_selected_piece_and_points(main_win)
    if not p or not sel_pts:
        return

    if src_pair is not None:
        src_p, src_vi = src_pair
        dst_vi = next(iter(sel_pts))
        if src_p is p and src_vi != dst_vi and 0 <= src_vi < len(p.points):
            sp = p.points[src_vi]
            dp = p.points[dst_vi]
            src_gd = _get_point_grade(sp, ss)
            dst_gd = _get_point_grade(dp, ss)
            dx_span = abs(dp.x - sp.x)
            dy_span = abs(dp.y - sp.y)

            main_win.undo_stack.push_state("Orthogonal Copy Grading (Length/Width)", main_win.project)
            if dx_span >= dy_span:
                for sz in ss["sizes"]:
                    if sz == ss["base_size"]:
                        continue
                    dst_gd[sz] = list((dst_gd[sz].__getitem__(0), src_gd[sz].__getitem__(1)))
                mode_msg = "Width-wise (dY) grading copied along horizontal edge (dX kept locked at 0)."
            else:
                for sz in ss["sizes"]:
                    if sz == ss["base_size"]:
                        continue
                    dst_gd[sz] = list((src_gd[sz].__getitem__(0), dst_gd[sz].__getitem__(1)))
                mode_msg = "Length-wise (dX) grading copied along vertical edge (dY kept locked at 0)."

            main_win.canvas.render_project(main_win.project)
            if hasattr(main_win, "_x9_grading_table_dlg"):
                main_win._x9_grading_table_dlg.refresh_from_selection()
            main_win.statusBar().showMessage(mode_msg, 6000)
            return

    n = len(p.points)
    if n < 3:
        return
    main_win.undo_stack.push_state("Orthogonal Auto-Grade", main_win.project)
    for pi in sel_pts:
        prev_pt = p.points[(pi - 1) % n]
        next_pt = p.points[(pi + 1) % n]
        cur_pt = p.points[pi]
        g_prev = _get_point_grade(prev_pt, ss)
        g_next = _get_point_grade(next_pt, ss)
        g_cur = _get_point_grade(cur_pt, ss)
        for sz in ss["sizes"]:
            if sz == ss["base_size"]:
                continue
            nx = g_prev[sz].__getitem__(0) if abs(prev_pt.x - cur_pt.x) < abs(next_pt.x - cur_pt.x) else g_next[sz].__getitem__(0)
            ny = g_prev[sz].__getitem__(1) if abs(prev_pt.y - cur_pt.y) < abs(next_pt.y - cur_pt.y) else g_next[sz].__getitem__(1)
            g_cur[sz] = list((round(nx, 3), round(ny, 3)))
    main_win.canvas.render_project(main_win.project)
    if hasattr(main_win, "_x9_grading_table_dlg"):
        main_win._x9_grading_table_dlg.refresh_from_selection()
    main_win.statusBar().showMessage("Applied Orthogonal Length-wise / Width-wise grading from adjacent edges.", 5000)


def _toggle_grade_notches_and_internals(main_win):
    p = getattr(main_win, "selected_piece", None)
    if not p: return
    p._x9_grade_internals = not getattr(p, "_x9_grade_internals", False)
    main_win.canvas.render_project(main_win.project)

def _toggle_grading_grid(main_win):
    ss = _get_size_set(main_win.project)
    ss["show_grid"] = not ss.get("show_grid", False)
    main_win.canvas.render_project(main_win.project)

def attach_grading_rules_and_alignment(main_win):
    def _inject_step2_buttons():
        for tb in main_win.findChildren(QToolBar):
            texts = [a.text() for a in tb.actions()]
            if any("Create Style Size" in t or "Copy Grading" in t for t in texts):
                if not any("Modify One Size" in t for t in texts):
                    tb.addSeparator()
                    for label, fn in [
                        ("Modify One Size", lambda: ModifyOneSizeDialog(main_win, main_win).exec()),
                        ("Alignment (Perm / Temp)", lambda: PermanentAndTemporaryAlignmentDialog(main_win, main_win).exec()),
                        ("Rotate Grading", lambda: RotateGradingDialog(main_win, main_win).exec()),
                        ("Auto-Grade Nearby", lambda: _auto_interpolate_nearby_points(main_win)),
                        ("Grade Notches & Internals", lambda: _toggle_grade_notches_and_internals(main_win)),
                        ("Update Size Indexes", lambda: UpdateSizeIndexesDialog(main_win, main_win).exec()),
                        ("Grading Grid", lambda: _toggle_grading_grid(main_win)),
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

