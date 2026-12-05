from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QDialog, QDialogButtonBox, QFormLayout, QGroupBox, QLabel,
    QListWidget, QSplitter, QVBoxLayout, QWidget
)
from persistence.spd_1000px_layout_package import extract_spd_1000px_preview

class SPD1000PxLivePreviewDialog(QDialog):
    def __init__(self, parent, filepath: str):
        super().__init__(parent)
        self.setWindowTitle("Open SPD Project — 1000x1000 High-Resolution Pattern Layout Preview")
        self.resize(1040, 680)
        self.info = extract_spd_1000px_preview(filepath)
        self._build_ui()

    def _build_ui(self):
        root = QVBoxLayout(self)
        split = QSplitter(Qt.Orientation.Horizontal)

        left = QWidget(); lv = QVBoxLayout(left)
        gb = QGroupBox("SPD Project Profile (2026 Standard)")
        fm = QFormLayout(gb)
        fm.addRow("Project File:", QLabel(f"<b>{self.info['file_name']}</b>"))
        fm.addRow("Layout Snapshot:", QLabel("<b>1000 x 1000 px HD PNG</b>"))
        fm.addRow("Total Pieces:", QLabel(f"<b>{self.info['pieces_count']}</b> pattern piece(s)"))
        lv.addWidget(gb)

        lv.addWidget(QLabel("<b>Pattern Pieces Inside Project:</b>"))
        lst = QListWidget()
        for nm in self.info["piece_names"]:
            lst.addItem(nm)
        lv.addWidget(lst, 1)

        right = QWidget(); rv = QVBoxLayout(right)
        rv.addWidget(QLabel("<b>1000x1000 High-Resolution Pattern Layout Preview:</b>"))
        lbl_img = QLabel("No 1000x1000 thumbnail yet — Save once with Ctrl+S to generate HD layout!")
        lbl_img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lbl_img.setStyleSheet("border: 1px solid #CBD5E1; background: #FFFFFF; border-radius: 6px; padding: 6px;")
        if self.info.get("thumbnail"):
            pm = QPixmap.fromImage(QImage.fromData(self.info["thumbnail"]))
            if not pm.isNull():
                lbl_img.setPixmap(pm.scaled(620, 560, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
        rv.addWidget(lbl_img, 1)

        split.addWidget(left); split.addWidget(right)
        split.setSizes([320, 720])
        root.addWidget(split, 1)

        bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        bb.button(QDialogButtonBox.StandardButton.Ok).setText("Open Project (OK)")
        bb.accepted.connect(self.accept); bb.rejected.connect(self.reject)
        root.addWidget(bb)
