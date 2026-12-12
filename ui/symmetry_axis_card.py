# -*- coding: utf-8 -*-
import math
from PySide6.QtWidgets import (
    QCheckBox, QGroupBox, QHBoxLayout, QLabel, QMessageBox, QPushButton, QVBoxLayout
)
from Tools.Garment_Construction.symmetry_fold_engine import (
    define_symmetry_axis,
    delete_symmetry_axis,
    fold_symmetric_piece,
    get_symmetry_axis_points,
    unfold_symmetric_piece,
)

class SymmetryAxisCard(QGroupBox):
    def __init__(self, main_win):
        super().__init__("Symmetry axis")
        self.mw = main_win
        self.setStyleSheet(
            "QGroupBox { font-weight: bold; color: #15803D; border: 1.5px solid #16A34A; "
            "border-radius: 5px; margin-top: 6px; padding-top: 10px; background: #F0FDF4; } "
            "QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 4px; }"
        )
        lay = QVBoxLayout(self)
        lay.setSpacing(5)
        lay.setContentsMargins(8, 8, 8, 8)

        self.lbl_status = QLabel("No symmetry axis defined")
        self.lbl_status.setStyleSheet("font-weight: normal; color: #166534; font-size: 11px;")
        lay.addWidget(self.lbl_status)

        self.chk_fold = QCheckBox("Symmetrical fold")
        self.chk_fold.setStyleSheet("font-weight: bold; color: #0F172A;")
        self.chk_fold.toggled.connect(self._on_fold_toggled)
        lay.addWidget(self.chk_fold)

        row = QHBoxLayout()
        row.setSpacing(4)
        self.btn_make = QPushButton("Make symmetry axis")
        self.btn_make.setStyleSheet("background:#16A34A;color:white;font-weight:bold;padding:5px 6px;border-radius:3px;")
        self.btn_make.clicked.connect(self._on_make_axis)

        self.btn_del = QPushButton("Delete symmetry axis")
        self.btn_del.setStyleSheet("background:#DC2626;color:white;font-weight:bold;padding:5px 6px;border-radius:3px;")
        self.btn_del.clicked.connect(self._on_delete_axis)

        row.addWidget(self.btn_make)
        row.addWidget(self.btn_del)
        lay.addLayout(row)

    def _active_piece(self):
        p = getattr(self.mw, "selected_piece", None)
        if not p and getattr(self.mw, "project", None) and self.mw.project.pieces:
            p = next(iter(self.mw.project.pieces))
            self.mw.selected_piece = p
        return p

    def _has_axis(self, p) -> bool:
        if not p:
            return False
        for il in getattr(p, "internal_lines", None) or []:
            if any(k in str(getattr(il, "line_type", "")).lower() for k in ("sym", "fold")):
                return True
        if getattr(p, "symmetry_axis_pts", None):
            return True
        return int(getattr(p, "fold_edge_idx", -1) or -1) >= 0

    def sync_from_piece(self, p=None):
        p = p or self._active_piece()
        has_ax = self._has_axis(p)
        self.chk_fold.blockSignals(True)
        if has_ax:
            _, (ax, ay), (bx, by) = get_symmetry_axis_points(p)
            dx, dy = bx - ax, by - ay
            sides = [dx * (pt.y - ay) - dy * (pt.x - ax) for pt in getattr(p, "points", [])]
            is_unfolded = any(s > 3.0 for s in sides) and any(s < -3.0 for s in sides)
            is_folded = not is_unfolded
            p.is_symmetrical_fold = is_folded
            self.chk_fold.setChecked(is_folded)
            self.lbl_status.setText(f"Active Axis ({'Folded 1x' if is_folded else 'Unfolded 2x'})")
        else:
            self.chk_fold.setChecked(False)
            self.lbl_status.setText("Select edge/line or click Make symmetry axis")
        self.chk_fold.blockSignals(False)

    def toggle_fold_unfold(self, force_mode=None) -> bool:
        p = self._active_piece()
        if not p:
            return False
        if not self._has_axis(p):
            QMessageBox.information(self.mw, "Symmetry axis", "The object you selected to symmetrize doesn't have a symmetry axis!")
            return False
        _, (ax, ay), (bx, by) = get_symmetry_axis_points(p)
        dx, dy = bx - ax, by - ay
        sides = [dx * (pt.y - ay) - dy * (pt.x - ax) for pt in getattr(p, "points", [])]
        is_unfolded = any(s > 3.0 for s in sides) and any(s < -3.0 for s in sides)
        self.mw.undo_stack.push_state("Symmetry Fold / Unfold", self.mw.project)
        if force_mode == "FOLD":
            ok = fold_symmetric_piece(p)
        elif force_mode == "UNFOLD":
            ok = unfold_symmetric_piece(p)
        else:
            ok = fold_symmetric_piece(p) if is_unfolded else unfold_symmetric_piece(p)
        if ok:
            if hasattr(self.mw, "right_panel"):
                try: self.mw.right_panel.set_piece(p)
                except Exception: pass
            self.sync_from_piece(p)
            self.mw.canvas.render_project(self.mw.project)
        return ok

    def _on_fold_toggled(self, checked: bool):
        p = self._active_piece()
        if not p or not self._has_axis(p):
            self.chk_fold.blockSignals(True)
            self.chk_fold.setChecked(False)
            self.chk_fold.blockSignals(False)
            QMessageBox.information(self.mw, "Symmetry axis", "The object you selected to symmetrize doesn't have a symmetry axis!")
            return
        self.toggle_fold_unfold(force_mode="FOLD" if checked else "UNFOLD")

    def _on_make_axis(self):
        p = self._active_piece()
        if not p:
            return
        self.mw.undo_stack.push_state("Make Symmetry Axis", self.mw.project)
        ils = list(getattr(p, "internal_lines", []))
        sel_idx = getattr(self.mw.canvas, "selected_il_idx", -1)
        if 0 <= sel_idx < len(ils):
            il = ils[sel_idx]
            il.line_type = "symmetry_fold"
            il.label = "SYMMETRY AXIS"
            il.color = "#16A34A"
            define_symmetry_axis(p, -1, (il.x1, il.y1), (il.x2, il.y2))
        else:
            define_symmetry_axis(p, -1)
            _, p1, p2 = get_symmetry_axis_points(p)
            from models.project import InternalLine
            p.internal_lines = [x for x in ils if not any(k in str(getattr(x, "line_type", "")).lower() for k in ("sym", "fold"))]
            fl = InternalLine(p1[0], p1[1], p2[0], p2[1], "symmetry_fold")
            fl.label = "SYMMETRY AXIS"
            fl.color = "#16A34A"
            p.internal_lines.append(fl)
        self.sync_from_piece(p)
        self.mw.canvas.render_project(self.mw.project)

    def _on_delete_axis(self):
        p = self._active_piece()
        if not p:
            return
        self.mw.undo_stack.push_state("Delete Symmetry Axis", self.mw.project)
        delete_symmetry_axis(p)
        self.sync_from_piece(p)
        self.mw.canvas.render_project(self.mw.project)
