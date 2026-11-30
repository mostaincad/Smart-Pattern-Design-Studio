from PySide6.QtCore import QObject, QEvent, Qt
from PySide6.QtWidgets import QMenu
from PySide6.QtGui import QAction
from core.cad_icons import make_cad_icon

NEUTRAL_TOOLS = {"", "Select Pattern", "Select & Drag Point"}

class UniversalAllGroupsRightClickController(QObject):
    """
    100% Zero-Precision & Zero-Regression Right-Click Controller for ALL Main Tool Groups:
    - If a multi-point line/curve is being drawn -> commits/saves the line AND exits the running sub-tool.
    - If ANY sub-tool is currently active -> Right-Click immediately disables/finishes that sub-tool back to neutral Select mode.
    - If NO sub-tool is active (idle) -> Right-Click opens a complete menu of ALL sub-functions for the current Main Tool group (with icons), preserving every native function.
    """
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.canvas = main_win.canvas
        self.canvas.viewport().installEventFilter(self)

    def _get_current_group(self) -> str:
        grp = getattr(self.mw, "_active_tool_group", "") or ""
        if not grp and hasattr(self.mw, "lbl_tool"):
            txt = self.mw.lbl_tool.text() or ""
            if txt.startswith("Group: "):
                grp = txt.replace("Group: ", "").strip()
        return grp or "Pattern Management"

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

    def _commit_active_drawing_if_any(self):
        flt = getattr(self.mw, "_cad_tool_filter", None)
        if flt is not None and len(getattr(flt, "draw_pts", list())) >= 2:
            target = self.mw.selected_piece if self.mw.selected_piece else (
                next(iter(self.mw.project.pieces)) if getattr(self.mw.project, "pieces", None) else None
            )
            if target is not None:
                from models.project import InternalLine
                px, py = target.position
                self.mw.undo_stack.push_state("Draw Line/Curve", self.mw.project)
                loc_pts = [(float(x) - float(px), float(y) - float(py)) for x, y in flt.draw_pts]
                it = iter(loc_pts)
                x1, y1 = next(it)
                for x2, y2 in it:
                    target.internal_lines.append(InternalLine(x1, y1, x2, y2, "construction"))
                    x1, y1 = x2, y2
        if flt is not None:
            flt.draw_pts.clear()
            if hasattr(flt, "_clear_draw"):
                flt._clear_draw()

        if len(getattr(self.canvas, "temp_points", list())) >= 2:
            pts = list(self.canvas.temp_points)
            self.canvas.temp_points.clear()
            self.canvas.internal_chain_finished.emit(pts)
        elif hasattr(self.canvas, "temp_points"):
            self.canvas.temp_points.clear()

    def _disable_running_subtool(self):
        self._commit_active_drawing_if_any()
        from ui.subtool_temp_props import reset_all_active_subtools
        grp = self._get_current_group()
        reset_all_active_subtools(self.mw, keep_group=grp)
        default_tool = "Select & Drag Point" if grp == "Geometry Editing" else "Select Pattern"
        self.mw.active_command = default_tool
        if hasattr(self.mw, "sub_actions"):
            for t_name, act in self.mw.sub_actions.items():
                is_def = (t_name == default_tool)
                act.setChecked(is_def)
                act.setIcon(make_cad_icon(t_name, active=is_def, size=16))
        self.mw.canvas.render_project(self.mw.project)
        self.mw.statusBar().showMessage(f"Sub-tool disabled -> Returned to {default_tool}", 3000)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.RightButton:
            # 1. If ANY sub-tool is currently active -> Right-Click finishes & disables it immediately
            if self._is_subtool_running():
                self._disable_running_subtool()
                return True

            # 2. If NO sub-tool is active -> Show ALL sub-functions for the current Main Tool group
            grp = self._get_current_group()
            self._show_all_group_subtools_menu(grp, event.globalPosition().toPoint())
            return True

        return False

    def _trigger_subtool(self, cmd: str):
        if not getattr(self.mw, "selected_piece", None) and getattr(self.mw.project, "pieces", None):
            self.mw.selected_piece = next(iter(self.mw.project.pieces))
            self.mw.canvas.selected_piece_id = self.mw.selected_piece.id
        self.mw._on_subtool_triggered(cmd)

    def _show_all_group_subtools_menu(self, grp: str, global_pos):
        from ui.main_window import SUBTOOLS
        # Merge live toolbar sub_actions + complete SUBTOOLS[grp] list so ZERO functions are ever missing
        ordered_tools = list()
        for t in list(getattr(self.mw, "sub_actions", {}).keys()):
            if t not in ordered_tools:
                ordered_tools.append(t)
        for t in list(SUBTOOLS.get(grp, list())):
            if t not in ordered_tools:
                ordered_tools.append(t)

        if not ordered_tools:
            return

        menu = QMenu(self.canvas)
        menu.setStyleSheet(
            "QMenu { background-color: #FFFFFF; border: 1px solid #94A3B8; padding: 4px; font-size: 12px; }"
            "QMenu::item { padding: 4px 22px 4px 10px; color: #0F172A; }"
            "QMenu::item:selected { background-color: #E0F2FE; color: #0369A1; }"
            "QMenu::separator { height: 1px; background: #CBD5E1; margin: 4px 6px; }"
        )

        header = QAction(f"— {grp} Tools —", menu)
        header.setEnabled(False)
        menu.addAction(header)
        menu.addSeparator()

        active_cmd = getattr(self.mw, "active_command", "")
        for idx, t_name in enumerate(ordered_tools):
            label = "Create Rectangle" if t_name == "Draw Rectangle" else t_name
            is_cur = (t_name == active_cmd)
            act = QAction(make_cad_icon(t_name, active=is_cur, size=16), label, menu)
            act.setCheckable(True)
            act.setChecked(is_cur)
            act.triggered.connect(lambda checked=False, cmd=t_name: self._trigger_subtool(cmd))
            menu.addAction(act)
            if idx > 0 and idx % 6 == 0 and idx < len(ordered_tools) - 1:
                menu.addSeparator()

        menu.exec(global_pos)

def attach_drafting_right_click_menu(main_win):
    if getattr(main_win, "_drafting_rmenu_filter", None) is None:
        main_win._drafting_rmenu_filter = UniversalAllGroupsRightClickController(main_win)
