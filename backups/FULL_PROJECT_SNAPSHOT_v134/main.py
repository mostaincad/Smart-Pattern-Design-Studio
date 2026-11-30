import sys, os, traceback, faulthandler
faulthandler.enable()

from PySide6.QtCore import QTimer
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
        ("ui.master_gc_interceptor", "attach_master_interceptor"),
        ("ui.modern_2026_curve_engine", "attach_modern_2026_curve_engine"),
        ("Tools.Garment_Construction.sub_tools.Pro_CAD_Symmetry_Suite.module", "attach_pro_cad_symmetry"),
        ("Tools.Garment_Construction.sub_tools.Gemini_Batch2_Suite.module", "attach_gemini_batch2"),
        ("Tools.Pattern_Management.sub_tools.Export_1to1_PDF.module", "attach_export_1to1_pdf"),
        ("Tools.Pattern_Management.sub_tools.Export_AAMA_DXF.module", "attach_export_aama_dxf"),
        ("Tools.Grading.sub_tools.Gemini_X9_Exact_Grading.module", "attach_gemini_x9_exact_grading"),
        ("Tools.Measurement_Verification.sub_tools.Pro_Self_Intersection_Validator.module", "attach_pro_self_intersection_validator"),
        ("Tools.Geometry_Editing.sub_tools.Pro_Curve_Point_Optimizer.module", "attach_pro_curve_point_optimizer"),
        ("Tools.Geometry_Editing.sub_tools.Pro_Curve_And_Grade_Point_Engine.module", "attach_pro_curve_and_grade_point_engine"),
        ("Tools.Pattern_Management.sub_tools.Pro_Industrial_Pattern_Print_System.module", "attach_pro_industrial_pattern_print_system"),
        ("Tools.Pattern_Management.sub_tools.Pro_File_Preview_Import_Export.module", "attach_pro_file_preview_and_menus"),
    ]:
        try:
            mod = __import__(mod_path, fromlist=[fn_name])
            getattr(mod, fn_name)(w)
        except Exception:
            traceback.print_exc()

    try:
        from Tools.Pattern_Management.sub_tools.Pro_File_Preview_Import_Export.gem_support import attach_gem_support
        attach_gem_support(w)
    except Exception:
        pass
    try:
        from Tools.Pattern_Management.sub_tools.Pro_SPD_Container_And_Technical_Suite.module import attach_spd_tech_container_suite
        attach_spd_tech_container_suite(w)
    except Exception:
        pass
    try:
        from Tools.Grading.sub_tools.Pro_Grading_Rules_And_Alignment.module import attach_grading_rules_and_alignment
        attach_grading_rules_and_alignment(w)
    except Exception:
        pass
    w.show()

    # If double-clicked an .spd or .dxf file from Windows Explorer/Desktop, open it automatically!
    if len(sys.argv) > 1 and os.path.isfile(sys.argv.__getitem__(1)):
        target_file = sys.argv.__getitem__(1)
        def _open_cli_file():
            try:
                from Tools.Pattern_Management.sub_tools.Pro_File_Preview_Import_Export.module import load_spd_or_dxf_safely
                load_spd_or_dxf_safely(w, target_file)
            except Exception:
                traceback.print_exc()
        QTimer.singleShot(120, _open_cli_file)

    sys.exit(app.exec())

if __name__ == "__main__":
    main()




