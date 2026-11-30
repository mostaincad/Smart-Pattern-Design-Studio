import copy
from PySide6.QtWidgets import QApplication
from PySide6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QToolBar, QLabel, QFileDialog, QMessageBox,
    QInputDialog, QComboBox, QDialog, QVBoxLayout, QFormLayout, QCheckBox,
    QDialogButtonBox, QLineEdit, QTableWidget, QTableWidgetItem, QPushButton,
    QRadioButton, QButtonGroup, QGridLayout, QGroupBox
)
from PySide6.QtGui import QAction
from PySide6.QtGui import QShortcut, QKeySequence, QShortcut, QKeySequence
from PySide6.QtCore import Qt
from shapely.geometry import Polygon
from models.project import PatternPiece, PatternPoint, Notch, DrillHole, InternalLine, create_default_sample_project
from core.units import LengthUnit, to_mm, from_mm, parse_unit
from core.undo_stack import UndoStack
from core.shape_ops import (
    distance_mm, angle_three_points_deg, project_point_on_segment,
    insert_point_on_nearest_edge, round_all_corners, round_single_corner,
    create_circle_points, create_arc_sector_points, smooth_bezier_points,
    trace_intersection_contour, divide_segment_equal, set_segment_length,
    find_nearest_edge_info, insert_point_at_edge_distance,
    insert_signed_points_from_vertex, set_piece_origin_to_point,
    compute_segment_arc_length_mm, mirror_piece_across_segment, apply_shrinkage_to_points,
    modify_bezier_curve_length, offset_curve_segment, set_curve_inward_with_tangent_angle, align_selected_points
)
from core.garment_ops import add_typed_notch_on_edge, add_dart_on_edge, add_pleat_on_edge, add_hem_turnup_on_edge, create_distance_or_percent_notch, reposition_notch_from_props, create_intersection_notches, create_corner_notch_at_point
from core.garment_ops import add_typed_notch_on_edge, add_dart_on_edge, add_pleat_on_edge, add_hem_turnup_on_edge, create_distance_or_percent_notch, reposition_notch_from_props, create_intersection_notches, create_corner_notch_at_point
from persistence.spd_format import save_spd_project, load_spd_project
from canvas.cad_canvas import CADCanvas
from ui.left_toolbar import LeftToolPanel
from core.cad_icons import make_cad_icon
from ui.properties_panel import RightPropertiesPanel
from core.modaris_drafting import create_modaris_parallel_with_edge_points, add_point_along_internal_line
from ui.dialogs import PiecePropertiesTableDialog, EditorSettingsDialog, ShapeGeneratorDialog

SUBTOOLS = {
    "Pattern Management": ["Select Pattern", "Duplicate Piece", "Rotate Piece (deg)", "Flip Horizontal", "Flip Vertical", "Symmetric Piece (Fold)", "Piece Shrinkage (%)", "Extract Seam Line", "Uniform Seam Allowance", "Align Pieces (Top)", "Arrange Patterns", "Piece Properties Table", "Delete Piece"],
    "Geometry Editing": ["Select & Drag Point", "Add Point from Selected", "Add Point on Edge", "Line to Curve", "Curve to Line", "Delete Selected Point", "Divide Segment", "Set Segment Length", "Convert line to curve", "Tangent 90 deg", "Convert curve to line", "Modify Curve Length", "Curve Offset", "Smooth Bezier Curve", "Round Selected Corner", "Align Points Horizontal", "Align Points Vertical", "Set Piece Origin"],
    "Drafting Tools": ["Parallel", "Edit Parallel", "Text Line", "Delete Parallel Line", "Draw Rectangle", "Draw Circle", "Draw Arc", "Draw Line / Polygon", "Draw Smooth Curve", "Trace Intersection Contour", "Finish Drawing"],
    "Garment Construction": ["Create Grain Axis", "Align Grain H", "Align Grain V", "Define Symmetry Axis", "Unfold Symmetric Piece", "Create Dart", "Slash & Spread", "Text Line", "Create Distance Notch", "Create Percent Notch", "Intersection Notch", "Corner Notch", "Add Multiple Notches", "Delete Notch", "Add Internal Line", "Add Drill Hole", "Add Dart", "Add Pleat (Knife/Box)", "Set Fold Line", "Add Hem Allowance", "Edge Seam Allowance", "Uniform Seam Allowance"],
    "Pattern Grading": ["Edit Grade Table", "Show/Hide Graded Sizes", "Copy Grading"],
    "Measurement & Verification": ["Seam Walk", "Measurement Table", "Measure Distance (2-Pt)", "Measure Angle (3-Pt)", "Piece Perimeter & Area", "Validate Geometry"],
    "Shape Generator": ["Basic Shape Generator", "Geometric Shape Generator", "Garment Shape Generator", "Measurement-Based Shape Generator", "Curve & Contour Generator", "Custom Shape Generator", "Shape Library", "Draft Block (Rect)", "Draft Line (dX/dY)", "Drag Line to Curve", "Trim Line", "Extend to Line", "Build Piece (Extract)"],
}
class AddNewPointDialog(QDialog):
    def __init__(self, parent, default_text: str, unit_str: str):
        super().__init__(parent)
        self.setWindowTitle("Add new point"); self.setFixedWidth(310)
        lay = QVBoxLayout(self); form = QFormLayout()
        self.dist_edit = QLineEdit(default_text); self.dist_edit.selectAll()
        self.cb_grade = QCheckBox("Derived gradings for the new point"); self.cb_grade.setChecked(True)
        form.addRow(f"Distance ({unit_str}) [space-separated]:", self.dist_edit)
        form.addRow(self.cb_grade); lay.addLayout(form)
        btns = QDialogButtonBox(); btns.addButton("Accept", QDialogButtonBox.ButtonRole.AcceptRole); btns.addButton("Quit", QDialogButtonBox.ButtonRole.RejectRole)
        btns.accepted.connect(self.accept); btns.rejected.connect(self.reject); lay.addWidget(btns)
    def get_distances(self) -> list:
        vals = list()
        for tok in self.dist_edit.text().replace(",", " ").split():
            try: vals.append(float(tok))
            except ValueError: pass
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
        self.setWindowTitle(f"Modify curve length - {unit_str}"); self.setFixedWidth(430); self.apply_cb = apply_cb
        lay = QVBoxLayout(self); top = QFormLayout()
        self.target_edit = QLineEdit(f"{actual_val:.2f}"); self.target_edit.selectAll()
        top.addRow(f"Actual: {actual_val:.2f} {unit_str} | New Length ({unit_str}):", self.target_edit); lay.addLayout(top)
        box = QGroupBox("Modification Method (Anchor & Direction)"); grid = QGridLayout(box); self.bg = QButtonGroup(self)
        modes = [("Shrinkage (Both Fixed)", "shrinkage", 0, 0), ("First horizontal", "first_h", 0, 1), ("Last horizontal", "last_h", 0, 2), ("First vertical", "first_v", 1, 0), ("Last vertical", "last_v", 1, 1), ("First diagonal", "first_diag", 2, 0), ("Last diagonal", "last_diag", 2, 1), ("Both diagonal", "both_diag", 2, 2)]
        for idx, (lbl, code, r, c) in enumerate(modes):
            rb = QRadioButton(lbl); rb.setProperty("mode_code", code)
            if idx == 0: rb.setChecked(True)
            self.bg.addButton(rb); grid.addWidget(rb, r, c)
        lay.addWidget(box)
        btns = QDialogButtonBox(); btn_app = btns.addButton("Apply", QDialogButtonBox.ButtonRole.ApplyRole); btns.addButton("OK", QDialogButtonBox.ButtonRole.AcceptRole); btns.addButton("Cancel", QDialogButtonBox.ButtonRole.RejectRole)
        btn_app.clicked.connect(self._do_apply); btns.accepted.connect(self._do_ok); btns.rejected.connect(self.reject); lay.addWidget(btns)
    def _do_apply(self):
        try: val = float(self.target_edit.text().strip())
        except ValueError: return
        b = self.bg.checkedButton(); self.apply_cb(val, b.property("mode_code") if b else "shrinkage")
    def _do_ok(self): self._do_apply(); self.accept()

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

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Smart Pattern Design Studio (SPD) - Apparels Village Limited")
        self.resize(1380, 840)
        self.project = create_default_sample_project(); self.current_file_path = None; self.selected_piece = None
        self.active_command = "Select Pattern"; self.current_unit = LengthUnit.CM; self.measure_pts = list(); self.meas_table = None
        self.undo_stack = UndoStack(max_history=99); self._build_ui(); self._spd_install_management_shortcuts(); self._update_toolbar("Pattern Management"); self.canvas.render_project(self.project)

        # Application-wide F4/F5 shortcuts work while focus is on canvas, toolbar or dock widgets.
        self._spd_f4_shortcut = QShortcut(QKeySequence("F4"), self)
        self._spd_f4_shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
        self._spd_f4_shortcut.activated.connect(lambda: self.canvas.zoom_to_piece(self.selected_piece))
        self._spd_f5_shortcut = QShortcut(QKeySequence("F5"), self)
        self._spd_f5_shortcut.setContext(Qt.ShortcutContext.ApplicationShortcut)
        self._spd_f5_shortcut.activated.connect(lambda: self.canvas.zoom_to_piece(None))

        # Install the isolated Piece Tool controller once; its attach function is idempotent.
        from Gemini_Audit_Implementation.engines.piece_gui_integration import attach_piece_gui_integration
        attach_piece_gui_integration(self)
        from ui.interline_sidebar_addon import InterlineRightBox; self.il_box = InterlineRightBox(self); self.right_panel.findChild(QGroupBox).parentWidget().layout().insertWidget(0, self.il_box); self.canvas.internal_line_selected.connect(self.il_box.show_line)
        from Tools.Garment_Construction.sub_tools.Grain_Symmetry_Suite.module import GeminiGrainSymController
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
        ag = QAction("Toggle Grid", self, checkable=True); ag.setChecked(True); ag.triggered.connect(lambda c: (setattr(self.canvas, "show_grid", c), self.canvas.viewport().update())); menus["View"].addAction(ag)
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
            self.undo_stack.push_state(f"Delete {self.selected_piece.name}", self.project); self.project.pieces.remove(self.selected_piece); self.selected_piece = None; self.right_panel.set_piece(None); self.canvas.render_project(self.project)
    def _on_unit_changed(self, unit_str: str):
        self.current_unit = parse_unit(unit_str); self.project.unit = self.current_unit.value; self.canvas.display_unit = self.current_unit; self.right_panel.set_unit(self.current_unit); self.canvas.render_project(self.project)
    def _on_cursor_moved(self, x_mm: float, y_mm: float):
        u = self.current_unit.value; self.lbl_coords.setText(f"X: {from_mm(x_mm, self.current_unit):.2f} {u}  Y: {from_mm(y_mm, self.current_unit):.2f} {u}")
    def _update_toolbar(self, grp: str):
        self._active_tool_group = grp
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
        for idx, t in enumerate(tools):
            a = QAction(make_cad_icon(t, active=(idx == 0), size=16), t, self)
            a.setCheckable(True); a.setChecked(idx == 0)
            a.triggered.connect(lambda chk, n=t: self._on_subtool_triggered(n))
            self.sub_actions[t] = a
            (self.ctx_tb if idx < half else self.ctx_tb2).addAction(a)
        self.ctx_tb2.setVisible(len(tools) > 7)

    def _on_subtool_triggered(self, name: str):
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
    def _on_select(self, p): self.selected_piece = p; self.right_panel.set_piece(p); self.lbl_sel.setText(f"Selected: {p.name}")
    def _on_move(self, p, pos):
        self._ensure_ghost(p); self.undo_stack.push_state(f"Move {p.name}", self.project); p.position = pos
    def _select_all_geom(self):
        if self.selected_piece: self._on_multi_points_selected(self.selected_piece, list(range(len(self.selected_piece.points))))
    def _on_multi_points_selected(self, p, indices: list):
        self.selected_piece = p; self.canvas.selected_piece_id = p.id; self.canvas.selected_pt_indices = set(indices); self.canvas.selected_pt_idx = indices
        self.right_panel.set_selected_point(p, indices, self.canvas.selected_pt_indices); self.lbl_sel.setText(f"Selected: {p.name} ({len(indices)} Points)"); self.canvas.render_project(self.project)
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
        self.undo_stack.push_state("Edit Notch", self.project); reposition_notch_from_props(p, nt); self.right_panel.set_selected_notch(p, nt); self.canvas.render_project(self.project)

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
    def _on_point_edited(self, p, idx: int = -1):
        self._ensure_ghost(p)
        self.undo_stack.push_state(f"Edit Point ({p.name})", self.project)
        if idx >= 0: self.right_panel.set_selected_point(p, idx, self.canvas.selected_pt_indices)
        self.canvas.render_project(self.project)
    def _on_props_applied(self, p):
        self.undo_stack.push_state(f"Edit {p.name}", self.project); _, ok, msg = p.get_cut_coords(); self.lbl_valid.setText(f"Geometry: {'VALID' if ok else msg}"); self.canvas.render_project(self.project)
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
        elif name == "Symmetric Piece (Fold)" and self._require_piece():
            idx = self.canvas.selected_seg_idx if self.canvas.selected_seg_idx >= 0 else 0; self.undo_stack.push_state("Symmetric Piece", self.project); self.selected_piece.points = mirror_piece_across_segment(self.selected_piece.points, idx); self.canvas.render_project(self.project)
        elif name == "Piece Shrinkage (%)" and self._require_piece():
            sx, ok1 = QInputDialog.getDouble(self, "Edit piece shrinkage", "Shrinkage X (%):", 0.0, -50.0, 50.0, 2)
            if not ok1: return
            sy, ok2 = QInputDialog.getDouble(self, "Edit piece shrinkage", "Shrinkage Y (%):", 0.0, -50.0, 50.0, 2)
            if ok2: self.undo_stack.push_state("Shrinkage", self.project); apply_shrinkage_to_points(self.selected_piece.points, sx, sy); self.canvas.render_project(self.project)
        elif name == "Align Pieces (Top)" and len(self.project.pieces) >= 2:
            self.undo_stack.push_state("Align Top", self.project); ty = min(p.position for p in self.project.pieces)
            for p in self.project.pieces: p.position = (p.position, ty)
            self.canvas.render_project(self.project)
        elif name == "Arrange Patterns":
            self.undo_stack.push_state("Arrange Patterns", self.project); cx, cy, rh = 80.0, 80.0, 0.0
            for p in self.project.pieces:
                xs, ys = [pt.x for pt in p.points], [pt.y for pt in p.points]; w, h = (max(xs)-min(xs))+p.seam_allowance_mm*2, (max(ys)-min(ys))+p.seam_allowance_mm*2
                if cx + w > 1100.0 and cx > 80.0: cx = 80.0; cy += rh + 60.0; rh = 0.0
                p.position = (round(cx-min(xs)+p.seam_allowance_mm, 1), round(cy-min(ys)+p.seam_allowance_mm, 1)); cx += w + 60.0; rh = max(rh, h)
            self.canvas.render_project(self.project)
        elif name == "Select & Drag Point": self.canvas.set_mode("POINT_EDIT"); self.canvas.render_project(self.project)
        elif name == "Add Point from Selected" and self._require_piece():
            idx = max(0, self.canvas.selected_pt_idx); dlg = AddNewPointDialog(self, f"{round(from_mm(10.0, self.current_unit), 2)}", u)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                dists_mm = [to_mm(v, self.current_unit) for v in dlg.get_distances()]
                if dists_mm: self.undo_stack.push_state("Add Points", self.project); insert_signed_points_from_vertex(self.selected_piece.points, idx, dists_mm, dlg.cb_grade.isChecked()); self.canvas.set_mode("POINT_EDIT"); self.canvas.render_project(self.project)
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
        elif name == "Convert line to curve" and self._require_piece():
            idx = self.canvas.selected_seg_idx if self.canvas.selected_seg_idx >= 0 else max(0, self.canvas.selected_pt_idx); self.undo_stack.push_state("Convert line to curve", self.project); set_curve_inward_with_tangent_angle, align_selected_points
            set_curve_inward_with_tangent_angle, align_selected_points(self.selected_piece.points, idx, 90.0)
            self.canvas.selected_seg_idx = idx; self.canvas.set_mode("POINT_EDIT"); self.canvas.render_project(self.project)
        elif name == "Tangent 90 deg" and self._require_piece():
            idx = self.canvas.selected_seg_idx if self.canvas.selected_seg_idx >= 0 else max(0, self.canvas.selected_pt_idx)
            ang, ok = QInputDialog.getDouble(self, "Tangent Angle", "Tangent Angle to Edge (degree):", 90.0, 0.0, 180.0, 1)
            if ok:
                self.undo_stack.push_state("Tangent Angle", self.project)
                set_curve_inward_with_tangent_angle, align_selected_points(self.selected_piece.points, idx, ang)
                self.canvas.selected_seg_idx = idx; self.canvas.set_mode("POINT_EDIT"); self.canvas.render_project(self.project)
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
            idx = self.canvas.selected_seg_idx if self.canvas.selected_seg_idx >= 0 else 0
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
            idx = self.canvas.selected_seg_idx if self.canvas.selected_seg_idx >= 0 else 0
            dw, ok1 = QInputDialog.getDouble(self, "Add Dart", f"Dart Intake Width ({u}):", round(from_mm(25.0, self.current_unit), 2), 0.2, 200.0, 2)
            if not ok1: return
            dl, ok2 = QInputDialog.getDouble(self, "Add Dart", f"Dart Length / Depth ({u}):", round(from_mm(90.0, self.current_unit), 2), 0.5, 500.0, 2)
            if ok2:
                self.undo_stack.push_state("Add Dart", self.project)
                add_dart_on_edge(self.selected_piece, idx, to_mm(dw, self.current_unit), to_mm(dl, self.current_unit))
                self.canvas.render_project(self.project)
        elif name == "Add Pleat (Knife/Box)" and self._require_piece():
            idx = self.canvas.selected_seg_idx if self.canvas.selected_seg_idx >= 0 else 0
            ptype, ok1 = QInputDialog.getItem(self, "Add Pleat", "Pleat Style:", ["Knife", "Box"], 0, False)
            if not ok1: return
            pd, ok2 = QInputDialog.getDouble(self, "Add Pleat", f"Pleat Fold Depth ({u}):", round(from_mm(30.0, self.current_unit), 2), 0.2, 300.0, 2)
            if ok2:
                self.undo_stack.push_state("Add Pleat", self.project)
                add_pleat_on_edge(self.selected_piece, idx, to_mm(pd, self.current_unit), ptype)
                self.canvas.render_project(self.project)
        elif name == "Set Fold Line" and self._require_piece():
            idx = self.canvas.selected_seg_idx if self.canvas.selected_seg_idx >= 0 else 0
            self.undo_stack.push_state("Set Fold Line", self.project)
            self.selected_piece.fold_edge_idx = idx
            self.selected_piece.is_symmetrical_fold = True
            self.right_panel.set_piece(self.selected_piece)
            self.canvas.render_project(self.project)
        elif name == "Add Hem Allowance" and self._require_piece():
            idx = self.canvas.selected_seg_idx if self.canvas.selected_seg_idx >= 0 else 0
            hd, ok = QInputDialog.getDouble(self, "Add Hem Allowance", f"Hem Turn-up Depth ({u}):", round(from_mm(25.0, self.current_unit), 2), 0.2, 200.0, 2)
            if ok:
                self.undo_stack.push_state("Add Hem", self.project)
                add_hem_turnup_on_edge, create_distance_or_percent_notch, reposition_notch_from_props, create_intersection_notches, create_corner_notch_at_point(self.selected_piece, idx, to_mm(hd, self.current_unit))
                self.canvas.render_project(self.project)
        elif name == "Edge Seam Allowance" and self._require_piece():
            idx = self.canvas.selected_seg_idx if self.canvas.selected_seg_idx >= 0 else 0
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
        elif name in ("Add Point on Edge", "Line to Curve", "Curve to Line", "Add V-Notch") and self._require_piece(): self.canvas.set_mode("CLICK_ACTION")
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
            if len(traced) >= 3: self.undo_stack.push_state("Trace Contour", self.project); mx, my = min(p for p in traced), min(p for p in traced); idx = len(self.project.pieces) + 1; self.project.pieces.append(PatternPiece(f"Traced-{idx}", f"TRC-0{idx}", points=[PatternPoint(round(p-mx, 2), round(p-my, 2)) for p in traced], position=(mx+40, my+40))); self.canvas.render_project(self.project)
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

    def _on_canvas_clicked(self, x: float, y: float):
        u = self.current_unit.value
        if self.active_command in ("Draw Line / Polygon", "Draw Smooth Curve"): return
        if self.active_command == "Add Point on Edge" and self.selected_piece:
            px, py = self.selected_piece.position; e_idx, best_d, d_start, _ = find_nearest_edge_info(self.selected_piece.points, (x - px, y - py))
            if e_idx >= 0 and best_d <= 35.0:
                dlg = AddNewPointDialog(self, f"{from_mm(d_start, self.current_unit):.2f}", u)
                if dlg.exec() == QDialog.DialogCode.Accepted:
                    dists = dlg.get_distances(); t_mm = to_mm(dists, self.current_unit) if dists else d_start; self.undo_stack.push_state("Add Point", self.project); insert_point_at_edge_distance(self.selected_piece.points, e_idx, t_mm, dlg.cb_grade.isChecked()); self.canvas.set_mode("POINT_EDIT"); self.canvas.render_project(self.project)
        elif self.active_command == "Add V-Notch" and self.selected_piece:
            px, py = self.selected_piece.position; pts = self.selected_piece.points; best_proj, best_d = (x - px, y - py), float("inf")
            for i in range(len(pts)):
                proj, d = project_point_on_segment((x - px, y - py), (pts[i].x, pts[i].y), (pts[(i+1)%len(pts)].x, pts[(i+1)%len(pts)].y))
                if d < best_d: best_d, best_proj = d, proj
            if best_d <= 35.0: self.undo_stack.push_state("Add Notch", self.project); self.selected_piece.notches.append(Notch(round(best_proj, 2), round(best_proj, 2), 0.0, 5.0, getattr(self, "_pending_notch_type", "V"))); self.canvas.set_mode("SELECT"); self.canvas.render_project(self.project)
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
                (x1, y1), (x2, y2) = self.measure_pts, self.measure_pts
                self.selected_piece.internal_lines.append(InternalLine(x1, y1, x2, y2, "internal"))
                self.measure_pts.clear(); self.canvas.set_mode("SELECT"); self.canvas.render_project(self.project)
        elif self.active_command == "Measure Distance (2-Pt)":
            self.measure_pts.append((x, y))
            if len(self.measure_pts) == 2: d_mm = distance_mm(self.measure_pts, self.measure_pts); val_s = f"{from_mm(d_mm, self.current_unit):.2f} {u}"; (self.meas_table.add_entry("2-Pt Distance", val_s) if self.meas_table else None); QMessageBox.information(self, "Distance", f"Distance: {val_s}"); self.measure_pts.clear(); self.canvas.set_mode("SELECT")
        elif self.active_command == "Measure Angle (3-Pt)":
            self.measure_pts.append((x, y))
            if len(self.measure_pts) == 3: ang = angle_three_points_deg(self.measure_pts, self.measure_pts, self.measure_pts); QMessageBox.information(self, "Angle", f"Angle: {ang:.2f} deg"); self.measure_pts.clear(); self.canvas.set_mode("SELECT")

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
        idx = len(self.project.pieces) + 1; self.project.pieces.append(PatternPiece(f"Custom-{idx}", f"CST-0{idx}", points=local_pts, grainline=((20.0, (xy-my)/2), (max(30.0, xx-mx-20.0), (xy-my)/2)), position=(mx, my))); self.canvas.set_mode("SELECT"); self.canvas.render_project(self.project)

    def _undo(self):
        if self.undo_stack.can_undo(): _, self.project = self.undo_stack.undo(self.project); self.canvas.render_project(self.project)
    def _redo(self):
        if self.undo_stack.can_redo(): _, self.project = self.undo_stack.redo(self.project); self.canvas.render_project(self.project)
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
        p, _ = QFileDialog.getSaveFileName(self, "Save SPD", "", "SPD (*.spd)")
        if p: self.current_file_path = p if p.endswith(".spd") else p + ".spd"; self._save_proj()
    def _open_proj(self):
        p, _ = QFileDialog.getOpenFileName(self, "Open SPD", "", "SPD (*.spd)")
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
        if self._run_grading_or_grain(name): return
        if name == "Draw Rectangle":
            self.active_command = name
            self._create_rect_piece_prompt()
            return
        if name == "Parallel": self.active_command = name; self.canvas.set_mode("PARALLEL_DRAG"); return
        if name == "Draw Line / Polygon": self.active_command = name; self.canvas.set_mode("DRAW_POLY"); return
        return self._orig_run_cmd(name)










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
                from Tools.Garment_Construction.sub_tools.Grain_Symmetry_Suite.module import rotate_piece_to_target_grain_angle
                self.undo_stack.push_state("Align Grain H", self.project)
                rotate_piece_to_target_grain_angle(self.selected_piece, 0.0)
                self.canvas.render_project(self.project)
            return True
        if name == "Align Grain V" and self._require_piece():
            if hasattr(self, "_grain_sym_ctrl"):
                self._grain_sym_ctrl.right_box.align_piece_by_grain("V")
            else:
                from Tools.Garment_Construction.sub_tools.Grain_Symmetry_Suite.module import rotate_piece_to_target_grain_angle
                self.undo_stack.push_state("Align Grain V", self.project)
                rotate_piece_to_target_grain_angle(self.selected_piece, 90.0)
                self.canvas.render_project(self.project)
            return True
        if name == "Grading Table" and self._require_piece():
            from Tools.Grading.sub_tools.Grade_Table.module import GeminiGradingDialog
            GeminiGradingDialog(self, self.project, self.selected_piece, self.current_unit, lambda: (self.undo_stack.push_state("Pattern Grading", self.project), self.canvas.render_project(self.project))).exec()
            return True
        return False








