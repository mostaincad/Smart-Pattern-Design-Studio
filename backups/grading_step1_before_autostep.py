import copy
from PySide6.QtCore import Qt, QPointF, QTimer
from PySide6.QtGui import QAction, QPen, QColor, QPainterPath, QBrush
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QTableWidget, QTableWidgetItem, QHeaderView, QColorDialog, QMessageBox,
    QAbstractItemView, QDoubleSpinBox, QToolBar
)
from core.units import to_mm, from_mm

DEFAULT_PALETTE = ["#2563EB", "#059669", "#111827", "#D97706", "#DC2626", "#7C3AED", "#0891B2", "#BE123C"]

def zero_pair():
    return list((0.0, 0.0))

def ensure_size_set(project) -> dict:
    ss = getattr(project, "x9_size_set", None)
    if not isinstance(ss, dict) or not ss.get("sizes"):
        ss = {
            "sizes": ["XS", "S", "M", "L", "XL", "XXL"],
            "base_size": "M",
            "colors": {"XS": "#2563EB", "S": "#059669", "M": "#111827", "L": "#D97706", "XL": "#DC2626", "XXL": "#7C3AED"},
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
    if not ss.get("visible", True):
        return
    sizes, base_sz, colors = ss["sizes"], ss["base_size"], ss["colors"]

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
            pen = QPen(QColor(colors.get(sz, "#2563EB")), 1.4)
            pen.setCosmetic(True)
            item = canvas.scene.addPath(path, pen)
            item.setZValue(60)
            canvas._x9_nest_items.append(item)

class EditSizeSetDialog(QDialog):
    def __init__(self, parent, project):
        super().__init__(parent)
        self.setWindowTitle("Edit Size Set (Gemini X9 Standard)")
        self.resize(520, 420)
        self.project = project
        self.ss = copy.deepcopy(ensure_size_set(project))
        lay = QVBoxLayout(self)

        gen_row = QHBoxLayout()
        gen_row.addWidget(QLabel("Auto-Generate Sizes:"))
        self.gen_edit = QLineEdit(", ".join(self.ss["sizes"]))
        btn_gen = QPushButton("Generate")
        btn_gen.setStyleSheet("background:#0F766E; color:white; font-weight:bold; padding:4px 12px;")
        btn_gen.clicked.connect(self._on_generate)
        gen_row.addWidget(self.gen_edit, 1)
        gen_row.addWidget(btn_gen)
        lay.addLayout(gen_row)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Size Name", "Nest Color", "Base Size"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.cellDoubleClicked.connect(lambda r, c: self._set_base() if c == 2 else (self._pick_color() if c == 1 else None))
        lay.addWidget(self.table)

        act_row = QHBoxLayout()
        for txt, fn in [("+ Add Size", self._add_size), ("- Delete Size", self._del_size), ("Set as Base Size", self._set_base), ("Change Color", self._pick_color)]:
            b = QPushButton(txt); b.clicked.connect(fn); act_row.addWidget(b)
        lay.addLayout(act_row)

        bot = QHBoxLayout()
        btn_ok = QPushButton("Accept")
        btn_ok.setStyleSheet("background:#1D4ED8; color:white; font-weight:bold; padding:6px 18px;")
        btn_cancel = QPushButton("Cancel")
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
            c_hex = colors.get(sz, DEFAULT_PALETTE[r % len(DEFAULT_PALETTE)])
            it_col = QTableWidgetItem(c_hex)
            it_col.setBackground(QBrush(QColor(c_hex)))
            it_col.setForeground(QBrush(QColor("#FFFFFF")))
            it_col.setFlags(it_col.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(r, 1, it_col)
            it_base = QTableWidgetItem("BASE" if sz == base else "")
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
            if sz not in self.ss["colors"]:
                self.ss["colors"][sz] = DEFAULT_PALETTE[idx % len(DEFAULT_PALETTE)]
        self._refresh_table()

    def _add_size(self):
        ns = f"SZ_{len(self.ss['sizes'])+1}"
        self.ss["sizes"].append(ns)
        self.ss["colors"][ns] = DEFAULT_PALETTE[len(self.ss["sizes"]) % len(DEFAULT_PALETTE)]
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
            col = QColorDialog.getColor(QColor(self.ss["colors"].get(sz, "#2563EB")), self)
            if col.isValid():
                self.ss["colors"][sz] = col.name()
                self._refresh_table()

    def _on_accept(self):
        new_sizes, new_colors = list(), dict()
        old_base, new_base = self.ss["base_size"], self.ss["base_size"]
        for r in range(self.table.rowCount()):
            txt = self.table.item(r, 0).text().strip() or f"SZ_{r+1}"
            old_sz = self.ss["sizes"][r]
            new_sizes.append(txt)
            new_colors[txt] = self.ss["colors"].get(old_sz, DEFAULT_PALETTE[r % len(DEFAULT_PALETTE)])
            if old_sz == old_base:
                new_base = txt
        if new_base not in new_sizes:
            new_base = next(iter(new_sizes))
        self.project.x9_size_set = {"sizes": new_sizes, "base_size": new_base, "colors": new_colors, "visible": True}
        for p in getattr(self.project, "pieces", list()):
            for pt in p.points:
                ensure_point_grading(pt, self.project.x9_size_set)
        self.accept()

class EditGradingTableDialog(QDialog):
    def __init__(self, parent, main_win, piece, point_indices: list):
        super().__init__(parent)
        self.mw, self.piece, self.pt_indices = main_win, piece, point_indices
        self.unit = main_win.current_unit
        self.ss = ensure_size_set(main_win.project)
        self.sizes, self.base_sz = self.ss["sizes"], self.ss["base_size"]

        self.setWindowTitle(f"Edit Grading Table — {piece.name} ({len(point_indices)} Point(s), Unit: {self.unit.value})")
        self.resize(760, 440)
        lay = QVBoxLayout(self)

        op_bar = QHBoxLayout()
        op_bar.addWidget(QLabel(f"Step ({self.unit.value}):"))
        self.step_spin = QDoubleSpinBox()
        self.step_spin.setRange(-500.0, 500.0); self.step_spin.setDecimals(2)
        self.step_spin.setValue(round(from_mm(10.0, self.unit), 2))
        op_bar.addWidget(self.step_spin)

        for txt, fn in [
            ("+ Add Step", lambda: self._shift(1.0)),
            ("- Sub Step", lambda: self._shift(-1.0)),
            ("Linearize Sizes", self._linearize),
            ("Copy X -> All Pts", lambda: self._copy_axis(0)),
            ("Copy Y -> All Pts", lambda: self._copy_axis(1)),
            ("Zero Selected", self._zero_sel),
        ]:
            b = QPushButton(txt); b.clicked.connect(fn); op_bar.addWidget(b)
        lay.addLayout(op_bar)

        headers = list()
        for pi in self.pt_indices:
            headers.extend([f"Pt #{pi+1} dX ({self.unit.value})", f"Pt #{pi+1} dY ({self.unit.value})"])

        self.table = QTableWidget(len(self.sizes), len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.setVerticalHeaderLabels([f"{sz} {'(BASE)' if sz == self.base_sz else ''}" for sz in self.sizes])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        lay.addWidget(self.table)
        self._populate()

        bot = QHBoxLayout()
        btn_upd = QPushButton("Update Preview")
        btn_acc = QPushButton("Accept")
        btn_acc.setStyleSheet("background:#0F766E; color:white; font-weight:bold; padding:6px 18px;")
        btn_can = QPushButton("Cancel")
        btn_upd.clicked.connect(self._apply)
        btn_acc.clicked.connect(self._accept)
        btn_can.clicked.connect(self.reject)
        bot.addStretch(); bot.addWidget(btn_upd); bot.addWidget(btn_acc); bot.addWidget(btn_can)
        lay.addLayout(bot)

    def _populate(self):
        for r, sz in enumerate(self.sizes):
            is_base = (sz == self.base_sz)
            vh = self.table.verticalHeaderItem(r)
            if vh:
                vh.setForeground(QBrush(QColor(self.ss["colors"].get(sz, "#2563EB"))))
            for c_idx, pi in enumerate(self.pt_indices):
                gd = ensure_point_grading(self.piece.points[pi], self.ss)
                dx_mm, dy_mm = gd[sz]
                for axis, val_mm in enumerate((dx_mm, dy_mm)):
                    it = QTableWidgetItem(f"{from_mm(val_mm, self.unit):.2f}")
                    it.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                    if is_base:
                        it.setText("0.00")
                        it.setBackground(QBrush(QColor("#F3F4F6")))
                        it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                    self.table.setItem(r, c_idx * 2 + axis, it)

    def _shift(self, sgn: float):
        d = sgn * self.step_spin.value()
        for it in self.table.selectedItems():
            if it.flags() & Qt.ItemFlag.ItemIsEditable:
                try: v = float(it.text())
                except ValueError: v = 0.0
                it.setText(f"{v + d:.2f}")

    def _zero_sel(self):
        for it in self.table.selectedItems():
            if it.flags() & Qt.ItemFlag.ItemIsEditable:
                it.setText("0.00")

    def _linearize(self):
        nr = self.table.rowCount()
        if nr < 3: return
        for col in range(self.table.columnCount()):
            try:
                v0, v1 = float(self.table.item(0, col).text()), float(self.table.item(nr - 1, col).text())
            except ValueError:
                continue
            for r in range(1, nr - 1):
                it = self.table.item(r, col)
                if it and (it.flags() & Qt.ItemFlag.ItemIsEditable):
                    it.setText(f"{v0 + (v1 - v0) * (r / float(nr - 1)):.2f}")

    def _copy_axis(self, axis: int):
        if len(self.pt_indices) < 2: return
        for r in range(self.table.rowCount()):
            src = self.table.item(r, axis)
            if not src: continue
            for c_idx in range(1, len(self.pt_indices)):
                dst = self.table.item(r, c_idx * 2 + axis)
                if dst and (dst.flags() & Qt.ItemFlag.ItemIsEditable):
                    dst.setText(src.text())

    def _apply(self):
        self.mw.undo_stack.push_state("Edit Grading Table", self.mw.project)
        for r, sz in enumerate(self.sizes):
            is_base = (sz == self.base_sz)
            for c_idx, pi in enumerate(self.pt_indices):
                gd = ensure_point_grading(self.piece.points[pi], self.ss)
                if is_base:
                    gd[sz] = zero_pair()
                else:
                    try: dx = float(self.table.item(r, c_idx * 2).text())
                    except ValueError: dx = 0.0
                    try: dy = float(self.table.item(r, c_idx * 2 + 1).text())
                    except ValueError: dy = 0.0
                    gd[sz] = list((round(to_mm(dx, self.unit), 3), round(to_mm(dy, self.unit), 3)))
        self.mw.canvas.render_project(self.mw.project)

    def _accept(self):
        self._apply()
        self.accept()

def open_edit_size_set(mw):
    if EditSizeSetDialog(mw, mw.project).exec() == QDialog.DialogCode.Accepted:
        mw.canvas.render_project(mw.project)

def open_edit_grading_table(mw):
    p = getattr(mw, "selected_piece", None) or (next(iter(mw.project.pieces)) if getattr(mw.project, "pieces", None) else None)
    if not p or not p.points:
        QMessageBox.information(mw, "Grading Table", "Select a pattern piece first.")
        return
    mw.selected_piece = p
    sel_pts = sorted(list(getattr(mw.canvas, "selected_pts", set()))) or list(range(len(p.points)))
    EditGradingTableDialog(mw, mw, p, sel_pts).exec()

def toggle_display_graded_sizes(mw):
    ss = ensure_size_set(mw.project)
    ss["visible"] = not ss.get("visible", True)
    mw.canvas.render_project(mw.project)

def cancel_grading(mw):
    p = getattr(mw, "selected_piece", None)
    if not p: return
    ss = ensure_size_set(mw.project)
    sel_pts = sorted(list(getattr(mw.canvas, "selected_pts", set()))) or list(range(len(p.points)))
    mw.undo_stack.push_state("Cancel Grading", mw.project)
    for idx in sel_pts:
        if 0 <= idx < len(p.points):
            p.points[idx].x9_grade = {sz: zero_pair() for sz in ss["sizes"]}
    mw.canvas.render_project(mw.project)

def attach_gemini_x9_grading_step1(main_win):
    orig_render = main_win.canvas.render_project
    def wrapped_render(project):
        res = orig_render(project)
        render_nested_graded_outlines(main_win.canvas, project)
        return res
    main_win.canvas.render_project = wrapped_render

    def sync_grading_toolbar():
        for tb in main_win.findChildren(QToolBar):
            texts = [a.text() for a in tb.actions()]
            if any("Edit Grade Table" in t or "Copy Grading" in t for t in texts):
                tb.clear()
                for label, fn in [
                    ("Edit Size Set", lambda: open_edit_size_set(main_win)),
                    ("Edit Grading Table", lambda: open_edit_grading_table(main_win)),
                    ("Display / Hide Graded Sizes", lambda: toggle_display_graded_sizes(main_win)),
                    ("Cancel Point / Piece Grading", lambda: cancel_grading(main_win)),
                ]:
                    act = QAction(label, main_win)
                    act.triggered.connect(fn)
                    tb.addAction(act)

    orig_cat = main_win._update_toolbar
    def wrapped_cat(cat_name: str):
        res = orig_cat(cat_name)
        if cat_name == "Pattern Grading":
            QTimer.singleShot(15, sync_grading_toolbar)
        return res
    main_win._update_toolbar = wrapped_cat
