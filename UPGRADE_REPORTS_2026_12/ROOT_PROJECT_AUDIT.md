# ROOT PROJECT AUDIT

Smart Pattern Design Studio — 2026-12 zero-regression upgrade
Date: 2026-12-13  |  Project root: C:\Users\Mostain\SmartPatternDesignStudio  |  Backup: _backups/pre_upgrade_20261213_1830
Evidence base: automated runs on PySide6 6.12.1 / Python 3.13 (Qt offscreen platform).

## 1. Scope inspected

* 921 files, 454 Python files, about 31,186 lines of Python (original package).
* File types: .py 454, .pyc 439, .md 7, .svg 5, .zero_reg_20261206_144642 3, .png 3, .bat 2, .ico 2, .json 2, .txt 1, .before_grade_curve_patch 1, .bak_20261204_142335 1, .bak_20261204_142606 1.
* Every Python file was parsed (syntax), every application module was imported, pyflakes was run on the whole tree, and the GUI was driven end-to-end (every Main Tool, every Sub Tool button, three canvas clicks, ESC) by tests/tool_audit.py on the original and on the upgraded code.
* Dependencies (requirements.txt): PySide6>=6.6, shapely>=2.0, numpy>=1.24, ezdxf>=1.1, openpyxl>=3.1.

## 2. Architecture as found

MainWindow (ui/main_window.py) builds menus, the left Main Tool panel (7 groups), two Sub Tool rows and the CADCanvas. main.py then attaches about 20 add-ons in a fixed order. Each add-on either wraps MainWindow methods (_run_cmd, _on_subtool_triggered, _update_toolbar, canvas.render_project) or installs an event filter on the canvas viewport or on the whole application. Seven of them hold their own 'active tool' state:

| Engine | Installed by | Filter level | State it keeps |
|---|---|---|---|
| Canvas interaction mode | canvas/cad_canvas.py | - | interaction_mode, temp_points, box/parallel previews |
| Master GC engine | ui/master_gc_interceptor.py | application | active_tool, mode, pts, rubber-band items, badge, cursor |
| CanvasToolFilter / SingleCurveManager | ui/cad_event_fix.py | viewport | draw_pts, draw_items, par_ref, curve handles |
| GeometryEditingViewportFilter | ui/main_window.py | viewport (re-installed on top at 0.4 s / 1.2 s) | box drag, handle drag, active_command |
| GeminiGrainSymController | Grain_Symmetry_Suite | viewport | mode, p1, preview |
| ShapeGen2026Controller | ShapeGen_2026_Studio | viewport + application | active_tool, faces, previews |
| Right-click controller | ui/drafting_right_click_addon.py | viewport + application (re-installed on top at 0.5 s / 1.5 s) | none (exits tools) |

Additional application-level filters: Modern2026CurveAndEdgeEngine, GradingCanvasSelectionSync (X9 grading), Arrange_And_4Zoom (zoom window).

## 3. Defects found and repaired

| ID | Area | Location | Defect (verified) | Repair | Verification |
|---|---|---|---|---|---|
| D01 | Start-up | ui/main_window.py:633, main.py:84,222 | Unguarded import of the optional package Gemini_Audit_Implementation (not in the project) -> ModuleNotFoundError: the application could not start at all. | Guarded import; the absence is recorded in MainWindow._spd_missing_dependencies, printed and shown in the status bar. Attached automatically when the package is present. | test_F4, tests/startup_check.py |
| D02 | Shut-down | all application-level event filters | On exit Qt kept dispatching into Python event filters whose canvas was already deleted (RuntimeError at atexit; segmentation fault observed in the harness). | ToolLifecycleManager.shutdown() removes every application/viewport filter owned by the window on QApplication.aboutToQuit. | tests/startup_check.py (exit code 0, no atexit errors) |
| D03 | Tool lifecycle | 7 independent tool engines | No single authority for the active tool; 17 of 95 toolbar tools kept an engine running after ESC; tools of different engines could run at the same time. | core/tool_lifecycle_manager.py (single active_tool_id, invariant ACTIVE_INTERACTIVE_TOOL_COUNT <= 1). | tests A1-A9, final audit: 0 tools running after ESC |
| D04 | Duplicate handlers | master_gc_interceptor toolbar hook, MainWindow._run_cmd, Gemini_Batch2 actionTriggered | One click executed 2-3 implementations: Slash & Spread applied twice, Align Grain H/V and Unfold 3 undo entries, Uniform SA two nested dialogs, Delete Notch deleted the last notch on selection, Set Fold Line / Pleat / Hem / Edge SA / Multiple Notches double behaviour. | Ownership table: exactly one implementation per tool, dispatched by the manager; the two extra hooks defer to the manager. | test_A10, audit undo counts |
| D05 | Entry-path inconsistency | toolbar overflow (>>) menu, right-click tool menu | The master engine only reacted to a QToolButton release, so the same tool behaved differently from the overflow menu or the right-click menu. | All entry paths go through ToolLifecycleManager.activate_tool(). | test_A3 |
| D07 | Canvas input | canvas/cad_canvas.py CADCanvas.mousePressEvent (defined twice) | The second definition silently replaced the first: middle-button panning was dead and CLICK_ACTION never emitted canvas_clicked (Measure Distance/Angle, Line Symmetry, legacy click tools dead). | First handler renamed _core_mousePressEvent and called for middle button, DRAW_POLY, PARALLEL_DRAG and CLICK_ACTION; SELECT/POINT_EDIT behaviour unchanged. | test_F3, test_measure_distance_and_angle_values |
| D08 | Lost subscripts (systematic) | main_window (6), master_gc_interceptor (3), cad_canvas (2), dialogs (1), subtool_temp_props (1), shape_ops (1), print system (4) | Index operators were missing in many places (e.g. position = (position, ty), distance_mm(pts, pts), p1 = self.pts, int(val.split()), points[idxs], sc.views().window()). Each caused a TypeError/AttributeError or corrupted data. | Each site restored to the evident intent ([0], [1], [2], [-1] ...). | per-tool tests in tests/test_upgrade_2026_tools.py |
| D09 | Geometry precision | master_gc_interceptor._pick_edge, Intersection Notch | find_nearest_edge_info returns (edge, distance, distance-from-start, segment-length) but was unpacked as (edge, distance, projected-point, ratio): notch defaults and positions were wrong, dart legs crashed. | Ratio and projected point computed from the returned values. | test_E4_dimensions_precision, test_percent_notch_default_is_click_position |
| D10 | Data integrity | core/garment_ops.py (5), main_window Add V-Notch, Pro_File_Preview import | Notch(...) called positionally with the type string in the width_mm/angle_deg slot -> notch_type lost, numeric fields holding strings (saved to SPD); the canvas then crashed while drawing the piece (ValueError: could not convert string to float: 'Slit' / 'V' after Add Pleat / Add Multiple Notches). | notch_type passed by keyword. | tests/test_garment_construction.py (previously failing project test now passes), test_typed_notch_fields_not_corrupted |
| D11 | Import error | ui/main_window.py | QToolButton not imported -> Modify Curve Length dialog raised NameError. | Import added. | test_modify_curve_length_dialog_and_apply |
| D12 | Tool activation | MainWindow._on_subtool_triggered | Cusp / Smooth / 90° Cusp / Curve Bulge did not record active_command; clicks were ignored unless points were pre-selected. | active_command set before entering point-edit mode. | test_point_shape_tools_click_point, test_90deg_cusp_on_edge_creates_curve |
| D13 | Tool mapping | GeometryEditingViewportFilter.INTERACTIVE_GEOM_TOOLS | Alias names "Line to Curve"/"Curve to Line" written by _on_subtool_triggered were not recognised -> clicks ignored. | Aliases added to the set. | test_convert_line_to_curve_click |
| D14 | Geometry | gemini_15_geometry_engine.convert_segment_to_curve | Wrote only out_handle/in_handle which renderer, contour and SPD writer never read. | Also fills native ctrl_x/ctrl_y/ctrl2_x/ctrl2_y exactly like convert_segment_to_90deg_curve. | test_curve_bulge_creates_visible_curve |
| D15 | Data integrity | Split / Break Contour | Selecting the tool split edge 1 without a target or confirmation. | Splits immediately only with an explicit selection; otherwise waits for an edge click. | test_split_contour_waits_for_click |
| D16 | Dead button | Finish Drawing | Read canvas.temp_points; the active draw engine stores points in CanvasToolFilter.draw_pts. | Finishes the running Draw Line / Smooth Curve (completion action that does not deactivate the draw tool first). | test_finish_drawing_closes_polygon, test_draw_smooth_curve_finish |
| D17 | Dead buttons | Shape Generator (7 categories) | ShapeGeneratorDialog with matching categories existed in ui/dialogs.py but was never connected. | Wired in MainWindow._run_upgrade_2026_tools; generated piece added with undo, placed beside existing pieces. | test_shape_generator_categories_create_piece |
| D18 | Dead button | Line Symmetry | handle_line_symmetry_click called with the wrong signature; the activation flag was never set. | Activation + click routing implemented with the module's existing function; undo recorded. | test_line_symmetry_two_clicks |
| D19 | Missing implementation | Delete Shape / Line | No handler. | Deletes the selected internal line, else the selected shape (existing delete behaviours, undoable). | test_delete_shape_or_line |
| D20 | Silent dependency | Assembly Pieces, Marry Pieces | Silently did nothing when the Measure & Check add-on is missing. | Status-bar message names the missing add-on. | test_assembly_tools_report_missing_addon |
| D21 | Undo/redo integrity | MainWindow._undo/_redo | After undo/redo, selected_piece still pointed at the discarded piece object -> following edits changed a piece outside the document. | Selection re-resolved by piece id after every undo/redo. | test_E3_undo_redo_integrity_and_selection |
| D22 | Memory leak | PieceGraphicsItem.rebuild_geometry | Old children were only detached, staying in the scene as orphan top-level items. | Old children removed from the scene. | test_rebuild_geometry_leaves_no_orphan_items |
| D23 | Conflicting shortcuts | F3 / F4 / F5 | Registered 2-3 times (MainWindow management shortcuts, MainWindow application shortcuts, main.py). Qt reported them as ambiguous: none fired (verified on the original code). | Duplicates disabled (not deleted); the main.py shortcuts are kept. | test_F2_menus_and_shortcuts |
| D24 | Precision | CADCanvas.zoom_factor | Only updated by the mouse wheel; after fitInView/F3-F5/zoom window, snap tolerances and the zoom label were wrong. | zoom_factor derived from the real view transform after scale()/fitInView(). | test_F2_menus_and_shortcuts |
| D25 | Precision | CADCanvas.mouseMoveEvent | Status-bar coordinates were rounded to whole logical pixels. | Sub-pixel exact scene_pos_f() used for the cursor_moved signal. | test_status_coordinates_subpixel |
| D26 | Event-filter conflict | GeminiGrainSymController idle selection | Clicks near any internal line/grainline were consumed even while another tool was active (Line Symmetry and measuring could not receive them). | Idle selection only while a neutral selection tool is active. | test_line_symmetry_two_clicks |
| D27 | Lifecycle | attach_master_interceptor class-level hook | Captured the first window's engine for every later MainWindow instance. | Uses the engine of the window it is called on. | test suites with two windows |
| D28 | Data integrity | master engine Edge SA / Hem | edge_sa_overrides written with int keys (model and other writers use str) -> duplicate entries after save/reopen. | str keys. | test_edge_sa_and_hem_use_string_keys |
| D29 | Import error (dormant module) | ui/pro_symmetry_addon.py | QAction imported from QtWidgets (Qt 6 moved it to QtGui). | Import corrected; module still not attached (unchanged). | tests/validate_project.py |
| D30 | Dead dialog | Settings > Editor Settings... | int("Layer 1".split()) -> TypeError; the dialog never opened. | int(val.split()[-1]). | test_editor_settings_dialog_opens, test_F2 |
| D31 | Event-filter conflict | UniversalAllGroupsRightClickController | After re-installing itself on top (1.5 s after start) it turned Build Piece's right-click "create" into "exit tool". | Right-click is left to Build Piece while it is active. | test_build_piece_extract_face (harness waits for the re-install) |
| D32 | Print preview | Pro_Industrial_Pattern_Print_System._refresh_preview | position tuple + float and list.x (lost subscripts) -> preview crashed. | Subscripts restored. | test_industrial_print_preview_renders |

D06 (left panel bound to the original _update_toolbar) was suspected during inspection but disproved on the original code: PySide resolves the bound slot at emit time, so the grading add-on wrappers did run. It is not counted as a defect.

## 4. Inactive / dormant code (not wired into the running application)

These are present in the package but are never attached by main.py or MainWindow. They were not activated, because several duplicate existing tools and would re-introduce the double-dispatch problem fixed in D04. They are inventoried, not removed.

| Module | Status |
|---|---|
| ui/central_dispatcher_addon.py | INACTIVE + import error (missing Tools.Pattern_Management.sub_tools.Piece_Shrinkage) |
| ui/modaris_dialog.py | INACTIVE + import error (core.modaris_drafting.add_parallel_internal_line does not exist) |
| ui/pro_symmetry_addon.py | INACTIVE (import error fixed, D29) |
| ui/strong_gc_binder.py, ui/dynamic_tool_cursor_2026.py, ui/cad_drafting_addon.py, ui/gemini_extract_addon.py, ui/flip_horizontal_addon.py, ui/align_grain_axis_addon.py, ui/interline_dialog.py, ui/studio_canvas.py | INACTIVE (importable, never attached). TOOL_UNIFORMS colour table of dynamic_tool_cursor_2026 is now re-used by the cursor manager. |
| core/tool_mode_controller.py | INACTIVE (only used by verify_all_tools.py). Its MODE_CONTEXT_LABELS are re-used by the properties context manager. |
| core/event_manager.py, core/tool_registry.py, core/snap_engine.py, core/scaffold_tools.py, core/new_tool_generator.py, core/backup_manager.py, core/dxf_bezier_codec.py, core/interline_split_ops.py | INACTIVE / utility scripts not referenced by the running application |
| Tools/*/sub_tools/*/module.py | 109 modules; 13 are loaded by the running application. The others are a parallel modular scaffold (get_metadata/execute) listed in Tools/module_manifest.json; the GUI implements those features elsewhere. |
| Tools/Garment_Construction/sub_tools/{All_22_GC_Tools_Suite, Create_Grain_Axis, Text_Line, Gemini_Grain_Text_Suite, Pro_CAD_Symmetry_Suite.attach_gemini_exact_2026} | INACTIVE alternative engines (attach functions never called; attach_pro_cad_symmetry is a no-op). |
| SPD_Format_Upgrade/ | Separate sub-project (own main.py). Not part of the running application; untouched. |

## 5. Static analysis

| Check | Original | Upgraded |
|---|---|---|
| Python files | 454 | 463 |
| Syntax errors | 0 | 0 |
| Application modules imported | 343 | 346 |
| Import failures | 3 | 2 |
| pyflakes findings | 37 | 32 |
| pyflakes undefined names | 1 | 0 |

Remaining pyflakes findings are unused imports/variables and intentionally kept shadowed duplicate definitions (renamed _legacy_*_v1 where they caused redefinition warnings).

## 6. Change control

* Original package preserved: _backups/pre_upgrade_20261213_1830/ORIGINAL_SHA256_MANIFEST.txt (all 921 files) and ORIGINAL_FILE_INVENTORY.txt.
* Every modified file has its original copy in _backups/pre_upgrade_20261213_1830/<path>.bak (the .bak suffix keeps it out of imports and test collection).
* Line endings (CRLF/LF) and UTF-8 BOMs of modified files were restored to match each original file.
* 15 files modified, 9 files added, 0 files deleted. See SHA256_CHANGE_MANIFEST.txt.
