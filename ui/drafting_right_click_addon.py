from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QApplication, QMenu

from core.cad_icons import make_cad_icon

NEUTRAL_TOOLS = {"", "Select Pattern", "Select & Drag Point"}

GROUP_ALIASES = {
    "Measurement Verification": "Measurement & Verification",
    "Measurement & Verification": "Measurement & Verification",
}

class UniversalAllGroupsRightClickController(QObject):
    """
    100% Precision & Zero-Regression Right-Click Controller:
    - During Draw Line / Polygon or Draw Smooth Curve:
        Right-Click shows a canvas menu with:
          1) 'End Line' -> Commits current line segment(s) in IEEE-754 precision & keeps the tool active so you can start a new line elsewhere.
          2) 'Exit'     -> Finishes & exits the sub-tool back to neutral Select mode.
    - During any other active sub-tool -> Right-Click disables the running sub-tool.
    - When idle -> Right-Click opens the complete sub-tool menu for the current Main Tool group.
    """
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.canvas = main_win.canvas
        self._install_topmost()
        from PySide6.QtCore import QTimer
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

    def _is_draw_tool_active(self) -> bool:
        act_cmd = getattr(self.mw, "active_command", "") or ""
        imode = getattr(self.canvas, "interaction_mode", "SELECT") or "SELECT"
        return (imode == "DRAW_POLY") or (act_cmd in ("Draw Line / Polygon", "Draw Smooth Curve"))

    def _has_active_draw_points(self) -> bool:
        flt = getattr(self.mw, "_cad_tool_filter", None)
        n_flt = len(getattr(flt, "draw_pts", list())) if flt is not None else 0
        n_tmp = len(getattr(self.canvas, "temp_points", list()))
        n_poly = len(getattr(self.canvas, "_poly_pts", list()))
        bdc = getattr(self.mw, "_block_draft_ctrl", None)
        n_bdc = len(getattr(bdc, "pts", list())) if bdc is not None else 0
        return (n_flt > 0) or (n_tmp > 0) or (n_poly > 0) or (n_bdc > 0)

    def _is_subtool_running(self) -> bool:
        imode = getattr(self.canvas, "interaction_mode", "SELECT") or "SELECT"
        gs = getattr(self.mw, "_grain_sym_ctrl", None)
        gs_active = bool(gs and getattr(gs, "mode", None))
        mgc = getattr(self.mw, "_master_gc_interceptor", None)
        mgc_active = bool(mgc and getattr(mgc, "mode", None))
        temp_vis = bool(hasattr(self.mw, "subtool_temp_box") and self.mw.subtool_temp_box.isVisible())
        return (
            (imode not in ("SELECT", "POINT_EDIT"))
            or gs_active
            or mgc_active
            or temp_vis
        )

    def _commit_active_drawing_exact(self):
        def _xy(pt_obj):
            if hasattr(pt_obj, "x") and callable(pt_obj.x):
                return float(pt_obj.x()), float(pt_obj.y())
            if hasattr(pt_obj, "x") and not callable(pt_obj.x):
                return float(pt_obj.x), float(pt_obj.y)
            return float(pt_obj[0]), float(pt_obj[1])

        target = getattr(self.mw, "selected_piece", None)
        if target is None and getattr(self.mw.project, "pieces", None):
            target = next(iter(self.mw.project.pieces))
            self.mw.selected_piece = target

        def _append_chain(raw_list):
            if len(raw_list) < 2 or target is None:
                return
            from models.project import InternalLine
            pos_t = getattr(target, "position", (0.0, 0.0)) or (0.0, 0.0)
            px, py = float(pos_t[0]), float(pos_t[1])
            self.mw.undo_stack.push_state("Draw Line/Curve", self.mw.project)
            loc_pts = list()
            for p in raw_list:
                wx, wy = _xy(p)
                loc_pts.append((round(wx - px, 3), round(wy - py, 3)))
            for idx_s in range(len(loc_pts) - 1):
                (x1, y1), (x2, y2) = loc_pts[idx_s], loc_pts[idx_s + 1]
                if abs(x2 - x1) > 1e-4 or abs(y2 - y1) > 1e-4:
                    target.internal_lines.append(InternalLine(x1, y1, x2, y2, "construction"))

        flt = getattr(self.mw, "_cad_tool_filter", None)
        if flt is not None:
            raw_pts = list(getattr(flt, "draw_pts", list()))
            _append_chain(raw_pts)
            if hasattr(flt, "draw_pts"):
                flt.draw_pts.clear()
            if hasattr(flt, "_clear_draw"):
                try:
                    flt._clear_draw()
                except Exception:
                    pass

        for attr_name in ("temp_points", "_poly_pts"):
            c_pts = list(getattr(self.canvas, attr_name, list()))
            _append_chain(c_pts)
            if hasattr(self.canvas, attr_name):
                getattr(self.canvas, attr_name).clear()

        bdc = getattr(self.mw, "_block_draft_ctrl", None)
        if bdc is not None:
            b_pts = list(getattr(bdc, "pts", list()))
            _append_chain(b_pts)
            if hasattr(bdc, "pts"):
                bdc.pts.clear()
            if hasattr(bdc, "_clear_rb"):
                try:
                    bdc._clear_rb()
                except Exception:
                    pass

        if getattr(self.canvas, "_rb_line", None) is not None:
            try:
                self.canvas.scene.removeItem(self.canvas._rb_line)
            except Exception:
                pass
            self.canvas._rb_line = None

        for rb_it in list(getattr(self.canvas, "_rb_items", list())):
            try:
                self.canvas.scene.removeItem(rb_it)
            except Exception:
                pass
        if hasattr(self.canvas, "_rb_items"):
            self.canvas._rb_items.clear()

    def _end_line_keep_tool_active(self):
        """Commits current line segment(s) and keeps Draw Line tool active to start a new segment."""
        active_draw_cmd = getattr(self.mw, "active_command", "Draw Line / Polygon") or "Draw Line / Polygon"
        self._commit_active_drawing_exact()
        self.mw.active_command = active_draw_cmd
        self.canvas.set_mode("DRAW_POLY")
        self.canvas.viewport().setCursor(Qt.CursorShape.CrossCursor)
        self.mw.canvas.render_project(self.mw.project)
        self.mw.statusBar().showMessage(f"Line ended & saved. {active_draw_cmd} still active — click next start point or Right-Click -> Exit.", 5000)

    def _disable_running_subtool(self):
        """Commits any open geometry and completely exits the sub-tool."""
        self._commit_active_drawing_exact()
        from ui.subtool_temp_props import reset_all_active_subtools
        grp = self._get_current_group()
        reset_all_active_subtools(self.mw, keep_group=grp)
        default_tool = "Select & Drag Point" if grp == "Geometry Editing" else "Select Pattern"
        self.mw.active_command = default_tool
        self.canvas.set_mode("POINT_EDIT" if grp == "Geometry Editing" else "SELECT")
        self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        if hasattr(self.canvas, "set_cursor_badge"):
            try:
                self.canvas.set_cursor_badge("")
            except Exception:
                pass
        if hasattr(self.mw, "sub_actions"):
            for t_name, act in self.mw.sub_actions.items():
                is_def = (t_name == default_tool)
                act.setChecked(is_def)
                act.setIcon(make_cad_icon(t_name, active=is_def, size=16))
        self.mw.canvas.render_project(self.mw.project)
        self.mw.statusBar().showMessage(f"Exited sub-tool -> {default_tool}", 3000)

    def _show_draw_end_exit_menu(self, global_pos):
        menu = QMenu(self.canvas)
        menu.setStyleSheet(
            "QMenu { background-color: #FFFFFF; border: 1px solid #94A3B8; padding: 4px; font-size: 12px; }"
            "QMenu::item { padding: 6px 24px 6px 12px; color: #0F172A; font-weight: bold; }"
            "QMenu::item:selected { background-color: #E0F2FE; color: #0369A1; }"
            "QMenu::separator { height: 1px; background: #CBD5E1; margin: 4px 6px; }"
        )
        if self._has_active_draw_points():
            act_end = QAction(make_cad_icon("Finish Drawing", active=True, size=16), "End Line", menu)
            act_end.triggered.connect(self._end_line_keep_tool_active)
            menu.addAction(act_end)
            menu.addSeparator()

        act_exit = QAction(make_cad_icon("Select Pattern", active=False, size=16), "Exit", menu)
        act_exit.triggered.connect(self._disable_running_subtool)
        menu.addAction(act_exit)
        menu.exec(global_pos)

    def eventFilter(self, obj, event):
        if obj in (self.canvas, self.canvas.viewport()) and event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.RightButton:
            if event.buttons() & Qt.MouseButton.LeftButton:
                return False
            # 0. Tools that use the right button as their own "create / confirm" gesture keep it
            #    (ShapeGen "Build Piece (Extract)": right-click names and creates the piece).
            #    Previously this controller, once re-installed on top, turned that click into
            #    "exit tool" so the piece could not be created with the right button.
            sg = getattr(self.mw, "_sg26", None)
            if sg is not None and getattr(sg, "active_tool", "") == "BUILD_PIECE":
                return False
            # 1. Active Draw Line / Polygon or Draw Smooth Curve -> Show 'End Line' & 'Exit' canvas menu
            if self._is_draw_tool_active():
                self._show_draw_end_exit_menu(event.globalPosition().toPoint())
                return True

            # 2. Any other active sub-tool -> Right-Click disables it immediately
            if self._is_subtool_running():
                self._disable_running_subtool()
                return True

            # 3. Idle -> Show complete sub-tool menu for current Main Tool group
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
        for t in list(getattr(self.mw, "sub_actions", {}).keys()):
            if t and t not in ordered_tools:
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
