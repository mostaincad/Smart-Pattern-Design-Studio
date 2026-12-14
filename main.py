import os as _spd_boot_os
import sys as _spd_boot_sys

_SPD_ROOT = _spd_boot_os.path.dirname(_spd_boot_os.path.abspath(__file__))
if _SPD_ROOT not in _spd_boot_sys.path:
    _spd_boot_sys.path.insert(0, _SPD_ROOT)
_spd_boot_os.chdir(_SPD_ROOT)
import faulthandler
import os
import sys
import traceback

faulthandler.enable()

from PySide6.QtCore import QTimer
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from ui.main_window import MainWindow

# 2026-12 upgrade: paths are resolved from the project root instead of a hard-coded
# drive path. On the production machine (C:\Users\Mostain\SmartPatternDesignStudio)
# these resolve to exactly the same files as before.
_CRASH_LOG = os.path.join(_SPD_ROOT, "crash_log.txt")
_APP_ICON = os.path.join(_SPD_ROOT, "assets", "spd_icon.ico")


def _global_excepthook(exc_type, exc_val, exc_tb):
    try:
        with open(_CRASH_LOG, "a", encoding="utf-8") as f:
            traceback.print_exception(exc_type, exc_val, exc_tb, file=f)
    except Exception:
        pass
    traceback.print_exception(exc_type, exc_val, exc_tb)

sys.excepthook = _global_excepthook


def _record_missing_dependency(w, module_name: str, exc: Exception):
    """Optional add-on packages that are not shipped must not stop the application from
    starting. The failure is recorded (not hidden) and shown in the status bar."""
    missing = getattr(w, "_spd_missing_dependencies", None)
    if missing is None:
        missing = []
        w._spd_missing_dependencies = missing
    entry = f"{module_name}: {exc.__class__.__name__}: {exc}"
    if entry not in missing:
        missing.append(entry)
    print(f"[SPD] Optional add-on not available -> {entry}", file=sys.stderr)


def build_main_window():
    """Create the main window and attach every add-on in the original order.

    Split out of main() so the application start-up can be exercised by automated tests
    without entering the Qt event loop. The attach order is unchanged."""
    w = MainWindow()
    w.setWindowIcon(QIcon(_APP_ICON))
    for mod_path, fn_name in [
        ("ui.master_gc_interceptor", "attach_master_interceptor"),
        ("ui.modern_2026_curve_engine", "attach_modern_2026_curve_engine"),
        ("Tools.Garment_Construction.sub_tools.Pro_CAD_Symmetry_Suite.module", "attach_pro_cad_symmetry"),
        ("Tools.Garment_Construction.sub_tools.Gemini_Batch2_Suite.module", "attach_gemini_batch2"),
        ("Tools.Pattern_Management.sub_tools.Export_1to1_PDF.module", "attach_export_1to1_pdf"),
        ("Tools.Pattern_Management.sub_tools.Export_AAMA_DXF.module", "attach_export_aama_dxf"),
        ("Tools.Grading.sub_tools.Gemini_X9_Exact_Grading.module", "attach_gemini_x9_exact_grading"),
        ("Tools.Measurement_Verification.sub_tools.Pro_Self_Intersection_Validator.module", "attach_pro_self_intersection_validator"),
        ("Tools.Pattern_Management.sub_tools.Pro_Industrial_Pattern_Print_System.module", "attach_pro_industrial_pattern_print_system"),
        ("Tools.Pattern_Management.sub_tools.Pro_File_Preview_Import_Export.module", "attach_pro_file_preview_and_menus"),
    ]:
        try:
            mod = __import__(mod_path, fromlist=[fn_name])
            getattr(mod, fn_name)(w)
        except Exception:
            traceback.print_exc()

    try:
        from Tools.Pattern_Management.sub_tools.Pro_File_Preview_Import_Export.gem_support import (
            attach_gem_support,
        )
        attach_gem_support(w)
    except Exception:
        traceback.print_exc()
    try:
        from Tools.Pattern_Management.sub_tools.Pro_SPD_Container_And_Technical_Suite.module import (
            attach_spd_tech_container_suite,
        )
        attach_spd_tech_container_suite(w)
    except Exception:
        traceback.print_exc()
    try:
        from Tools.Grading.sub_tools.Pro_Grading_Rules_And_Alignment.module import (
            attach_grading_rules_and_alignment,
        )
        attach_grading_rules_and_alignment(w)
    except Exception:
        traceback.print_exc()
    try:
        from ui.cad_event_fix import apply_clean_cad_fixes
        apply_clean_cad_fixes(w)
    except Exception:
        traceback.print_exc()
    from ui.drafting_right_click_addon import attach_drafting_right_click_menu
    attach_drafting_right_click_menu(w)
    # Piece Tool GUI integration lives in the optional Gemini_Audit_Implementation package.
    # Previously an unguarded import: when the package is absent the application crashed
    # at start-up. It is now attached when present and reported when absent.
    try:
        from Gemini_Audit_Implementation.engines.piece_gui_integration import (
            attach_piece_gui_integration,
        )
        attach_piece_gui_integration(w)
    except ImportError as exc:
        _record_missing_dependency(w, "Gemini_Audit_Implementation.engines.piece_gui_integration", exc)
    try:
        from Tools.Shape_Generator.sub_tools.ShapeGen_2026_Studio.module import attach_shapegen_2026_studio
        attach_shapegen_2026_studio(w)
    except Exception:
        traceback.print_exc()
    try:
        from Tools.Pattern_Management.sub_tools.Arrange_And_4Zoom_Pro.module import install_arrange_and_4zoom
        install_arrange_and_4zoom(w)
    except Exception:
        traceback.print_exc()
    try:
        from PySide6.QtGui import QAction
        from PySide6.QtWidgets import QFileDialog, QMessageBox
        def _open_gem_import():
            import os
            fn, _ = QFileDialog.getOpenFileName(w, "Import Gemini CAD File (.gem / .gemx)", "", "Gemini CAD Files (*.gem *.gemx);;All Files (*.*)")
            if not fn: return
            try:
                from ui.gemini_import_preview_dialog import GeminiImportPreviewDialog
                dlg = GeminiImportPreviewDialog(w, fn)
                if dlg.exec() == dlg.DialogCode.Accepted:
                    pcs = dlg.get_selected_pieces()
                    if pcs:
                        w.undo_stack.push_state("Import Gemini CAD (.gem/.gemx)", w.project)
                        w.project.pieces.extend(pcs)
                        w.selected_piece = pcs[0]
                        w.canvas.selected_piece_id = pcs[0].id
                        w.canvas.render_project(w.project)
                        if hasattr(w, "_arrange_4zoom"):
                            w._arrange_4zoom.arrange_all_pieces_j()
                        w.statusBar().showMessage(f"Imported {len(pcs)} piece(s) from '{os.path.basename(fn)}'!", 6000)
            except Exception as ex:
                QMessageBox.warning(w, "Gemini CAD Import", f"Could not read file: {ex}")

        for act in w.menuBar().actions():
            if "File" in act.text() and act.menu():
                for sub in act.menu().actions():
                    if "Import" in sub.text() and sub.menu():
                        im = sub.menu()
                        if not any(".gem" in a.text() for a in im.actions()):
                            ga = QAction("Gemini CAD Files (*.gem, *.gemx)...", w)
                            ga.triggered.connect(_open_gem_import)
                            first = im.actions()[0] if im.actions() else None
                            im.insertAction(first, ga)
    except Exception:
        traceback.print_exc()
    try:
        from Tools.Shape_Generator.sub_tools.ShapeGen_2026_Studio.module import sync_live_line_symmetries
        _orig_rp = w.canvas.render_project
        def _rp_with_live_line_sym(proj, *a, **kw):
            for _pc in getattr(proj, "pieces", []):
                sync_live_line_symmetries(_pc)
            return _orig_rp(proj, *a, **kw)
        w.canvas.render_project = _rp_with_live_line_sym
    except Exception:
        traceback.print_exc()

    def _open_cli_spd_or_dxf():
        import sys
        target_path = ""
        for raw_arg in sys.argv[1:]:
            cand = str(raw_arg).strip().strip('"').strip("'")
            if cand.lower().endswith((".spd", ".dxf")) and os.path.isfile(cand):
                target_path = os.path.abspath(cand)
                break
        if not target_path:
            return
        if os.path.abspath(str(getattr(w, "current_file_path", "") or "")) == target_path:
            return
        if target_path.lower().endswith(".spd"):
            from persistence.spd_format import load_spd_project
            proj, ok, _ = load_spd_project(target_path)
            if ok and proj is not None:
                w.project, w.current_file_path = proj, target_path
                w.selected_piece = proj.pieces.__getitem__(0) if proj.pieces else None
                if hasattr(w, "unit_combo") and getattr(proj, "unit", None):
                    try: w.unit_combo.setCurrentText(proj.unit)
                    except Exception: pass
                w.canvas.selected_piece_id = w.selected_piece.id if w.selected_piece else None
                if hasattr(w, "_x9_refresh_all_grading_ui"):
                    w._x9_refresh_all_grading_ui()
                else:
                    w.canvas.render_project(w.project)
                w.canvas.zoom_to_piece(None)
                w.setWindowTitle(f"Smart Pattern Design Studio ? {os.path.basename(target_path)}")
        elif target_path.lower().endswith(".dxf"):
            from Tools.Pattern_Management.sub_tools.Pro_Industrial_Pattern_Print_System.dxf_aama_engine import (
                import_dxf_with_settings,
            )
            import_dxf_with_settings(w, target_path, {"units": "MM", "import_grading": True})
            w.canvas.zoom_to_piece(None)

    w._spd_open_cli_spd_or_dxf = _open_cli_spd_or_dxf

    from PySide6.QtCore import QRectF, Qt
    from PySide6.QtGui import QKeySequence, QShortcut
    def _do_zoom_f4():
        p = getattr(w, 'selected_piece', None)
        if not p or not getattr(p, 'points', None):
            return
        px, py = float(p.position[0]), float(p.position[1])
        xs = [px + float(pt.x) for pt in p.points]
        ys = [py + float(pt.y) for pt in p.points]
        rect = QRectF(min(xs) - 35.0, min(ys) - 35.0, (max(xs) - min(xs)) + 70.0, (max(ys) - min(ys)) + 70.0)
        w.canvas.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)
        w.statusBar().showMessage(f"F4: Zoomed to Selected Piece '{p.name}'", 3000)

    def _do_zoom_f5():
        pieces = list(getattr(w.project, 'pieces', list()))
        if not pieces:
            return
        xs, ys = list(), list()
        for p in pieces:
            px, py = float(p.position[0]), float(p.position[1])
            for pt in getattr(p, 'points', list()):
                xs.append(px + float(pt.x))
                ys.append(py + float(pt.y))
        if xs and ys:
            rect = QRectF(min(xs) - 45.0, min(ys) - 45.0, (max(xs) - min(xs)) + 90.0, (max(ys) - min(ys)) + 90.0)
            w.canvas.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)
            w.statusBar().showMessage("F5: Zoomed to Whole Project", 3000)

    w._sc_f3 = QShortcut(QKeySequence('F3'), w)
    w._sc_f3.setContext(Qt.ShortcutContext.ApplicationShortcut)
    w._sc_f3.activated.connect(lambda: w.canvas.scale(0.8, 0.8))

    w._sc_f4 = QShortcut(QKeySequence('F4'), w)
    w._sc_f4.setContext(Qt.ShortcutContext.ApplicationShortcut)
    w._sc_f4.activated.connect(_do_zoom_f4)

    w._sc_f5 = QShortcut(QKeySequence('F5'), w)
    w._sc_f5.setContext(Qt.ShortcutContext.ApplicationShortcut)
    w._sc_f5.activated.connect(_do_zoom_f5)
    # Measure & Check GUI also lives in the optional Gemini_Audit_Implementation package.
    try:
        from Gemini_Audit_Implementation.engines.measure_check_gui import (
            attach_measure_check_suite,
        )
        attach_measure_check_suite(w)
    except ImportError as exc:
        _record_missing_dependency(w, "Gemini_Audit_Implementation.engines.measure_check_gui", exc)

    # 2026-12 stage 2: native Assembly Pieces / Marry Pieces when the add-on above is absent.
    from ui.assembly_marry_native import attach_assembly_marry_native
    attach_assembly_marry_native(w)

    # 2026-12 upgrade: central single-active-tool lifecycle, properties context and cursor
    # management. Attached last so it wraps every add-on hook installed above.
    from core.tool_lifecycle_manager import attach_tool_lifecycle_manager
    attach_tool_lifecycle_manager(w)

    # 2026-12 stage 2: persistent editor settings (restored at every start-up)
    from core.app_settings import attach_app_settings
    attach_app_settings(w)
    if getattr(w, "_spd_missing_dependencies", None):
        w.statusBar().showMessage(
            "Optional add-on(s) not installed: " + "; ".join(m.split(":", 1)[0] for m in w._spd_missing_dependencies),
            15000,
        )
    return w


def main():
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(_APP_ICON))
    w = build_main_window()
    w.show()
    QTimer.singleShot(150, w._spd_open_cli_spd_or_dxf)
    QTimer.singleShot(700, w._spd_open_cli_spd_or_dxf)
    sys.exit(app.exec())

if __name__ == "__main__":
    main()
