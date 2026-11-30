import os
import sys
from PySide6.QtWidgets import QApplication, QLabel
from PySide6.QtGui import QPixmap
from PySide6.QtCore import Qt, QTimer
from ui.main_window import MainWindow

def main():
    app = QApplication(sys.argv)
    base_dir = os.path.dirname(os.path.abspath(__file__))
    banner = os.path.join(base_dir, "assets", "startup_banner.png")
    w = MainWindow()
    from ui.cad_event_fix import apply_clean_cad_fixes; apply_clean_cad_fixes(w)
    from ui.gemini_extract_addon import attach_gemini_extract_tools; attach_gemini_extract_tools(w)
    w.showMaximized()

    if os.path.exists(banner):
        overlay = QLabel(w)
        pix = QPixmap(banner).scaled(720, 440, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        overlay.setPixmap(pix)
        overlay.setStyleSheet("border: 2px solid #0EA5E9; background: #0B192C;")
        overlay.resize(pix.size())

        def center_and_show():
            overlay.move((w.width() - overlay.width()) // 2, (w.height() - overlay.height()) // 2)
            overlay.show()
            overlay.raise_()
            QTimer.singleShot(3000, overlay.deleteLater)

        QTimer.singleShot(50, center_and_show)

    sys.exit(app.exec())

if __name__ == "__main__":
    main()


