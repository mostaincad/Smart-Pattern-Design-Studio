"""
Smart Pattern Design Studio - Pro Symmetry UI Connector
Developer: Md. Mostain Billah | Apparels Village Limited
"""
from PySide6.QtCore import QTimer
from PySide6.QtGui import QAction  # Qt 6: QAction lives in QtGui (import from QtWidgets failed)
from PySide6.QtWidgets import QPushButton, QToolButton

from Tools.Garment_Construction.sub_tools.Pro_CAD_Symmetry_Suite import (
    module as sym_suite,
)


def attach_pro_symmetry_tools(w):
    try:
        buttons = w.findChildren(QPushButton) + w.findChildren(QToolButton)
        for btn in buttons:
            txt = (btn.text() or "").strip()
            tip = (btn.toolTip() or "").strip()

            # 1. Define Symmetry Axis
            if "Define Symmetry" in txt or "Define Symmetry" in tip or "Symmetry Axis" in txt:
                try: btn.clicked.disconnect()
                except: pass
                btn.clicked.connect(lambda chk=False: sym_suite.execute_define_symmetry(w))
                print("[Pro_Symmetry_Hook] Bound 'Define Symmetry Axis'.")

            # 2. Intercept legacy Unfold / Symmetric Piece (Fold)
            if "Unfold Symmetric" in txt or "Symmetric Piece (Fold)" in txt or "Unfold" in txt:
                try: btn.clicked.disconnect()
                except: pass
                btn.clicked.connect(lambda chk=False: sym_suite.toggle_unfold_fold(w))
                print("[Pro_Symmetry_Hook] Bound clean 'Unfold / Fold Symmetry'.")

            # 3. Create New Symmetric Piece
            if "Create New Symmetric" in txt or "Symmetrize in New" in txt:
                try: btn.clicked.disconnect()
                except: pass
                btn.clicked.connect(lambda chk=False: sym_suite.create_new_symmetric_piece(w))
                print("[Pro_Symmetry_Hook] Bound 'Create New Symmetric Piece'.")

            # 4. Clean Flip Horizontal
            if "Flip Horizontal" in txt or "Flip Horizontal" in tip:
                try: btn.clicked.disconnect()
                except: pass
                btn.clicked.connect(lambda chk=False: sym_suite.clean_flip_piece(w, horizontal=True))
                print("[Pro_Symmetry_Hook] Bound clean 'Flip Horizontal'.")

            # 5. Clean Flip Vertical
            if "Flip Vertical" in txt or "Flip Vertical" in tip:
                try: btn.clicked.disconnect()
                except: pass
                btn.clicked.connect(lambda chk=False: sym_suite.clean_flip_piece(w, horizontal=False))
                print("[Pro_Symmetry_Hook] Bound clean 'Flip Vertical'.")

        for act in w.findChildren(QAction):
            txt = (act.text() or "").strip()
            if "Define Symmetry" in txt:
                try: act.triggered.disconnect()
                except: pass
                act.triggered.connect(lambda chk=False: sym_suite.execute_define_symmetry(w))
            elif "Unfold Symmetric" in txt or "Symmetric Piece (Fold)" in txt:
                try: act.triggered.disconnect()
                except: pass
                act.triggered.connect(lambda chk=False: sym_suite.toggle_unfold_fold(w))
            elif "Create New Symmetric" in txt:
                try: act.triggered.disconnect()
                except: pass
                act.triggered.connect(lambda chk=False: sym_suite.create_new_symmetric_piece(w))

    except Exception as e:
        print(f"[Pro_Symmetry_Hook] Note: {e}")

def attach_pro_symmetry_suite(w):
    attach_pro_symmetry_tools(w)
    QTimer.singleShot(300, lambda: attach_pro_symmetry_tools(w))
