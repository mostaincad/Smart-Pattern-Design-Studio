"""
Zero-Regression Hook for Align to Grain Axis
Developer: Md. Mostain Billah | Apparels Village Limited
"""
import os
from PySide6.QtWidgets import QPushButton, QToolButton, QMenu
from PySide6.QtGui import QAction, QIcon
from PySide6.QtCore import QTimer, QSize
from Tools.Pattern_Management.sub_tools.Align_Grain_Axis import module as align_module

def setup_grain_axis_dropdown(w):
    try:
        canvas = getattr(w, 'cad_canvas', None) or getattr(w, 'canvas', None)
        if not canvas:
            return

        base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "assets"))
        main_icon = QIcon(os.path.join(base_dir, "089_align_grain_axis.svg"))
        icon_h = QIcon(os.path.join(base_dir, "grain_horiz.svg"))
        icon_hi = QIcon(os.path.join(base_dir, "grain_horiz_inv.svg"))
        icon_v = QIcon(os.path.join(base_dir, "grain_vert.svg"))
        icon_vi = QIcon(os.path.join(base_dir, "grain_vert_inv.svg"))

        all_buttons = w.findChildren(QPushButton) + w.findChildren(QToolButton)
        for btn in all_buttons:
            txt = (btn.text() or "").strip()
            tip = (btn.toolTip() or "").strip()

            if "Align Pieces" in txt or "Align to Grain" in txt or "Align Pieces (Top)" in txt:
                try: btn.disconnect()
                except: pass

                menu = QMenu(btn)
                menu.setStyleSheet("""
                    QMenu {
                        background-color: #FFFFFF;
                        color: #0F172A;
                        border: 1px solid #94A3B8;
                        font-family: Arial, sans-serif;
                        font-size: 13px;
                        padding: 4px;
                    }
                    QMenu::item {
                        padding: 7px 28px 7px 14px;
                    }
                    QMenu::item:selected {
                        background-color: #0284C7;
                        color: #FFFFFF;
                    }
                """)

                # 4 Distinct actions with 4 distinct icons
                act1 = menu.addAction(icon_h, "Align grain axis horizontally")
                act2 = menu.addAction(icon_hi, "Align grain axis horizontally inverted")
                act3 = menu.addAction(icon_v, "Align grain axis vertically")
                act4 = menu.addAction(icon_vi, "Align grain axis vertically inverted")

                act1.triggered.connect(lambda: align_module.execute(canvas, w, mode="horiz"))
                act2.triggered.connect(lambda: align_module.execute(canvas, w, mode="horiz_inv"))
                act3.triggered.connect(lambda: align_module.execute(canvas, w, mode="vert"))
                act4.triggered.connect(lambda: align_module.execute(canvas, w, mode="vert_inv"))

                if isinstance(btn, QToolButton):
                    btn.setMenu(menu)
                    btn.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
                else:
                    btn.setMenu(menu)

                if not main_icon.isNull():
                    btn.setIcon(main_icon)
                    btn.setIconSize(QSize(22, 22))

                btn.setText("Align to Grain Axis")
                btn.setToolTip("Align selected pattern piece to grain axis (Horizontal / Vertical)")
                pass
                return

    except Exception as e:
        print(f"[Align_Grain_Hook] Note: {e}")

def attach_align_grain_axis_tools(w):
    setup_grain_axis_dropdown(w)
    QTimer.singleShot(250, lambda: setup_grain_axis_dropdown(w))

