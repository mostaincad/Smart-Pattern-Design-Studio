from PySide6.QtCore import QObject, QEvent, Qt
from PySide6.QtWidgets import QMenu, QApplication
from PySide6.QtGui import QAction
from core.cad_icons import make_cad_icon

DRAFTING_TOOL_LIST = [
    "Parallel",
    "Edit Parallel",
    "Text Line",
    "Delete Parallel Line",
    "Draw Rectangle",
    "Draw Circle",
    "Draw Arc",
    "Draw Line / Polygon",
    "Draw Smooth Curve",
    "Trace Intersection Contour",
    "Finish Drawing",
]

NEUTRAL_TOOLS = {"", "Select Pattern", "Select & Drag Point"}

class UniversalFastRightClickController(QObject):
    """
    Zero-Regression Fast CAD Right-Click Controller:
    1. If a drawing/poly/curve tool is actively placing points -> lets native Right-Click save/finish the line cleanly, then resets to neutral mode.
    2. If ANY sub-tool is currently active (e.g., Parallel, Notch, Dart, Grain, Offset, etc.) -> Right-Click immediately finishes & disables the running sub-tool so user can work rapidly without moving to toolbar.
    3. When idle in Drafting Tools mode -> Right-Click opens the full Drafting Tools icon context menu (including Create Rectangle).
    """
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.canvas = main_win.canvas
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
        else:
            self.canvas.viewport().installEventFilter(self)

    def _is_subtool_running(self) -> bool:
        act_cmd = getattr(self.mw, "active_command", "") or ""
        imode = getattr(self.canvas, "interaction_mode", "SELECT") or "SELECT"
        gs = getattr(self.mw, "_grain_sym_ctrl", None)
        gs_active = bool(gs and getattr(gs, "mode", None))
        mgc = getattr(self.mw, "_master_gc_interceptor", None)
        mgc_active = bool(mgc and getattr(mgc, "mode", None))
        any_checked = any(
            act.isChecked() and (t_name not in NEUTRAL_TOOLS)
            for t_name, act in getattr(self.mw, "sub_actions", {}).items()
        )
        return (
            (act_cmd not in NEUTRAL_TOOLS)
            or (imode not in ("SELECT", "POINT_EDIT"))
            or gs_active
            or mgc_active
            or any_checked
        )

    def _finish_and_disable_running_tool(self):
        from ui.subtool_temp_props import reset_all_active_subtools
        reset_all_active_subtools(self.mw, keep_group=getattr(self.mw, "_active_tool_group", None))
        grp = getattr(self.mw, "_active_tool_group", "Pattern Management")
        default_tool = "Select & Drag Point" if grp == "Geometry Editing" else "Select Pattern"
        self.mw.active_command = default_tool
        if hasattr(self.mw, "sub_actions"):
            for t_name, act in self.mw.sub_actions.items():
                is_def = (t_name == default_tool)
                act.setChecked(is_def)
                act.setIcon(make_cad_icon(t_name, active=is_def, size=16))
        self.mw.canvas.render_project(self.mw.project)
        self.mw.statusBar().showMessage("Running sub-tool finished & disabled (Right-Click).", 3000)

    def eventFilter(self, obj, event):
        if obj in (self.canvas, self.canvas.viewport()) and event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.RightButton:
            act_cmd = getattr(self.mw, "active_command", "") or ""
            imode = getattr(self.canvas, "interaction_mode", "SELECT") or "SELECT"
            flt = getattr(self.mw, "_cad_tool_filter", None)
            has_draw_pts = (
                len(getattr(self.canvas, "temp_points", list())) > 0
                or (flt is not None and len(getattr(flt, "draw_pts", list())) > 0)
            )

            # Case 1: Active multi-point line/curve drawing -> allow native handler to commit/save line first
            if imode == "DRAW_POLY" or act_cmd in ("Draw Line / Polygon", "Draw Smooth Curve") or has_draw_pts:
                if not has_draw_pts:
                    self._finish_and_disable_running_tool()
                    return True
                return False

            # Case 2: Any other sub-tool is currently active -> Right-Click immediately disables/finishes it
            if self._is_subtool_running():
                self._finish_and_disable_running_tool()
                return True

            # Case 3: Idle in Drafting Tools -> Show full Drafting Tools Context Menu with Icons
            if getattr(self.mw, "_active_tool_group", "") == "Drafting Tools":
                self._show_drafting_menu(event.globalPosition().toPoint())
                return True

        return False

    def _trigger_drafting_tool(self, cmd: str):
        if not getattr(self.mw, "selected_piece", None) and getattr(self.mw.project, "pieces", None):
            self.mw.selected_piece = next(iter(self.mw.project.pieces))
            self.mw.canvas.selected_piece_id = self.mw.selected_piece.id
        self.mw._on_subtool_triggered(cmd)

    def _show_drafting_menu(self, global_pos):
        menu = QMenu(self.canvas)
        menu.setStyleSheet(
            "QMenu { background-color: #FFFFFF; border: 1px solid #94A3B8; padding: 4px; font-size: 12px; }"
            "QMenu::item { padding: 5px 22px 5px 10px; color: #0F172A; }"
            "QMenu::item:selected { background-color: #E0F2FE; color: #0369A1; }"
            "QMenu::separator { height: 1px; background: #CBD5E1; margin: 4px 6px; }"
        )

        active_cmd = getattr(self.mw, "active_command", "")
        for idx, t_name in enumerate(DRAFTING_TOOL_LIST):
            label = "Create Rectangle" if t_name == "Draw Rectangle" else t_name
            is_cur = (t_name == active_cmd)
            act = QAction(make_cad_icon(t_name, active=is_cur, size=16), label, menu)
            act.setCheckable(True)
            act.setChecked(is_cur)
            act.triggered.connect(lambda checked=False, cmd=t_name: self._trigger_drafting_tool(cmd))
            menu.addAction(act)
            if idx in (3, 8):
                menu.addSeparator()

        menu.exec(global_pos)

def attach_drafting_right_click_menu(main_win):
    if getattr(main_win, "_drafting_rmenu_filter", None) is None:
        main_win._drafting_rmenu_filter = UniversalFastRightClickController(main_win)
