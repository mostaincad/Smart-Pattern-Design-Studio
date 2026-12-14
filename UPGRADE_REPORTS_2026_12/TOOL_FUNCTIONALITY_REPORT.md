# TOOL FUNCTIONALITY REPORT

Smart Pattern Design Studio — 2026-12 zero-regression upgrade
Date: 2026-12-13  |  Project root: C:\Users\Mostain\SmartPatternDesignStudio  |  Backup: _backups/pre_upgrade_20261213_1830
Evidence base: automated runs on PySide6 6.12.1 / Python 3.13 (Qt offscreen platform).

Classification rule: FUNCTIONAL only when an automated test (or the GUI audit) observed the intended effect on the document or on the UI that is the tool's purpose. A button that merely responds is never counted. NOT_VERIFIED is used, in addition to the six required classes, for tools that run without error but whose result could not be checked here; they are deliberately not claimed FUNCTIONAL.

## Summary (95 Sub Tools on the toolbars)

| Status | Before upgrade | After upgrade |
|---|---|---|
| FUNCTIONAL | 33 | 77 |
| PARTIALLY_FUNCTIONAL | 23 | 2 |
| BROKEN | 14 | 0 |
| INACTIVE | 8 | 0 |
| NOT_IMPLEMENTED | 5 | 4 |
| BLOCKED_BY_DEPENDENCY | 2 | 2 |
| NOT_VERIFIED | 10 | 10 |

GUI audit (every Sub Tool: activate, 3 canvas clicks, ESC): Python exceptions 10 -> 0; tools still running after ESC 17 -> 0. The original could not start; its audit was run with only the start-up guard (D01) applied.

## Pattern Management

| Sub Tool | Before | After | Defect found / note | Fix | Evidence |
|---|---|---|---|---|---|
| Select Pattern | FUNCTIONAL | FUNCTIONAL | Neutral selection tool (drag move, Ctrl axis-lock, Alt snap). | - | test_F3_mouse_drag_moves_piece_and_middle_pan |
| Duplicate Piece | FUNCTIONAL | FUNCTIONAL | - | - | audit: +1 piece, undo +1 |
| Rotate Piece (deg) | FUNCTIONAL | FUNCTIONAL | - | - | test_B4_temporary_values_never_written_without_apply |
| Flip Horizontal | FUNCTIONAL | FUNCTIONAL | - | - | test_E3_undo_redo_integrity_and_selection |
| Flip Vertical | FUNCTIONAL | FUNCTIONAL | - | - | audit: geometry changed, undo +1 |
| Piece Shrinkage (%) | FUNCTIONAL | FUNCTIONAL | - | - | audit: two inputs, undo on change |
| Extract Seam Line | FUNCTIONAL | FUNCTIONAL | - | - | audit: +1 piece |
| Uniform Seam Allowance | PARTIALLY_FUNCTIONAL | FUNCTIONAL | Two implementations ran from one click (MainWindow._run_cmd + master engine 15 ms later) -> two nested modal dialogs, two undo entries. | D04 | test_A10_single_dispatch_no_double_execution |
| Align Pieces (Top) | BROKEN | FUNCTIONAL | Wrote a tuple into piece.position (position = (position, (x,y))) -> corrupted document, crash on next render. | D08 | test_align_pieces_top |
| Arrange Patterns | FUNCTIONAL | FUNCTIONAL | - | - | audit: positions changed |
| Piece Properties Table | FUNCTIONAL | FUNCTIONAL | - | - | audit: dialog opens |
| Delete Piece | FUNCTIONAL | FUNCTIONAL | - | - | audit: piece removed, undo +1 |

## Geometry Editing

| Sub Tool | Before | After | Defect found / note | Fix | Evidence |
|---|---|---|---|---|---|
| Select & Drag Point | FUNCTIONAL | FUNCTIONAL | Neutral point-edit tool (box select, handle drag). | - | test_align_and_join_points_with_selection |
| Add New Point | PARTIALLY_FUNCTIONAL | FUNCTIONAL | Worked on click but stayed active after ESC (CLICK_ACTION left running). | D03 | test_add_new_point_click_edge |
| Delete Selected Point | FUNCTIONAL | FUNCTIONAL | - | - | test_delete_selected_point_click_vertex |
| Cusp Point | PARTIALLY_FUNCTIONAL | FUNCTIONAL | Without a prior point selection the tool did nothing: active_command was never set, so the geometry filter ignored clicks. | D12 | test_point_shape_tools_click_point |
| Smooth Point (R) | PARTIALLY_FUNCTIONAL | FUNCTIONAL | Same as Cusp Point. | D12 | test_point_shape_tools_click_point |
| 90° Defined Cusp (V) | PARTIALLY_FUNCTIONAL | FUNCTIONAL | Same as Cusp Point. | D12 | test_90deg_cusp_on_edge_creates_curve |
| Curve Bulge | BROKEN | FUNCTIONAL | Clicks ignored (D12) and convert_segment_to_curve wrote only non-native in/out handles -> no visible, contour or saved effect. | D12, D14 | test_curve_bulge_creates_visible_curve |
| Divide Segment | FUNCTIONAL | FUNCTIONAL | - | - | test_dialog_driven_geometry_tools[Divide Segment] |
| Set Segment Length | FUNCTIONAL | FUNCTIONAL | - | - | audit: dialog per edge click |
| Convert Line to Curve | PARTIALLY_FUNCTIONAL | FUNCTIONAL | Only worked with a pre-selected segment; the alias "Line to Curve" written to active_command was unknown to the geometry filter, so clicks were ignored. | D13 | test_convert_line_to_curve_click |
| Convert Curve to Line | FUNCTIONAL | FUNCTIONAL | - | - | test_convert_curve_to_line |
| Modify Curve Length | BROKEN | FUNCTIONAL | NameError: QToolButton not imported -> dialog could never open. | D11 | test_modify_curve_length_dialog_and_apply |
| Curve Offset | FUNCTIONAL | FUNCTIONAL | - | - | test_dialog_driven_geometry_tools[Curve Offset] |
| Round Selected Corner | FUNCTIONAL | FUNCTIONAL | - | - | test_dialog_driven_geometry_tools[Round Selected Corner] |
| Align Points Horizontal | BROKEN | FUNCTIONAL | core.shape_ops.align_selected_points indexed a list with a list (points[idxs]) -> TypeError with any real selection. | D08 | test_align_and_join_points_with_selection |
| Align Points Vertical | BROKEN | FUNCTIONAL | Same defect as Align Points Horizontal. | D08 | same function, test above |
| Split / Break Contour | PARTIALLY_FUNCTIONAL | FUNCTIONAL | Choosing the tool split edge 1 immediately, without a target or confirmation. | D15 | test_split_contour_waits_for_click |
| Join / Merge Points | FUNCTIONAL | FUNCTIONAL | - | - | test_align_and_join_points_with_selection |
| Set Piece Origin | FUNCTIONAL | FUNCTIONAL | - | - | test_set_piece_origin_click_vertex |

## Drafting Tools

| Sub Tool | Before | After | Defect found / note | Fix | Evidence |
|---|---|---|---|---|---|
| Parallel | PARTIALLY_FUNCTIONAL | FUNCTIONAL | Worked, but stayed active after ESC (PARALLEL_DRAG left running). | D03 | test_D2_repairing_one_tool_keeps_others_working |
| Edit Parallel | PARTIALLY_FUNCTIONAL | FUNCTIONAL | Worked, but stayed active after ESC. | D03 | test_edit_and_delete_parallel_line |
| Delete Parallel Line | FUNCTIONAL | FUNCTIONAL | - | - | test_edit_and_delete_parallel_line |
| Text Line | BROKEN | FUNCTIONAL | Second click crashed: p1 = self.pts (list) then p1.x(). | D08 | test_text_line_two_clicks |
| Draw Rectangle | FUNCTIONAL | FUNCTIONAL | - | - | audit: piece created |
| Draw Circle | FUNCTIONAL | FUNCTIONAL | - | - | audit: piece created |
| Draw Arc | FUNCTIONAL | FUNCTIONAL | - | - | audit: piece created |
| Draw Line / Polygon | PARTIALLY_FUNCTIONAL | FUNCTIONAL | Stayed active after ESC with pending points and preview items left in the scene. | D03 | test_A1_switch_tool_deactivates_previous, test_finish_drawing_closes_polygon |
| Draw Smooth Curve | PARTIALLY_FUNCTIONAL | FUNCTIONAL | Same as Draw Line / Polygon. | D03 | test_draw_smooth_curve_finish |
| Trace Intersection Contour | BROKEN | FUNCTIONAL | min(p for p in traced) compared tuples and subtracted a tuple from a float -> TypeError. | D08 | test_trace_intersection_contour |
| Finish Drawing | BROKEN | FUNCTIONAL | Dead button: read canvas.temp_points, which the active draw engine never fills. | D16 | test_finish_drawing_closes_polygon |

## Garment Construction

| Sub Tool | Before | After | Defect found / note | Fix | Evidence |
|---|---|---|---|---|---|
| Create Grain Axis | FUNCTIONAL | FUNCTIONAL | - | - | audit: grainline changed by 2 clicks |
| Create Grain Axis to All | FUNCTIONAL | FUNCTIONAL | - | - | test_grain_axis_to_all_dialog |
| Align Grain H | PARTIALLY_FUNCTIONAL | FUNCTIONAL | Three implementations ran per click (_run_cmd, Gemini_Batch2 toolbar hook, master engine): 3 undo entries. | D04 | test_A10_single_dispatch_no_double_execution |
| Align Grain V | PARTIALLY_FUNCTIONAL | FUNCTIONAL | Same as Align Grain H. | D04 | audit: undo 3 -> 1 |
| Define Symmetry Axis | FUNCTIONAL | FUNCTIONAL | - | - | audit: axis created by 2 clicks |
| Unfold Symmetric Piece | PARTIALLY_FUNCTIONAL | FUNCTIONAL | Three implementations per click: the piece was folded/unfolded three times (3 undo entries). | D04 | audit: undo 3 -> 1 |
| Set Fold Line | PARTIALLY_FUNCTIONAL | FUNCTIONAL | Two implementations: immediate fold on edge 1 on selection plus a click mode. | D04 | audit: undo on selection 2 -> 0 |
| Create Dart | PARTIALLY_FUNCTIONAL | FUNCTIONAL | A dialog dart was created on selection (Gemini_Batch2) and the 3-click mode crashed (proj tuple + float). | D04, D08, D09 | test_create_dart_three_clicks |
| Slash & Spread | BROKEN | FUNCTIONAL | Applied twice per click (Gemini_Batch2 + master engine) -> wrong spread geometry. | D04 | test_A10_single_dispatch_no_double_execution |
| Add Pleat (Knife/Box) | BROKEN | FUNCTIONAL | Toolbar button and overflow menu ran different implementations (immediate dialog pleat on edge 1 vs click mode); the dialog pleat stored corrupted notches and the piece rendering crashed (D10). | D04, D05, D10 | test_A3_toolbar_overflow_path_same_as_button |
| Create Distance Notch | PARTIALLY_FUNCTIONAL | FUNCTIONAL | Dialog default and placement ratio used the segment length as the 0..1 ratio; tool left CLICK_ACTION running after ESC. | D09, D03 | test_E4_dimensions_precision |
| Create Percent Notch | PARTIALLY_FUNCTIONAL | FUNCTIONAL | Default percentage was wrong (segment length used as ratio). | D09 | test_percent_notch_default_is_click_position |
| Intersection Notch | PARTIALLY_FUNCTIONAL | FUNCTIONAL | Two implementations, two message boxes; the master variant placed notches at the edge end (wrong ratio). | D04, D09 | test_intersection_notch_core |
| Corner Notch | FUNCTIONAL | FUNCTIONAL | - | - | test_corner_and_delete_notch |
| Add Multiple Notches | BROKEN | FUNCTIONAL | Two different implementations fired (distance-list dialog + evenly-spaced click mode); the distance-list notches were stored with corrupted fields and the piece rendering crashed (D10). | D04, D10 | audit: single implementation |
| Delete Notch | PARTIALLY_FUNCTIONAL | FUNCTIONAL | Choosing the tool immediately deleted the last notch (legacy) in addition to the click-to-delete mode. | D04 | test_corner_and_delete_notch |
| Add Internal Line | BROKEN | FUNCTIONAL | Second click crashed (same p1 defect as Text Line). | D08 | test_add_internal_line_master_engine |
| Add Drill Hole | FUNCTIONAL | FUNCTIONAL | - | - | audit: drill hole added |
| Add Hem Allowance | PARTIALLY_FUNCTIONAL | PARTIALLY_FUNCTIONAL | Legacy branch built a tuple of function objects instead of calling the hem function (undo entry, no change). Now one implementation; the per-edge value is recorded but the cut contour generator does not read edge_sa_overrides (see REMAINING_ISSUES R-03). | D04, D08, D28 | test_hem_allowance_legacy_command_fixed |
| Edge Seam Allowance | PARTIALLY_FUNCTIONAL | PARTIALLY_FUNCTIONAL | Value stored with int keys by one engine and str keys by others; per-edge override not used by the cut contour (R-03). | D04, D28 | test_edge_sa_and_hem_use_string_keys |

## Pattern Grading

| Sub Tool | Before | After | Defect found / note | Fix | Evidence |
|---|---|---|---|---|---|
| Create Style Size | NOT_VERIFIED | NOT_VERIFIED | Gemini X9 grading add-on action. Runs without exceptions and its dialog/toggle opens; grading results were not verified numerically against graded reference documents. Not claimed FUNCTIONAL. | - | audit + test_F1 (no exception) |
| Display / Hide graded sizes | NOT_VERIFIED | NOT_VERIFIED | Gemini X9 grading add-on action. Runs without exceptions and its dialog/toggle opens; grading results were not verified numerically against graded reference documents. Not claimed FUNCTIONAL. | - | audit + test_F1 (no exception) |
| Cancel model grading | NOT_VERIFIED | NOT_VERIFIED | Gemini X9 grading add-on action. Runs without exceptions and its dialog/toggle opens; grading results were not verified numerically against graded reference documents. Not claimed FUNCTIONAL. | - | audit + test_F1 (no exception) |
| Modify One Size | NOT_VERIFIED | NOT_VERIFIED | Gemini X9 grading add-on action. Runs without exceptions and its dialog/toggle opens; grading results were not verified numerically against graded reference documents. Not claimed FUNCTIONAL. | - | audit + test_F1 (no exception) |
| Alignment (Perm / Temp) | NOT_VERIFIED | NOT_VERIFIED | Gemini X9 grading add-on action. Runs without exceptions and its dialog/toggle opens; grading results were not verified numerically against graded reference documents. Not claimed FUNCTIONAL. | - | audit + test_F1 (no exception) |
| Rotate Grading | NOT_VERIFIED | NOT_VERIFIED | Gemini X9 grading add-on action. Runs without exceptions and its dialog/toggle opens; grading results were not verified numerically against graded reference documents. Not claimed FUNCTIONAL. | - | audit + test_F1 (no exception) |
| Auto-Grade Nearby | NOT_VERIFIED | NOT_VERIFIED | Gemini X9 grading add-on action. Runs without exceptions and its dialog/toggle opens; grading results were not verified numerically against graded reference documents. Not claimed FUNCTIONAL. | - | audit + test_F1 (no exception) |
| Grade Notches & Internals | NOT_VERIFIED | NOT_VERIFIED | Gemini X9 grading add-on action. Runs without exceptions and its dialog/toggle opens; grading results were not verified numerically against graded reference documents. Not claimed FUNCTIONAL. | - | audit + test_F1 (no exception) |
| Update Size Indexes | NOT_VERIFIED | NOT_VERIFIED | Gemini X9 grading add-on action. Runs without exceptions and its dialog/toggle opens; grading results were not verified numerically against graded reference documents. Not claimed FUNCTIONAL. | - | audit + test_F1 (no exception) |
| Grading Grid | NOT_VERIFIED | NOT_VERIFIED | Gemini X9 grading add-on action. Runs without exceptions and its dialog/toggle opens; grading results were not verified numerically against graded reference documents. Not claimed FUNCTIONAL. | - | audit + test_F1 (no exception) |

## Measurement & Verification

| Sub Tool | Before | After | Defect found / note | Fix | Evidence |
|---|---|---|---|---|---|
| Assembly Pieces | BLOCKED_BY_DEPENDENCY | BLOCKED_BY_DEPENDENCY | Implemented by the optional Gemini_Audit_Implementation Measure & Check add-on, which is not in the project. Previously silent; now reports the missing add-on. | D20 | test_assembly_tools_report_missing_addon |
| Marry Pieces | BLOCKED_BY_DEPENDENCY | BLOCKED_BY_DEPENDENCY | Same as Assembly Pieces. | D20 | test_assembly_tools_report_missing_addon |
| Seam Walk | FUNCTIONAL | FUNCTIONAL | - | - | test_seam_walk_lengths |
| Measurement Table | FUNCTIONAL | FUNCTIONAL | - | - | audit: table window opens |
| Measure Distance (2-Pt) | BROKEN | FUNCTIONAL | Canvas never emitted canvas_clicked (shadowed mousePressEvent) and the handler passed the whole point list to distance_mm. | D07, D08 | test_measure_distance_and_angle_values |
| Measure Angle (3-Pt) | BROKEN | FUNCTIONAL | Same as Measure Distance. | D07, D08 | test_measure_distance_and_angle_values |
| Piece Perimeter & Area | FUNCTIONAL | FUNCTIONAL | - | - | audit: result shown |
| Validate Geometry | FUNCTIONAL | FUNCTIONAL | - | - | audit: result shown |

## Shape Generator

| Sub Tool | Before | After | Defect found / note | Fix | Evidence |
|---|---|---|---|---|---|
| Basic Shape Generator | INACTIVE | FUNCTIONAL | Dead button: ShapeGeneratorDialog existed in ui/dialogs.py but was never wired. | D17 | test_shape_generator_categories_create_piece |
| Geometric Shape Generator | INACTIVE | FUNCTIONAL | Same as Basic Shape Generator. | D17 | test_shape_generator_categories_create_piece |
| Garment Shape Generator | INACTIVE | FUNCTIONAL | Same. | D17 | test_shape_generator_categories_create_piece |
| Measurement-Based Shape Generator | INACTIVE | FUNCTIONAL | Same. | D17 | test_shape_generator_categories_create_piece |
| Curve & Contour Generator | INACTIVE | FUNCTIONAL | Same. | D17 | test_shape_generator_categories_create_piece |
| Custom Shape Generator | INACTIVE | FUNCTIONAL | Same. | D17 | test_shape_generator_categories_create_piece |
| Shape Library | INACTIVE | FUNCTIONAL | Same. | D17 | test_shape_generator_categories_create_piece |
| Draft Block (Rect) | FUNCTIONAL | FUNCTIONAL | - | - | audit: dialog opens |
| Draft Line (dX/dY) | NOT_IMPLEMENTED | NOT_IMPLEMENTED | Mode is set but ShapeGen2026Controller.eventFilter has no handling for DRAFT_LINE; clicks do nothing. Was also left running after ESC (fixed). | D03 | audit: no geometry change; R-05 |
| Drag Line to Curve | NOT_IMPLEMENTED | NOT_IMPLEMENTED | Same: CURVE_DRAG has no event handling. | D03 | R-05 |
| Trim Line | NOT_IMPLEMENTED | NOT_IMPLEMENTED | Same: TRIM_LINE has no event handling. | D03 | R-05 |
| Extend to Line | NOT_IMPLEMENTED | NOT_IMPLEMENTED | Same: EXTEND_LINE has no event handling. | D03 | R-05 |
| Build Piece (Extract) | PARTIALLY_FUNCTIONAL | FUNCTIONAL | Right-click "create" was swallowed as "exit tool" by the right-click controller once it re-installed itself on top (1.5 s after start); double-click / Enter still worked. | D31 | test_build_piece_extract_face |
| Line Symmetry | INACTIVE | FUNCTIONAL | Dead: the click handler was called with the wrong signature and the activation flag was never set. | D18, D07 | test_line_symmetry_two_clicks |
| Delete Shape / Line | NOT_IMPLEMENTED | FUNCTIONAL | No handler existed. Now deletes the selected internal line, otherwise the selected shape (undoable), re-using the existing delete behaviours. | D19 | test_delete_shape_or_line |

## Per-tool checks performed (directive Phase 5)

For every Sub Tool the audit verified: toolbar connection (real QToolButton click or overflow action), mouse press/release on the canvas, ESC cancel, exceptions, document change and undo entry count, active engines after activation and after ESC, cursor and temporary properties box. Keyboard shortcuts and menus are covered by test_F2; undo/redo by test_E3; save/reopen by test_E1/E2; compatibility with other tools by tests A2, A9 and D2.
