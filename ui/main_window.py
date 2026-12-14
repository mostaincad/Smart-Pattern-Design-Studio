from PySide6.QtGui import QPen, QColor, QBrush, QPainter, QFont
import math
from PySide6.QtCore import QObject, QEvent
import copy

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QToolBar,
    QToolButton,
    QVBoxLayout,
    QWidget,
)
from shapely.geometry import Polygon

from canvas.cad_canvas import CADCanvas
from core.cad_icons import make_cad_icon
from core.garment_ops import (
    add_dart_on_edge,
    add_hem_turnup_on_edge,
    add_pleat_on_edge,
    add_typed_notch_on_edge,
    create_corner_notch_at_point,
    create_distance_or_percent_notch,
    create_intersection_notches,
    reposition_notch_from_props,
)
from core.modaris_drafting import (
    add_point_along_internal_line,
    create_modaris_parallel_with_edge_points,
)
from core.shape_ops import (
    align_selected_points,
    angle_three_points_deg,
    apply_shrinkage_to_points,
    compute_segment_arc_length_mm,
    create_arc_sector_points,
    create_circle_points,
    distance_mm,
    divide_segment_equal,
    find_nearest_edge_info,
    insert_point_at_edge_distance,
    insert_signed_points_from_vertex,
    mirror_piece_across_segment,
    modify_bezier_curve_length,
    offset_curve_segment,
    project_point_on_segment,
    round_single_corner,
    set_curve_inward_with_tangent_angle,
    set_piece_origin_to_point,
    set_segment_length,
    smooth_bezier_points,
    trace_intersection_contour,
)
from core.undo_stack import UndoStack
from core.units import LengthUnit, from_mm, parse_unit, to_mm
from models.project import (
    DrillHole,
    InternalLine,
    Notch,
    PatternPiece,
    PatternPoint,
    create_default_sample_project,
)
from persistence.spd_format import load_spd_project, save_spd_project
from ui.dialogs import EditorSettingsDialog, PiecePropertiesTableDialog
from ui.left_toolbar import LeftToolPanel
from ui.properties_panel import RightPropertiesPanel

SUBTOOLS = {
    "Pattern Management": [
        "Select Pattern", "Duplicate Piece", "Rotate Piece (deg)", "Flip Horizontal", "Flip Vertical",
        "Piece Shrinkage (%)", "Extract Seam Line", "Uniform Seam Allowance",
        "Align Pieces (Top)", "Arrange Patterns", "Piece Properties Table", "Delete Piece"
    ],
    "Geometry Editing": [
        "Select & Drag Point", "Add New Point", "Delete Selected Point",
        "Cusp Point", "Smooth Point (R)", "90° Defined Cusp (V)", "Curve Bulge",
        "Divide Segment", "Set Segment Length", "Convert Line to Curve", "Convert Curve to Line",
        "Modify Curve Length", "Curve Offset", "Round Selected Corner",
        "Align Points Horizontal", "Align Points Vertical", "Split / Break Contour", "Join / Merge Points", "Set Piece Origin"
    ],
    "Drafting Tools": [
        "Parallel", "Edit Parallel", "Delete Parallel Line", "Text Line",
        "Draw Rectangle", "Draw Circle", "Draw Arc", "Draw Line / Polygon",
        "Draw Smooth Curve", "Trace Intersection Contour", "Finish Drawing"
    ],
    "Garment Construction": [
        "Create Grain Axis", "Create Grain Axis to All", "Align Grain H", "Align Grain V",
        "Define Symmetry Axis", "Unfold Symmetric Piece", "Set Fold Line",
        "Create Dart", "Slash & Spread", "Add Pleat (Knife/Box)",
        "Create Distance Notch", "Create Percent Notch", "Intersection Notch",
        "Corner Notch", "Add Multiple Notches", "Delete Notch",
        "Add Internal Line", "Add Drill Hole", "Add Hem Allowance", "Edge Seam Allowance"
    ],
    "Pattern Grading": [
        "Edit Grade Table", "Show/Hide Graded Sizes", "Copy Grading"
    ],
    "Measurement & Verification": [
        "Assembly Pieces", "Marry Pieces", "Seam Walk", "Measurement Table",
        "Measure Distance (2-Pt)", "Measure Angle (3-Pt)", "Piece Perimeter & Area", "Validate Geometry"
    ],
    "Shape Generator": [
        "Basic Shape Generator", "Geometric Shape Generator", "Garment Shape Generator",
        "Measurement-Based Shape Generator", "Curve & Contour Generator", "Custom Shape Generator",
        "Shape Library", "Draft Block (Rect)", "Draft Line (dX/dY)", "Drag Line to Curve",
        "Trim Line", "Extend to Line", "Build Piece (Extract)", "Line Symmetry", "Delete Shape / Line"
    ],
}

class PrecisionAddPointDialog(QDialog):
    def __init__(self, parent, default_val_str: str, unit_str: str):
        super().__init__(parent)
        self.setWindowTitle("Add new point")
        self.setFixedWidth(295)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(12, 10, 12, 10)
        lay.setSpacing(8)

        lbl_top = QLabel("Distance\nthe new created point:")
        lay.addWidget(lbl_top)

        row_in = QHBoxLayout()
        init_txt = "" if default_val_str in ("0.00", "0", "0.0") else default_val_str
        self.dist_edit = QLineEdit(init_txt)
        self.dist_edit.setPlaceholderText("e.g. 8.5 22 -2.5 -5 -8.5")
        self.dist_edit.setStyleSheet("background: #FEF08A; color: #111827; font-weight: bold; padding: 4px; border: 1px solid #CA8A04;")
        self.dist_edit.selectAll()
        self.dist_edit.setFocus()
        row_in.addWidget(self.dist_edit, 1)
        row_in.addWidget(QLabel(unit_str))
        lay.addLayout(row_in)

        self.cb_grade = QCheckBox("Derived gradings for the new points")
        self.cb_grade.setChecked(True)
        lay.addWidget(self.cb_grade)

        btns = QHBoxLayout()
        btn_acc = QPushButton("Accept")
        btn_quit = QPushButton("Quit")
        btn_acc.setDefault(True)
        btn_acc.clicked.connect(self.accept)
        btn_quit.clicked.connect(self.reject)
        btns.addWidget(btn_acc)
        btns.addWidget(btn_quit)
        lay.addLayout(btns)

    def get_distances(self) -> list[float]:
        vals = list()
        for tok in self.dist_edit.text().replace(",", " ").split():
            try:
                vals.append(float(tok))
            except ValueError:
                pass
        return vals

class MeasurementTableDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle("Measurement table"); self.resize(340, 220)
        lay = QVBoxLayout(self); self.tbl = QTableWidget(0, 3)
        self.tbl.setHorizontalHeaderLabels(["No.", "Current measurement", "Value"]); lay.addWidget(self.tbl)
        btn_clr = QPushButton("Clear Table"); btn_clr.clicked.connect(lambda: self.tbl.setRowCount(0)); lay.addWidget(btn_clr)
    def add_entry(self, label: str, val_str: str):
        r = self.tbl.rowCount(); self.tbl.insertRow(r)
        self.tbl.setItem(r, 0, QTableWidgetItem(str(r + 1))); self.tbl.setItem(r, 1, QTableWidgetItem(label)); self.tbl.setItem(r, 2, QTableWidgetItem(val_str))

class ModifyCurveLengthDialog(QDialog):
    def __init__(self, parent, actual_val: float, unit_str: str, apply_cb):
        super().__init__(parent)
        self.setWindowTitle(f"Modify curve length - {unit_str}")
        self.setFixedWidth(440)
        self.apply_cb = apply_cb
        self.actual_val = float(actual_val)
        self._copied_val = None

        lay = QVBoxLayout(self)
        lay.setContentsMargins(10, 10, 10, 10)
        lay.setSpacing(8)

        # Top row: Size | Length | offset | step table on left, OK / Cancel / Copy/Paste / Apply / Undo on right
        top_h = QHBoxLayout()
        self.tbl = QTableWidget(1, 4)
        self.tbl.setHorizontalHeaderLabels(["Size", "Length", "offset", "step"])
        self.tbl.verticalHeader().setVisible(False)
        self.tbl.setFixedHeight(110)
        for col_i, w_c in enumerate((55, 75, 65, 65)):
            self.tbl.setColumnWidth(col_i, w_c)
        self.tbl.setItem(0, 0, QTableWidgetItem("BS"))
        self.tbl.item(0, 0).setFlags(Qt.ItemFlag.ItemIsEnabled)
        self.tbl.setItem(0, 1, QTableWidgetItem(f"{self.actual_val:.2f}"))
        self.tbl.setItem(0, 2, QTableWidgetItem("0"))
        self.tbl.setItem(0, 3, QTableWidgetItem("0"))
        self.tbl.itemChanged.connect(self._on_table_edited)
        top_h.addWidget(self.tbl, 1)

        btn_col = QVBoxLayout()
        btn_col.setSpacing(4)
        b_ok = QPushButton("Ok")
        b_cancel = QPushButton("Cancel")
        b_cp = QPushButton("Copy/Paste")
        b_app = QPushButton("Apply")
        b_undo = QPushButton("Undo")
        for b in (b_ok, b_cancel, b_cp, b_app, b_undo):
            b.setFixedWidth(84)
        b_ok.clicked.connect(self._do_ok)
        b_cancel.clicked.connect(self.reject)
        b_cp.clicked.connect(self._copy_paste)
        b_app.clicked.connect(self._do_apply)
        b_undo.clicked.connect(lambda: getattr(parent, "_undo", lambda: None)())
        btn_col.addWidget(b_ok)
        btn_col.addWidget(b_cancel)
        btn_col.addSpacing(4)
        btn_col.addWidget(b_cp)
        btn_col.addWidget(b_app)
        btn_col.addWidget(b_undo)
        top_h.addLayout(btn_col)
        lay.addLayout(top_h)

        self.cb_base_only = QCheckBox("Base size only")
        self.cb_base_only.setChecked(True)
        lay.addWidget(self.cb_base_only)

        # Bottom 10 Gemini Curve Deformation Icon Buttons (5x2 Grid)
        box = QGroupBox()
        grid = QGridLayout(box)
        grid.setSpacing(6)
        self.bg = QButtonGroup(self)
        self.bg.setExclusive(True)

        modes = [
            ("Shrinkage", "shrinkage", 0, 0),
            ("First horizontal", "first_h", 0, 1),
            ("Last horizontal", "last_h", 0, 2),
            ("First vertical", "first_v", 0, 3),
            ("Last vertical", "last_v", 0, 4),
            ("First diagonal", "first_diag", 1, 0),
            ("Last diagonal", "last_diag", 1, 1),
            ("Both diagonal", "both_diag", 1, 2),
            ("First tangent", "first_tangent", 1, 3),
            ("Last tangent", "last_tangent", 1, 4),
        ]

        from PySide6.QtGui import QPixmap, QPainter, QPen, QColor, QIcon, QPainterPath
        from PySide6.QtCore import QSize

        def _make_curve_mode_icon(code: str) -> QIcon:
            pm = QPixmap(36, 28)
            pm.fill(Qt.GlobalColor.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            # Original dashed curve
            p.setPen(QPen(QColor("#6B7280"), 1.3, Qt.PenStyle.DashLine))
            p.drawArc(6, 4, 24, 20, 0, 180 * 16)
            # Modified solid blue curve + red endpoint arrow
            p.setPen(QPen(QColor("#1D4ED8"), 2.0))
            if "horizontal" in code or code == "first_h" or code == "last_h":
                p.drawArc(3, 4, 30, 20, 0, 180 * 16)
            elif "vertical" in code or code == "first_v" or code == "last_v":
                p.drawArc(6, 1, 24, 26, 0, 180 * 16)
            else:
                p.drawArc(4, 2, 28, 24, 0, 180 * 16)
            p.setPen(QPen(QColor("#DC2626"), 2.0))
            if code.startswith("first") or code in ("shrinkage", "both_diag"):
                p.drawEllipse(4, 12, 4, 4)
            if code.startswith("last") or code in ("shrinkage", "both_diag"):
                p.drawEllipse(28, 12, 4, 4)
            p.end()
            return QIcon(pm)

        for idx, (lbl, code, r, c) in enumerate(modes):
            tb = QToolButton()
            tb.setText(lbl)
            tb.setIcon(_make_curve_mode_icon(code))
            tb.setIconSize(QSize(36, 28))
            tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            tb.setCheckable(True)
            tb.setFixedSize(78, 56)
            tb.setStyleSheet("QToolButton { font-size: 9px; border: 1px solid #D1D5DB; border-radius: 3px; background: #F9FAFB; } QToolButton:checked { background: #DBEAFE; border: 1px solid #2563EB; font-weight: bold; }")
            tb.setProperty("mode_code", code)
            if idx == 0:
                tb.setChecked(True)
            self.bg.addButton(tb)
            grid.addWidget(tb, r, c)

        lay.addWidget(box)

    def _on_table_edited(self, item):
        self.tbl.blockSignals(True)
        try:
            if item.column() == 1:
                new_l = float(item.text())
                self.tbl.item(0, 2).setText(f"{new_l - self.actual_val:.2f}")
            elif item.column() == 2:
                off = float(item.text())
                self.tbl.item(0, 1).setText(f"{self.actual_val + off:.2f}")
        except ValueError:
            pass
        finally:
            self.tbl.blockSignals(False)

    def _copy_paste(self):
        if self._copied_val is None:
            self._copied_val = self.tbl.item(0, 1).text()
        else:
            self.tbl.item(0, 1).setText(self._copied_val)

    def _do_apply(self):
        try:
            val = float(self.tbl.item(0, 1).text().strip())
        except Exception:
            return
        b = self.bg.checkedButton()
        self.apply_cb(val, b.property("mode_code") if b else "shrinkage")

    def _do_ok(self):
        self._do_apply()
        self.accept()

class ModarisFloatingDistanceDialog(QDialog):
    def __init__(self, parent, def_val: float, unit_str: str):
        super().__init__(parent)
        self.setWindowTitle("Parallel")
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.WindowStaysOnTopHint)
        self.setFixedSize(260, 74)
        lay = QHBoxLayout(self); lay.setContentsMargins(8, 8, 8, 8)
        lay.addWidget(QLabel("Distance:"))
        self.ed = QLineEdit(f"{def_val:.2f}")
        self.ed.setFixedWidth(68); self.ed.selectAll(); self.ed.setFocus()
        self.ed.returnPressed.connect(self.accept)
        lay.addWidget(self.ed)
        lay.addWidget(QLabel(unit_str))
        self.cb_link = QCheckBox("Link"); self.cb_link.setChecked(True)
        lay.addWidget(self.cb_link)
        btn_ok = QPushButton("OK"); btn_ok.setFixedWidth(36); btn_ok.clicked.connect(self.accept)
        lay.addWidget(btn_ok)

    def get_value(self) -> tuple[float, bool, bool]:
        ok = (self.exec() == QDialog.DialogCode.Accepted)
        try: val = float(self.ed.text().strip())
        except ValueError: val = 0.0
        return val, self.cb_link.isChecked(), ok

class GeometryEditingViewportFilter(QObject):
    INTERACTIVE_GEOM_TOOLS = {
        "Add New Point", "Add Point on Edge",
        "Cusp Point", "Smooth Point (R)", "90° Defined Cusp (V)",
        "Curve Bulge", "Convert Line to Curve", "Convert Curve to Line",
        "Modify Curve Length", "Divide Segment", "Set Segment Length",
        "Split / Break Contour", "Delete Selected Point", "Set Piece Origin",
        # aliases written to active_command by _on_subtool_triggered (_alias_map)
        "Line to Curve", "Curve to Line",
    }

    def __init__(self, mw):
        super().__init__(mw)
        self.mw = mw
        self.canvas = mw.canvas
        self._drag_start_sc = None
        self._rb_rect = None
        self._active_handle_drag = None
        self.canvas.viewport().installEventFilter(self)
        from PySide6.QtCore import QTimer
        QTimer.singleShot(400, self._reinstall_topmost)
        QTimer.singleShot(1200, self._reinstall_topmost)

    def _reinstall_topmost(self):
        self.canvas.viewport().removeEventFilter(self)
        self.canvas.viewport().installEventFilter(self)

    def _clear_rb_rect(self):
        if self._rb_rect is not None:
            try:
                self.canvas.scene.removeItem(self._rb_rect)
            except Exception:
                pass
            self._rb_rect = None

    def _tol(self, px: float) -> float:
        """Pick tolerance given in screen pixels, converted to document units at the current
        zoom (fixed document-unit tolerances were far too large when zoomed in and too small
        when zoomed out). At 100 % zoom the values are unchanged."""
        from core.app_settings import pick_tolerance_factor   # Editor Settings > Units
        px = float(px) * pick_tolerance_factor(self.mw)
        return float(px) / max(1e-6, float(getattr(self.canvas, "zoom_factor", 1.0) or 1.0))

    def _layer_on(self, key: str) -> bool:
        return bool(getattr(self.canvas, "layer_visibility", {}).get(key, True))

    def _find_nearest_internal_line(self, scene_pt):
        best = None
        best_d = self._tol(14.0)
        for pc in getattr(self.mw.project, "pieces", list()):
            px, py = getattr(pc, "position", (0.0, 0.0)) or (0.0, 0.0)
            lx, ly = float(scene_pt.x()) - float(px), float(scene_pt.y()) - float(py)
            for ii, il in enumerate(getattr(pc, "internal_lines", list())):
                if getattr(il, "ctrl_x", None) is not None:
                    c2x = il.ctrl2_x if il.ctrl2_x is not None else il.ctrl_x
                    c2y = il.ctrl2_y if il.ctrl2_y is not None else il.ctrl_y
                    d = self.mw._dist_to_cubic_curve(lx, ly, il.x1, il.y1, il.ctrl_x, il.ctrl_y, c2x, c2y, il.x2, il.y2)
                else:
                    _, d = project_point_on_segment((lx, ly), (il.x1, il.y1), (il.x2, il.y2))
                if d < best_d:
                    best_d, best = d, (pc, ii)
        return best

    def _click_select(self, sc_pt, shift: bool):
        kind = self._click_select_inner(sc_pt, shift)
        box = getattr(self.mw, "subtool_temp_box", None)
        if box is not None and hasattr(box, "refresh_from_selection"):
            box.refresh_from_selection()
        return kind

    def _click_select_inner(self, sc_pt, shift: bool):
        """Single click in point-edit mode: nearest point, else nearest contour section, else
        nearest internal line, else clear the selection (previously a click on a line or on
        empty space did nothing)."""
        hit_pt = self._find_nearest_piece_point(sc_pt)
        if hit_pt is not None:
            pc, idx = hit_pt
            self.mw._on_point_selected(pc, idx, shift)
            return "point"
        hit_edge = self._find_nearest_piece_edge(sc_pt, self._tol(10.0))
        if hit_edge is not None:
            pc, e_idx, _ = hit_edge
            self.canvas.selected_il_idx = -1
            self.mw._on_segment_selected(pc, e_idx)
            return "segment"
        hit_il = self._find_nearest_internal_line(sc_pt)
        if hit_il is not None:
            pc, ii = hit_il
            self.mw.selected_piece = pc
            self.canvas.selected_piece_id = pc.id
            self.canvas.selected_il_idx = ii
            self.canvas.selected_seg_idx = -1
            self.canvas.selected_pt_idx = -1
            self.canvas.selected_pt_indices = set()
            self.mw.right_panel.set_selected_point(pc, -1, set())
            self.canvas.internal_line_selected.emit(ii)
            return "line"
        if not shift:
            self.canvas.selected_pt_idx = -1
            self.canvas.selected_pt_indices = set()
            self.canvas.selected_seg_idx = -1
            self.canvas.selected_il_idx = -1
            self.mw.right_panel.set_selected_point(getattr(self.mw, "selected_piece", None), -1, set())
            self.canvas.render_project(self.mw.project)
            self.mw.statusBar().showMessage("Selection cleared.", 2000)
        return "none"

    def _find_nearest_piece_edge(self, scene_pt, max_d=None):
        best = None
        if not (self._layer_on("seam_line") or self._layer_on("cut_line")):
            return None   # hidden contour cannot be picked
        best_d = self._tol(32.0) if max_d is None else float(max_d)
        for pc in getattr(self.mw.project, "pieces", list()):
            px, py = getattr(pc, "position", (0.0, 0.0)) or (0.0, 0.0)
            lx, ly = float(scene_pt.x()) - float(px), float(scene_pt.y()) - float(py)
            # True distance per section: Bezier sections are measured to the curve (the chord
            # was used before, so a click on a bulging curve missed it).
            e_idx, dist, d_start = -1, float("inf"), 0.0
            n_pts = len(pc.points)
            for ci in range(n_pts if n_pts >= 2 else 0):
                ca, cb = pc.points[ci], pc.points[(ci + 1) % n_pts]
                proj, dl = project_point_on_segment((lx, ly), (ca.x, ca.y), (cb.x, cb.y))
                if ca.ctrl_x is not None and ca.ctrl_y is not None:
                    c2x = ca.ctrl2_x if ca.ctrl2_x is not None else ca.ctrl_x
                    c2y = ca.ctrl2_y if ca.ctrl2_y is not None else ca.ctrl_y
                    dl = self.mw._dist_to_cubic_curve(lx, ly, ca.x, ca.y, ca.ctrl_x, ca.ctrl_y, c2x, c2y, cb.x, cb.y)
                if dl < dist:
                    e_idx, dist, d_start = ci, dl, math.hypot(proj[0] - ca.x, proj[1] - ca.y)
            if e_idx >= 0 and dist < best_d:
                best_d = dist
                best = (pc, e_idx, d_start)
        return best

    def _find_nearest_piece_point(self, scene_pt):
        best = None
        if not self._layer_on("points"):
            return None   # hidden points cannot be picked
        best_d = self._tol(18.0)
        for pc in getattr(self.mw.project, "pieces", list()):
            px, py = getattr(pc, "position", (0.0, 0.0)) or (0.0, 0.0)
            lx, ly = float(scene_pt.x()) - float(px), float(scene_pt.y()) - float(py)
            for idx, pt in enumerate(pc.points):
                d = math.hypot(float(pt.x) - lx, float(pt.y) - ly)
                if d < best_d:
                    best_d = d
                    best = (pc, idx)
        return best

    def eventFilter(self, obj, event):
        if obj is not self.canvas.viewport():
            return False
        cmd = getattr(self.mw, "active_command", "") or ""
        etype = event.type()
        grp = getattr(self.mw, "_active_tool_group", "") or ""
        is_point_mode = (cmd not in self.INTERACTIVE_GEOM_TOOLS) and ((cmd == "Select & Drag Point") or (grp == "Geometry Editing" and getattr(self.canvas, "interaction_mode", "") == "POINT_EDIT"))

        # Function 1: Universal Box-Drag Multi-Point Selection on ANY Pattern
        if self._active_handle_drag is not None:
            pc, target_obj, h_num = self._active_handle_drag
            if etype == QEvent.Type.MouseMove:
                pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
                sc = self.canvas.mapToScene(pos)
                px, py = getattr(pc, "position", (0.0, 0.0)) or (0.0, 0.0)
                lx, ly = round(float(sc.x()) - float(px), 2), round(float(sc.y()) - float(py), 2)
                if h_num == 1:
                    target_obj.ctrl_x, target_obj.ctrl_y = lx, ly
                else:
                    target_obj.ctrl2_x, target_obj.ctrl2_y = lx, ly
                self.canvas.render_project(self.mw.project)
                return True
            elif etype == QEvent.Type.MouseButtonRelease:
                self._active_handle_drag = None
                self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
                self.canvas.render_project(self.mw.project)
                return True

        if grp in ("Geometry Editing", "Shape Generator") and etype == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
            sc = self.canvas.mapToScene(pos)
            # Record nearest curved internal line if clicked
            for pc_chk in getattr(self.mw.project, "pieces", list()):
                px_c, py_c = getattr(pc_chk, "position", (0.0, 0.0)) or (0.0, 0.0)
                lx_c, ly_c = float(sc.x()) - float(px_c), float(sc.y()) - float(py_c)
                for ii, il_c in enumerate(getattr(pc_chk, "internal_lines", list())):
                    if getattr(il_c, "ctrl_x", None) is not None:
                        c1x, c1y = float(il_c.ctrl_x), float(il_c.ctrl_y)
                        c2x = float(il_c.ctrl2_x) if getattr(il_c, "ctrl2_x", None) is not None else c1x
                        c2y = float(il_c.ctrl2_y) if getattr(il_c, "ctrl2_y", None) is not None else c1y
                        if self.mw._dist_to_cubic_curve(lx_c, ly_c, il_c.x1, il_c.y1, c1x, c1y, c2x, c2y, il_c.x2, il_c.y2) < self._tol(35.0):
                            self.mw.selected_piece = pc_chk
                            self.canvas.selected_piece_id = pc_chk.id
                            self.canvas.selected_il_idx = ii
                            if cmd in ("Convert Curve to Line", "Curve to Line"):
                                self.mw._execute_geom_edge_action("Convert Curve to Line", pc_chk, ("IL", ii), 0.0)
                                return True
            for pc in getattr(self.mw.project, "pieces", list()):
                px, py = getattr(pc, "position", (0.0, 0.0)) or (0.0, 0.0)
                lx, ly = float(sc.x()) - float(px), float(sc.y()) - float(py)
                all_curve_carriers = list(getattr(pc, "points", list())) + list(getattr(pc, "internal_lines", list()))
                for carrier in all_curve_carriers:
                    for hn, (hx, hy) in ((1, (getattr(carrier, "ctrl_x", None), getattr(carrier, "ctrl_y", None))), (2, (getattr(carrier, "ctrl2_x", None), getattr(carrier, "ctrl2_y", None)))):
                        if hx is not None and hy is not None and math.hypot(float(hx) - lx, float(hy) - ly) < self._tol(20.0):
                            self.mw.selected_piece = pc
                            self.canvas.selected_piece_id = pc.id
                            self.mw.undo_stack.push_state("Adjust Curve Handle", self.mw.project)
                            self._active_handle_drag = (pc, carrier, hn)
                            self.canvas.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
                            return True

        if is_point_mode:
            if etype == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
                sc_pt = self.canvas.mapToScene(pos)
                # Let CurveControlHandle & DraggablePointHandle receive native Qt mouse drag events!
                # (hit-test in VIEW coordinates: the handles ignore the zoom transform, so the
                # scene-coordinate test reported a handle up to several mm away when zoomed in
                # and the click then fell through to the canvas box-select / edge pick)
                for g_it in self.canvas.items(pos):
                    if type(g_it).__name__ in ("CurveControlHandle", "DraggablePointHandle"):
                        return False
                if self._find_nearest_piece_point(sc_pt) is None:
                    self._drag_start_sc = sc_pt
                    self._drag_shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                    self._clear_rb_rect()
                    return True
                # near a point but not exactly on its small handle: select that point
                self._click_select(sc_pt, bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier))
                return True
            elif etype == QEvent.Type.MouseMove and self._drag_start_sc is not None:
                pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
                cur_sc = self.canvas.mapToScene(pos)
                self._clear_rb_rect()
                x1, y1 = min(self._drag_start_sc.x(), cur_sc.x()), min(self._drag_start_sc.y(), cur_sc.y())
                w, h = abs(cur_sc.x() - self._drag_start_sc.x()), abs(cur_sc.y() - self._drag_start_sc.y())
                if w > 2.0 or h > 2.0:
                    pen = QPen(QColor("#2563EB"), 1.3, Qt.PenStyle.DashLine)
                    pen.setCosmetic(True)
                    brush = QBrush(QColor(37, 99, 235, 28))
                    self._rb_rect = self.canvas.scene.addRect(x1, y1, w, h, pen, brush)
                    self._rb_rect.setZValue(9999)
                return True
            elif etype == QEvent.Type.MouseButtonRelease and self._drag_start_sc is not None:
                pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
                end_sc = self.canvas.mapToScene(pos)
                start_sc = self._drag_start_sc
                self._drag_start_sc = None
                self._clear_rb_rect()
                if abs(end_sc.x() - start_sc.x()) > 3.0 or abs(end_sc.y() - start_sc.y()) > 3.0:
                    from Tools.Geometry_Editing.gemini_15_geometry_engine import box_select_points
                    best_piece = None
                    best_hits = list()
                    # Prioritize currently selected piece first, then scan all patterns
                    ordered_pieces = list()
                    if getattr(self.mw, "selected_piece", None) is not None:
                        ordered_pieces.append(self.mw.selected_piece)
                    for pc in getattr(self.mw.project, "pieces", list()):
                        if pc not in ordered_pieces:
                            ordered_pieces.append(pc)
                    for pc in ordered_pieces:
                        px, py = getattr(pc, "position", (0.0, 0.0)) or (0.0, 0.0)
                        hits = box_select_points(pc, (start_sc.x() - px, start_sc.y() - py, end_sc.x() - px, end_sc.y() - py))
                        if hits:
                            best_piece = pc
                            best_hits = hits
                            break
                    if not self._layer_on("points"):
                        best_hits = list()   # hidden points are not selectable
                    if best_piece is not None and best_hits:
                        self.mw._on_multi_points_selected(best_piece, best_hits)
                        self.mw.statusBar().showMessage(f"Selected {len(best_hits)} point(s) on {best_piece.name}.", 3500)
                        return True
                    return True
                # click without drag: select a section / line, or clear the selection
                self._click_select(start_sc, bool(getattr(self, "_drag_shift", False)))
                return True

        if cmd not in self.INTERACTIVE_GEOM_TOOLS:
            return False

        if etype == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            pos = event.position().toPoint() if hasattr(event, "position") else event.pos()
            sc_pt = self.canvas.mapToScene(pos)

            if cmd in ("Add New Point", "Add Point on Edge"):
                hit_pt = self._find_nearest_piece_point(sc_pt)
                if hit_pt is not None:
                    pc, p_idx = hit_pt
                    self.mw.selected_piece = pc
                    self.canvas.selected_piece_id = pc.id
                    self.canvas.selected_pt_idx = p_idx
                    self.canvas.selected_pt_indices = {p_idx}
                    self.mw._execute_geom_edge_action("Add New Point", pc, p_idx, 0.0)
                    return True

            if cmd in ("Cusp Point", "Smooth Point (R)", "90° Defined Cusp (V)", "Delete Selected Point", "Set Piece Origin"):
                hit_pt = self._find_nearest_piece_point(sc_pt)
                if hit_pt is not None:
                    pc, p_idx = hit_pt
                    self.mw.selected_piece = pc
                    self.canvas.selected_piece_id = pc.id
                    self.canvas.selected_pt_idx = p_idx
                    self.canvas.selected_pt_indices = {p_idx}
                    self.mw._execute_geom_point_action(cmd, pc, p_idx)
                    return True
                if cmd in ("Cusp Point", "Smooth Point (R)", "90° Defined Cusp (V)"):
                    hit_edge = self._find_nearest_piece_edge(sc_pt)
                    if hit_edge is not None:
                        pc, e_idx, _ = hit_edge
                        self.mw.selected_piece = pc
                        self.canvas.selected_piece_id = pc.id
                        self.canvas.selected_seg_idx = e_idx
                        if cmd == "90° Defined Cusp (V)":
                            self.mw._execute_geom_edge_action("Convert Line to Curve", pc, e_idx, 0.0)
                        elif cmd == "Smooth Point (R)":
                            self.mw._execute_geom_point_action(cmd, pc, e_idx)
                            self.mw._execute_geom_point_action(cmd, pc, (e_idx + 1) % len(pc.points))
                        else:
                            self.mw._execute_geom_point_action(cmd, pc, e_idx)
                        return True
                return False

            if cmd in ("Convert Curve to Line", "Curve to Line"):
                for pc in getattr(self.mw.project, "pieces", list()):
                    px, py = getattr(pc, "position", (0.0, 0.0)) or (0.0, 0.0)
                    lx, ly = float(sc_pt.x()) - float(px), float(sc_pt.y()) - float(py)
                    for il_i, il in enumerate(getattr(pc, "internal_lines", list())):
                        if getattr(il, "ctrl_x", None) is not None:
                            c1x, c1y = float(il.ctrl_x), float(il.ctrl_y)
                            c2x = float(il.ctrl2_x) if getattr(il, "ctrl2_x", None) is not None else c1x
                            c2y = float(il.ctrl2_y) if getattr(il, "ctrl2_y", None) is not None else c1y
                            if self.mw._dist_to_cubic_curve(lx, ly, il.x1, il.y1, c1x, c1y, c2x, c2y, il.x2, il.y2) < self._tol(48.0):
                                self.mw._execute_geom_edge_action(cmd, pc, ("IL", il_i), 0.0)
                                return True
                    pts = getattr(pc, "points", list())
                    n_p = len(pts)
                    for e_i in range(n_p):
                        pa, pb = pts[e_i], pts[(e_i + 1) % n_p]
                        if getattr(pa, "ctrl_x", None) is not None and getattr(pa, "ctrl_y", None) is not None:
                            c1x, c1y = float(pa.ctrl_x), float(pa.ctrl_y)
                            c2x = float(pa.ctrl2_x) if getattr(pa, "ctrl2_x", None) is not None else c1x
                            c2y = float(pa.ctrl2_y) if getattr(pa, "ctrl2_y", None) is not None else c1y
                            if self.mw._dist_to_cubic_curve(lx, ly, pa.x, pa.y, c1x, c1y, c2x, c2y, pb.x, pb.y) < self._tol(48.0):
                                self.mw._execute_geom_edge_action(cmd, pc, e_i, 0.0)
                                return True
            hit_edge = self._find_nearest_piece_edge(sc_pt)
            if hit_edge is not None:
                pc, e_idx, d_start = hit_edge
                self.mw.selected_piece = pc
                self.canvas.selected_piece_id = pc.id
                self.canvas.selected_seg_idx = e_idx
                self.mw._execute_geom_edge_action(cmd, pc, e_idx, d_start)
                return True
        return False

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Smart Pattern Design Studio (SPD) - Apparels Village Limited")
        self.resize(1380, 840)
        self.project = create_default_sample_project(); self.current_file_path = None; self.selected_piece = None
        self.active_command = "Select Pattern"; self.current_unit = LengthUnit.CM; self.measure_pts = list(); self.meas_table = None
        self.undo_stack = UndoStack(max_history=99); self._build_ui(); self._spd_install_management_shortcuts(); self.canvas._handles_tab_ok = False; self._update_toolbar("Pattern Management"); self.canvas.render_project(self.project)

        # Application-wide F4/F5 shortcuts work while focus is on canvas, toolbar or dock widgets.
        self._spd_f4_shortcut = QShortcut(QKeySequence("F4"), self)
        self._spd_f4_shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
        self._spd_f4_shortcut.activated.connect(lambda: self.canvas.zoom_to_piece(self.selected_piece))
        self._spd_f5_shortcut = QShortcut(QKeySequence("F5"), self)
        self._spd_f5_shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
        self._spd_f5_shortcut.activated.connect(lambda: self.canvas.zoom_to_piece(None))

        # Install the isolated Piece Tool controller once; its attach function is idempotent.
        # The controller lives in the optional Gemini_Audit_Implementation package. When that
        # package is not installed the window must still open (previously: ModuleNotFoundError
        # at start-up). The absence is recorded and reported by main.build_main_window().
        try:
            from Gemini_Audit_Implementation.engines.piece_gui_integration import (
                attach_piece_gui_integration,
            )
            attach_piece_gui_integration(self)
        except ImportError as _exc:
            self._spd_missing_dependencies = [
                f"Gemini_Audit_Implementation.engines.piece_gui_integration: {_exc.__class__.__name__}: {_exc}"
            ]
        from ui.interline_sidebar_addon import InterlineRightBox; self.il_box = InterlineRightBox(self); self.right_panel.findChild(QGroupBox).parentWidget().layout().insertWidget(0, self.il_box); self.canvas.internal_line_selected.connect(self.il_box.show_line)
        from Tools.Garment_Construction.sub_tools.Grain_Symmetry_Suite.module import (
            GeminiGrainSymController,
        )
        self._grain_sym_ctrl = GeminiGrainSymController(self)
        from ui.subtool_temp_props import SubToolTemporaryPropertiesBox
        self.subtool_temp_box = SubToolTemporaryPropertiesBox(self)
        self.subtool_temp_box.mount_to_right_panel()
    def _build_ui(self):
        mb = self.menuBar()
        menus = {m: mb.addMenu(m) for m in ["File", "Edit", "View", "Pattern Management", "Geometry Editing", "Drafting Tools", "Garment Construction", "Pattern Grading", "Measurement & Verification", "Shape Generator", "Settings", "Help"]}
        for lbl, sc, fn in [("New Sample", "Ctrl+N", self._new_proj), ("Open .SPD...", "Ctrl+O", self._open_proj), ("Save .SPD", "Ctrl+S", self._save_proj), ("Save .SPD As...", "Ctrl+Shift+S", self._save_as)]:
            a = QAction(lbl, self); a.setShortcut(sc); a.triggered.connect(fn); menus["File"].addAction(a)
        for lbl, sc, fn in [("Undo", "Ctrl+Z", self._undo), ("Redo", "Ctrl+Y", self._redo)]:
            a = QAction(lbl, self); a.setShortcut(sc); a.triggered.connect(fn); menus["Edit"].addAction(a)
        ag = QAction("Toggle Grid", self, checkable=True); ag.setChecked(True); ag.triggered.connect(lambda c: (setattr(self.canvas, "show_grid", c), self.canvas.viewport().update(), self._persist_setting("show_grid", c))); menus["View"].addAction(ag)
        self._act_toggle_grid = ag
        for u_lbl in ["cm", "mm", "inch"]:
            au = QAction(f"Unit: {u_lbl}", self); au.triggered.connect(lambda chk, u=u_lbl: self.unit_combo.setCurrentText(u)); menus["Settings"].addAction(au)
        act_set = QAction("Editor Settings...", self); act_set.triggered.connect(lambda: EditorSettingsDialog(self, self).exec()); menus["Settings"].addAction(act_set)

        self.ctx_tb = QToolBar("Sub-Tools Row 1"); self.ctx_tb.setMovable(False); self.ctx_tb.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.ctx_tb.setStyleSheet("QToolBar { background: #F3F4F6; spacing: 3px; padding: 2px; border-bottom: 1px solid #E5E7EB; } QToolButton { color: #1E293B; background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 4px; padding: 3px 6px; font-size: 11px; } QToolButton:checked { background: #ECFDF5; color: #15803D; border-color: #16A34A; font-weight: bold; } QToolButton:hover:!checked { background: #FFFBEB; border-color: #D97706; }")
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.ctx_tb); self.addToolBarBreak(Qt.ToolBarArea.TopToolBarArea)
        self.ctx_tb2 = QToolBar("Sub-Tools Row 2"); self.ctx_tb2.setMovable(False); self.ctx_tb2.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.ctx_tb2.setStyleSheet("QToolBar { background: #F3F4F6; spacing: 3px; padding: 2px; border-bottom: 1px solid #E5E7EB; } QToolButton { color: #1E293B; background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 4px; padding: 3px 6px; font-size: 11px; } QToolButton:checked { background: #ECFDF5; color: #15803D; border-color: #16A34A; font-weight: bold; } QToolButton:hover:!checked { background: #FFFBEB; border-color: #D97706; }")
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.ctx_tb2); self.addToolBarBreak(Qt.ToolBarArea.TopToolBarArea)
        self.unit_tb = QToolBar("Unit & Global Actions"); self.unit_tb.setMovable(False); self.unit_tb.addWidget(QLabel("  Unit: "))
        self.unit_combo = QComboBox(); self.unit_combo.addItems(["cm", "mm", "inch"]); self.unit_combo.setFixedWidth(68)
        self.unit_combo.currentTextChanged.connect(self._on_unit_changed); self.unit_tb.addWidget(self.unit_combo); self.unit_tb.addSeparator()
        for lbl, fn in [("Undo (99)", self._undo), ("Redo", self._redo), ("Delete", self._delete_selected), ("Zoom Selected", lambda: self.canvas.zoom_to_piece(self.selected_piece)), ("Arrange", lambda: self._run_cmd("Arrange Patterns"))]:
            act = QAction(lbl, self); act.triggered.connect(fn); self.unit_tb.addAction(act)
        act_dim = QAction("Measurements", self, checkable=True); act_dim.setChecked(True)
        act_dim.triggered.connect(lambda c: (setattr(self.canvas, "show_measurements", c), self.canvas.render_project(self.project))); self.unit_tb.addAction(act_dim)
        act_hnd = QAction("Curve Handles", self, checkable=True); act_hnd.setChecked(True)
        act_hnd = QAction("Curve Handles", self, checkable=True); act_hnd.setChecked(True); act_hnd.triggered.connect(lambda c: (setattr(self.canvas, "show_handles", c), self.canvas.render_project(self.project))); self.unit_tb.addAction(act_hnd)
        act_gh = QAction("Ghost", self, checkable=True); act_gh.setChecked(True); act_gh.triggered.connect(lambda c: (setattr(self.canvas, "show_ghost", c), self.canvas.render_project(self.project))); self.unit_tb.addAction(act_gh)
        act_rgh = QAction("Reset Ghost", self); act_rgh.triggered.connect(self._reset_ghost); self.unit_tb.addAction(act_rgh)
        self.addToolBar(Qt.ToolBarArea.TopToolBarArea, self.unit_tb)

        self.left_panel = LeftToolPanel(); self.left_panel.group_selected.connect(self._update_toolbar); self.addToolBar(Qt.ToolBarArea.LeftToolBarArea, self.left_panel)
        central = QWidget(); hl = QHBoxLayout(central); hl.setContentsMargins(0, 0, 0, 0); hl.setSpacing(0)
        self.canvas = CADCanvas(); self.right_panel = RightPropertiesPanel(); self.right_panel.set_unit(self.current_unit)
        self._geom_vp_filter = GeometryEditingViewportFilter(self)
        self.canvas.cursor_moved.connect(self._on_cursor_moved); self.canvas.piece_selected.connect(self._on_select); self.canvas.piece_moved.connect(self._on_move)
        self.canvas.point_selected.connect(self._on_point_selected); self.canvas.multi_points_selected.connect(self._on_multi_points_selected)
        self.canvas.segment_selected.connect(self._on_segment_selected); self.canvas.point_edited.connect(self._on_point_edited)
        self.canvas.canvas_clicked.connect(self._on_canvas_clicked); self.canvas.polygon_finished.connect(self._on_polygon_finished)
        self.canvas.internal_chain_finished.connect(self._on_internal_chain_finished)
        self.canvas.parallel_drag_finished.connect(self._on_parallel_drag_finished)
        self.canvas.internal_line_double_clicked.connect(self._on_parallel_double_clicked)
        self.canvas.internal_line_selected.connect(self._on_internal_line_selected)
        self.canvas.zoom_changed.connect(lambda z: self.lbl_zoom.setText(f"Zoom: {z:.0f}%"))
        self.right_panel.piece_updated.connect(self._on_props_applied); self.right_panel.point_updated.connect(self._on_point_edited)
        self.right_panel.edit_started.connect(self._begin_doc_edit)
        self.right_panel.validation_failed.connect(lambda msg: self.statusBar().showMessage(f"Invalid input \u2014 {msg} Nothing was changed.", 5000))
        self.canvas.edit_about_to_start.connect(self._begin_doc_edit)
        self.right_panel.origin_requested.connect(lambda: self._run_cmd("Set Piece Origin")); self.right_panel.select_all_points_requested.connect(self._select_all_geom)
        self.right_panel.piece_table_requested.connect(lambda: self._run_cmd("Piece Properties Table"))
        self.right_panel.notch_updated.connect(self._on_notch_updated)
        self.right_panel.notch_to_point_requested.connect(self._on_notch_to_point)
        self.right_panel.notch_delete_requested.connect(self._on_notch_deleted)
        self.right_panel.piece_info_requested.connect(lambda: self._run_cmd("Piece Perimeter & Area"))
        self.right_panel.layer_toggled.connect(lambda k, v: (self.canvas.layer_visibility.__setitem__(k, v), self.canvas.render_project(self.project)))
        hl.addWidget(self.canvas, 1); hl.addWidget(self.right_panel); self.setCentralWidget(central)
        sb = self.statusBar(); self.lbl_coords, self.lbl_tool, self.lbl_sel, self.lbl_zoom, self.lbl_valid = QLabel("X: 0.00 cm  Y: 0.00 cm"), QLabel("Group: Pattern Management"), QLabel("Selected: None"), QLabel("Zoom: 100%"), QLabel("Geometry: VALID")
        for w in [self.lbl_coords, self.lbl_tool, self.lbl_sel, self.lbl_zoom, self.lbl_valid]: sb.addWidget(w)


    def _spd_install_management_shortcuts(self):
        if getattr(self, "_spd_management_shortcuts_ready", False):
            return

        self._spd_management_shortcuts_ready = True
        self._spd_management_shortcuts = []

        def bind(sequence, callback, attribute):
            # Preserve an existing shortcut if this application already owns it.
            if getattr(self, attribute, None) is not None:
                return
            shortcut = QShortcut(QKeySequence(sequence), self)
            shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            shortcut.activated.connect(callback)
            setattr(self, attribute, shortcut)
            self._spd_management_shortcuts.append(shortcut)

        # F3: Zoom Out
        bind(
            "F3",
            lambda: self.canvas.scale(1.0 / 1.2, 1.0 / 1.2),
            "_spd_f3_shortcut"
        )

        # F4 and F5: preserve existing bindings; add only if absent.
        bind(
            "F4",
            lambda: self.canvas.zoom_to_piece(self.selected_piece),
            "_spd_f4_shortcut"
        )
        bind(
            "F5",
            lambda: self.canvas.zoom_to_piece(None),
            "_spd_f5_shortcut"
        )

        # F7: Open Piece Properties panel.
        bind(
            "F7",
            lambda: self.right_panel.setVisible(True),
            "_spd_f7_shortcut"
        )

        # Arrow movement: 10 mm; Ctrl + Arrow: 1 mm.
        directions = {
            "Left": (-1.0, 0.0),
            "Right": (1.0, 0.0),
            "Up": (0.0, -1.0),
            "Down": (0.0, 1.0),
        }

        for key, (dx, dy) in directions.items():
            bind(
                key,
                lambda x=dx, y=dy: self._spd_nudge_selected_piece(x * 10.0, y * 10.0),
                "_spd_arrow_" + key.lower()
            )
            bind(
                "Ctrl+" + key,
                lambda x=dx, y=dy: self._spd_nudge_selected_piece(x, y),
                "_spd_ctrl_arrow_" + key.lower()
            )

    def _spd_nudge_selected_piece(self, dx_mm, dy_mm):
        focus = QApplication.focusWidget()
        if focus is not None:
            class_name = focus.metaObject().className()
            if class_name in (
                "QLineEdit", "QTextEdit", "QPlainTextEdit",
                "QComboBox", "QSpinBox", "QDoubleSpinBox"
            ):
                return

        piece = self.selected_piece
        if piece is None or piece not in self.project.pieces:
            return

        if getattr(self.canvas, "interaction_mode", "SELECT") != "SELECT":
            return

        old_x, old_y = piece.position
        new_position = (old_x + float(dx_mm), old_y + float(dy_mm))

        self.undo_stack.push_state("Move Piece", self.project)
        piece.position = new_position

        self.canvas.render_project(self.project)

        self.statusBar().showMessage(
            f"{piece.name}: moved {dx_mm:g} mm, {dy_mm:g} mm",
            1800
        )

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Delete: self._delete_selected(); return
        super().keyPressEvent(event)
    def _delete_selected(self):
        if self.canvas.interaction_mode == "POINT_EDIT" and self.selected_piece and self.canvas.selected_pt_idx >= 0: self._run_cmd("Delete Selected Point"); return
        if self.selected_piece and self.selected_piece in self.project.pieces:
            self.undo_stack.push_state(f"Delete {self.selected_piece.name}", self.project); self.project.pieces.remove(self.selected_piece); self.selected_piece = None;         self.right_panel.set_piece(None); self.canvas.render_project(self.project)
    def _on_unit_changed(self, unit_str: str):
        self.current_unit = parse_unit(unit_str); self.project.unit = self.current_unit.value; self.canvas.display_unit = self.current_unit; self.right_panel.set_unit(self.current_unit); self.canvas.render_project(self.project)
    def _on_cursor_moved(self, x_mm: float, y_mm: float):
        u = self.current_unit.value; self.lbl_coords.setText(f"X: {from_mm(x_mm, self.current_unit):.2f} {u}  Y: {from_mm(y_mm, self.current_unit):.2f} {u}")
    def _update_toolbar(self, grp: str):
        if hasattr(self, 'right_panel'): self.right_panel.show()
        if getattr(self, "_in_update_toolbar", False): return
        self._in_update_toolbar = True
        try: self._update_toolbar_impl(grp)
        finally: self._in_update_toolbar = False

    def _update_toolbar_impl(self, grp: str):
        self._active_tool_group = grp
        allow_h = (grp in ("Geometry Editing", "Shape Generator"))
        if hasattr(self, "canvas"):
            self.canvas._handles_tab_ok = allow_h
            if not allow_h and hasattr(self.canvas, "scene"):
                for it in list(self.canvas.scene.items()):
                    if type(it).__name__ in ("CurveControlHandle", "SmoothHandleItem"):
                        self.canvas.scene.removeItem(it)
        if hasattr(self, "canvas") and hasattr(self, "project"):
            self.canvas.render_project(self.project)
        from ui.subtool_temp_props import reset_all_active_subtools
        reset_all_active_subtools(self, keep_group=grp)
        self.ctx_tb.clear(); self.ctx_tb2.clear(); self.sub_actions = {}; self.lbl_tool.setText(f"Group: {grp}")
        self.active_command = "Select & Drag Point" if grp == "Geometry Editing" else "Select Pattern"
        if hasattr(self, "canvas") and hasattr(self.canvas, "set_cursor_badge"):
            try: self.canvas.set_cursor_badge("")
            except Exception: pass
        if hasattr(self, "canvas") and self.canvas is not None:
            self.canvas._show_curve_points_mode = grp in ("Geometry Editing", "Drafting Tools", "Shape Generator")
            if hasattr(self, "project") and self.project is not None:
                self.canvas.render_project(self.project)
        is_shape = (grp == "Geometry Editing")
        self.right_panel.show_shape_mode(is_shape); self.canvas.set_mode("POINT_EDIT" if is_shape else "SELECT"); self.canvas.render_project(self.project)
        tools = SUBTOOLS.get(grp, list())
        half = (len(tools) + 1) // 2 if len(tools) > 7 else len(tools)
        seen_tools = set()
        for idx, t in enumerate(tools):
            if t in seen_tools:
                continue
            seen_tools.add(t)
            a = QAction(make_cad_icon(t, active=(idx == 0), size=16), t, self)
            a.setCheckable(True); a.setChecked(idx == 0)
            a.triggered.connect(lambda chk, n=t: self._on_subtool_triggered(n))
            self.sub_actions[t] = a
            (self.ctx_tb if idx < half else self.ctx_tb2).addAction(a)
        self.ctx_tb2.setVisible(len(tools) > 7)

    def _on_subtool_triggered(self, name: str):
        if name in ("Cusp Point", "Smooth Point (R)", "90° Defined Cusp (V)", "Curve Bulge"):
            p = getattr(self, "selected_piece", None)
            if p is not None:
                idxs = sorted(getattr(self.canvas, "selected_pt_indices", None) or ({self.canvas.selected_pt_idx} if getattr(self.canvas, "selected_pt_idx", -1) >= 0 else set()))
                if name in ("Curve Bulge", "90° Defined Cusp (V)") and getattr(self.canvas, "selected_seg_idx", -1) >= 0:
                    act_cmd = "Convert Line to Curve" if name == "90° Defined Cusp (V)" else name
                    self._execute_geom_edge_action(act_cmd, p, int(self.canvas.selected_seg_idx))
                    return
                elif name != "Curve Bulge" and idxs:
                    for pi in idxs:
                        self._execute_geom_point_action(name, p, pi)
                    return
            # Record the command so GeometryEditingViewportFilter executes it on the next click
            # (previously active_command stayed "Select & Drag Point" and clicks did nothing).
            self.active_command = name
            self.canvas.set_mode("POINT_EDIT")
            self.statusBar().showMessage(f"{name} Active: Click directly on any point or edge on the pattern.", 5000)
            return
        if False and name in ("Cusp Point", "Smooth Point (R)", "90° Defined Cusp (V)", "Curve Bulge"):
            p = getattr(self, "selected_piece", None)
            if p is None:
                return
            from Tools.Geometry_Editing.gemini_15_geometry_engine import (
                set_point_shape_mode, convert_segment_to_curve
            )
            set_point_cusp = lambda pc, i: set_point_shape_mode(pc, i, "cusp")
            set_point_smooth = lambda pc, i: set_point_shape_mode(pc, i, "smooth")
            set_point_90deg_defined_cusp = lambda pc, i: set_point_shape_mode(pc, i, "cusp_90")
            apply_curve_bulge = convert_segment_to_curve
            self.undo_stack.push_state(name, self.project)
            idxs = sorted(getattr(self.canvas, "selected_pt_indices", None) or ({self.canvas.selected_pt_idx} if getattr(self.canvas, "selected_pt_idx", -1) >= 0 else set()))
            if name == "Curve Bulge":
                seg_i = int(getattr(self.canvas, "selected_seg_idx", -1))
                if seg_i < 0 and idxs:
                    seg_i = idxs[0]
                if seg_i >= 0:
                    from PySide6.QtWidgets import QInputDialog
                    from core.units import to_mm, from_mm
                    u = self.current_unit.value
                    b_val, ok = QInputDialog.getDouble(self, "Curve Bulge / Fullness", f"Bulge height ({u}):", round(from_mm(15.0, self.current_unit), 2), -300.0, 300.0, 2)
                    if ok:
                        apply_curve_bulge(p, seg_i, to_mm(b_val, self.current_unit))
            else:
                for pi in idxs:
                    if name == "Cusp Point":
                        set_point_cusp(p, pi)
                    elif name == "Smooth Point (R)":
                        set_point_smooth(p, pi)
                    elif name == "90° Defined Cusp (V)":
                        set_point_90deg_defined_cusp(p, pi)
            self.canvas.render_project(self.project)
            return

        if name in ("Draft Block (Rect)", "Draft Line (dX/dY)", "Drag Line to Curve", "Trim Line", "Extend to Line", "Seam Line (Extract)"):
            self.active_command = name
            for t_name, act in getattr(self, "sub_actions", {}).items():
                is_act = (t_name == name)
                act.setChecked(is_act)
                act.setIcon(make_cad_icon(t_name, active=is_act, size=16))
            from Tools.Shape_Generator.sub_tools.ShapeGen_2026_Studio.module import run_shapegen_2026_command
            run_shapegen_2026_command(self, name)
            return

        if name == "Arrange Patterns":
            from Tools.Pattern_Management.sub_tools.Arrange_And_4Zoom_Pro.module import install_arrange_and_4zoom
            install_arrange_and_4zoom(self).arrange_all_pieces_j()
            return
        if name == "Zoom Selected":
            from Tools.Pattern_Management.sub_tools.Arrange_And_4Zoom_Pro.module import install_arrange_and_4zoom
            install_arrange_and_4zoom(self).zoom_selected_piece()
            return
        _alias_map = {
            
            "Convert Line to Curve": "Line to Curve",
            "Convert Curve to Line": "Curve to Line",
        }
        name = _alias_map.get(name, name)
        from ui.subtool_temp_props import reset_all_active_subtools
        reset_all_active_subtools(self, keep_group=getattr(self, "_active_tool_group", None))
        self.active_command = name
        for t_name, act in getattr(self, "sub_actions", {}).items():
            is_act = (t_name == name)
            act.setChecked(is_act)
            act.setIcon(make_cad_icon(t_name, active=is_act, size=16))
        if hasattr(self, "subtool_temp_box"):
            self.subtool_temp_box.show_for_subtool(name)
        self._run_cmd(name)
    def _ensure_ghost(self, p):
        if p and p.id not in self.canvas.ghost_map:
            self.canvas.ghost_map[p.id] = list(p.get_seam_coords())

    def _reset_ghost(self):
        self.canvas.ghost_map.clear()
        for p in self.project.pieces:
            self.canvas.ghost_map[p.id] = list(p.get_seam_coords())
        self.canvas.render_project(self.project)
    def _on_select(self, p):
        self.selected_piece = p
        self.right_panel.set_piece(p)
        self.lbl_sel.setText(f"Selected: {p.name}")


    def _on_move(self, p, pos):
        self._ensure_ghost(p); self.undo_stack.push_state(f"Move {p.name}", self.project); p.position = pos
    def _select_all_geom(self):
        if self.selected_piece: self._on_multi_points_selected(self.selected_piece, list(range(len(self.selected_piece.points))))
    def _on_multi_points_selected(self, p, indices: list):
        clean_idxs = sorted(int(i) for i in (indices or list()) if 0 <= int(i) < len(p.points))
        first_i = clean_idxs[0] if clean_idxs else -1
        self.selected_piece = p
        self.canvas.selected_piece_id = p.id
        self.canvas.selected_pt_indices = set(clean_idxs)
        self.canvas.selected_pt_idx = first_i
        self.right_panel.set_selected_point(p, first_i, self.canvas.selected_pt_indices)
        self.lbl_sel.setText(f"Selected: {p.name} ({len(clean_idxs)} Points)")
        self.canvas.render_project(self.project)


    def _on_point_selected(self, p, idx: int, shift: bool = False):
        self.selected_piece = p; self.canvas.selected_piece_id = p.id
        if shift: self.canvas.selected_pt_indices.symmetric_difference_update({idx})
        else: self.canvas.selected_pt_indices = {idx}
        self.canvas.selected_pt_idx = idx; self.canvas.selected_seg_idx = -1; self.right_panel.set_selected_point(p, idx, self.canvas.selected_pt_indices); self.canvas.render_project(self.project)
    def _on_segment_selected(self, p, seg_idx: int):
        self.selected_piece = p; self.canvas.selected_piece_id = p.id; self.canvas.selected_seg_idx = seg_idx
        n = len(p.points); self.canvas.selected_pt_idx = seg_idx
        self.canvas.selected_pt_indices = {seg_idx, (seg_idx + 1) % n} if n >= 2 else set()
        self.right_panel.set_selected_point(p, seg_idx, self.canvas.selected_pt_indices)
        if 0 <= seg_idx < n:
            arc_mm = compute_segment_arc_length_mm(p.points[seg_idx], p.points[(seg_idx + 1) % n]); val_s = f"{from_mm(arc_mm, self.current_unit):.2f} {self.current_unit.value}"
            self.lbl_sel.setText(f"Selected: {p.name} (Line {seg_idx+1} = {val_s})")
            if self.meas_table is not None and self.meas_table.isVisible(): self.meas_table.add_entry(f"{p.name} Seg-{seg_idx+1}", val_s)
        self.canvas.render_project(self.project)

    def _on_notch_updated(self, p, nt):
        self._commit_doc_edit("Edit Notch"); reposition_notch_from_props(p, nt); self.right_panel.set_selected_notch(p, nt); self.canvas.render_project(self.project)

    def _on_notch_to_point(self, p, nt):
        if not p or not nt: return
        self.undo_stack.push_state("Convert Notch to Point", self.project); p.points.insert(nt.edge_idx + 1, PatternPoint(nt.x, nt.y, "corner", True))
        if nt in p.notches: p.notches.remove(nt)
        self.right_panel.show_shape_mode(False); self.canvas.render_project(self.project)

    def _on_notch_deleted(self, p, nt):
        if not p or not nt: return
        self.undo_stack.push_state("Delete Notch", self.project)
        if nt in p.notches: p.notches.remove(nt)
        self.right_panel.show_shape_mode(False); self.canvas.render_project(self.project)
    # ---------------------------------------------------------------- undo snapshots
    def _begin_doc_edit(self, label: str = ""):
        """Snapshot the document BEFORE an interactive edit (panel apply, handle drag)."""
        self._pre_edit_snapshot = copy.deepcopy(self.project)

    def _commit_doc_edit(self, label: str):
        """Record the undo step for an edit that has already been applied.
        Uses the snapshot taken by _begin_doc_edit; a click that changed nothing records no
        empty undo step. Without a snapshot the previous behaviour is kept."""
        snap = getattr(self, "_pre_edit_snapshot", None)
        self._pre_edit_snapshot = None
        if snap is None:
            self.undo_stack.push_state(label, self.project)
            return True
        try:
            import dataclasses as _dc
            if [_dc.asdict(pc) for pc in snap.pieces] == [_dc.asdict(pc) for pc in self.project.pieces]:
                return False
        except Exception:
            pass
        self.undo_stack.push_state(label, snap)
        return True

    def _on_point_edited(self, p, idx: int = -1):
        self._ensure_ghost(p)
        self._commit_doc_edit(f"Edit Point ({p.name})")
        if idx >= 0: self.right_panel.set_selected_point(p, idx, self.canvas.selected_pt_indices)
        self.canvas.render_project(self.project)
    def _on_props_applied(self, p):
        self._commit_doc_edit(f"Edit {p.name}"); _, ok, msg = p.get_cut_coords(); self.lbl_valid.setText(f"Geometry: {'VALID' if ok else msg}"); self.canvas.render_project(self.project)
    def _require_piece(self) -> bool:
        if not self.selected_piece: QMessageBox.information(self, "Select Piece", "Please click and select a pattern piece first."); return False
        return True
    def _run_cmd(self, name: str):
        self.active_command = name; self.measure_pts.clear(); u = self.current_unit.value
        if name == "Select Pattern": self.canvas.set_mode("SELECT"); self.canvas.render_project(self.project)
        elif name == "Piece Properties Table":
            PiecePropertiesTableDialog(self, self.project, self.current_unit, lambda: (self.undo_stack.push_state("Table Edit", self.project), self.canvas.render_project(self.project))).exec()
        elif name == "Delete Piece": self._delete_selected()
        elif name == "Measurement Table":
            if self.meas_table is None: self.meas_table = MeasurementTableDialog(self)
            self.meas_table.show(); self.meas_table.raise_()
        elif name == "Duplicate Piece" and self._require_piece():
            self.undo_stack.push_state("Duplicate Piece", self.project); dup = copy.deepcopy(self.selected_piece); dup.name = f"{dup.name}_Copy"; dup.code = f"{dup.code}-C"; px, py = dup.position; dup.position = (round(px + 40.0, 2), round(py + 40.0, 2)); self.project.pieces.append(dup); self.canvas.render_project(self.project)
        elif name == "Rotate Piece (deg)" and self._require_piece():
            ang, ok = QInputDialog.getDouble(self, "Rotate Piece", "Rotation Angle (degrees):", self.selected_piece.rotation_deg, -360.0, 360.0, 1)
            if ok: self.undo_stack.push_state("Rotate Piece", self.project); self.selected_piece.rotation_deg = ang; self.right_panel.set_piece(self.selected_piece); self.canvas.render_project(self.project)
        elif name == "Create Grain Axis to All":
            from ui.master_gc_interceptor import open_grainline_to_all_dialog
            open_grainline_to_all_dialog(self, default_all=True)
        elif name == "Symmetric Piece (Fold)" and self._require_piece():
            idx = max(self.canvas.selected_seg_idx, 0); self.undo_stack.push_state("Symmetric Piece", self.project); self.selected_piece.points = mirror_piece_across_segment(self.selected_piece.points, idx); self.canvas.render_project(self.project)
        elif name == "Piece Shrinkage (%)" and self._require_piece():
            sx, ok1 = QInputDialog.getDouble(self, "Edit piece shrinkage", "Shrinkage X (%):", 0.0, -50.0, 50.0, 2)
            if not ok1: return
            sy, ok2 = QInputDialog.getDouble(self, "Edit piece shrinkage", "Shrinkage Y (%):", 0.0, -50.0, 50.0, 2)
            if ok2: self.undo_stack.push_state("Shrinkage", self.project); apply_shrinkage_to_points(self.selected_piece.points, sx, sy); self.canvas.render_project(self.project)
        elif name == "Align Pieces (Top)" and len(self.project.pieces) >= 2:
            # Align the top edge of every piece to the highest top edge (piece position y +
            # minimum local y). Previously a whole tuple was written into position[0].
            self.undo_stack.push_state("Align Top", self.project)
            tops = {id(p): float(p.position[1]) + min(float(pt.y) for pt in p.points) for p in self.project.pieces if p.points}
            ty = min(tops.values()) if tops else 0.0
            for p in self.project.pieces:
                if id(p) in tops:
                    p.position = (float(p.position[0]), round(float(p.position[1]) + (ty - tops[id(p)]), 4))
            self.canvas.render_project(self.project)
        elif name == "Arrange Patterns":
            self.undo_stack.push_state("Arrange Patterns", self.project); cx, cy, rh = 80.0, 80.0, 0.0
            for p in self.project.pieces:
                xs, ys = [pt.x for pt in p.points], [pt.y for pt in p.points]; w, h = (max(xs)-min(xs))+p.seam_allowance_mm*2, (max(ys)-min(ys))+p.seam_allowance_mm*2
                if cx + w > 1100.0 and cx > 80.0: cx = 80.0; cy += rh + 60.0; rh = 0.0
                p.position = (round(cx-min(xs)+p.seam_allowance_mm, 1), round(cy-min(ys)+p.seam_allowance_mm, 1)); cx += w + 60.0; rh = max(rh, h)
            self.canvas.render_project(self.project)
        elif name == "Select & Drag Point": self.canvas.set_mode("POINT_EDIT"); self.canvas.render_project(self.project)
        elif name == "Delete Selected Point" and self._require_piece():
            idx = self.canvas.selected_pt_idx
            if idx >= 0 and len(self.selected_piece.points) > 3: self.undo_stack.push_state("Delete Point", self.project); self.selected_piece.points.pop(idx); self.canvas.selected_pt_idx = -1; self.right_panel.set_selected_point(self.selected_piece, -1); self.canvas.render_project(self.project)
        elif name == "Divide Segment" and self._require_piece():
            idx = self.canvas.selected_seg_idx if self.canvas.selected_seg_idx >= 0 else max(0, self.canvas.selected_pt_idx); parts, ok = QInputDialog.getInt(self, "Divide Segment", "Number of equal parts:", 2, 2, 20, 1)
            if ok: self.undo_stack.push_state("Divide Segment", self.project); self.selected_piece.points = divide_segment_equal(self.selected_piece.points, idx, parts); self.canvas.render_project(self.project)
        elif name == "Set Segment Length" and self._require_piece():
            idx = self.canvas.selected_seg_idx if self.canvas.selected_seg_idx >= 0 else max(0, self.canvas.selected_pt_idx); n = len(self.selected_piece.points); a, b = self.selected_piece.points[idx], self.selected_piece.points[(idx + 1) % n]
            new_u, ok = QInputDialog.getDouble(self, "Set Segment Length", f"Target Length ({u}):", round(from_mm(distance_mm((a.x, a.y), (b.x, b.y)), self.current_unit), 2), 0.05, 5000.0, 2)
            if ok: self.undo_stack.push_state("Set Segment Length", self.project); set_segment_length(self.selected_piece.points, idx, to_mm(new_u, self.current_unit)); self.canvas.render_project(self.project)
        elif name in ("Line to Curve", "Convert Line to Curve", "Convert line to curve") and self._require_piece():
            seg_i = int(getattr(self.canvas, "selected_seg_idx", -1))
            if seg_i < 0:
                sel_pts = sorted(getattr(self.canvas, "selected_pt_indices", None) or set())
                if len(sel_pts) >= 2:
                    seg_i = sel_pts[0]
            if 0 <= seg_i < len(self.selected_piece.points):
                self._execute_geom_edge_action("Convert Line to Curve", self.selected_piece, seg_i)
                return
            self.canvas.set_mode("CLICK_ACTION")
            self.statusBar().showMessage("Convert Line to Curve: Click any straight edge to apply 90° curve at one click.", 5000)
            return
        elif name in ("Curve to Line", "Convert Curve to Line", "Convert curve to line"):
            if self.selected_piece is None and getattr(self.project, "pieces", None):
                self.selected_piece = next(iter(self.project.pieces))
                self.canvas.selected_piece_id = self.selected_piece.id
            if not self._require_piece():
                return
            self.active_command = "Convert Curve to Line"
            il_i = int(getattr(self.canvas, "selected_il_idx", -1))
            ils = getattr(self.selected_piece, "internal_lines", list())
            if 0 <= il_i < len(ils) and getattr(ils[il_i], "ctrl_x", None) is not None:
                self._execute_geom_edge_action("Convert Curve to Line", self.selected_piece, ("IL", il_i))
                return
            seg_i = int(getattr(self.canvas, "selected_seg_idx", -1))
            if seg_i < 0:
                sel_pts = sorted(getattr(self.canvas, "selected_pt_indices", None) or set())
                if len(sel_pts) >= 2:
                    seg_i = sel_pts[0]
            if 0 <= seg_i < len(self.selected_piece.points):
                pt_a = self.selected_piece.points[seg_i]
                if getattr(pt_a, "ctrl_x", None) is not None or getattr(pt_a, "point_type", "") == "curve":
                    self._execute_geom_edge_action("Convert Curve to Line", self.selected_piece, seg_i)
                    return
            # Check if piece has an active/only curved internal line or curved boundary edge
            curved_ils = [i for i, il in enumerate(ils) if getattr(il, "ctrl_x", None) is not None]
            curved_edges = [i for i, pt in enumerate(self.selected_piece.points) if getattr(pt, "ctrl_x", None) is not None]
            if len(curved_ils) == 1 and not curved_edges:
                self._execute_geom_edge_action("Convert Curve to Line", self.selected_piece, ("IL", curved_ils[0]))
                return
            if len(curved_edges) == 1 and not curved_ils:
                self._execute_geom_edge_action("Convert Curve to Line", self.selected_piece, curved_edges[0])
                return
            self.canvas.set_mode("CLICK_ACTION")
            self.statusBar().showMessage("Convert Curve to Line: Click any boundary or internal curve to straighten at one click.", 5000)
            return
        elif name == "Modify Curve Length" and self._require_piece():
            idx = self.canvas.selected_seg_idx if self.canvas.selected_seg_idx >= 0 else max(0, self.canvas.selected_pt_idx)
            pts = self.selected_piece.points
            if 0 <= idx < len(pts):
                a, b = pts[idx], pts[(idx + 1) % len(pts)]
                cur_u = round(from_mm(distance_mm((a.x, a.y), (b.x, b.y)), self.current_unit), 2)
                from Tools.Geometry_Editing.gemini_15_geometry_engine import modify_curve_length_exact
                def _apply_mcl(new_u_val: float, mode_code: str):
                    self.undo_stack.push_state("Modify Curve Length", self.project)
                    modify_curve_length_exact(self.selected_piece, idx, to_mm(new_u_val, self.current_unit), mode_code)
                    self.canvas.render_project(self.project)
                dlg = ModifyCurveLengthDialog(self, cur_u, u, _apply_mcl)
                dlg.exec()
        elif name == "Split / Break Contour" and self._require_piece():
            if self.canvas.selected_seg_idx < 0 and self.canvas.selected_pt_idx < 0:
                # No explicit target: wait for the user to click an edge (handled by
                # GeometryEditingViewportFilter) instead of silently splitting edge 1.
                self.canvas.set_mode("POINT_EDIT")
                self.statusBar().showMessage("Split / Break Contour: click the edge to split at its midpoint.", 5000)
                return
            idx = self.canvas.selected_seg_idx if self.canvas.selected_seg_idx >= 0 else max(0, self.canvas.selected_pt_idx)
            from Tools.Geometry_Editing.gemini_15_geometry_engine import split_segment_midpoint
            self.undo_stack.push_state("Split Midpoint", self.project)
            new_i = split_segment_midpoint(self.selected_piece, idx)
            if new_i >= 0:
                self._on_multi_points_selected(self.selected_piece, [new_i])
        elif name == "Join / Merge Points" and self._require_piece():
            idxs = sorted(getattr(self.canvas, "selected_pt_indices", None) or set())
            pts = self.selected_piece.points
            if len(idxs) >= 2 and len(pts) - (len(idxs) - 1) >= 3:
                self.undo_stack.push_state("Join / Merge Points", self.project)
                mx = round(sum(pts[i].x for i in idxs) / len(idxs), 2)
                my = round(sum(pts[i].y for i in idxs) / len(idxs), 2)
                keep_i = idxs[0]
                pts[keep_i].x, pts[keep_i].y = mx, my
                pts[keep_i].point_type = "corner"
                pts[keep_i].is_grade_point = True
                for rem_i in reversed(idxs[1:]):
                    pts.pop(rem_i)
                self._on_multi_points_selected(self.selected_piece, [keep_i])
        elif name == "Tangent 90 deg" and self._require_piece():
            idx = self.canvas.selected_pt_idx if getattr(self.canvas, "selected_pt_idx", -1) >= 0 else max(0, self.canvas.selected_seg_idx)
            from Tools.Geometry_Editing.gemini_15_geometry_engine import set_point_shape_mode
            self.undo_stack.push_state("Tangent 90 deg", self.project)
            set_point_shape_mode(self.selected_piece, idx, "cusp_90")
            self.canvas.set_mode("POINT_EDIT")
            self.canvas.render_project(self.project)
        elif name == "Convert curve to line" and self._require_piece():
            idx = self.canvas.selected_seg_idx if self.canvas.selected_seg_idx >= 0 else max(0, self.canvas.selected_pt_idx); self.undo_stack.push_state("Convert curve to line", self.project); pt = self.selected_piece.points[idx]; pt.ctrl_x = pt.ctrl_y = pt.ctrl2_x = pt.ctrl2_y = None; self.canvas.render_project(self.project)
        elif name == "Modify Curve Length" and self._require_piece():
            idx = self.canvas.selected_seg_idx if self.canvas.selected_seg_idx >= 0 else max(0, self.canvas.selected_pt_idx); n = len(self.selected_piece.points); cur_u = round(from_mm(compute_segment_arc_length_mm(self.selected_piece.points[idx], self.selected_piece.points[(idx + 1) % n]), self.current_unit), 2)
            def on_apply_mcl(val_u: float, mode_code: str):
                self.undo_stack.push_state("Modify Curve Length", self.project); modify_bezier_curve_length(self.selected_piece.points, idx, to_mm(val_u, self.current_unit), mode_code); self.canvas.render_project(self.project)
            ModifyCurveLengthDialog(self, cur_u, u, on_apply_mcl).exec()
        elif name == "Curve Offset" and self._require_piece():
            idx = self.canvas.selected_seg_idx if self.canvas.selected_seg_idx >= 0 else max(0, self.canvas.selected_pt_idx); off_u, ok = QInputDialog.getDouble(self, "Curve offset", f"Input distance ({u}):", 0.5, -500.0, 500.0, 2)
            if ok: self.undo_stack.push_state("Curve Offset", self.project); offset_curve_segment(self.selected_piece.points, idx, to_mm(off_u, self.current_unit)); self.canvas.render_project(self.project)
        elif name == "Smooth Bezier Curve" and self._require_piece():
            self.undo_stack.push_state("Smooth Bezier", self.project); ctrl = [(pt.x, pt.y) for pt in self.selected_piece.points]; self.selected_piece.points = smooth_bezier_points(ctrl, samples=max(16, len(ctrl)*4)); self.canvas.render_project(self.project)
        elif name == "Round Selected Corner" and self._require_piece():
            idx = max(0, self.canvas.selected_pt_idx); rad_in, ok = QInputDialog.getDouble(self, "Round Corner", f"Radius ({u}):", round(from_mm(10.0, self.current_unit), 2), 0.05, 200.0, 2)
            if ok: self.undo_stack.push_state("Round Corner", self.project); self.selected_piece.points = round_single_corner(self.selected_piece.points, idx, to_mm(rad_in, self.current_unit)); self.canvas.render_project(self.project)
        elif name == "Align Points Horizontal" and self._require_piece():
            self._ensure_ghost(self.selected_piece); self.undo_stack.push_state("Align Points H", self.project)
            align_selected_points(self.selected_piece.points, self.canvas.selected_pt_indices, "H"); self.canvas.render_project(self.project)
        elif name == "Align Points Vertical" and self._require_piece():
            self._ensure_ghost(self.selected_piece); self.undo_stack.push_state("Align Points V", self.project)
            align_selected_points(self.selected_piece.points, self.canvas.selected_pt_indices, "V"); self.canvas.render_project(self.project)
        elif name == "Set Piece Origin" and self._require_piece():
            idx = max(0, self.canvas.selected_pt_idx); self.undo_stack.push_state("Set Origin", self.project); ox, oy = set_piece_origin_to_point(self.selected_piece.points, idx); px, py = self.selected_piece.position; self.selected_piece.position = (round(px + ox, 2), round(py + oy, 2)); self.right_panel.set_selected_point(self.selected_piece, idx); self.canvas.render_project(self.project)
        elif name in ("Create Distance Notch", "Create Percent Notch", "Corner Notch") and self._require_piece():
            self.canvas.set_mode("CLICK_ACTION")
            self.canvas.setCursor(Qt.CursorShape.CrossCursor); self.canvas.viewport().setCursor(Qt.CursorShape.CrossCursor)
            self.statusBar().showMessage(f"{name}: Click on pattern contour/corner to place notch.", 6000)
        elif name == "Intersection Notch" and self._require_piece():
            self.undo_stack.push_state("Intersection Notch", self.project)
            cnt = create_intersection_notches(self.selected_piece, "I Notch")
            if cnt > 0:
                self.right_panel.set_selected_notch(self.selected_piece, self.selected_piece.notches[-1])
                self.canvas.render_project(self.project)
            else:
                QMessageBox.information(self, "Intersection Notch", "Draw an Internal Line crossing a contour edge first.")
        elif name == "Add Multiple Notches" and self._require_piece():
            idx = max(self.canvas.selected_seg_idx, 0)
            txt, ok = QInputDialog.getText(self, "Add Multiple Notches", f"Distances from start ({u}) [space-separated]:", text="1")
            if ok and txt.strip():
                self.undo_stack.push_state("Multiple Notches", self.project)
                for tok in txt.replace(",", " ").split():
                    try: add_typed_notch_on_edge(self.selected_piece, idx, to_mm(float(tok), self.current_unit), "V", 5.0)
                    except ValueError: pass
                self.canvas.render_project(self.project)
        elif name == "Delete Notch" and self._require_piece():
            if self.selected_piece.notches:
                self.undo_stack.push_state("Delete Notch", self.project)
                self.selected_piece.notches.pop()
                self.canvas.render_project(self.project)
        elif name in ("Add Internal Line", "Add Drill Hole") and self._require_piece():
            self.measure_pts.clear()
            self.canvas.set_mode("CLICK_ACTION")
            self.statusBar().showMessage(f"Click inside {self.selected_piece.name} to place {name}.", 5000)
        elif name == "Add Dart" and self._require_piece():
            idx = max(self.canvas.selected_seg_idx, 0)
            dw, ok1 = QInputDialog.getDouble(self, "Add Dart", f"Dart Intake Width ({u}):", round(from_mm(25.0, self.current_unit), 2), 0.2, 200.0, 2)
            if not ok1: return
            dl, ok2 = QInputDialog.getDouble(self, "Add Dart", f"Dart Length / Depth ({u}):", round(from_mm(90.0, self.current_unit), 2), 0.5, 500.0, 2)
            if ok2:
                self.undo_stack.push_state("Add Dart", self.project)
                add_dart_on_edge(self.selected_piece, idx, to_mm(dw, self.current_unit), to_mm(dl, self.current_unit))
                self.canvas.render_project(self.project)
        elif name == "Add Pleat (Knife/Box)" and self._require_piece():
            idx = max(self.canvas.selected_seg_idx, 0)
            ptype, ok1 = QInputDialog.getItem(self, "Add Pleat", "Pleat Style:", ["Knife", "Box"], 0, False)
            if not ok1: return
            pd, ok2 = QInputDialog.getDouble(self, "Add Pleat", f"Pleat Fold Depth ({u}):", round(from_mm(30.0, self.current_unit), 2), 0.2, 300.0, 2)
            if ok2:
                self.undo_stack.push_state("Add Pleat", self.project)
                add_pleat_on_edge(self.selected_piece, idx, to_mm(pd, self.current_unit), ptype)
                self.canvas.render_project(self.project)
        elif name == "Set Fold Line" and self._require_piece():
            idx = max(self.canvas.selected_seg_idx, 0)
            self.undo_stack.push_state("Set Fold Line", self.project)
            self.selected_piece.fold_edge_idx = idx
            self.selected_piece.is_symmetrical_fold = True
            self.right_panel.set_piece(self.selected_piece)
            self.canvas.render_project(self.project)
        elif name == "Add Hem Allowance" and self._require_piece():
            idx = max(self.canvas.selected_seg_idx, 0)
            hd, ok = QInputDialog.getDouble(self, "Add Hem Allowance", f"Hem Turn-up Depth ({u}):", round(from_mm(25.0, self.current_unit), 2), 0.2, 200.0, 2)
            if ok:
                self.undo_stack.push_state("Add Hem", self.project)
                add_hem_turnup_on_edge(self.selected_piece, idx, to_mm(hd, self.current_unit))
                self.canvas.render_project(self.project)
        elif name == "Edge Seam Allowance" and self._require_piece():
            idx = max(self.canvas.selected_seg_idx, 0)
            sa_in, ok = QInputDialog.getDouble(self, "Edge Seam Allowance", f"Edge {idx+1} Allowance ({u}):", round(from_mm(self.selected_piece.seam_allowance_mm, self.current_unit), 2), 0.0, 200.0, 2)
            if ok:
                self.undo_stack.push_state("Edge SA", self.project)
                self.selected_piece.edge_sa_overrides[str(idx)] = round(to_mm(sa_in, self.current_unit), 3)
                self.statusBar().showMessage(f"Edge {idx+1} Seam Allowance set to {sa_in} {u}.", 4000)
        elif name == "Seam Corner Finish" and self._require_piece():
            c_style, ok = QInputDialog.getItem(self, "Seam Corner Finish", "Corner Type:", ["mitre", "bevel", "round"], 0, False)
            if ok:
                self.undo_stack.push_state("Corner Finish", self.project)
                self.selected_piece.join_style = c_style
                self.right_panel.set_piece(self.selected_piece)
                self.canvas.render_project(self.project)
        elif name in ("Add New Point", "Add Point on Edge") and self._require_piece():
            pt_i = int(getattr(self.canvas, "selected_pt_idx", -1))
            if 0 <= pt_i < len(self.selected_piece.points):
                self._execute_geom_edge_action("Add New Point", self.selected_piece, pt_i, 0.0)
                return
            self.canvas.set_mode("CLICK_ACTION")
            self.statusBar().showMessage("Add New Point: Click a corner point or edge to open Distance dialog.", 5000)
        elif name in ("Line to Curve", "Curve to Line", "Add V-Notch") and self._require_piece():
            self.canvas.set_mode("CLICK_ACTION")
        elif name in ("Assembly Pieces", "Marry Pieces", "Walking Pieces", "Seam Walk") and hasattr(self, "_measure_check_ctrl"):
            self._measure_check_ctrl.start_tool(name); return
        elif name in ("Measure Distance (2-Pt)", "Measure Angle (3-Pt)"): self.canvas.set_mode("CLICK_ACTION")
        elif name in ("Draw Line / Polygon", "Draw Smooth Curve"): self.canvas.set_mode("DRAW_POLY"); self.canvas.render_project(self.project)
        elif name == "Finish Drawing" and len(self.canvas.temp_points) >= 3: pts = list(self.canvas.temp_points); self.canvas.temp_points.clear(); self._on_polygon_finished(pts)
        elif name == "Parallel":
            self.canvas.set_mode("PARALLEL_DRAG"); self.statusBar().showMessage("Modaris Parallel: Click and drag any line to preview distance, or double-click a parallel line to add a point.", 6000)
        elif name == "Edit Parallel" and self._require_piece():
            self.canvas.set_mode("POINT_EDIT"); self.statusBar().showMessage("Click any parallel or drawn line to open temporary X/Y/Cut/Delete properties.", 5000); return
        elif False:
            ils = getattr(self.selected_piece, "internal_lines", list())
            if not ils:
                QMessageBox.information(self, "Edit Parallel", "Text Line", "No parallel or internal lines found on this piece."); return
            items = [f"{i+1}. ({from_mm(l.x1, self.current_unit):.2f}, {from_mm(l.y1, self.current_unit):.2f}) -> ({from_mm(l.x2, self.current_unit):.2f}, {from_mm(l.y2, self.current_unit):.2f}) {u}" for i, l in enumerate(ils)]
            sel, ok = QInputDialog.getItem(self, "Edit Parallel Line", "Select Parallel Line to Move or Add Point:", items, len(items)-1, False)
            if ok and sel:
                idx = int(sel.split(".") - 1)
                act_choice, ok2 = QInputDialog.getItem(self, "Parallel Action", "Choose Action:", ["Move Line Offset (dX / dY)", "Add Point at Distance on Line", "Delete This Line"], 0, False)
                if ok2:
                    self.undo_stack.push_state("Edit Parallel", "Text Line", self.project)
                    if "Delete" in act_choice:
                        ils.pop(idx)
                    elif "Add Point" in act_choice:
                        self._on_parallel_double_clicked(idx)
                    else:
                        dx_u, ok_x = QInputDialog.getDouble(self, "Move Parallel Line", f"Shift X ({u}):", 0.0, -2000.0, 2000.0, 2)
                        dy_u, ok_y = QInputDialog.getDouble(self, "Move Parallel Line", f"Shift Y ({u}):", 0.0, -2000.0, 2000.0, 2)
                        if ok_x and ok_y:
                            dx_m, dy_m = to_mm(dx_u, self.current_unit), -to_mm(dy_u, self.current_unit)
                            ils[idx].x1 = round(ils[idx].x1 + dx_m, 2); ils[idx].x2 = round(ils[idx].x2 + dx_m, 2)
                            ils[idx].y1 = round(ils[idx].y1 + dy_m, 2); ils[idx].y2 = round(ils[idx].y2 + dy_m, 2)
                    self.canvas.render_project(self.project)
        elif name == "Delete Parallel Line" and self._require_piece():
            ils = getattr(self.selected_piece, "internal_lines", list())
            if ils:
                self.undo_stack.push_state("Delete Parallel", self.project)
                ils.pop(self.canvas.selected_il_idx if 0 <= getattr(self.canvas, "selected_il_idx", -1) < len(ils) else -1); self.canvas.selected_il_idx = -1
                self.canvas.render_project(self.project)
        elif self._run_grading_or_grain(name): return
        if name == "Draw Rectangle":
            w_u, ok1 = QInputDialog.getDouble(self, "Draw Rectangle", f"Width ({u}):", round(from_mm(250.0, self.current_unit), 2), 0.5, 5000.0, 2)
            if ok1:
                h_u, ok2 = QInputDialog.getDouble(self, "Draw Rectangle", f"Height ({u}):", round(from_mm(400.0, self.current_unit), 2), 0.5, 5000.0, 2)
                if ok2:
                    self._on_polygon_finished([(100.0, 100.0), (100.0, 100.0 + to_mm(h_u, self.current_unit)), (100.0 + to_mm(w_u, self.current_unit), 100.0 + to_mm(h_u, self.current_unit)), (100.0 + to_mm(w_u, self.current_unit), 100.0)])
            return
        elif name == "_old_rect":
            w_u, ok1 = QInputDialog.getDouble(self, "Draw Rectangle", f"Width ({u}):", round(from_mm(250.0, self.current_unit), 2), 0.5, 5000.0, 2)
            if not ok1: return
            h_u, ok2 = QInputDialog.getDouble(self, "Draw Rectangle", f"Height ({u}):", round(from_mm(400.0, self.current_unit), 2), 0.5, 5000.0, 2)
            if ok2:
                self._on_polygon_finished([(100.0, 100.0), (100.0, 100.0 + to_mm(h_u, self.current_unit)), (100.0 + to_mm(w_u, self.current_unit), 100.0 + to_mm(h_u, self.current_unit)), (100.0 + to_mm(w_u, self.current_unit), 100.0)])
        elif name == "Draw Circle":
            r_in, ok = QInputDialog.getDouble(self, "Create Circle", f"Radius ({u}):", round(from_mm(60.0, self.current_unit), 2), 0.1, 2000.0, 2)
            if ok: r = to_mm(r_in, self.current_unit); self.undo_stack.push_state("Draw Circle", self.project); idx = len(self.project.pieces) + 1; self.project.pieces.append(PatternPiece(f"Circle-{idx}", f"CIR-0{idx}", seam_allowance_mm=0.0, points=create_circle_points(r), position=(460.0, 140.0))); self.canvas.set_mode("SELECT"); self.canvas.render_project(self.project)
        elif name == "Draw Arc":
            r_in, ok1 = QInputDialog.getDouble(self, "Create Arc", f"Radius ({u}):", round(from_mm(100.0, self.current_unit), 2), 0.1, 2000.0, 2)
            if not ok1: return
            ang, ok2 = QInputDialog.getDouble(self, "Create Arc", "Sweep Angle (deg):", 90.0, 15.0, 350.0, 1)
            if ok2: r = to_mm(r_in, self.current_unit); self.undo_stack.push_state("Draw Arc", self.project); idx = len(self.project.pieces) + 1; self.project.pieces.append(PatternPiece(f"Arc-{idx}", f"ARC-0{idx}", seam_allowance_mm=0.0, points=create_arc_sector_points(r, ang), position=(480.0, 280.0))); self.canvas.set_mode("SELECT"); self.canvas.render_project(self.project)
        elif name == "Trace Intersection Contour" and len(self.project.pieces) >= 2:
            p1, p2 = self.project.pieces[-2], self.project.pieces[-1]; (x1, y1), (x2, y2) = p1.position, p2.position; traced = trace_intersection_contour([(pt.x+x1, pt.y+y1) for pt in p1.points], [(pt.x+x2, pt.y+y2) for pt in p2.points])
            if len(traced) >= 3: self.undo_stack.push_state("Trace Contour", self.project); mx, my = min(p[0] for p in traced), min(p[1] for p in traced); idx = len(self.project.pieces) + 1; self.project.pieces.append(__import__("core.app_settings", fromlist=["x"]).apply_new_piece_defaults(self, PatternPiece(f"Traced-{idx}", f"TRC-0{idx}", points=[PatternPoint(round(p[0]-mx, 2), round(p[1]-my, 2)) for p in traced], position=(mx+40, my+40)))); self.canvas.render_project(self.project)
        elif name == "Flip Horizontal" and self._require_piece():
            self.undo_stack.push_state("Flip H", self.project); xs = [pt.x for pt in self.selected_piece.points]; cx = (min(xs)+max(xs))/2
            for pt in self.selected_piece.points: pt.x = 2*cx - pt.x
            self.canvas.render_project(self.project)
        elif name == "Flip Vertical" and self._require_piece():
            self.undo_stack.push_state("Flip V", self.project); ys = [pt.y for pt in self.selected_piece.points]; cy = (min(ys)+max(ys))/2
            for pt in self.selected_piece.points: pt.y = 2*cy - pt.y
            self.canvas.render_project(self.project)
        elif name == "Extract Seam Line" and self._require_piece():
            self.undo_stack.push_state("Extract Seam", self.project); src = self.selected_piece; px, py = src.position; self.project.pieces.append(PatternPiece(f"{src.name}_SeamOnly", f"{src.code}-S", src.material, seam_allowance_mm=0.0, points=[PatternPoint(pt.x, pt.y, pt.point_type, pt.is_grade_point) for pt in src.points], grainline=src.grainline, position=(px + 300.0, py))); self.canvas.render_project(self.project)
        elif name in ("Uniform Seam Allowance", "Edit Seam Allowance") and self._require_piece():
            sa_in, ok = QInputDialog.getDouble(self, "Seam Allowance", f"Allowance ({u}):", round(from_mm(self.selected_piece.seam_allowance_mm, self.current_unit), 3), 0.0, 200.0, 3)
            if ok: self.undo_stack.push_state("Set SA", self.project); self.selected_piece.seam_allowance_mm = round(to_mm(sa_in, self.current_unit), 4); self.right_panel.set_piece(self.selected_piece); self.canvas.render_project(self.project)
        elif name in ("Set Grainline Horizontal", "Set Grainline Vertical") and self._require_piece():
            self.undo_stack.push_state("Set Grainline", self.project); xs, ys = [pt.x for pt in self.selected_piece.points], [pt.y for pt in self.selected_piece.points]; cx, cy = (min(xs)+max(xs))/2, (min(ys)+max(ys))/2; self.selected_piece.grainline = ((min(xs)+20, cy), (max(xs)-20, cy)) if "Horizontal" in name else ((cx, min(ys)+20), (cx, max(ys)-20)); self.canvas.render_project(self.project)
        elif name == "Piece Perimeter & Area" and self._require_piece():
            coords = self.selected_piece.get_seam_coords(); perim_mm = sum(distance_mm(coords[i], coords[(i+1)%len(coords)]) for i in range(len(coords))); QMessageBox.information(self, "Measurement", f"Piece: {self.selected_piece.name}\nPerimeter: {from_mm(perim_mm, self.current_unit):.2f} {u}\nArea: {Polygon(coords).area/100.0:.2f} cm²")
        elif name == "Validate Geometry":
            errs = [f"{p.name}: {msg}" for p in self.project.pieces for _, ok, msg in [p.get_cut_coords()] if not ok]; QMessageBox.information(self, "Validation", "\n".join(errs) if errs else "All contours valid!")



    def _dist_to_cubic_curve(self, lx: float, ly: float, x0: float, y0: float, c1x: float, c1y: float, c2x: float, c2y: float, x3: float, y3: float) -> float:
        best = float("inf")
        px_prev, py_prev = float(x0), float(y0)
        for s in range(1, 21):
            t = s / 20.0
            mt = 1.0 - t
            qx = (mt**3)*x0 + 3*(mt**2)*t*c1x + 3*mt*(t**2)*c2x + (t**3)*x3
            qy = (mt**3)*y0 + 3*(mt**2)*t*c1y + 3*mt*(t**2)*c2y + (t**3)*y3
            _, d = project_point_on_segment((lx, ly), (px_prev, py_prev), (qx, qy))
            if d < best:
                best = d
            px_prev, py_prev = qx, qy
        return best

    def _execute_geom_point_action(self, cmd: str, pc, p_idx: int):
        from Tools.Geometry_Editing.gemini_15_geometry_engine import set_point_shape_mode
        if not (0 <= p_idx < len(pc.points)):
            return
        if cmd == "Cusp Point":
            self.undo_stack.push_state("Cusp Point", self.project)
            set_point_shape_mode(pc, p_idx, "cusp")
        elif cmd == "Smooth Point (R)":
            self.undo_stack.push_state("Smooth Point", self.project)
            set_point_shape_mode(pc, p_idx, "smooth")
        elif cmd == "90° Defined Cusp (V)":
            self.undo_stack.push_state("90° Defined Cusp", self.project)
            set_point_shape_mode(pc, p_idx, "cusp_90")
        elif cmd == "Delete Selected Point":
            if len(pc.points) > 3:
                self.undo_stack.push_state("Delete Point", self.project)
                pc.points.pop(p_idx)
                self.canvas.selected_pt_idx = -1
                self.canvas.selected_pt_indices = set()
        elif cmd == "Set Piece Origin":
            self.undo_stack.push_state("Set Piece Origin", self.project)
            pc.points = pc.points[p_idx:] + pc.points[:p_idx]
            self.canvas.selected_pt_idx = 0
            self.canvas.selected_pt_indices = {0}
        self.canvas.set_mode("POINT_EDIT")
        self.canvas.render_project(self.project)
        self.statusBar().showMessage(f"{cmd} applied on {pc.name}.", 3000)

    def _execute_geom_edge_action(self, cmd: str, pc, e_idx: int, d_start: float = 0.0):
        from Tools.Geometry_Editing.gemini_15_geometry_engine import (
            convert_segment_to_curve, modify_curve_length_exact, split_segment_midpoint
        )
        u = self.current_unit.value
        pts = pc.points
        if not isinstance(e_idx, tuple) and not (0 <= e_idx < len(pts)):
            return
        # keep the floating sub-tool box in step with the clicked section (stage 2)
        self.selected_piece = pc
        box = getattr(self, "subtool_temp_box", None)
        if box is not None and hasattr(box, "refresh_from_selection"):
            box.refresh_from_selection()
        if cmd in ("Add New Point", "Add Point on Edge"):
            dlg = PrecisionAddPointDialog(self, f"{from_mm(d_start, self.current_unit):.2f}", u)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                raw_dists = dlg.get_distances()
                dists_mm = [to_mm(float(v), self.current_unit) for v in raw_dists if abs(float(v)) > 1e-6] if raw_dists else [float(d_start)]
                before_coords = {(round(p.x, 2), round(p.y, 2)) for p in pts}
                self.undo_stack.push_state("Add Grade Point", self.project)
                insert_signed_points_from_vertex(pts, e_idx, dists_mm, dlg.cb_grade.isChecked())
                new_indices = [i for i, p in enumerate(pts) if (round(p.x, 2), round(p.y, 2)) not in before_coords]
                self.canvas.set_mode("POINT_EDIT")
                self.canvas.render_project(self.project)
                if new_indices:
                    self._on_multi_points_selected(pc, new_indices)
                self.canvas.viewport().update()
                self.statusBar().showMessage(f"Added {len(new_indices)} Grade Point(s) (*).", 4000)
        elif cmd in ("Convert Line to Curve", "Line to Curve"):
            from Tools.Geometry_Editing.gemini_15_geometry_engine import convert_segment_to_90deg_curve
            self.undo_stack.push_state("Convert Line to Curve (90°)", self.project)
            convert_segment_to_90deg_curve(pc, e_idx, 0.36)
            self.canvas.show_handles = True
            self.canvas.selected_seg_idx = e_idx
            self.canvas.set_mode("POINT_EDIT")
            self.canvas.render_project(self.project)
            self.statusBar().showMessage("Line converted to 90° tangent curve (handles active).", 3500)
        elif cmd in ("Convert Curve to Line", "Curve to Line"):
            from Tools.Geometry_Editing.gemini_15_geometry_engine import convert_segment_to_straight_line
            self.undo_stack.push_state("Convert Curve to Line", self.project)
            if isinstance(e_idx, tuple) and e_idx[0] == "IL":
                il = pc.internal_lines[e_idx[1]]
                il.ctrl_x = il.ctrl_y = il.ctrl2_x = il.ctrl2_y = None
            else:
                convert_segment_to_straight_line(pc, e_idx)
                self.canvas.selected_seg_idx = e_idx
            self.canvas.set_mode("POINT_EDIT")
            self.canvas.render_project(self.project)
            self.statusBar().showMessage("Curve converted to straight line.", 3500)
        elif cmd == "Curve Bulge":
            b_val, ok = QInputDialog.getDouble(self, "Curve Bulge / Fullness", f"Bulge height ({u}):", round(from_mm(15.0, self.current_unit), 2), -300.0, 300.0, 2)
            if ok:
                self.undo_stack.push_state("Curve Bulge", self.project)
                convert_segment_to_curve(pc, e_idx, to_mm(b_val, self.current_unit))
                self.canvas.set_mode("POINT_EDIT")
                self.canvas.render_project(self.project)
        elif cmd == "Modify Curve Length":
            a, b = pts[e_idx], pts[(e_idx + 1) % len(pts)]
            cur_u = round(from_mm(distance_mm((a.x, a.y), (b.x, b.y)), self.current_unit), 2)
            def _apply_mcl(new_u_val: float, mode_code: str):
                self.undo_stack.push_state("Modify Curve Length", self.project)
                modify_curve_length_exact(pc, e_idx, to_mm(new_u_val, self.current_unit), mode_code)
                self.canvas.render_project(self.project)
            dlg = ModifyCurveLengthDialog(self, cur_u, u, _apply_mcl)
            dlg.exec()
        elif cmd == "Divide Segment":
            parts, ok = QInputDialog.getInt(self, "Divide Segment", "Number of equal parts:", 2, 2, 20, 1)
            if ok:
                self.undo_stack.push_state("Divide Segment", self.project)
                pc.points = divide_segment_equal(pts, e_idx, parts)
                self.canvas.set_mode("POINT_EDIT")
                self.canvas.render_project(self.project)
        elif cmd == "Set Segment Length":
            a, b = pts[e_idx], pts[(e_idx + 1) % len(pts)]
            # stage 2: curved sections show / set their arc length (the chord was used, so
            # accepting the proposed value straightened the measurement basis of a curve)
            cur_mm = compute_segment_arc_length_mm(a, b)
            new_u, ok = QInputDialog.getDouble(self, "Set Segment Length", f"Target Length ({u}):", round(from_mm(cur_mm, self.current_unit), 2), 0.05, 5000.0, 2)
            if ok and abs(to_mm(new_u, self.current_unit) - cur_mm) > 0.005:
                self.undo_stack.push_state("Set Segment Length", self.project)
                if a.ctrl_x is not None and a.ctrl_y is not None:
                    modify_curve_length_exact(pc, e_idx, to_mm(new_u, self.current_unit), "shrinkage")
                else:
                    set_segment_length(pts, e_idx, to_mm(new_u, self.current_unit))
                self.canvas.set_mode("POINT_EDIT")
                self.canvas.render_project(self.project)
        elif cmd == "Split / Break Contour":
            self.undo_stack.push_state("Split Midpoint", self.project)
            new_i = split_segment_midpoint(pc, e_idx)
            if new_i >= 0:
                self._on_multi_points_selected(pc, [new_i])

    def _on_canvas_clicked(self, x: float, y: float):
        if getattr(self, "_active_tool", "") == "Line Symmetry":
            self._line_symmetry_click(x, y)
            return
        if getattr(self, "_active_tool", "") == "Line Symmetry":
            from Tools.Shape_Generator.sub_tools.ShapeGen_2026_Studio.module import create_seam_line_on_closed_zone
            if create_seam_line_on_closed_zone(self, getattr(self, "selected_piece", None), x, y):
                return
        u = self.current_unit.value
        if self.active_command in ("Draw Line / Polygon", "Draw Smooth Curve"): return
        if self.active_command in ("Add New Point", "Add Point on Edge"):
            if self.selected_piece is None and getattr(self.project, "pieces", None):
                self.selected_piece = next(iter(self.project.pieces))
                self.canvas.selected_piece_id = self.selected_piece.id
            if self.selected_piece is not None:
                px, py = self.selected_piece.position
                e_idx, best_d, d_start, _ = find_nearest_edge_info(self.selected_piece.points, (x - px, y - py))
                if e_idx >= 0 and best_d <= 35.0:
                    dlg = PrecisionAddPointDialog(self, f"{from_mm(d_start, self.current_unit):.2f}", u)
                    if dlg.exec() == QDialog.DialogCode.Accepted:
                        raw_dists = dlg.get_distances()
                        dists_mm = [to_mm(float(v), self.current_unit) for v in raw_dists if abs(float(v)) > 1e-6] if raw_dists else [float(d_start)]
                        before_coords = {(round(p.x, 2), round(p.y, 2)) for p in self.selected_piece.points}
                        self.undo_stack.push_state("Add Grade Point", self.project)
                        insert_signed_points_from_vertex(self.selected_piece.points, e_idx, dists_mm, dlg.cb_grade.isChecked())
                        new_indices = [
                            i for i, p in enumerate(self.selected_piece.points)
                            if (round(p.x, 2), round(p.y, 2)) not in before_coords
                        ]
                        self.canvas.set_mode("POINT_EDIT")
                        if new_indices:
                            self._on_multi_points_selected(self.selected_piece, new_indices)
                        else:
                            self.canvas.render_project(self.project)
                        self.statusBar().showMessage(f"Added {len(new_indices)} Grade Point(s) (*).", 4000)
                return
        elif self.active_command == "Add V-Notch" and self.selected_piece:
            px, py = self.selected_piece.position; pts = self.selected_piece.points; best_proj, best_d = (x - px, y - py), float("inf")
            for i in range(len(pts)):
                proj, d = project_point_on_segment((x - px, y - py), (pts[i].x, pts[i].y), (pts[(i+1)%len(pts)].x, pts[(i+1)%len(pts)].y))
                if d < best_d: best_d, best_proj = d, proj
            if best_d <= 35.0: self.undo_stack.push_state("Add Notch", self.project); self.selected_piece.notches.append(Notch(round(best_proj[0], 2), round(best_proj[1], 2), 0.0, 5.0, notch_type=getattr(self, "_pending_notch_type", "V"))); self.canvas.set_mode("SELECT"); self.canvas.render_project(self.project)
        elif self.active_command in ("Create Distance Notch", "Create Percent Notch") and self.selected_piece:
            px, py = self.selected_piece.position
            mode = "percent" if "Percent" in self.active_command else "distance"
            self.undo_stack.push_state(self.active_command, self.project)
            nt = create_distance_or_percent_notch(self.selected_piece, (x - px, y - py), mode, "I Notch")
            if nt:
                self.right_panel.set_selected_notch(self.selected_piece, nt)
                self.canvas.set_mode("SELECT"); self.canvas.render_project(self.project)
        elif self.active_command == "Corner Notch" and self.selected_piece:
            px, py = self.selected_piece.position
            best_i = min(range(len(self.selected_piece.points)), key=lambda i: distance_mm((x - px, y - py), (self.selected_piece.points[i].x, self.selected_piece.points[i].y)))
            self.undo_stack.push_state("Corner Notch", self.project)
            nt = create_corner_notch_at_point(self.selected_piece, best_i, "I Notch")
            if nt:
                self.right_panel.set_selected_notch(self.selected_piece, nt)
                self.canvas.set_mode("SELECT"); self.canvas.render_project(self.project)
        elif self.active_command == "Add Drill Hole" and self.selected_piece:
            px, py = self.selected_piece.position
            self.undo_stack.push_state("Add Drill Hole", self.project)
            self.selected_piece.drill_holes.append(DrillHole(round(x - px, 2), round(y - py, 2), 4.0, "circle"))
            self.canvas.set_mode("SELECT"); self.canvas.render_project(self.project)
        elif self.active_command == "Add Internal Line" and self.selected_piece:
            px, py = self.selected_piece.position
            self.measure_pts.append((round(x - px, 2), round(y - py, 2)))
            if len(self.measure_pts) == 2:
                self.undo_stack.push_state("Add Internal Line", self.project)
                (x1, y1), (x2, y2) = self.measure_pts[0], self.measure_pts[1]
                self.selected_piece.internal_lines.append(InternalLine(x1, y1, x2, y2, "internal"))
                self.measure_pts.clear(); self.canvas.set_mode("SELECT"); self.canvas.render_project(self.project)
        elif self.active_command == "Measure Distance (2-Pt)":
            self.measure_pts.append((x, y))
            if len(self.measure_pts) == 2: d_mm = distance_mm(self.measure_pts[0], self.measure_pts[1]); val_s = f"{from_mm(d_mm, self.current_unit):.2f} {u}"; (self.meas_table.add_entry("2-Pt Distance", val_s) if self.meas_table else None); QMessageBox.information(self, "Distance", f"Distance: {val_s}"); self.measure_pts.clear(); self.canvas.set_mode("SELECT")
        elif self.active_command == "Measure Angle (3-Pt)":
            self.measure_pts.append((x, y))
            if len(self.measure_pts) == 3: ang = angle_three_points_deg(self.measure_pts[0], self.measure_pts[1], self.measure_pts[2]); QMessageBox.information(self, "Angle", f"Angle: {ang:.2f} deg"); self.measure_pts.clear(); self.canvas.set_mode("SELECT")

    def _on_parallel_drag_finished(self, p1_local: tuple, p2_local: tuple, dragged_mm: float):
        if not self.selected_piece and self.project.pieces:
            self.selected_piece = self.project.pieces[0]
        if not self.selected_piece:
            return
        u = self.current_unit.value
        pts = self.selected_piece.points
        n = len(pts)
        area2 = sum(pts[i].x * pts[(i + 1) % n].y - pts[(i + 1) % n].x * pts[i].y for i in range(n))
        inward_sign = 1.0 if area2 > 0 else -1.0
        if abs(dragged_mm) > 3.0:
            inward_sign = 1.0 if dragged_mm >= 0 else -1.0
        def_str = f"{from_mm(abs(dragged_mm), self.current_unit):.2f}" if abs(dragged_mm) > 3.0 else "2"
        raw, ok = QInputDialog.getText(self, "Parallel", f"Parallel Distance ({u}) [e.g. 2 or 2 8 22 or -3]:", text=def_str)
        if ok and raw.strip():
            vals = list()
            for tok in raw.replace(",", " ").split():
                try: vals.append(float(tok))
                except ValueError: pass
            if vals:
                self._ensure_ghost(self.selected_piece)
                self.undo_stack.push_state("Parallel", self.project)
                for val_u in vals:
                    if abs(val_u) > 0.001:
                        d_signed = (inward_sign if val_u >= 0 else -inward_sign) * to_mm(abs(val_u), self.current_unit)
                        create_modaris_parallel_with_edge_points(self.selected_piece, p1_local, p2_local, d_signed, True)
                self.canvas.render_project(self.project)

    def _on_internal_line_selected(self, il_idx: int):
        self.canvas.render_project(self.project)
        self.statusBar().showMessage(f"Internal Line #{il_idx+1} selected (Red). Use Edit Parallel to move or Delete Parallel Line to remove it.", 5000)

    def _on_parallel_double_clicked(self, il_idx: int):
        if not self.selected_piece or il_idx < 0 or il_idx >= len(self.selected_piece.internal_lines): return
        u = self.current_unit.value
        il = self.selected_piece.internal_lines[il_idx]
        max_u = round(from_mm(distance_mm((il.x1, il.y1), (il.x2, il.y2)), self.current_unit), 2)
        d_u, ok = QInputDialog.getDouble(self, "Point on Parallel Line", f"Distance from start ({u}) [Max: {max_u}]:", round(max_u / 2.0, 2), 0.0, max_u, 2)
        if ok:
            self.undo_stack.push_state("Point on Parallel Line", self.project)
            add_point_along_internal_line(self.selected_piece, il_idx, to_mm(d_u, self.current_unit))
            self.canvas.render_project(self.project)
    def _on_internal_chain_finished(self, pts: list):
        if len(pts) < 2: return
        target = self.selected_piece if self.selected_piece else (next(iter(self.project.pieces)) if self.project.pieces else None)
        if target is None: return
        self.selected_piece = target; px, py = target.position
        self.undo_stack.push_state("Draw Line", self.project)
        from models.project import InternalLine
        it = iter(pts); x1, y1 = next(it)
        for x2, y2 in it:
            target.internal_lines.append(InternalLine(round(x1 - px, 2), round(y1 - py, 2), round(x2 - px, 2), round(y2 - py, 2), "construction"))
            x1, y1 = x2, y2
        self.canvas.render_project(self.project)
    def _on_polygon_finished(self, pts: list):
        self.undo_stack.push_state("Draw Polygon", self.project); mx, my, xx, xy = min(x for x, y in pts), min(y for x, y in pts), max(x for x, y in pts), max(y for x, y in pts); local_pts = [PatternPoint(round(x - mx, 2), round(y - my, 2)) for x, y in pts]
        if self.active_command == "Draw Smooth Curve": local_pts = smooth_bezier_points([(pt.x, pt.y) for pt in local_pts], samples=max(16, len(local_pts)*4))
        idx = len(self.project.pieces) + 1; new_pc = PatternPiece(f"Custom-{idx}", f"CST-0{idx}", points=local_pts, grainline=((20.0, (xy-my)/2), (max(30.0, xx-mx-20.0), (xy-my)/2)), position=(mx, my))
        from core.app_settings import apply_new_piece_defaults
        apply_new_piece_defaults(self, new_pc)   # Editor Settings > Defaults (stage 2)
        self.project.pieces.append(new_pc); self.canvas.set_mode("SELECT"); self.canvas.render_project(self.project)

    def _default_dir(self) -> str:
        """Editor Settings > Path > Default project folder (when it exists)."""
        import os
        s = getattr(self, "_spd_settings", None)
        folder = s.get("project_folder") if s is not None else ""
        return folder if folder and os.path.isdir(folder) else ""

    def _persist_setting(self, key, value):
        """Store one editor setting immediately (grid toggle, unit, layer visibility)."""
        s = getattr(self, "_spd_settings", None)
        if s is not None and s.set(key, value):
            s.save()

    def _undo(self):
        if self.undo_stack.can_undo(): _, self.project = self.undo_stack.undo(self.project); self._resync_selection_after_history(); self.canvas.render_project(self.project)
    def _redo(self):
        if self.undo_stack.can_redo(): _, self.project = self.undo_stack.redo(self.project); self._resync_selection_after_history(); self.canvas.render_project(self.project)
    def _resync_selection_after_history(self):
        """Undo/redo replace the project with a restored copy. The selection is re-resolved by
        piece id; before, selected_piece kept referencing the discarded object, so the next
        edit changed a piece that was no longer part of the document."""
        sel = getattr(self, "selected_piece", None)
        sel_id = getattr(sel, "id", None) or getattr(self.canvas, "selected_piece_id", None)
        new_sel = next((p for p in self.project.pieces if p.id == sel_id), None)
        self.selected_piece = new_sel
        self.canvas.selected_piece_id = new_sel.id if new_sel is not None else None
        if new_sel is None:
            self.canvas.selected_pt_idx = -1
            self.canvas.selected_pt_indices = set()
            self.canvas.selected_seg_idx = -1
            self.canvas.selected_il_idx = -1
        self.right_panel.set_piece(new_sel)
    def _new_proj(self):
        self.project = create_default_sample_project()
        self.current_file_path = None
        self.selected_piece = None
        self.canvas.selected_piece_id = None
        self.canvas.selected_pts = set()
        if hasattr(self, "_x9_refresh_all_grading_ui"):
            self._x9_refresh_all_grading_ui()
        else:
            self.canvas.render_project(self.project)
    def _save_proj(self):
        if not self.current_file_path: return self._save_as()
        _, msg = save_spd_project(self.project, self.current_file_path); self.statusBar().showMessage(msg, 3000)
    def _save_as(self):
        p, _ = QFileDialog.getSaveFileName(self, "Save SPD", self._default_dir(), "SPD (*.spd)")
        if p: self.current_file_path = p if p.endswith(".spd") else p + ".spd"; self._save_proj()
    def _open_proj(self):
        p, _ = QFileDialog.getOpenFileName(self, "Open SPD", self._default_dir(), "SPD (*.spd)")
        if p:
            proj, ok, _ = load_spd_project(p)
            if ok:
                self.project, self.current_file_path = proj, p
                self.unit_combo.setCurrentText(proj.unit)
                if hasattr(self, "_x9_refresh_all_grading_ui"):
                    self._x9_refresh_all_grading_ui()
                else:
                    self.canvas.render_project(self.project)














































    def _create_rect_piece_prompt(self):
        u = self.current_unit.value
        w_u, ok1 = QInputDialog.getDouble(self, "Draw Rectangle", f"Width ({u}):", round(from_mm(250.0, self.current_unit), 2), 0.5, 5000.0, 2)
        if not ok1: return
        h_u, ok2 = QInputDialog.getDouble(self, "Draw Rectangle", f"Height ({u}):", round(from_mm(400.0, self.current_unit), 2), 0.5, 5000.0, 2)
        if ok2:
            w_m, h_m = to_mm(w_u, self.current_unit), to_mm(h_u, self.current_unit)
            self._on_polygon_finished([(100.0, 100.0), (100.0, 100.0 + h_m), (100.0 + w_m, 100.0 + h_m), (100.0 + w_m, 100.0)])

    _orig_run_cmd = _run_cmd
    def _run_cmd(self, name: str):
        if hasattr(self, '_highlight_ribbon_tool'):
            self._highlight_ribbon_tool(name)
        if self._run_grading_or_grain(name): return
        if self._run_upgrade_2026_tools(name): return
        if name == "Draw Rectangle":
            self.active_command = name
            self._create_rect_piece_prompt()
            return
        if name == "Parallel": self.active_command = name; self.canvas.set_mode("PARALLEL_DRAG"); return
        if name == "Draw Line / Polygon": self.active_command = name; self.canvas.set_mode("DRAW_POLY"); return
        return self._orig_run_cmd(name)










    # ------------------------------------------------------------------ 2026-12 tool repairs
    def _run_upgrade_2026_tools(self, name: str) -> bool:
        """Toolbar buttons that had no implementation wired to them."""
        from ui.dialogs import SHAPE_GEN_PRESETS
        if name in SHAPE_GEN_PRESETS:
            self.active_command = name
            self._open_shape_generator(name)
            return True
        if name == "Line Symmetry":
            self.active_command = name
            self._active_tool = "Line Symmetry"
            self._line_sym_state = {}
            self.canvas.set_mode("CLICK_ACTION")
            self.statusBar().showMessage("Line Symmetry: click the internal line to mirror, then click the symmetry axis line.", 8000)
            return True
        if name == "Delete Shape / Line":
            self._delete_shape_or_line()
            return True
        if name == "Finish Drawing":
            self._finish_drawing()
            return True
        if name in ("Assembly Pieces", "Marry Pieces") and not hasattr(self, "_measure_check_ctrl") \
                and getattr(self, "_assembly_native", None) is not None:
            # 2026-12 stage 2: native implementation (ui/assembly_marry_native.py)
            self.active_command = name
            self._assembly_native.start(name)
            return True
        if name in ("Assembly Pieces", "Marry Pieces", "Walking Pieces") and not hasattr(self, "_measure_check_ctrl"):
            # These tools are implemented by the optional Gemini_Audit_Implementation
            # Measure & Check add-on. Report it instead of silently doing nothing.
            self.statusBar().showMessage(
                f"{name}: requires the Measure & Check add-on (Gemini_Audit_Implementation) which is not installed.", 8000)
            return True
        return False

    def _open_shape_generator(self, category: str):
        from ui.dialogs import ShapeGeneratorDialog

        def _accept_piece(piece):
            self.undo_stack.push_state(f"Shape Generator: {category}", self.project)
            occupied = [float(p.position[0]) + max(float(pt.x) for pt in p.points) for p in self.project.pieces if p.points]
            if occupied:
                piece.position = (round(max(occupied) + 60.0, 2), float(piece.position[1]))
            self.project.pieces.append(piece)
            self.selected_piece = piece
            self.canvas.selected_piece_id = piece.id
            self.right_panel.set_piece(piece)
            self.canvas.render_project(self.project)
            self.statusBar().showMessage(f"{category}: '{piece.name}' created.", 4000)

        dlg = ShapeGeneratorDialog(self, category, self.current_unit, _accept_piece)
        self._shape_gen_dialog = dlg
        dlg.exec()

    def _line_symmetry_click(self, x: float, y: float):
        from Tools.Shape_Generator.sub_tools.ShapeGen_2026_Studio.module import handle_line_symmetry_click
        piece = None
        best_d = 25.0
        for pc in getattr(self.project, "pieces", []):
            px, py = pc.position
            for il in getattr(pc, "internal_lines", []):
                _, d = project_point_on_segment((x - px, y - py), (il.x1, il.y1), (il.x2, il.y2))
                if d < best_d:
                    best_d, piece = d, pc
        if piece is None:
            self.statusBar().showMessage("Line Symmetry: click on an internal line.", 4000)
            return
        state = getattr(self, "_line_sym_state", None)
        if state is None:
            state = self._line_sym_state = {}
        if state.get("sym2_piece") not in (None, piece.id):
            state.clear()
        state["sym2_piece"] = piece.id
        self.selected_piece = piece
        self.canvas.selected_piece_id = piece.id
        before = copy.deepcopy(self.project)
        n_before = len(piece.internal_lines)
        px, py = piece.position
        msg = handle_line_symmetry_click(piece, x - px, y - py, state)
        if len(piece.internal_lines) > n_before:
            self.undo_stack.push_state("Line Symmetry", before)
            state.pop("sym2_piece", None)
        self.canvas.render_project(self.project)
        self.statusBar().showMessage(f"Line Symmetry: {msg}", 5000)

    def _delete_shape_or_line(self):
        p = getattr(self, "selected_piece", None)
        il_i = int(getattr(self.canvas, "selected_il_idx", -1))
        if p is not None and p in self.project.pieces and 0 <= il_i < len(p.internal_lines):
            self.undo_stack.push_state("Delete Shape Line", self.project)
            p.internal_lines.pop(il_i)
            self.canvas.selected_il_idx = -1
            self.canvas.render_project(self.project)
            self.statusBar().showMessage(f"Deleted internal line {il_i + 1} of {p.name}.", 4000)
        elif p is not None and p in self.project.pieces:
            self._delete_selected()
            self.statusBar().showMessage("Deleted selected shape.", 4000)
        else:
            self.statusBar().showMessage("Delete Shape / Line: select a line or a shape first.", 4000)

    def _finish_drawing(self):
        flt = getattr(self, "_cad_tool_filter", None)
        pts = []
        if flt is not None and len(getattr(flt, "draw_pts", [])) >= 3:
            pts = list(flt.draw_pts)
            flt.draw_pts.clear()
            try:
                flt._clear_draw()
            except Exception:
                pass
        elif len(self.canvas.temp_points) >= 3:
            pts = list(self.canvas.temp_points)
            self.canvas.temp_points.clear()
        if len(pts) >= 3:
            target = getattr(self, "_spd_finish_target", None)   # draw tool being finished
            if target in ("Draw Line / Polygon", "Draw Smooth Curve"):
                self.active_command = target
            elif self.active_command not in ("Draw Line / Polygon", "Draw Smooth Curve"):
                self.active_command = "Draw Line / Polygon"
            self._on_polygon_finished(pts)
            self.statusBar().showMessage(f"Finish Drawing: closed shape with {len(pts)} points created.", 4000)
        else:
            self.statusBar().showMessage("Finish Drawing: place at least 3 points with Draw Line / Polygon first.", 4000)

    def _run_grading_or_grain(self, name: str):
        if name == "Create Grain Axis":
            if not self.selected_piece and getattr(self.project, "pieces", None):
                self.selected_piece = next(iter(self.project.pieces))
                self.canvas.selected_piece_id = self.selected_piece.id
            if hasattr(self, "_grain_sym_ctrl"):
                if self.selected_piece:
                    self.selected_piece.grain_selected = True
                    self._grain_sym_ctrl.right_box.show_grain(self.selected_piece)
                self._grain_sym_ctrl.start_grain()
            return True
        if name == "Align Grain H" and self._require_piece():
            if hasattr(self, "_grain_sym_ctrl"):
                self._grain_sym_ctrl.right_box.align_piece_by_grain("H")
            else:
                from Tools.Garment_Construction.sub_tools.Grain_Symmetry_Suite.module import (
                    rotate_piece_to_target_grain_angle,
                )
                self.undo_stack.push_state("Align Grain H", self.project)
                rotate_piece_to_target_grain_angle(self.selected_piece, 0.0)
                self.canvas.render_project(self.project)
            return True
        if name == "Align Grain V" and self._require_piece():
            if hasattr(self, "_grain_sym_ctrl"):
                self._grain_sym_ctrl.right_box.align_piece_by_grain("V")
            else:
                from Tools.Garment_Construction.sub_tools.Grain_Symmetry_Suite.module import (
                    rotate_piece_to_target_grain_angle,
                )
                self.undo_stack.push_state("Align Grain V", self.project)
                rotate_piece_to_target_grain_angle(self.selected_piece, 90.0)
                self.canvas.render_project(self.project)
            return True
        if name == "Grading Table" and self._require_piece():
            from Tools.Grading.sub_tools.Grade_Table.module import GeminiGradingDialog
            GeminiGradingDialog(self, self.project, self.selected_piece, self.current_unit, lambda: (self.undo_stack.push_state("Pattern Grading", self.project), self.canvas.render_project(self.project))).exec()
            return True
        return False








