import copy
import math

from PySide6.QtCore import QPointF, QTimer
from PySide6.QtGui import QAction, QColor, QPainterPath, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDoubleSpinBox,
    QGraphicsPathItem,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QMessageBox,
    QPushButton,
    QToolBar,
    QVBoxLayout,
)

from models.project import PatternPoint


def _point_to_seg_dist(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 <= 1e-9:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))

def classify_protected_points(piece, corner_angle_deg: float = 25.0) -> set:
    """Identify Protected Main Points (corners, endpoints, notches, graded anchors) that MUST NEVER be removed."""
    pts = list(getattr(piece, "points", list()))
    n = len(pts)
    if n <= 4:
        return set(range(n))

    protected = {0}
    for i in range(n):
        pt = pts[i]
        ptype = str(getattr(pt, "point_type", "corner")).lower()
        # Protect explicit corners, notches, darts, or points with non-zero grading rules
        gd = getattr(pt, "x9_grade", None)
        has_grade = isinstance(gd, dict) and any(
            isinstance(v, list) and len(v) >= 2 and (abs(float(v.__getitem__(0))) > 1e-4 or abs(float(v.__getitem__(1))) > 1e-4)
            for v in gd.values()
        )
        if has_grade or ptype in ("notch", "dart", "dart_tip", "apex"):
            protected.add(i)
            continue

        p_prev = pts[(i - 1) % n]
        p_next = pts[(i + 1) % n]
        v1x, v1y = pt.x - p_prev.x, pt.y - p_prev.y
        v2x, v2y = p_next.x - pt.x, p_next.y - pt.y
        l1, l2 = math.hypot(v1x, v1y), math.hypot(v2x, v2y)
        if l1 <= 1e-5 or l2 <= 1e-5:
            continue
        cos_a = max(-1.0, min(1.0, (v1x * v2x + v1y * v2y) / (l1 * l2)))
        turn_deg = math.degrees(math.acos(cos_a))
        if turn_deg >= corner_angle_deg:
            protected.add(i)
    return protected

def analyze_and_optimize_contour(piece, tol_mm: float = 0.35, fit_bezier: bool = True, corner_deg: float = 25.0) -> dict:
    """Compute exact Protected, Excess, Removable, Remaining point counts and Max Deviation without mutating piece."""
    pts = list(getattr(piece, "points", list()))
    n = len(pts)
    protected = classify_protected_points(piece, corner_deg)
    if n <= 4:
        return {
            "original_count": n,
            "protected_indices": sorted(protected),
            "retained_indices": list(range(n)),
            "removed_indices": list(),
            "max_deviation_mm": 0.0,
            "optimized_points": copy.deepcopy(pts),
        }

    prot_sorted = sorted(protected)
    if prot_sorted.__getitem__(0) != 0:
        prot_sorted.insert(0, 0)

    def _rdp_indices(idx_run: list, eps: float) -> list:
        if len(idx_run) <= 2:
            return idx_run
        i1, i2 = idx_run.__getitem__(0), idx_run[-1]
        p1, p2 = pts[i1], pts[i2]
        max_d, best_k = -1.0, -1
        for k in range(1, len(idx_run) - 1):
            pk = pts[idx_run[k]]
            d = _point_to_seg_dist(pk.x, pk.y, p1.x, p1.y, p2.x, p2.y)
            if d > max_d:
                max_d, best_k = d, k
        if max_d > eps and best_k != -1:
            left = _rdp_indices(idx_run[:best_k + 1], eps)
            right = _rdp_indices(idx_run[best_k:], eps)
            return left[:-1] + right
        return [i1, i2]

    retained_set = set(prot_sorted)
    max_dev = 0.0
    m = len(prot_sorted)
    for seg_k in range(m):
        a_idx = prot_sorted[seg_k]
        b_idx = prot_sorted[(seg_k + 1) % m]
        if b_idx > a_idx:
            run = list(range(a_idx, b_idx + 1))
        else:
            run = list(range(a_idx, n)) + list(range(b_idx + 1))
        kept_run = _rdp_indices(run, tol_mm)
        for ki in kept_run:
            retained_set.add(ki)
        # Measure maximum perpendicular deviation of removed points in this run
        for pos_r in range(len(kept_run) - 1):
            u_idx = kept_run[pos_r]
            v_idx = kept_run[pos_r + 1]
            # Find intermediate points between u_idx and v_idx
            cur_i = (u_idx + 1) % n
            while cur_i != v_idx:
                d_err = _point_to_seg_dist(pts[cur_i].x, pts[cur_i].y, pts[u_idx].x, pts[u_idx].y, pts[v_idx].x, pts[v_idx].y)
                max_dev = max(max_dev, d_err)
                cur_i = (cur_i + 1) % n

    retained_sorted = sorted(retained_set)
    removed_sorted = [i for i in range(n) if i not in retained_set]

    opt_pts = list()
    for pos_idx, orig_i in enumerate(retained_sorted):
        orig_pt = pts[orig_i]
        is_main = orig_i in protected
        npt = PatternPoint(round(orig_pt.x, 3), round(orig_pt.y, 3), "corner" if is_main else "curve", bool(is_main))
        if hasattr(orig_pt, "x9_grade"):
            npt.x9_grade = copy.deepcopy(orig_pt.x9_grade)
        if hasattr(orig_pt, "_x9_assigned_sizes"):
            npt._x9_assigned_sizes = copy.deepcopy(orig_pt._x9_assigned_sizes)
        if hasattr(orig_pt, "grade_name"):
            npt.grade_name = orig_pt.grade_name

        # Fit smooth cubic Bezier handles across curved runs where intermediate points were simplified
        if fit_bezier:
            next_orig_i = retained_sorted[(pos_idx + 1) % len(retained_sorted)]
            span_count = (next_orig_i - orig_i) if next_orig_i > orig_i else (n - orig_i + next_orig_i)
            if span_count >= 3:
                sub_pts = [pts[(orig_i + step) % n] for step in range(span_count + 1)]
                pA, pB = sub_pts.__getitem__(0), sub_pts[-1]
                pM1 = sub_pts[len(sub_pts) // 3]
                pM2 = sub_pts[(2 * len(sub_pts)) // 3]
                npt.ctrl_x = round((18.0 * pM1.x - 9.0 * pM2.x - 5.0 * pA.x + 2.0 * pB.x) / 6.0, 3)
                npt.ctrl_y = round((18.0 * pM1.y - 9.0 * pM2.y - 5.0 * pA.y + 2.0 * pB.y) / 6.0, 3)
                npt.ctrl2_x = round((-9.0 * pM1.x + 18.0 * pM2.x + 2.0 * pA.x - 5.0 * pB.x) / 6.0, 3)
                npt.ctrl2_y = round((-9.0 * pM1.y + 18.0 * pM2.y + 2.0 * pA.y - 5.0 * pB.y) / 6.0, 3)
        opt_pts.append(npt)

    return {
        "original_count": n,
        "protected_indices": prot_sorted,
        "retained_indices": retained_sorted,
        "removed_indices": removed_sorted,
        "max_deviation_mm": round(max_dev, 4),
        "optimized_points": opt_pts,
    }

class OptimizeCurvePointsDialog(QDialog):
    """User-Controlled Curve Point Optimization Dialog with Analyze Only, Before/After Overlay, Tolerance & Undo/Redo"""
    def __init__(self, parent, main_win):
        super().__init__(parent)
        self.mw = main_win
        self.setWindowTitle("Optimize Curve Points — Protected Main Point & Curve Reduction")
        self.resize(480, 370)
        self.piece = getattr(main_win, "selected_piece", None)
        if not self.piece and getattr(main_win.project, "pieces", None):
            self.piece = next(iter(main_win.project.pieces))
        self._overlay_items = list()
        self._last_report = None

        lay = QVBoxLayout(self)
        pc_label = f"{self.piece.name} [{self.piece.code}]" if self.piece else "No Pattern Selected"
        lbl_hdr = QLabel(f"Target Pattern Piece: {pc_label}")
        lbl_hdr.setStyleSheet("font-weight:bold; font-size:12px; color:#0F766E;")
        lay.addWidget(lbl_hdr)

        gb_cfg = QGroupBox("Optimization & Protection Settings")
        g = QGridLayout(gb_cfg)
        g.addWidget(QLabel("Geometric Tolerance (mm):"), 0, 0)
        self.sp_tol = QDoubleSpinBox()
        self.sp_tol.setRange(0.05, 5.00); self.sp_tol.setSingleStep(0.05); self.sp_tol.setDecimals(2); self.sp_tol.setValue(0.35)
        self.sp_tol.valueChanged.connect(self._run_analyze_and_preview)
        g.addWidget(self.sp_tol, 0, 1)

        g.addWidget(QLabel("Corner Protection Angle (°):"), 1, 0)
        self.sp_ang = QDoubleSpinBox()
        self.sp_ang.setRange(10.0, 85.0); self.sp_ang.setSingleStep(5.0); self.sp_ang.setValue(25.0)
        self.sp_ang.valueChanged.connect(self._run_analyze_and_preview)
        g.addWidget(self.sp_ang, 1, 1)

        self.chk_bezier = QCheckBox("Reconstruct Smooth Cubic Bezier Curves")
        self.chk_bezier.setChecked(True)
        self.chk_bezier.toggled.connect(self._run_analyze_and_preview)
        g.addWidget(self.chk_bezier, 2, 0, 1, 2)
        lay.addWidget(gb_cfg)

        gb_rep = QGroupBox("Point Classification & Geometric Deviation Report")
        r_lay = QVBoxLayout(gb_rep)
        self.lbl_report = QLabel("Click 'Analyze Only' or 'Preview Before/After' to inspect points.")
        self.lbl_report.setStyleSheet("font-family: Consolas, monospace; font-size:11px;")
        r_lay.addWidget(self.lbl_report)
        lay.addWidget(gb_rep)

        mid_btns = QHBoxLayout()
        btn_analyze = QPushButton("Analyze Only")
        btn_preview = QPushButton("Preview Before/After")
        btn_analyze.clicked.connect(lambda: self._run_analyze_and_preview(draw_overlay=False))
        btn_preview.clicked.connect(lambda: self._run_analyze_and_preview(draw_overlay=True))
        mid_btns.addWidget(btn_analyze); mid_btns.addWidget(btn_preview)
        lay.addLayout(mid_btns)

        bot_btns = QHBoxLayout()
        btn_apply = QPushButton("Apply")
        btn_apply.setStyleSheet("background:#0F766E; color:white; font-weight:bold; padding:6px 18px;")
        btn_cancel = QPushButton("Cancel")
        btn_apply.clicked.connect(self._apply_optimization)
        btn_cancel.clicked.connect(self._cancel_close)
        bot_btns.addStretch(); bot_btns.addWidget(btn_apply); bot_btns.addWidget(btn_cancel)
        lay.addLayout(bot_btns)

        self._run_analyze_and_preview(draw_overlay=True)

    def _clear_overlay(self):
        for it in self._overlay_items:
            try:
                if it.scene() is self.mw.canvas.scene:
                    self.mw.canvas.scene.removeItem(it)
            except Exception:
                pass
        self._overlay_items.clear()

    def _run_analyze_and_preview(self, draw_overlay: bool = True):
        self._clear_overlay()
        if not self.piece or len(self.piece.points) < 3:
            return
        rep = analyze_and_optimize_contour(
            self.piece,
            tol_mm=self.sp_tol.value(),
            fit_bezier=self.chk_bezier.isChecked(),
            corner_deg=self.sp_ang.value(),
        )
        self._last_report = rep
        orig_n = rep["original_count"]
        prot_n = len(rep["protected_indices"])
        rem_n = len(rep["removed_indices"])
        keep_n = len(rep["retained_indices"])
        curve_n = max(0, keep_n - prot_n)
        max_dev = rep["max_deviation_mm"]

        self.lbl_report.setText(
            f"Original Point Count       : {orig_n}\n"
            f"Protected Main Points      : {prot_n}  (Green Squares — Locked)\n"
            f"Retained Curve Points      : {curve_n}  (Blue Dots — Shape Preserved)\n"
            f"Removed Excess Points      : {rem_n}  (Red Crosses — Redundant)\n"
            f"Final Optimized Point Count: {keep_n}\n"
            f"Max Geometric Deviation    : {max_dev:.4f} mm  (Tolerance: {self.sp_tol.value():.2f} mm)"
        )

        if draw_overlay:
            px, py = getattr(self.piece, "position", (0.0, 0.0))
            pts = self.piece.points
            # Draw Protected Main Points (Green Squares)
            p_prot = QPainterPath()
            for idx in rep["protected_indices"]:
                p_prot.addRect(px + pts[idx].x - 4.0, py + pts[idx].y - 4.0, 8.0, 8.0)
            pen_g = QPen(QColor("#16A34A"), 2.0); pen_g.setCosmetic(True)
            it_g = QGraphicsPathItem(p_prot); it_g.setPen(pen_g); it_g.setZValue(9995)
            self.mw.canvas.scene.addItem(it_g); self._overlay_items.append(it_g)

            # Draw Retained Curve Points (Blue Circles)
            p_keep = QPainterPath()
            for idx in rep["retained_indices"]:
                if idx not in rep["protected_indices"]:
                    p_keep.addEllipse(QPointF(px + pts[idx].x, py + pts[idx].y), 3.5, 3.5)
            pen_b = QPen(QColor("#2563EB"), 1.8); pen_b.setCosmetic(True)
            it_b = QGraphicsPathItem(p_keep); it_b.setPen(pen_b); it_b.setZValue(9995)
            self.mw.canvas.scene.addItem(it_b); self._overlay_items.append(it_b)

            # Draw Removable Excess Points (Red X)
            p_rem = QPainterPath()
            for idx in rep["removed_indices"]:
                cx, cy = px + pts[idx].x, py + pts[idx].y
                p_rem.moveTo(cx - 3.5, cy - 3.5); p_rem.lineTo(cx + 3.5, cy + 3.5)
                p_rem.moveTo(cx - 3.5, cy + 3.5); p_rem.lineTo(cx + 3.5, cy - 3.5)
            pen_r = QPen(QColor("#DC2626"), 1.6); pen_r.setCosmetic(True)
            it_r = QGraphicsPathItem(p_rem); it_r.setPen(pen_r); it_r.setZValue(9996)
            self.mw.canvas.scene.addItem(it_r); self._overlay_items.append(it_r)

    def _apply_optimization(self):
        self._clear_overlay()
        if not self.piece or not self._last_report:
            self.reject()
            return
        opt_pts = self._last_report["optimized_points"]
        if len(opt_pts) < 3:
            QMessageBox.warning(self, "Optimization Rejected", "Optimized contour must retain at least 3 valid points.")
            return
        self.mw.undo_stack.push_state("Optimize Curve Points", self.mw.project)
        self.piece.points = opt_pts
        self.mw.canvas.selected_pts = set()
        self.mw.canvas.render_project(self.mw.project)
        self.mw.statusBar().showMessage(
            f"Optimized {self.piece.name}: {self._last_report['original_count']} -> {len(opt_pts)} pts (Max Dev: {self._last_report['max_deviation_mm']:.4f} mm).",
            6000
        )
        self.accept()

    def _cancel_close(self):
        self._clear_overlay()
        self.reject()

def attach_pro_curve_point_optimizer(main_win):
    def _inject_optimizer_btn():
        for tb in main_win.findChildren(QToolBar):
            texts = [a.text() for a in tb.actions()]
            if any("Curve Handles" in t or "Smooth Curve" in t or "Move Point" in t for t in texts):
                if "Optimize Curve Points" not in texts:
                    tb.addSeparator()
                    act = QAction("Optimize Curve Points", main_win)
                    act.setToolTip("Analyze and reduce excess DXF curve points while protecting main corners and notches")
                    act.triggered.connect(lambda: OptimizeCurvePointsDialog(main_win, main_win).exec())
                    tb.addAction(act)

    orig_cat = main_win._update_toolbar
    def wrapped_cat(cat_name: str):
        res = orig_cat(cat_name)
        if cat_name == "Geometry Editing":
            QTimer.singleShot(25, _inject_optimizer_btn)
        return res
    main_win._update_toolbar = wrapped_cat
    QTimer.singleShot(250, _inject_optimizer_btn)
