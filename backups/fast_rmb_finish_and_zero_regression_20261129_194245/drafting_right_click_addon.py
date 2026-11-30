from PySide6.QtCore import QObject, QEvent, Qt
from PySide6.QtWidgets import QMenu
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

class DraftingToolsRightClickFilter(QObject):
    """Non-intrusive Right-Click Context Menu for Drafting Tools mode with icons."""
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.canvas = main_win.canvas
        self.canvas.viewport().installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.RightButton:
            grp = getattr(self.mw, "_active_tool_group", "")
            if grp == "Drafting Tools":
                flt = getattr(self.mw, "_cad_tool_filter", None)
                if flt is not None and len(getattr(flt, "draw_pts", list())) > 0:
                    return False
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

        menu.addSeparator()
        act_exit = QAction(make_cad_icon("Select Pattern", active=False, size=16), "Exit Drafting Tool (ESC)", menu)
        act_exit.triggered.connect(lambda: self.mw.subtool_temp_box._on_exit_tool() if hasattr(self.mw, "subtool_temp_box") else None)
        menu.addAction(act_exit)
        menu.exec(global_pos)

def attach_drafting_right_click_menu(main_win):
    if getattr(main_win, "_drafting_rmenu_filter", None) is None:
        main_win._drafting_rmenu_filter = DraftingToolsRightClickFilter(main_win)
