from PySide6.QtWidgets import QToolBar
from Tools.Grading.sub_tools.Grade_Table.module import open_grading_tool

def attach_grading_and_generator_ui(win):
    orig_tb = win._update_toolbar
    def wrapped_tb(cat_name: str):
        orig_tb(cat_name)
        if cat_name == "Grading":
            for tb in win.findChildren(QToolBar):
                existing = [a.text() for a in tb.actions()]
                if "Grade Rule Table" not in existing:
                    act = tb.addAction("Grade Rule Table")
                    act.triggered.connect(lambda: open_grading_tool(win))
                    break
    win._update_toolbar = wrapped_tb
    wrapped_tb(getattr(win, "current_category", "Pattern Management"))
