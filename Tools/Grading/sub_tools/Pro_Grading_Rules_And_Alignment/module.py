import copy
import math

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QToolBar,
    QVBoxLayout,
)

LIB_FOLDER = r"C:\Users\Mostain\SmartPatternDesignStudio\grading_rules_library"

def _get_size_set(project) -> dict:
    from Tools.Grading.sub_tools.Gemini_X9_Exact_Grading.module import ensure_size_set
    return ensure_size_set(project)

def _get_point_grade(pt, ss: dict) -> dict:
    from Tools.Grading.sub_tools.Gemini_X9_Exact_Grading.module import (
        ensure_point_grading,
    )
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
        # 2026-12 stage 2: previously fell back to point 0, so Rotate / Align / Auto-Grade
        # silently changed the first point of the piece when nothing was selected.
        try:
            mw.statusBar().showMessage("Select one or more grading points first (click a point in Pattern Grading).", 5000)
        except Exception:
            pass
        return p, list()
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
        if all(k == v for k, v in mapping.items()):
            self.accept()
            return
        self.mw.undo_stack.push_state("Update Size Indexes", self.mw.project)
        old_base = self.ss["base_size"]
        # Normalise every point with the OLD size names first (the base was previously
        # renamed before this step, adding a stray zero entry under the new base name).
        for p in getattr(self.mw.project, "pieces", list()):
            for pt in p.points:
                _get_point_grade(pt, {"sizes": old_sizes, "base_size": old_base})
        self.ss["sizes"] = new_sizes
        self.ss["base_size"] = mapping.get(self.ss["base_size"], next(iter(new_sizes)))
        self.ss["colors"] = {mapping.get(k, k): v for k, v in self.ss["colors"].items()}
        self.ss["visible_sizes"] = {mapping.get(k, k): v for k, v in self.ss.get("visible_sizes", dict()).items()}
        for p in getattr(self.mw.project, "pieces", list()):
            for pt in p.points:
                gd = getattr(pt, "x9_grade", None) or dict()
                pt.x9_grade = {mapping.get(k, k): v for k, v in gd.items() if k in mapping}
                asg = getattr(pt, "_x9_assigned_sizes", None)
                if isinstance(asg, set):
                    pt._x9_assigned_sizes = {mapping.get(k, k) for k in asg}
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

def _curve_arc_length(a, b) -> float:
    """Compute true chord/Bezier arc length between two PatternPoints (supports curves & straight edges)."""
    c1x, c1y = getattr(a, "ctrl_x", None), getattr(a, "ctrl_y", None)
    if c1x is None or c1y is None:
        return math.hypot(b.x - a.x, b.y - a.y)
    c2x = getattr(a, "ctrl2_x", None) or c1x
    c2y = getattr(a, "ctrl2_y", None) or c1y
    total = 0.0
    px, py = a.x, a.y
    for step in range(1, 17):
        t = step / 16.0
        mt = 1.0 - t
        qx = (mt**3)*a.x + 3*(mt**2)*t*c1x + 3*mt*(t**2)*c2x + (t**3)*b.x
        qy = (mt**3)*a.y + 3*(mt**2)*t*c1y + 3*mt*(t**2)*c2y + (t**3)*b.y
        total += math.hypot(qx - px, qy - py)
        px, py = qx, qy
    return total

def _validate_graded_contours(piece, ss: dict) -> tuple:
    """Validate that graded outlines have no collapsed/inverted edges or NaN coordinates."""
    for sz in ss["sizes"]:
        pts = list()
        for pt in piece.points:
            gd = _get_point_grade(pt, ss)
            dx, dy = gd[sz].__getitem__(0), gd[sz].__getitem__(1)
            if dx != dx or dy != dy:
                return False, f"Invalid NaN delta on size {sz}"
            pts.append((pt.x + dx, pt.y + dy))
        if len(pts) >= 3:
            area2 = 0.0
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                area2 += (x1 * y2 - x2 * y1)
            if abs(area2) < 10.0:
                return False, f"Collapsed zero-area contour detected on size {sz}"
    return True, "OK"

class AutoGradeNearbyDialog(QDialog):
    """Gemini CAD Option 1: Geometry-Aware Arc-Length Interpolation Relative to Nearby Graded Points (with Preview, Accept & Cancel)"""
    def __init__(self, parent, main_win):
        super().__init__(parent)
        self.mw = main_win
        self.setWindowTitle("Calculate Point Grading Relative to Nearby Points")
        self.resize(470, 310)
        self.p, self.sel_pts = _get_selected_piece_and_points(main_win)
        self.ss = _get_size_set(main_win.project)
        self.backup_grades = copy.deepcopy([_get_point_grade(pt, self.ss) for pt in self.p.points]) if self.p else list()

        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("Geometry-Aware Arc-Length Interpolation along connected curves & edges:"))
        self.tbl = QTableWidget(0, 4)
        self.tbl.setHorizontalHeaderLabels(["Point", "Size", "Calculated dX (mm)", "Calculated dY (mm)"])
        self.tbl.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        lay.addWidget(self.tbl)

        bot = QHBoxLayout()
        btn_prev = QPushButton("Preview")
        btn_acc = QPushButton("Accept")
        btn_acc.setStyleSheet("background:#0F766E; color:white; font-weight:bold; padding:5px 14px;")
        btn_can = QPushButton("Cancel")
        btn_prev.clicked.connect(self._compute_preview)
        btn_acc.clicked.connect(self._accept_commit)
        btn_can.clicked.connect(self._cancel_rollback)
        bot.addWidget(btn_prev); bot.addStretch(); bot.addWidget(btn_acc); bot.addWidget(btn_can)
        lay.addLayout(bot)

        self._compute_preview()

    def _find_nearest_graded_anchors(self, pi: int):
        n = len(self.p.points)
        sel_set = set(self.sel_pts)
        # Walk backward along contour to find nearest graded anchor point
        prev_idx = (pi - 1) % n
        s_prev = _curve_arc_length(self.p.points[prev_idx], self.p.points[pi])
        steps = 1
        while steps < n:
            gd_p = _get_point_grade(self.p.points[prev_idx], self.ss)
            has_g = any(abs(v.__getitem__(0)) > 1e-4 or abs(v.__getitem__(1)) > 1e-4 for v in gd_p.values())
            if prev_idx not in sel_set and has_g:
                break
            nxt_p = (prev_idx - 1) % n
            s_prev += _curve_arc_length(self.p.points[nxt_p], self.p.points[prev_idx])
            prev_idx = nxt_p
            steps += 1

        # Walk forward along contour to find nearest graded anchor point
        next_idx = (pi + 1) % n
        s_next = _curve_arc_length(self.p.points[pi], self.p.points[next_idx])
        steps = 1
        while steps < n:
            gd_n = _get_point_grade(self.p.points[next_idx], self.ss)
            has_g = any(abs(v.__getitem__(0)) > 1e-4 or abs(v.__getitem__(1)) > 1e-4 for v in gd_n.values())
            if next_idx not in sel_set and has_g:
                break
            nxt_n = (next_idx + 1) % n
            s_next += _curve_arc_length(self.p.points[next_idx], self.p.points[nxt_n])
            next_idx = nxt_n
            steps += 1

        return prev_idx, max(1e-6, s_prev), next_idx, max(1e-6, s_next)

    def _compute_preview(self):
        if not self.p or not self.sel_pts or len(self.p.points) < 3:
            return
        # Restore baseline before computing preview so repeated clicks never drift
        for idx, pt in enumerate(self.p.points):
            pt.x9_grade = copy.deepcopy(self.backup_grades.__getitem__(idx))

        rows = list()
        for pi in self.sel_pts:
            prev_idx, s1, next_idx, s2 = self._find_nearest_graded_anchors(pi)
            t = s1 / (s1 + s2)
            g_prev = _get_point_grade(self.p.points[prev_idx], self.ss)
            g_next = _get_point_grade(self.p.points[next_idx], self.ss)
            g_cur = _get_point_grade(self.p.points[pi], self.ss)
            for sz in self.ss["sizes"]:
                if sz == self.ss["base_size"]:
                    g_cur[sz] = list((0.0, 0.0))
                else:
                    dx = round(g_prev[sz].__getitem__(0) * (1.0 - t) + g_next[sz].__getitem__(0) * t, 3)
                    dy = round(g_prev[sz].__getitem__(1) * (1.0 - t) + g_next[sz].__getitem__(1) * t, 3)
                    g_cur[sz] = list((dx, dy))
                    rows.append((f"P{pi+1}", sz, f"{dx:.2f}", f"{dy:.2f}"))

        self.tbl.setRowCount(len(rows))
        for r, vals in enumerate(rows):
            for c, txt in enumerate(vals):
                self.tbl.setItem(r, c, QTableWidgetItem(txt))
        self.mw.canvas.render_project(self.mw.project)

    def _accept_commit(self):
        if not self.p or not self.sel_pts:
            self.reject()
            return
        ok, msg = _validate_graded_contours(self.p, self.ss)
        if not ok:
            QMessageBox.warning(self, "Geometry Validation Failed", msg)
            self._cancel_rollback()
            return
        # Push pre-preview state onto Undo stack before accepting
        final_grades = copy.deepcopy([_get_point_grade(pt, self.ss) for pt in self.p.points])
        for idx, pt in enumerate(self.p.points):
            pt.x9_grade = copy.deepcopy(self.backup_grades.__getitem__(idx))
        self.mw.undo_stack.push_state("Auto-Grade Relative to Nearby Points", self.mw.project)
        for idx, pt in enumerate(self.p.points):
            pt.x9_grade = final_grades.__getitem__(idx)
        self.mw.canvas.render_project(self.mw.project)
        if hasattr(self.mw, "_x9_grading_table_dlg"):
            self.mw._x9_grading_table_dlg.refresh_from_selection()
        self.accept()

    def _cancel_rollback(self):
        if self.p:
            for idx, pt in enumerate(self.p.points):
                pt.x9_grade = copy.deepcopy(self.backup_grades.__getitem__(idx))
            self.mw.canvas.render_project(self.mw.project)
        self.reject()

def _auto_interpolate_nearby_points(main_win):
    AutoGradeNearbyDialog(main_win, main_win).exec()

def _toggle_grade_notches_and_internals(main_win):
    p = getattr(main_win, "selected_piece", None)
    if not p:
        main_win.statusBar().showMessage("Select a piece first.", 4000)
        return
    p._x9_grade_internals = not getattr(p, "_x9_grade_internals", False)
    main_win.canvas.render_project(main_win.project)
    main_win.statusBar().showMessage(
        f"Grade Notches & Internals {'ON' if p._x9_grade_internals else 'OFF'} for {p.name}.", 4000)

def _toggle_grading_grid(main_win):
    ss = _get_size_set(main_win.project)
    ss["show_grid"] = not ss.get("show_grid", False)
    main_win.canvas.render_project(main_win.project)
    main_win.statusBar().showMessage(f"Grading Grid {'ON' if ss['show_grid'] else 'OFF'}.", 3000)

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
    QTimer.singleShot(80, _inject_step2_buttons)

