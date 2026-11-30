import sys
from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QIcon
from ui.main_window import MainWindow

def main():
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(r"C:\Users\Mostain\SmartPatternDesignStudio\assets\spd_icon.ico"))
    w = MainWindow()
    w.setWindowIcon(QIcon(r"C:\Users\Mostain\SmartPatternDesignStudio\assets\spd_icon.ico"))
    try:
        from ui.grading_addon import attach_grading_and_generator_ui
        attach_grading_and_generator_ui(w)
    except Exception:
        pass
    try:
        from ui.master_gc_interceptor import attach_master_interceptor
        attach_master_interceptor(w)
    except Exception:
        pass
    try:
        from ui.modern_2026_curve_engine import attach_modern_2026_curve_engine
        attach_modern_2026_curve_engine(w)
    except Exception:
        pass
    try:
        from Tools.Garment_Construction.sub_tools.Pro_CAD_Symmetry_Suite.module import attach_pro_cad_symmetry
        attach_pro_cad_symmetry(w)
    except Exception:
        pass
    w.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
