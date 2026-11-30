from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QFormLayout, QComboBox, QDoubleSpinBox, QLineEdit,
    QPushButton, QDialogButtonBox, QLabel, QHBoxLayout, QMessageBox
)
from core.units import LengthUnit, to_mm, from_mm
from models.project import InternalLine
from core.interline_split_ops import split_piece_by_internal_line

class InterlineModifyDialog(QDialog):
    def __init__(self, parent, project, piece, unit: LengthUnit, on_refresh_cb):
        super().__init__(parent)
        self.setWindowTitle("Interline Modify & Split Tool")
        self.resize(450, 340)
        self.project, self.piece, self.unit, self.on_refresh_cb = project, piece, unit, on_refresh_cb
        lay = QVBoxLayout(self)

        form = QFormLayout()
        self.line_combo = QComboBox()
        self._reload_combo()

        self.dx_spin = QDoubleSpinBox(); self.dx_spin.setRange(-2000.0, 2000.0); self.dx_spin.setDecimals(2); self.dx_spin.setSuffix(f" {unit.value}")
        self.dy_spin = QDoubleSpinBox(); self.dy_spin.setRange(-2000.0, 2000.0); self.dy_spin.setDecimals(2); self.dy_spin.setSuffix(f" {unit.value}")
        self.txt_edit = QLineEdit(); self.txt_edit.setPlaceholderText("e.g. PLACKET / FOLD / SSSS")

        form.addRow("Select Interline / Drawn Object:", self.line_combo)
        form.addRow("Move Offset dX:", self.dx_spin)
        form.addRow("Move Offset dY:", self.dy_spin)
        form.addRow("Internal Text Label:", self.txt_edit)
        lay.addLayout(form)

        row1 = QHBoxLayout()
        btn_move = QPushButton("Move Selected Line")
        btn_move.setStyleSheet("background: #0F766E; color: white; font-weight: bold; padding: 5px;")
        btn_move.clicked.connect(self._move_line)

        btn_txt = QPushButton("Add / Update Text")
        btn_txt.setStyleSheet("background: #1D4ED8; color: white; font-weight: bold; padding: 5px;")
        btn_txt.clicked.connect(self._add_text)
        row1.addWidget(btn_move); row1.addWidget(btn_txt)
        lay.addLayout(row1)

        row2 = QHBoxLayout()
        btn_split = QPushButton("Cut / Split Piece by Selected Line")
        btn_split.setStyleSheet("background: #B45309; color: white; font-weight: bold; padding: 5px;")
        btn_split.clicked.connect(self._split_piece)

        btn_del = QPushButton("Delete Selected Line")
        btn_del.setStyleSheet("background: #DC2626; color: white; font-weight: bold; padding: 5px;")
        btn_del.clicked.connect(self._del_line)
        row2.addWidget(btn_split); row2.addWidget(btn_del)
        lay.addLayout(row2)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        btns.rejected.connect(self.accept)
        lay.addWidget(btns)

    def _reload_combo(self):
        self.line_combo.clear()
        ils = getattr(self.piece, "internal_lines", list())
        for i, il in enumerate(ils):
            lbl = getattr(il, "label", "")
            tag = f" | Text: {lbl}" if lbl else ""
            self.line_combo.addItem(
                f"{i+1}. [{il.line_type}] ({from_mm(il.x1, self.unit):.2f}, {from_mm(il.y1, self.unit):.2f}) -> ({from_mm(il.x2, self.unit):.2f}, {from_mm(il.y2, self.unit):.2f}) {self.unit.value}{tag}", i
            )

    def _move_line(self):
        idx = self.line_combo.currentData()
        ils = getattr(self.piece, "internal_lines", list())
        if idx is None or idx < 0 or idx >= len(ils): return
        dx_m = to_mm(self.dx_spin.value(), self.unit)
        dy_m = -to_mm(self.dy_spin.value(), self.unit)
        ils[idx].x1 = round(ils[idx].x1 + dx_m, 2); ils[idx].x2 = round(ils[idx].x2 + dx_m, 2)
        ils[idx].y1 = round(ils[idx].y1 + dy_m, 2); ils[idx].y2 = round(ils[idx].y2 + dy_m, 2)
        self._reload_combo(); self.on_refresh_cb("Move Interline")

    def _add_text(self):
        idx = self.line_combo.currentData()
        ils = getattr(self.piece, "internal_lines", list())
        txt = self.txt_edit.text().strip()
        if idx is None or idx < 0 or idx >= len(ils) or not txt: return
        ils[idx].label = txt
        self._reload_combo(); self.on_refresh_cb("Add Interline Text")

    def _del_line(self):
        idx = self.line_combo.currentData()
        ils = getattr(self.piece, "internal_lines", list())
        if idx is None or idx < 0 or idx >= len(ils): return
        ils.pop(idx)
        self._reload_combo(); self.on_refresh_cb("Delete Interline")

    def _split_piece(self):
        idx = self.line_combo.currentData()
        if idx is None: return
        parts = split_piece_by_internal_line(self.piece, idx)
        if len(parts) < 2:
            QMessageBox.warning(self, "Split Piece", "Selected line must cross completely from one boundary edge to another to split the piece.")
            return
        self.project.pieces.remove(self.piece)
        for p in parts:
            self.project.pieces.append(p)
        self.on_refresh_cb("Cut / Split Piece")
        self.accept()
