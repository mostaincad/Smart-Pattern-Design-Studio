from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QComboBox, QTableWidget,
    QTableWidgetItem, QPushButton, QCheckBox, QHeaderView
)
from PySide6.QtGui import QColor
from core.units import LengthUnit, to_mm, from_mm
from core.grading_engine import DEFAULT_SIZE_SET, SIZE_COLORS

class GeminiGradingDialog(QDialog):
    def __init__(self, parent, project, piece, unit: LengthUnit, on_apply_cb):
        super().__init__(parent)
        self.setWindowTitle("Edit Size Set & Grading Table (dX / dY)")
        self.resize(620, 440)
        self.project, self.piece, self.unit, self.on_apply_cb = project, piece, unit, on_apply_cb
        lay = QVBoxLayout(self)

        top = QHBoxLayout()
        top.addWidget(QLabel("Base Size:"))
        self.base_combo = QComboBox()
        self.base_combo.addItems(DEFAULT_SIZE_SET)
        self.base_combo.setCurrentText(getattr(piece, "base_size", "M"))
        top.addWidget(self.base_combo)

        top.addWidget(QLabel("Grade Point:"))
        self.pt_combo = QComboBox()
        for i, pt in enumerate(piece.points):
            self.pt_combo.addItem(f"Point #{i+1} ({from_mm(pt.x, unit):.2f}, {from_mm(pt.y, unit):.2f} {unit.value})", i)
        self.pt_combo.currentIndexChanged.connect(self._load_table)
        top.addWidget(self.pt_combo)

        self.cb_show_nest = QCheckBox("Show Nested Sizes on Canvas")
        self.cb_show_nest.setChecked(True)
        top.addWidget(self.cb_show_nest)
        lay.addLayout(top)

        self.tbl = QTableWidget(len(DEFAULT_SIZE_SET), 4)
        self.tbl.setHorizontalHeaderLabels(["Active", "Size", f"dX ({unit.value})", f"dY ({unit.value})"])
        self.tbl.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        lay.addWidget(self.tbl)

        row_btns = QHBoxLayout()
        btn_auto = QPushButton("Auto-Fill Standard Grade Step")
        btn_auto.clicked.connect(self._auto_fill)
        btn_acc = QPushButton("Accept & Show Nested Grading")
        btn_acc.setStyleSheet("background: #0F766E; color: white; font-weight: bold; padding: 6px;")
        btn_acc.clicked.connect(self._accept_grade)
        btn_clr = QPushButton("Hide Nested")
        btn_clr.clicked.connect(self._hide_grade)
        row_btns.addWidget(btn_auto); row_btns.addWidget(btn_acc); row_btns.addWidget(btn_clr)
        lay.addLayout(row_btns)

        self._load_table()

    def _load_table(self):
        pt_i = self.pt_combo.currentData()
        if pt_i is None: pt_i = 0
        rules = getattr(self.piece, "grade_rules", dict()).get(pt_i, dict())
        active_sizes = list(getattr(self.piece, "size_set", DEFAULT_SIZE_SET))
        for r, sz in enumerate(DEFAULT_SIZE_SET):
            chk = QTableWidgetItem()
            chk.setCheckState(2 if sz in active_sizes else 0)
            self.tbl.setItem(r, 0, chk)
            it_sz = QTableWidgetItem(sz)
            it_sz.setForeground(QColor(SIZE_COLORS.get(sz, "#111827")))
            self.tbl.setItem(r, 1, it_sz)
            dx_m, dy_m = rules.get(sz, (0.0, 0.0))
            self.tbl.setItem(r, 2, QTableWidgetItem(f"{from_mm(dx_m, self.unit):.2f}"))
            self.tbl.setItem(r, 3, QTableWidgetItem(f"{from_mm(-dy_m, self.unit):.2f}"))

    def _auto_fill(self):
        base_sz = self.base_combo.currentText()
        b_idx = DEFAULT_SIZE_SET.index(base_sz)
        for r, sz in enumerate(DEFAULT_SIZE_SET):
            step = r - b_idx
            self.tbl.item(r, 2).setText(f"{from_mm(step * 10.0, self.unit):.2f}")
            self.tbl.item(r, 3).setText(f"{from_mm(step * 6.0, self.unit):.2f}")

    def _accept_grade(self):
        pt_i = self.pt_combo.currentData()
        if pt_i is None: pt_i = 0
        if not hasattr(self.piece, "grade_rules"):
            self.piece.grade_rules = dict()
        if pt_i not in self.piece.grade_rules:
            self.piece.grade_rules[pt_i] = dict()
        sel_sizes = list()
        for r, sz in enumerate(DEFAULT_SIZE_SET):
            if self.tbl.item(r, 0).checkState() == 2:
                sel_sizes.append(sz)
            try: dx_u = float(self.tbl.item(r, 2).text())
            except Exception: dx_u = 0.0
            try: dy_u = float(self.tbl.item(r, 3).text())
            except Exception: dy_u = 0.0
            self.piece.grade_rules[pt_i][sz] = (to_mm(dx_u, self.unit), -to_mm(dy_u, self.unit))
        for p in self.project.pieces:
            p.size_set = sel_sizes if sel_sizes else list(DEFAULT_SIZE_SET)
            p.base_size = self.base_combo.currentText()
            p.show_nested = self.cb_show_nest.isChecked()
        self.on_apply_cb()
        self.accept()

    def _hide_grade(self):
        for p in self.project.pieces:
            p.show_nested = False
        self.on_apply_cb()
        self.accept()

def open_grading_tool(main_win):
    if not getattr(main_win, 'selected_piece', None) and getattr(main_win.project, 'pieces', None):
        main_win.selected_piece = next(iter(main_win.project.pieces))
    if not getattr(main_win, 'selected_piece', None): return
    GeminiGradingDialog(main_win, main_win.project, main_win.selected_piece, main_win.current_unit, lambda: (main_win.undo_stack.push_state('Pattern Grading', main_win.project), main_win.canvas.render_project(main_win.project))).exec()
