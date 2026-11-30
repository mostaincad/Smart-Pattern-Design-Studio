from PySide6.QtCore import QObject, QEvent, Qt
from PySide6.QtWidgets import QMenu
from PySide6.QtGui import QAction
from core.cad_icons import make_cad_icon

class DraftingToolsRightClickFilter(QObject):
    """
    Strictly scoped Right-Click menu ONLY for Drafting Tools group when no drawing is in progress.
    Never blocks Pattern Grading, Garment Construction, Geometry Editing, or any native right-click menu.
    """
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.canvas = main_win.canvas
        self.canvas.viewport().installEventFilter(self)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.RightButton:
            grp = getattr(self.mw, "_active_tool_group", "")
            # ONLY act inside Drafting Tools when NOT actively drawing a polyline/curve
            if grp == "Drafting Tools":
                imode = getattr(self.canvas, "interaction_mode", "SELECT")
                flt = getattr(self.mw, "_cad_tool_filter", None)
                has_pts = (
                    len(getattr(self.canvas, "temp_points", list())) > 0
                    or (flt is not None and len(getattr(flt, "draw_pts", list())) > 0)
                )
                if imode == "DRAW_POLY" or has_pts:
                    return False
                self._show_drafting_menu(event.globalPosition().toPoint())
                return True
        return False

    def _show_drafting_menu(self, global_pos):
        from ui.main_window import SUBTOOLS
        tool_names = list(SUBTOOLS.get("Drafting Tools", list()))
        if not tool_names:
            return
        menu = QMenu(self.canvas)
        menu.setStyleSheet(
            "QMenu { background-color: #FFFFFF; border: 1px solid #94A3B8; padding: 4px; font-size: 12px; }"
            "QMenu::item { padding: 4px 20px 4px 10px; color: #0F172A; }"
            "QMenu::item:selected { background-color: #E0F2FE; color: #0369A1; }"
        )
        for t_name in tool_names:
            label = "Create Rectangle" if t_name == "Draw Rectangle" else t_name
            act = QAction(make_cad_icon(t_name, active=False, size=16), label, menu)
            act.triggered.connect(lambda checked=False, cmd=t_name: self.mw._on_subtool_triggered(cmd))
            menu.addAction(act)
        menu.exec(global_pos)

def attach_drafting_right_click_menu(main_win):
    if getattr(main_win, "_drafting_rmenu_filter", None) is None:
        main_win._drafting_rmenu_filter = DraftingToolsRightClickFilter(main_win)
