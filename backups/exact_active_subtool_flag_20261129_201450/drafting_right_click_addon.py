from PySide6.QtCore import QObject, QEvent, Qt, QTimer
from PySide6.QtWidgets import QMenu, QApplication
from PySide6.QtGui import QAction
from core.cad_icons import make_cad_icon

NEUTRAL_TOOLS = {"", "Select Pattern", "Select & Drag Point"}

GROUP_ALIASES = {
    "Measurement Verification": "Measurement & Verification",
    "Measurement & Verification": "Measurement & Verification",
}

class UniversalAllGroupsRightClickController(QObject):
    """
    100% Precision & Zero-Regression Right-Click Controller for ALL 7 Main Tool Groups:
    - Installs on QApplication so NO downstream addon filter can swallow Right-Click events.
    - Matches group names with or without '&' (e.g., Measurement Verification).
    - Reads live toolbar actions + SUBTOOLS dictionary so ALL 7 Main Tool groups show every sub-function with icons.
    - When ANY sub-tool is running -> Right-Click commits active geometry & disables the sub-tool back to neutral mode.
    """
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.canvas = main_win.canvas
        self._install_topmost()
        QTimer.singleShot(500, self._install_topmost)
        QTimer.singleShot(1500, self._install_topmost)

    def _install_topmost(self):
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
            app.installEventFilter(self)
        self.canvas.viewport().removeEventFilter(self)
        self.canvas.viewport().installEventFilter(self)

    def _get_current_group(self) -> str:
        grp = ""
        if hasattr(self.mw, "lbl_tool"):
            txt = self.mw.lbl_tool.text() or ""
            if "Group:" in txt:
                grp = txt.split("Group:", 1)[-1].strip()
        if not grp:
            grp = getattr(self.mw, "_active_tool_group", "") or "Pattern Management"
        return GROUP_ALIASES.get(grp, grp)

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

    def _commit_active_drawing_exact(self):
        flt = getattr(self.mw, "_cad_tool_filter", None)
        if flt is not None and len(getattr(flt, "draw_pts", list())) >= 2:
            target = self.mw.selected_piece if self.mw.selected_piece else (
                next(iter(self.mw.project.pieces)) if getattr(self.mw.project, "pieces", None) else None
            )
            if target is not None:
                from models.project import InternalLine
                px, py = float(target.position), float(target.position)
                self.mw.undo_stack.push_state("Draw Line/Curve", self.mw.project)
                loc_pts = [(float(x) - px, float(y) - py) for x, y in flt.draw_pts]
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
        self._commit_active_drawing_exact()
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
        self.mw.statusBar().showMessage(f"Sub-tool finished & disabled -> {default_tool}", 3000)

    def eventFilter(self, obj, event):
        if obj in (self.canvas, self.canvas.viewport()) and event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.RightButton:
            if self._is_subtool_running():
                self._disable_running_subtool()
                return True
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
        ordered_tools = list()
        # 1. Collect all currently displayed toolbar sub-actions (including Pattern Grading / Addon buttons)
        for t in list(getattr(self.mw, "sub_actions", {}).keys()):
            if t and t not in ordered_tools:
                ordered_tools.append(t)
        for tb_attr in ("ctx_tb", "ctx_tb2"):
            tb = getattr(self.mw, tb_attr, None)
            if tb is not None:
                for act in tb.actions():
                    t = (act.text() or "").strip()
                    if t and t not in ordered_tools:
                        ordered_tools.append(t)
        # 2. Merge complete SUBTOOLS list for this group
        sub_list = SUBTOOLS.get(grp) or SUBTOOLS.get(grp.replace("&", "").replace("  ", " "), list())
        for t in list(sub_list):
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

        header = QAction(f"— {grp} —", menu)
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
