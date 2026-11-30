"""
Zero-Regression Hook for Flip Horizontal SubTool
Developer: Md. Mostain Billah | Apparels Village Limited
"""
from PySide6.QtWidgets import QPushButton, QToolButton
from PySide6.QtGui import QAction
from Tools.Pattern_Management.sub_tools.Flip_Horizontal import module as flip_module

def attach_flip_horizontal_hook(w):
    try:
        canvas = getattr(w, 'cad_canvas', None) or getattr(w, 'canvas', None)
        if not canvas:
            return

        buttons = w.findChildren(QPushButton) + w.findChildren(QToolButton)
        for btn in buttons:
            txt = (btn.text() or "").strip()
            tip = (btn.toolTip() or "").strip()
            if "Flip Horizontal" in txt or "Flip Horizontal" in tip:
                try: btn.clicked.disconnect()
                except: pass
                btn.clicked.connect(lambda checked=False, c=canvas: flip_module.execute(c))
                print("[Flip_Horizontal_Hook] Successfully attached to Toolbar Button.")
                return

        for act in w.findChildren(QAction):
            txt = (act.text() or "").strip()
            if "Flip Horizontal" in txt:
                try: act.triggered.disconnect()
                except: pass
                act.triggered.connect(lambda checked=False, c=canvas: flip_module.execute(c))
                print("[Flip_Horizontal_Hook] Successfully attached to QAction.")
                return
    except Exception as e:
        print(f"[Flip_Horizontal_Hook] Note: {e}")
