import sys, traceback, faulthandler
faulthandler.enable()

from PySide6.QtWidgets import QApplication
from PySide6.QtGui import QIcon
from ui.main_window import MainWindow

def _global_excepthook(exc_type, exc_val, exc_tb):
    with open(r"C:\Users\Mostain\SmartPatternDesignStudio\crash_log.txt", "a", encoding="utf-8") as f:
        traceback.print_exception(exc_type, exc_val, exc_tb, file=f)
    traceback.print_exception(exc_type, exc_val, exc_tb)

sys.excepthook = _global_excepthook

def main():
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(r"C:\Users\Mostain\SmartPatternDesignStudio\assets\spd_icon.ico"))
    w = MainWindow()
    w.setWindowIcon(QIcon(r"C:\Users\Mostain\SmartPatternDesignStudio\assets\spd_icon.ico"))
    for mod_path, fn_name in [
        ("ui.grading_addon", "attach_grading_and_generator_ui"),
        ("ui.master_gc_interceptor", "attach_master_interceptor"),
        ("ui.modern_2026_curve_engine", "attach_modern_2026_curve_engine"),
        ("Tools.Garment_Construction.sub_tools.Pro_CAD_Symmetry_Suite.module", "attach_pro_cad_symmetry"),
        ("Tools.Garment_Construction.sub_tools.Gemini_Batch2_Suite.module", "attach_gemini_batch2"),
        ("Tools.Pattern_Management.sub_tools.Export_1to1_PDF.module", "attach_export_1to1_pdf"),
    ]:
        try:
            mod = __import__(mod_path, fromlist=[fn_name])
            getattr(mod, fn_name)(w)
        except Exception:
            traceback.print_exc()
    try:
        from Tools.Pattern_Management.sub_tools.Export_AAMA_DXF.module import attach_export_aama_dxf
        attach_export_aama_dxf(w)
    except Exception:
        pass
    w.show()
    sys.exit(app.exec())

if __name__ == "__main__":
    main()



