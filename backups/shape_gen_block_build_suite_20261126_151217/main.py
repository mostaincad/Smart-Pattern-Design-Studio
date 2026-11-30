import os as _spd_boot_os, sys as _spd_boot_sys
_SPD_ROOT = _spd_boot_os.path.dirname(_spd_boot_os.path.abspath(__file__))
if _SPD_ROOT not in _spd_boot_sys.path:
    _spd_boot_sys.path.insert(0, _SPD_ROOT)
_spd_boot_os.chdir(_SPD_ROOT)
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
    # SPD command-line file opening: execute exactly once.
    def _open_cli_spd_or_dxf():
        import os
        import sys
        import traceback

        target_path = ""
        for raw_arg in sys.argv[1:]:
            candidate = str(raw_arg).strip().strip('"').strip("'")
            if candidate.lower().endswith((".spd", ".dxf")):
                candidate = os.path.abspath(candidate)
                if os.path.isfile(candidate):
                    target_path = candidate
                    break

        if not target_path:
            return

        ext = os.path.splitext(target_path)[1].lower()

        try:
            from core.undo_stack import UndoStack

            if ext == ".spd":
                from persistence.spd_format import load_spd_project

                project, ok, message = load_spd_project(target_path)
                if not ok or project is None:
                    raise RuntimeError(message or "SPD project load failed.")

                w.project = project
                w.current_file_path = target_path
                w.selected_piece = project.pieces[0] if project.pieces else None
                w.undo_stack = UndoStack(max_history=99)

                w.canvas.selected_piece_id = (
                    w.selected_piece.id if w.selected_piece else None
                )
                if hasattr(w.canvas, "selected_pts"):
                    w.canvas.selected_pts = set()
                if hasattr(w.canvas, "selected_pt_indices"):
                    w.canvas.selected_pt_indices = set()

                if hasattr(w, "unit_combo") and project.unit:
                    w.unit_combo.setCurrentText(project.unit)

                if hasattr(w, "_x9_refresh_all_grading_ui"):
                    w._x9_refresh_all_grading_ui()
                else:
                    w.canvas.render_project(w.project)

                w.canvas.zoom_to_piece(w.selected_piece)
                w.setWindowTitle(
                    f"Smart Pattern Design Studio — {os.path.basename(target_path)}"
                )
                w.statusBar().showMessage(
                    f"Opened SPD project: {target_path}", 6000
                )

            elif ext == ".dxf":
                from models.project import SPDProject
                from Tools.Pattern_Management.sub_tools.Pro_Industrial_Pattern_Print_System.dxf_aama_engine import (
                    import_dxf_with_settings
                )

                old_project = w.project
                old_undo = w.undo_stack
                old_selected = w.selected_piece
                old_path = w.current_file_path
                old_canvas_id = w.canvas.selected_piece_id
                old_pts = set(getattr(w.canvas, "selected_pts", set()))
                old_pt_indices = set(getattr(w.canvas, "selected_pt_indices", set()))

                try:
                    w.project = SPDProject()
                    w.undo_stack = UndoStack(max_history=99)
                    w.selected_piece = None
                    w.current_file_path = None
                    w.canvas.selected_piece_id = None

                    if hasattr(w.canvas, "selected_pts"):
                        w.canvas.selected_pts = set()
                    if hasattr(w.canvas, "selected_pt_indices"):
                        w.canvas.selected_pt_indices = set()

                    imported = import_dxf_with_settings(
                        w,
                        target_path,
                        {
                            "units": "MM",
                            "scaling": "1/1",
                            "import_grading": True,
                            "import_seam": True,
                            "import_internal": True,
                            "rearrange": True,
                            "smooth_curves": True,
                            "detect_main_90": True,
                            "no_grade_to_curve": True,
                            "name_from_annotation": True
                        }
                    )

                    if not imported:
                        raise RuntimeError("No pattern pieces were imported.")

                    w.selected_piece = imported[0]
                    w.canvas.selected_piece_id = imported[0].id
                    w.current_file_path = None

                    if hasattr(w, "_x9_refresh_all_grading_ui"):
                        w._x9_refresh_all_grading_ui()
                    else:
                        w.canvas.render_project(w.project)

                    w.canvas.zoom_to_piece(w.selected_piece)
                    w.setWindowTitle(
                        f"Smart Pattern Design Studio — {os.path.basename(target_path)} (DXF)"
                    )
                    w.statusBar().showMessage(
                        f"Imported {len(imported)} DXF piece(s). Use Save As to save as SPD.",
                        8000
                    )

                except Exception:
                    w.project = old_project
                    w.undo_stack = old_undo
                    w.selected_piece = old_selected
                    w.current_file_path = old_path
                    w.canvas.selected_piece_id = old_canvas_id

                    if hasattr(w.canvas, "selected_pts"):
                        w.canvas.selected_pts = old_pts
                    if hasattr(w.canvas, "selected_pt_indices"):
                        w.canvas.selected_pt_indices = old_pt_indices

                    if hasattr(w, "_x9_refresh_all_grading_ui"):
                        w._x9_refresh_all_grading_ui()
                    else:
                        w.canvas.render_project(w.project)
                    raise

        except Exception as exc:
            details = traceback.format_exc()
            try:
                with open(
                    os.path.join(os.path.dirname(__file__), "crash_log.txt"),
                    "a",
                    encoding="utf-8"
                ) as log:
                    log.write("\n[SPD FILE STARTUP ERROR]\n" + details + "\n")
            except Exception:
                pass

            from PySide6.QtWidgets import QMessageBox
            QMessageBox.critical(
                w, "File Open Error",
                f"Could not open:\n{target_path}\n\n{exc}"
            )

    _open_cli_spd_or_dxf()
    try:
        from core.tool_mode_controller import attach_tool_mode_controller
        attach_tool_mode_controller(w)
    except Exception:
        traceback.print_exc()
    w.show()

    sys.exit(app.exec())

if __name__ == "__main__":
    main()




