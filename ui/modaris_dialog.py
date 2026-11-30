from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QVBoxLayout,
)

from core.modaris_drafting import add_parallel_internal_line
from core.units import LengthUnit, from_mm, to_mm


class ModarisParallelDialog(QDialog):
    def __init__(self, parent, piece, unit: LengthUnit, on_update_cb):
        super().__init__(parent)
        self.setWindowTitle("Modaris Parallel & Construction Lines")
        self.resize(420, 340)
        self.piece, self.unit, self.on_update_cb = piece, unit, on_update_cb
        lay = QVBoxLayout(self)

        form = QFormLayout()
        self.edge_combo = QComboBox()
        n = len(piece.points)
        for i in range(n):
            a, b = piece.points[i], piece.points[(i + 1) % n]
            self.edge_combo.addItem(f"Edge {i+1}: ({from_mm(a.x, unit):.1f}, {from_mm(a.y, unit):.1f}) -> ({from_mm(b.x, unit):.1f}, {from_mm(b.y, unit):.1f})", i)

        self.dist_spin = QDoubleSpinBox()
        self.dist_spin.setRange(-2000.0, 2000.0)
        self.dist_spin.setDecimals(2)
        self.dist_spin.setValue(round(from_mm(30.0, unit), 2))
        self.dist_spin.setSuffix(f" {unit.value}")

        form.addRow("Reference Boundary Edge:", self.edge_combo)
        form.addRow("Parallel Offset Distance:", self.dist_spin)
        lay.addLayout(form)

        btn_row = QHBoxLayout()
        btn_add = QPushButton("Add Parallel Line")
        btn_add.setStyleSheet("background: #0F766E; color: white; font-weight: bold; padding: 5px;")
        btn_add.clicked.connect(self._add_parallel)
        btn_clr = QPushButton("Clear Construction Lines")
        btn_clr.clicked.connect(self._clear_lines)
        btn_row.addWidget(btn_add); btn_row.addWidget(btn_clr)
        lay.addLayout(btn_row)

        lay.addWidget(QLabel("Active Parallel / Construction Lines:"))
        self.lst = QListWidget()
        self._refresh_list()
        lay.addWidget(self.lst)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        btns.rejected.connect(self.accept)
        lay.addWidget(btns)

    def _refresh_list(self):
        self.lst.clear()
        for idx, il in enumerate(self.piece.internal_lines):
            self.lst.addItem(f"{idx+1}. [{il.line_type}] ({from_mm(il.x1, self.unit):.2f}, {from_mm(il.y1, self.unit):.2f}) -> ({from_mm(il.x2, self.unit):.2f}, {from_mm(il.y2, self.unit):.2f}) {self.unit.value}")

    def _add_parallel(self):
        e_idx = self.edge_combo.currentData()
        d_mm = to_mm(self.dist_spin.value(), self.unit)
        if add_parallel_internal_line(self.piece, e_idx, d_mm):
            self._refresh_list()
            self.on_update_cb()

    def _clear_lines(self):
        self.piece.internal_lines.clear()
        self._refresh_list()
        self.on_update_cb()
