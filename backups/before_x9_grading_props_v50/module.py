import copy, math
from PySide6.QtCore import Qt, QPointF, QRectF, QTimer, QObject, QEvent
from PySide6.QtGui import QAction, QPen, QColor, QPainterPath, QBrush, QFont
from PySide6.QtWidgets import (
    QApplication, QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QColorDialog, QMessageBox,
    QAbstractItemView, QDoubleSpinBox, QToolBar, QRadioButton, QButtonGroup, QFrame
)
from core.units import to_mm, from_mm

# Exact Gemini Pattern Editor X9 Nest Colors (from screenshot)
GEMINI_X9_COLORS = {
    "XS": "#0284C7",
    "S": "#1D4ED8",
    "M": "#059669",
    "L": "#111827",
    "XL": "#DC2626",
    "2XL": "#DB2777",
    "XXL": "#DB2777",
    "3XL": "#EA580C",
}
FALLBACK_PALETTE = ["#1D4ED8", "#059669", "#111827", "#DC2626", "#DB2777", "#EA580C", "#7C3AED", "#0891B2"]

def zero_pair():
    return list((0.0, 0.0))

def ensure_size_set(project) -> dict:
    ss = getattr(project, "x9_size_set", None)
    if not isinstance(ss, dict) or not ss.get("sizes"):
        ss = {
            "sizes": ["S", "M", "L", "XL", "2XL", "3XL"],
            "base_size": "L",
            "colors": {
                "S": "#1D4ED8",
                "M": "#059669",
                "L": "#111827",
                "XL": "#DC2626",
                "2XL": "#DB2777",
                "3XL": "#EA580C",
            },
            "visible": True,
        }
        project.x9_size_set = ss
    return ss

def ensure_point_grading(pt, size_set: dict) -> dict:
    gd = getattr(pt, "x9_grade", None)
    if not isinstance(gd, dict):
        gd = dict()
        pt.x9_grade = gd
    for sz in size_set["sizes"]:
        if sz not in gd or not isinstance(gd[sz], list) or len(gd[sz]) < 2:
            gd[sz] = zero_pair()
    base = size_set["base_size"]
    if base in gd:
        gd[base] = zero_pair()
    return gd

def render_nested_graded_outlines(canvas, project):
    for it in list(getattr(canvas, "_x9_nest_items", list())):
        try:
            canvas.scene.removeItem(it)
        except Exception:
            pass
    canvas._x9_nest_items = list()

    ss = ensure_size_set(project)
    sizes, base_sz, colors = ss["sizes"], ss["base_size"], ss["colors"]

    # Highlight selected grading points with Gemini X9 green/red crosshair squares
    sel_pts = getattr(canvas, "selected_pts", set())
    for piece in getattr(project, "pieces", list()):
        px, py = piece.position
        for idx in sel_pts:
            if 0 <= idx < len(piece.points):
                pt = piece.points[idx]
                sq = canvas.scene.addRect(-4.0, -4.0, 8.0, 8.0, QPen(QColor("#111827"), 1.5), QBrush(QColor("#22C55E")))
                sq.setPos(pt.x + px, pt.y + py)
                sq.setZValue(9995)
                canvas._x9_nest_items.append(sq)

    if not ss.get("visible", True):
        return

    for piece in getattr(project, "pieces", list()):
        pts = list(piece.points)
        n = len(pts)
        if n < 3:
            continue
        px, py = piece.position
        for sz in sizes:
            if sz == base_sz:
                continue
            has_delta = False
            g_pts = list()
            for pt in pts:
                gd = ensure_point_grading(pt, ss)
                dx, dy = gd[sz]
                if abs(dx) > 1e-4 or abs(dy) > 1e-4:
                    has_delta = True
                g_pts.append((pt, dx, dy))
            if not has_delta:
                continue

            path = QPainterPath()
            p0, dx0, dy0 = next(iter(g_pts))
            path.moveTo(p0.x + dx0 + px, p0.y + dy0 + py)
            for i in range(n):
                a, dxa, dya = g_pts[i]
                b, dxb, dyb = g_pts[(i + 1) % n]
                c1x, c1y = getattr(a, "ctrl_x", None), getattr(a, "ctrl_y", None)
                if c1x is not None and c1y is not None:
                    c2x = getattr(a, "ctrl2_x", None) or c1x
                    c2y = getattr(a, "ctrl2_y", None) or c1y
                    path.cubicTo(
                        QPointF(c1x + (0.67 * dxa + 0.33 * dxb) + px, c1y + (0.67 * dya + 0.33 * dyb) + py),
                        QPointF(c2x + (0.33 * dxa + 0.67 * dxb) + px, c2y + (0.33 * dya + 0.67 * dyb) + py),
                        QPointF(b.x + dxb + px, b.y + dyb + py)
                    )
                else:
                    path.lineTo(b.x + dxb + px, b.y + dyb + py)
            path.closeSubpath()

            pen = QPen(QColor(colors.get(sz, "#1D4ED8")), 1.35)
            pen.setCosmetic(True)
            item = canvas.scene.addPath(path, pen)
            item.setZValue(60)
            canvas._x9_nest_items.append(item)

class EditSizeSetDialog(QDialog):
    def __init__(self, parent, project):
        super().__init__(parent)
        self.setWindowTitle("Edit size set")
        self.resize(480, 400)
        self.project = project
        self.ss = copy.deepcopy(ensure_size_set(project))
        lay = QVBoxLayout(self)

        gen_row = QHBoxLayout()
        gen_row.addWidget(QLabel("Size list:"))
        self.gen_edit = QLineEdit(", ".join(self.ss["sizes"]))
        btn_gen = QPushButton("Generate")
        btn_gen.clicked.connect(self._on_generate)
        gen_row.addWidget(self.gen_edit, 1)
        gen_row.addWidget(btn_gen)
        lay.addLayout(gen_row)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Size name", "Color", "Base size"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.cellDoubleClicked.connect(lambda r, c: self._set_base() if c == 2 else (self._pick_color() if c == 1 else None))
        lay.addWidget(self.table)

        act_row = QHBoxLayout()
        for txt, fn in [("Add size", self._add_size), ("Delete size", self._del_size), ("Set Base Size", self._set_base), ("Change Color", self._pick_color)]:
            b = QPushButton(txt); b.clicked.connect(fn); act_row.addWidget(b)
        lay.addLayout(act_row)

        bot = QHBoxLayout()
        btn_ok = QPushButton("Accept")
        btn_cancel = QPushButton("Exit")
        btn_ok.clicked.connect(self._on_accept)
        btn_cancel.clicked.connect(self.reject)
        bot.addStretch(); bot.addWidget(btn_ok); bot.addWidget(btn_cancel)
        lay.addLayout(bot)
        self._refresh_table()

    def _refresh_table(self):
        sizes, base, colors = self.ss["sizes"], self.ss["base_size"], self.ss["colors"]
        self.table.setRowCount(len(sizes))
        for r, sz in enumerate(sizes):
            self.table.setItem(r, 0, QTableWidgetItem(sz))
            c_hex = colors.get(sz, GEMINI_X9_COLORS.get(sz.upper(), FALLBACK_PALETTE[r % len(FALLBACK_PALETTE)]))
            it_col = QTableWidgetItem("")
            it_col.setBackground(QBrush(QColor(c_hex)))
            it_col.setFlags(it_col.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(r, 1, it_col)
            it_base = QTableWidgetItem("*" if sz == base else "")
            it_base.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            it_base.setFlags(it_base.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(r, 2, it_base)

    def _on_generate(self):
        raw = [s.strip() for s in self.gen_edit.text().split(",") if s.strip()]
        if len(raw) < 2: return
        self.ss["sizes"] = raw
        if self.ss["base_size"] not in raw:
            self.ss["base_size"] = raw[len(raw) // 2]
        for idx, sz in enumerate(raw):
            self.ss["colors"][sz] = GEMINI_X9_COLORS.get(sz.upper(), FALLBACK_PALETTE[idx % len(FALLBACK_PALETTE)])
        self._refresh_table()

    def _add_size(self):
        ns = f"SZ{len(self.ss['sizes'])+1}"
        self.ss["sizes"].append(ns)
        self.ss["colors"][ns] = FALLBACK_PALETTE[len(self.ss["sizes"]) % len(FALLBACK_PALETTE)]
        self._refresh_table()

    def _del_size(self):
        row = self.table.currentRow()
        if row >= 0 and len(self.ss["sizes"]) > 1:
            sz = self.ss["sizes"].pop(row)
            if self.ss["base_size"] == sz:
                self.ss["base_size"] = next(iter(self.ss["sizes"]))
            self._refresh_table()

    def _set_base(self):
        row = self.table.currentRow()
        if 0 <= row < len(self.ss["sizes"]):
            self.ss["base_size"] = self.ss["sizes"][row]
            self._refresh_table()

    def _pick_color(self):
        row = self.table.currentRow()
        if 0 <= row < len(self.ss["sizes"]):
            sz = self.ss["sizes"][row]
            col = QColorDialog.getColor(QColor(self.ss["colors"].get(sz, "#1D4ED8")), self)
            if col.isValid():
                self.ss["colors"][sz] = col.name()
                self._refresh_table()

    def _on_accept(self):
        new_sizes, new_colors = list(), dict()
        old_base, new_base = self.ss["base_size"], self.ss["base_size"]
        for r in range(self.table.rowCount()):
            txt = self.table.item(r, 0).text().strip() or f"SZ{r+1}"
            old_sz = self.ss["sizes"][r]
            new_sizes.append(txt)
            new_colors[txt] = self.ss["colors"].get(old_sz, FALLBACK_PALETTE[r % len(FALLBACK_PALETTE)])
            if old_sz == old_base:
                new_base = txt
        if new_base not in new_sizes:
            new_base = next(iter(new_sizes))
        self.project.x9_size_set = {"sizes": new_sizes, "base_size": new_base, "colors": new_colors, "visible": True}
        for p in getattr(self.project, "pieces", list()):
            for pt in p.points:
                ensure_point_grading(pt, self.project.x9_size_set)
        self.accept()

class GeminiX9GradingTableWindow(QDialog):
    """Modeless Floating Gemini Pattern Editor X9 Grading Table (Size | dX | dY | dl | X step | Y step | dist)"""
    def __init__(self, parent, main_win):
        super().__init__(parent)
        self.mw = main_win
        self.clipboard_grade = None
        self._updating_ui = False
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.resize(510, 340)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(6, 6, 6, 6)
        lay.setSpacing(5)

        # Top Gemini X9 Tool Icon Bar
        icon_bar = QHBoxLayout()
        icon_bar.setSpacing(3)
        tools = [
            ("Copy", "Copy point grading", self._copy_point),
            ("Paste", "Paste point grading", self._paste_point),
            ("Copy X", "Copy X grading only", lambda: self._paste_axis(0)),
            ("Copy Y", "Copy Y grading only", lambda: self._paste_axis(1)),
            ("Sym X", "Symmetrize X grading (-dX)", lambda: self._symmetrize(-1.0, 1.0)),
            ("Sym Y", "Symmetrize Y grading (-dY)", lambda: self._symmetrize(1.0, -1.0)),
            ("Sym XY", "Symmetrize XY grading (-dX, -dY)", lambda: self._symmetrize(-1.0, -1.0)),
            ("Linear", "Linearize grading across sizes", self._linearize),
            ("Cancel Pt", "Cancel grading on selected point(s)", self._cancel_selected_pts),
        ]
        for label, tip, fn in tools:
            b = QPushButton(label)
            b.setToolTip(tip)
            b.setStyleSheet("padding: 3px 6px; font-size: 11px;")
            b.clicked.connect(fn)
            icon_bar.addWidget(b)
        lay.addLayout(icon_bar)

        # Normal / Rotate Mode & Direction Angle Row (Matches Screenshot)
        mode_row = QHBoxLayout()
        self.rb_normal = QRadioButton("Normal")
        self.rb_rotate = QRadioButton("Rotate")
        self.rb_normal.setChecked(True)
        mode_row.addWidget(self.rb_normal)
        mode_row.addWidget(self.rb_rotate)
        mode_row.addSpacing(12)
        mode_row.addWidget(QLabel("Direction angle:"))
        self.angle_spin = QDoubleSpinBox()
        self.angle_spin.setRange(-360.0, 360.0); self.angle_spin.setDecimals(1); self.angle_spin.setValue(0.0)
        mode_row.addWidget(self.angle_spin)
        mode_row.addWidget(QLabel("degrees"))
        mode_row.addStretch()
        lay.addLayout(mode_row)

        # Exact 7-Column Gemini X9 Table: Size | dX | dY | dl | X step | Y step | dist
        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["Size", "dX", "dY", "dl", "X step", "Y step", "dist"])
        self.table.verticalHeader().setVisible(False)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setStyleSheet("QTableWidget { font-family: 'Segoe UI'; font-size: 11px; gridline-color: #9CA3AF; }")
        self.table.itemChanged.connect(self._on_cell_edited)
        lay.addWidget(self.table)

        # Bottom Point Name + Accept / Exit Row (Matches Screenshot)
        bot_row = QHBoxLayout()
        self.lbl_pt = QLabel("Point: None")
        self.lbl_pt.setStyleSheet("font-weight: bold; color: #111827;")
        btn_accept = QPushButton("Accept")
        btn_accept.setStyleSheet("padding: 4px 16px; font-weight: bold;")
        btn_exit = QPushButton("Exit")
        btn_exit.setStyleSheet("padding: 4px 14px;")
        btn_accept.clicked.connect(self._apply_to_selected_points)
        btn_exit.clicked.connect(self.hide)
        bot_row.addWidget(self.lbl_pt)
        bot_row.addStretch()
        bot_row.addWidget(btn_accept)
        bot_row.addWidget(btn_exit)
        lay.addLayout(bot_row)

        self.refresh_from_selection()

    def _get_target_piece_and_points(self):
        p = getattr(self.mw, "selected_piece", None)
        if not p and getattr(self.mw.project, "pieces", None):
            p = next(iter(self.mw.project.pieces))
            self.mw.selected_piece = p
        if not p or not p.points:
            return None, list()
        sel = sorted(list(getattr(self.mw.canvas, "selected_pts", set())))
        if not sel:
            sel = [0]
        return p, [i for i in sel if 0 <= i < len(p.points)]

    def refresh_from_selection(self):
        self._updating_ui = True
        unit = self.mw.current_unit
        self.setWindowTitle(f"Edit grading table - {unit.value}")
        ss = ensure_size_set(self.mw.project)
        sizes, base_sz, colors = ss["sizes"], ss["base_size"], ss["colors"]
        base_idx = sizes.index(base_sz) if base_sz in sizes else 0

        p, sel_pts = self._get_target_piece_and_points()
        if not p or not sel_pts:
            self.lbl_pt.setText("Point: None")
            self._updating_ui = False
            return

        if len(sel_pts) == 1:
            pi = next(iter(sel_pts))
            self.lbl_pt.setText(f"Point name: {p.code}-P{pi+1}")
        else:
            self.lbl_pt.setText(f"Selected points: {len(sel_pts)} pts")

        ref_pt = p.points[next(iter(sel_pts))]
        gd = ensure_point_grading(ref_pt, ss)

        self.table.setRowCount(len(sizes))
        dx_vals = [from_mm(gd[sz][0], unit) for sz in sizes]
        dy_vals = [from_mm(gd[sz][1], unit) for sz in sizes]

        for r, sz in enumerate(sizes):
            is_base = (sz == base_sz)
            dx, dy = dx_vals[r], dy_vals[r]
            dl = math.hypot(dx, dy)

            if is_base:
                xs, ys = 0.0, 0.0
            elif r < base_idx:
                xs = dx_vals[r + 1] - dx
                ys = dy_vals[r + 1] - dy
            else:
                xs = dx - dx_vals[r - 1]
                ys = dy - dy_vals[r - 1]
            dist = math.hypot(xs, ys)

            row_vals = [
                f"{sz}({r+1})",
                "0" if is_base else f"{dx:g}",
                "0" if is_base else f"{dy:g}",
                "0" if is_base else f"{dl:.2f}".rstrip("0").rstrip("."),
                "0" if is_base else f"{xs:g}",
                "0" if is_base else f"{ys:g}",
                "0" if is_base else f"{dist:.2f}".rstrip("0").rstrip("."),
            ]
            sz_col = QColor(colors.get(sz, "#1D4ED8"))
            for c, txt in enumerate(row_vals):
                it = QTableWidgetItem(txt)
                it.setTextAlignment(Qt.AlignmentFlag.AlignCenter if c == 0 else (Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter))
                if c == 0:
                    it.setForeground(QBrush(sz_col))
                    f = it.font(); f.setBold(True); it.setFont(f)
                    it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                elif is_base:
                    it.setBackground(QBrush(QColor("#374151")))
                    it.setForeground(QBrush(QColor("#FACC15")))
                    it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                elif c in (3, 6):
                    it.setBackground(QBrush(QColor("#F3F4F6")))
                    it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                else:
                    it.setForeground(QBrush(sz_col))
                self.table.setItem(r, c, it)

        self._updating_ui = False

    def _on_cell_edited(self, item: QTableWidgetItem):
        if self._updating_ui:
            return
        r, c = item.row(), item.column()
        ss = ensure_size_set(self.mw.project)
        sizes, base_sz = ss["sizes"], ss["base_size"]
        base_idx = sizes.index(base_sz) if base_sz in sizes else 0
        if r == base_idx:
            return

        self._updating_ui = True
        try:
            val = float(item.text())
        except ValueError:
            val = 0.0

        # If user edits X step (col 4) or Y step (col 5), cascade outward from Base Size just like Gemini X9!
        if c in (4, 5):
            target_d_col = 1 if c == 4 else 2
            if r > base_idx:
                for k in range(r, len(sizes)):
                    step_it = self.table.item(k, c)
                    if k == r:
                        step_it.setText(f"{val:g}")
                    prev_d = float(self.table.item(k - 1, target_d_col).text() or 0.0)
                    cur_step = float(self.table.item(k, c).text() or 0.0)
                    self.table.item(k, target_d_col).setText(f"{prev_d + cur_step:g}")
            elif r < base_idx:
                for k in range(r, -1, -1):
                    step_it = self.table.item(k, c)
                    if k == r:
                        step_it.setText(f"{val:g}")
                    next_d = float(self.table.item(k + 1, target_d_col).text() or 0.0)
                    cur_step = float(self.table.item(k, c).text() or 0.0)
                    self.table.item(k, target_d_col).setText(f"{next_d - cur_step:g}")

        # Recompute dl, X step, Y step, dist across all rows
        for k in range(len(sizes)):
            if k == base_idx:
                continue
            dx = float(self.table.item(k, 1).text() or 0.0)
            dy = float(self.table.item(k, 2).text() or 0.0)
            dl = math.hypot(dx, dy)
            if k < base_idx:
                xs = float(self.table.item(k + 1, 1).text() or 0.0) - dx
                ys = float(self.table.item(k + 1, 2).text() or 0.0) - dy
            else:
                xs = dx - float(self.table.item(k - 1, 1).text() or 0.0)
                ys = dy - float(self.table.item(k - 1, 2).text() or 0.0)
            dist = math.hypot(xs, ys)
            self.table.item(k, 3).setText(f"{dl:.2f}".rstrip("0").rstrip(".") or "0")
            self.table.item(k, 4).setText(f"{xs:g}")
            self.table.item(k, 5).setText(f"{ys:g}")
            self.table.item(k, 6).setText(f"{dist:.2f}".rstrip("0").rstrip(".") or "0")

        self._updating_ui = False

    def _apply_to_selected_points(self):
        p, sel_pts = self._get_target_piece_and_points()
        if not p or not sel_pts:
            return
        unit = self.mw.current_unit
        ss = ensure_size_set(self.mw.project)
        sizes, base_sz = ss["sizes"], ss["base_size"]
        ang_rad = math.radians(self.angle_spin.value()) if self.rb_rotate.isChecked() else 0.0
        cos_a, sin_a = math.cos(ang_rad), math.sin(ang_rad)

        self.mw.undo_stack.push_state("Accept Grading Table", self.mw.project)
        for pi in sel_pts:
            gd = ensure_point_grading(p.points[pi], ss)
            for r, sz in enumerate(sizes):
                if sz == base_sz:
                    gd[sz] = zero_pair()
                else:
                    dx_u = float(self.table.item(r, 1).text() or 0.0)
                    dy_u = float(self.table.item(r, 2).text() or 0.0)
                    if ang_rad != 0.0:
                        rx = dx_u * cos_a - dy_u * sin_a
                        ry = dx_u * sin_a + dy_u * cos_a
                        dx_u, dy_u = rx, ry
                    gd[sz] = list((round(to_mm(dx_u, unit), 3), round(to_mm(dy_u, unit), 3)))
        self.mw.canvas.render_project(self.mw.project)

    def _copy_point(self):
        p, sel_pts = self._get_target_piece_and_points()
        if not p or not sel_pts: return
        ss = ensure_size_set(self.mw.project)
        self.clipboard_grade = copy.deepcopy(ensure_point_grading(p.points[next(iter(sel_pts))], ss))
        self.mw.statusBar().showMessage("Copied point grading to clipboard.", 3000)

    def _paste_point(self):
        if not self.clipboard_grade: return
        p, sel_pts = self._get_target_piece_and_points()
        if not p or not sel_pts: return
        self.mw.undo_stack.push_state("Paste Grading", self.mw.project)
        for pi in sel_pts:
            p.points[pi].x9_grade = copy.deepcopy(self.clipboard_grade)
        self.refresh_from_selection()
        self.mw.canvas.render_project(self.mw.project)

    def _paste_axis(self, axis: int):
        if not self.clipboard_grade: return
        p, sel_pts = self._get_target_piece_and_points()
        if not p or not sel_pts: return
        ss = ensure_size_set(self.mw.project)
        self.mw.undo_stack.push_state("Paste X/Y Grading", self.mw.project)
        for pi in sel_pts:
            gd = ensure_point_grading(p.points[pi], ss)
            for sz, pair in self.clipboard_grade.items():
                if sz in gd:
                    gd[sz][axis] = pair[axis]
        self.refresh_from_selection()
        self.mw.canvas.render_project(self.mw.project)

    def _symmetrize(self, sx: float, sy: float):
        p, sel_pts = self._get_target_piece_and_points()
        if not p or not sel_pts: return
        ss = ensure_size_set(self.mw.project)
        self.mw.undo_stack.push_state("Symmetrize Grading", self.mw.project)
        for pi in sel_pts:
            gd = ensure_point_grading(p.points[pi], ss)
            for sz in ss["sizes"]:
                gd[sz] = list((round(gd[sz][0] * sx, 3), round(gd[sz][1] * sy, 3)))
        self.refresh_from_selection()
        self.mw.canvas.render_project(self.mw.project)

    def _linearize(self):
        nr = self.table.rowCount()
        if nr < 3: return
        self._updating_ui = True
        for col in (1, 2):
            v0 = float(self.table.item(0, col).text() or 0.0)
            v1 = float(self.table.item(nr - 1, col).text() or 0.0)
            for r in range(1, nr - 1):
                it = self.table.item(r, col)
                if it and (it.flags() & Qt.ItemFlag.ItemIsEditable):
                    it.setText(f"{v0 + (v1 - v0) * (r / float(nr - 1)):g}")
        self._updating_ui = False
        self._apply_to_selected_points()
        self.refresh_from_selection()

    def _cancel_selected_pts(self):
        p, sel_pts = self._get_target_piece_and_points()
        if not p or not sel_pts: return
        ss = ensure_size_set(self.mw.project)
        self.mw.undo_stack.push_state("Cancel Point Grading", self.mw.project)
        for pi in sel_pts:
            p.points[pi].x9_grade = {sz: zero_pair() for sz in ss["sizes"]}
        self.refresh_from_selection()
        self.mw.canvas.render_project(self.mw.project)

class GradingCanvasSelectionSync(QObject):
    def __init__(self, mw, table_dlg: GeminiX9GradingTableWindow):
        super().__init__(mw)
        self.mw = mw
        self.canvas = mw.canvas
        self.table_dlg = table_dlg
        self.active = False
        self.drag_start = None
        self.rb_rect = None
        QApplication.instance().installEventFilter(self)

    def eventFilter(self, obj, event):
        if not self.active:
            return False
        vp = self.canvas.viewport()
        if obj is not vp and obj is not self.canvas:
            return False

        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            sc_pt = self.canvas.mapToScene(event.position().toPoint())
            from canvas.cad_canvas import PieceGraphicsItem
            for it in self.canvas.scene.items():
                if isinstance(it, PieceGraphicsItem):
                    px, py = it.piece.position
                    for vi, v in enumerate(it.piece.points):
                        if math.hypot((sc_pt.x() - px) - v.x, (sc_pt.y() - py) - v.y) <= 12.0:
                            self.mw.selected_piece = it.piece
                            self.canvas.selected_piece_id = it.piece.id
                            if not (event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
                                self.canvas.selected_pts = {vi}
                            else:
                                self.canvas.selected_pts.add(vi)
                            self.canvas.render_project(self.mw.project)
                            self.table_dlg.refresh_from_selection()
                            return True
            self.drag_start = sc_pt
            return True

        if self.drag_start is not None and event.type() == QEvent.Type.MouseMove:
            sc_pt = self.canvas.mapToScene(event.position().toPoint())
            if self.rb_rect:
                try: self.canvas.scene.removeItem(self.rb_rect)
                except Exception: pass
            pen = QPen(QColor("#1D4ED8"), 1.2, Qt.PenStyle.DashLine); pen.setCosmetic(True)
            self.rb_rect = self.canvas.scene.addRect(QRectF(self.drag_start, sc_pt).normalized(), pen)
            self.rb_rect.setZValue(9998)
            return True

        if self.drag_start is not None and event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            sc_pt = self.canvas.mapToScene(event.position().toPoint())
            rect = QRectF(self.drag_start, sc_pt).normalized()
            self.drag_start = None
            if self.rb_rect:
                try: self.canvas.scene.removeItem(self.rb_rect)
                except Exception: pass
                self.rb_rect = None
            if rect.width() > 4.0 or rect.height() > 4.0:
                from canvas.cad_canvas import PieceGraphicsItem
                for it in self.canvas.scene.items():
                    if isinstance(it, PieceGraphicsItem):
                        px, py = it.piece.position
                        inside = {vi for vi, v in enumerate(it.piece.points) if rect.contains(QPointF(v.x + px, v.y + py))}
                        if inside:
                            self.mw.selected_piece = it.piece
                            self.canvas.selected_piece_id = it.piece.id
                            self.canvas.selected_pts = inside
                            self.canvas.render_project(self.mw.project)
                            self.table_dlg.refresh_from_selection()
                            break
            return True
        return False

def attach_gemini_x9_exact_grading(main_win):
    table_dlg = GeminiX9GradingTableWindow(main_win, main_win)
    sync_filter = GradingCanvasSelectionSync(main_win, table_dlg)
    main_win._x9_grading_table_dlg = table_dlg
    main_win._x9_grading_sync_filter = sync_filter

    orig_render = main_win.canvas.render_project
    def wrapped_render(project):
        res = orig_render(project)
        render_nested_graded_outlines(main_win.canvas, project)
        return res
    main_win.canvas.render_project = wrapped_render

    def open_size_set():
        if EditSizeSetDialog(main_win, main_win.project).exec() == QDialog.DialogCode.Accepted:
            table_dlg.refresh_from_selection()
            main_win.canvas.render_project(main_win.project)

    def open_table():
        table_dlg.refresh_from_selection()
        table_dlg.show()
        table_dlg.raise_()

    def toggle_nest():
        ss = ensure_size_set(main_win.project)
        ss["visible"] = not ss.get("visible", True)
        main_win.canvas.render_project(main_win.project)

    def cancel_piece_grade():
        p = getattr(main_win, "selected_piece", None)
        if not p: return
        ss = ensure_size_set(main_win.project)
        main_win.undo_stack.push_state("Cancel Piece Grading", main_win.project)
        for pt in p.points:
            pt.x9_grade = {sz: zero_pair() for sz in ss["sizes"]}
        table_dlg.refresh_from_selection()
        main_win.canvas.render_project(main_win.project)

    def sync_tb():
        for tb in main_win.findChildren(QToolBar):
            texts = [a.text() for a in tb.actions()]
            if any("Edit Grade" in t or "Copy Grading" in t or "Edit size set" in t or "Edit Size Set" in t for t in texts):
                tb.clear()
                for label, fn in [
                    ("Edit size set", open_size_set),
                    ("Edit grading table", open_table),
                    ("Display / Hide graded sizes", toggle_nest),
                    ("Cancel model grading", cancel_piece_grade),
                ]:
                    act = QAction(label, main_win)
                    act.triggered.connect(fn)
                    tb.addAction(act)

    orig_cat = main_win._update_toolbar
    def wrapped_cat(cat_name: str):
        sync_filter.active = (cat_name == "Pattern Grading")
        res = orig_cat(cat_name)
        if cat_name == "Pattern Grading":
            QTimer.singleShot(15, sync_tb)
        else:
            table_dlg.hide()
        return res
    main_win._update_toolbar = wrapped_cat
