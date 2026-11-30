from PySide6.QtCore import Qt, QObject
from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QGroupBox, QLabel, QPushButton, QFormLayout
)

class ToolModeController(QObject):
    """
    Centralized Tool & Sub-Tool Lifecycle + Strict State Isolation Controller.
    Guarantees clean transition across every Main Tool, Sub-Tool, and Working Mode
    without altering permanent project geometry, saved grading rules, or Undo/Redo history.
    """
    MODE_CONTEXT_LABELS = {
        "Pattern Management": ("Piece Properties", "Select a piece to edit Name, Fabric, Rotation, Flip, or Seam Allowance."),
        "Geometry Editing": ("Point & Curve Properties", "Click or drag-box select '*' Grade Points, Geom Points, or '.' Curve Points."),
        "Drafting Tools": ("Drafting Tool Properties", "Click on canvas to draft lines, curves, or internal chains with live snap."),
        "Garment Construction": ("Garment Construction Properties", "Select edges or points to construct darts, pleats, seams, or notches."),
        "Pattern Grading": ("Grading Properties & Table", "Select a '*' Grade Point to view or edit multi-size (dX, dY) rules."),
        "Measurement & Verification": ("Measurement & Spec Watcher", "Click points or edges to measure distances and compare graded specs."),
        "Measurement Verification": ("Measurement & Spec Watcher", "Click points or edges to measure distances and compare graded specs."),
        "Shape Generator": ("Shape & Block Generator Properties", "Configure parametric block dimensions or edit generated contour points."),
    }

    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.active_main_tool = "Pattern Management"
        self.active_sub_tool = "Select Pattern"
        self.active_mode = "SELECT"
        self._context_banner = None
        self._init_context_header()

    def _init_context_header(self):
        rp = getattr(self.mw, "right_panel", None)
        if rp is None or rp.layout() is None:
            return
        box = QGroupBox("Active Tool Context")
        box.setStyleSheet("QGroupBox { font-weight: bold; color: #1E3A8A; border: 1px solid #BFDBFE; border-radius: 5px; margin-top: 6px; padding-top: 10px; background: #EFF6FF; }")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(8, 4, 8, 6)
        lay.setSpacing(2)
        self._lbl_ctx_title = QLabel("Pattern Management ? Piece Properties")
        self._lbl_ctx_title.setStyleSheet("font-weight: bold; color: #1E40AF; font-size: 11px;")
        self._lbl_ctx_hint = QLabel("Select a piece to edit properties.")
        self._lbl_ctx_hint.setWordWrap(True)
        self._lbl_ctx_hint.setStyleSheet("color: #334155; font-size: 10px;")
        lay.addWidget(self._lbl_ctx_title)
        lay.addWidget(self._lbl_ctx_hint)
        rp.layout().insertWidget(0, box)
        self._context_banner = box

    def cancel_active_command(self):
        c = getattr(self.mw, "canvas", None)
        if c is None:
            return
        if hasattr(c, "temp_points") and isinstance(c.temp_points, list):
            c.temp_points.clear()
        c._box_selecting = False
        c._box_start_scene = None
        c._par_ref = None
        for attr in ("_box_item", "_par_preview_line", "_par_preview_txt", "_rb_line", "_snap_vis"):
            item = getattr(c, attr, None)
            if item is not None:
                try: c.scene.removeItem(item)
                except Exception: pass
                setattr(c, attr, None)
        if hasattr(self.mw, "measure_pts") and isinstance(self.mw.measure_pts, list):
            self.mw.measure_pts.clear()
        filt = getattr(self.mw, "_spd_priority_box_filter", None)
        if filt is not None:
            filt._dragging_box = False
            filt._start_sc = None
            if getattr(filt, "_rect_item", None) is not None:
                try: c.scene.removeItem(filt._rect_item)
                except Exception: pass
                filt._rect_item = None

    def clear_temporary_selection(self, preserve_piece: bool = True):
        c = getattr(self.mw, "canvas", None)
        if c is None:
            return
        if hasattr(c, "selected_pt_indices") and isinstance(c.selected_pt_indices, set):
            c.selected_pt_indices.clear()
        if hasattr(c, "selected_pts") and isinstance(c.selected_pts, set):
            c.selected_pts.clear()
        c.selected_pt_idx = -1
        c.selected_seg_idx = -1
        c.selected_il_idx = -1
        if not preserve_piece:
            c.selected_piece_id = None
            self.mw.selected_piece = None
        # Clear any temporary grading or interceptor selection caches without touching saved rules
        for attr in ("_x9_selected_pt", "_x9_sel_pts", "_x9_active_point"):
            if hasattr(c, attr):
                setattr(c, attr, None)
            if hasattr(self.mw, attr):
                setattr(self.mw, attr, None)
        from canvas.cad_canvas import PieceGraphicsItem
        for it in c.scene.items():
            if isinstance(it, PieceGraphicsItem):
                it.selected_pts = set()
                it.selected_seg = -1

    def reset_interaction_state(self, new_canvas_mode: str = "SELECT"):
        c = getattr(self.mw, "canvas", None)
        if c is None:
            return
        c.set_mode(new_canvas_mode)
        self.active_mode = new_canvas_mode

    def deactivate(self):
        self.cancel_active_command()
        self.clear_temporary_selection(preserve_piece=True)

    def activate(self, main_tool: str, sub_tool: str = ""):
        self.deactivate()
        self.active_main_tool = main_tool
        if sub_tool:
            self.active_sub_tool = sub_tool
        c = getattr(self.mw, "canvas", None)
        if c is not None:
            c._show_curve_points_mode = main_tool in ("Geometry Editing", "Drafting Tools", "Shape Generator")
            target_mode = "POINT_EDIT" if main_tool == "Geometry Editing" else "SELECT"
            self.reset_interaction_state(target_mode)
        self.refresh_properties_panel()
        if c is not None and getattr(self.mw, "project", None) is not None:
            c.render_project(self.mw.project)

    def transition_subtool(self, sub_tool_name: str):
        self.cancel_active_command()
        self.clear_temporary_selection(preserve_piece=True)
        self.active_sub_tool = sub_tool_name
        self.refresh_properties_panel()
        c = getattr(self.mw, "canvas", None)
        if c is not None and getattr(self.mw, "project", None) is not None:
            c.render_project(self.mw.project)

    def refresh_properties_panel(self):
        rp = getattr(self.mw, "right_panel", None)
        if rp is None:
            return
        is_geom = self.active_main_tool in ("Geometry Editing", "Drafting Tools", "Shape Generator")
        if hasattr(rp, "show_shape_mode"):
            rp.show_shape_mode(is_geom)
        pc = getattr(self.mw, "selected_piece", None)
        if hasattr(rp, "set_piece"):
            rp.set_piece(pc)
        if hasattr(rp, "set_selected_point"):
            rp.set_selected_point(pc, -1, set())
        title, hint = self.MODE_CONTEXT_LABELS.get(
            self.active_main_tool,
            (f"{self.active_main_tool} Properties", "Active workspace ready.")
        )
        if self._context_banner is not None:
            sub_txt = f" [{self.active_sub_tool}]" if self.active_sub_tool else ""
            self._lbl_ctx_title.setText(f"{title}{sub_txt}")
            self._lbl_ctx_hint.setText(hint)
        if hasattr(self.mw, "lbl_sel"):
            self.mw.lbl_sel.setText(f"Selected: {pc.name}" if pc is not None else "Selected: None")

def attach_tool_mode_controller(main_win):
    if hasattr(main_win, "tool_controller"):
        return main_win.tool_controller
    ctrl = ToolModeController(main_win)
    main_win.tool_controller = ctrl

    orig_ut = main_win._update_toolbar
    def _controlled_update_toolbar(grp: str):
        res = orig_ut(grp)
        first_sub = ""
        for act in getattr(main_win, "sub_actions", dict()).values():
            if act.isChecked():
                first_sub = act.text()
                break
        ctrl.activate(grp, first_sub)
        if grp == "Drafting Tools" and hasattr(main_win, "_on_subtool_triggered"):
            main_win._on_subtool_triggered("Parallel")
        return res
    main_win._update_toolbar = _controlled_update_toolbar

    orig_sub = main_win._on_subtool_triggered
    def _controlled_subtool(name: str):
        ctrl.active_sub_tool = name
        res = orig_sub(name)
        title, hint = ctrl.MODE_CONTEXT_LABELS.get(ctrl.active_main_tool, (f"{ctrl.active_main_tool} Properties", "Active workspace ready."))
        if ctrl._context_banner is not None:
            ctrl._lbl_ctx_title.setText(f"{title} [{name}]")
            ctrl._lbl_ctx_hint.setText(hint)
        return res
    pass  # Native subtools execute untouched

    return ctrl
