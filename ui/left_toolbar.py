from PySide6.QtCore import QSize, Qt, Signal
from PySide6.QtWidgets import QButtonGroup, QToolBar, QToolButton

from core.cad_icons import make_cad_icon

MAIN_TOOLS = [
    ("Pattern Management", "Manage pattern pieces, properties, symmetry, shrinkage & arrangement"),
    ("Geometry Editing", "Edit points, bezier curves, tangent handles, corners & origins"),
    ("Drafting Tools", "Draft rectangles, circles, arcs, polygons & intersection contours"),
    ("Garment Construction", "Add notches, seam allowances, grainlines & construction marks"),
    ("Pattern Grading", "Multi-size grade tables, size sets & nested grading"),
    ("Measurement & Verification", "Measurement table, 2-point distance, angles, area & validation"),
    ("Shape Generator", "Generate parametric basic, geometric & garment shapes with live preview"),
]

class LeftToolPanel(QToolBar):
    group_selected = Signal(str)

    def __init__(self):
        super().__init__("Main CAD Tools")
        self.setOrientation(Qt.Orientation.Vertical)
        self.setMovable(False)
        self.setFixedWidth(212)
        self.setIconSize(QSize(20, 20))
        self.setStyleSheet("""
            QToolBar { background: #F3F4F6; border-right: 1px solid #D1D5DB; spacing: 5px; padding: 6px; }
            QToolButton { background: #FFFFFF; border: 1px solid #CBD5E1; border-radius: 6px;
                          padding: 6px 8px; font-weight: bold; font-size: 11px; color: #1E293B; text-align: left; }
            QToolButton:checked { background: #ECFDF5; color: #15803D; border: 1.5px solid #16A34A; }
            QToolButton:hover:!checked { background: #FFFBEB; border-color: #D97706; }
        """)
        self.btn_group = QButtonGroup(self)
        self.btn_group.setExclusive(True)
        self.buttons = {}
        for idx, (name, tip) in enumerate(MAIN_TOOLS):
            btn = QToolButton()
            btn.setText(name)
            btn.setToolTip(tip)
            btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
            btn.setCheckable(True)
            btn.setFixedSize(198, 42)
            btn.setIcon(make_cad_icon(name, active=(idx == 0), size=20))
            if idx == 0:
                btn.setChecked(True)
            btn.clicked.connect(lambda checked, n=name: self._on_btn_clicked(n))
            self.btn_group.addButton(btn, idx)
            self.buttons[name] = btn
            self.addWidget(btn)

    def _on_btn_clicked(self, active_name: str):
        for name, btn in self.buttons.items():
            btn.setIcon(make_cad_icon(name, active=(name == active_name), size=20))
        self.group_selected.emit(active_name)
