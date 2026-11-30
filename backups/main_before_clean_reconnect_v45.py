import os
import sys
from PySide6.QtWidgets import QApplication, QLabel
from PySide6.QtGui import QPixmap, QIcon
from PySide6.QtCore import Qt, QTimer
from ui.main_window import MainWindow

def main():
    app = QApplication(sys.argv)
    base_dir = os.path.dirname(os.path.abspath(__file__))
    banner = os.path.join(base_dir, "assets", "startup_banner.png")
    w = MainWindow()
    w.setWindowIcon(QIcon(r'C:\Users\Mostain\SmartPatternDesignStudio\assets\spd_file.ico'))
    from ui.cad_event_fix import apply_clean_cad_fixes; apply_clean_cad_fixes(w)
    from ui.gemini_extract_addon import attach_gemini_extract_tools; attach_gemini_extract_tools(w)
    from ui.grading_addon import attach_grading_and_generator_ui; attach_grading_and_generator_ui(w)
    from ui.flip_horizontal_addon import attach_flip_horizontal_hook; attach_flip_horizontal_hook(w)
    from ui.align_grain_axis_addon import attach_align_grain_axis_tools; attach_align_grain_axis_tools(w)
    from Tools.Pattern_Management.sub_tools.Save_Project.module import attach_gemini_codec_ui; attach_gemini_codec_ui(w)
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

    from ui.master_gc_interceptor import attach_master_interceptor; attach_master_interceptor(w)
    from ui.modern_2026_curve_engine import attach_modern_2026_curve_engine; attach_modern_2026_curve_engine(w)
    from Tools.Garment_Construction.sub_tools.Pro_CAD_Symmetry_Suite.module import attach_pro_cad_symmetry; attach_pro_cad_symmetry(w)
    sys.exit(app.exec())

if __name__ == "__main__":
    main()















