# STAGE 2 IMPLEMENTATION REPORT

Smart Pattern Design Studio, stage 2 direct implementation (MASTER DIRECT IMPLEMENTATION PROMPT)
Date: 2026-12-14  |  Baseline: SmartPatternDesignStudio_Upgraded_2026_12 (stage 1)  |  Backup: `_backups/pre_upgrade2_20261214_0945/`
Evidence base: automated GUI runs (PySide6 6.12.1 / Python 3.13, Qt offscreen platform). Every tool listed as FUNCTIONAL was driven through the real window, and the resulting document data was checked numerically.

Evidence labels used below:
* **AUTOMATED VERIFIED**: driven through the GUI in a test, with the result data asserted.
* **ENGINEERING INTERPRETATION**: the behaviour follows standard 2D pattern-CAD practice. It was not taken from Gemini documentation, and no undocumented Gemini behaviour is claimed.
* **NOT VERIFIED**: not checkable in this environment.

The stage-1 repairs D01–D32 are unchanged. No toolbar button, menu entry, shortcut or property control was removed.

## 1. Defects found and fixed in stage 2

| ID | Area | Defect (before) | Fix | Evidence |
|---|---|---|---|---|
| S2-01 | Undo | Properties-panel edits (move to / by, section length, point type, notch, piece props) and point / curve-handle drags pushed the undo entry **after** the change, so Undo restored the changed state (undo did nothing). | Snapshot taken when the edit starts (`edit_started` / `edit_about_to_start` signals) and committed only if the document actually changed. | AUTOMATED VERIFIED (test_move_point_to_and_undo, test_drag_point_undo_restores_original, test_section_length_edit, test_point_type_radio_changes_data_with_undo) |
| S2-02 | Geometry | Point-type radios (main / geom / curve) changed nothing until "Move point" was pressed. | Applying a type changes the selected point(s) immediately, with undo. | AUTOMATED VERIFIED |
| S2-03 | Geometry | Invalid input in X / Y / dX / dY / dL silently became 0, so the point jumped to the origin. | Strict parsing: decimal comma accepted, values must be finite and at most 100 m. Invalid input gets a red field and a status-bar message, and nothing is changed. | AUTOMATED VERIFIED |
| S2-04 | Geometry | Section length showed the chord (wrong on curves) and was read-only. | Shows the arc length. It can now be edited: Enter sets the length (lines: `set_segment_length`; curves: `modify_curve_length_exact`). Values of 0 or less are rejected. | AUTOMATED VERIFIED |
| S2-05 | Geometry | Tangent angles were computed from the neighbouring points, ignoring the Bezier handles. | They now use the handles on curved sections (Y up, 0–360°). | Code review + panel test |
| S2-06 | Geometry | Loading a piece into the panel fired the "Symmetric (half)" checkbox, which could fold or unfold the piece. | Signal ignored while a piece is being loaded. | AUTOMATED VERIFIED (whole suite, geometry fingerprints) |
| S2-07 | Layers | The canvas honoured a `seam_allowance` layer but there was no control for it (it is visible in the user's running build but not in the uploaded zip). | "Seam Allowance" checkbox added as the first entry of **Layers Visibility**. | AUTOMATED VERIFIED (test_seam_allowance_layer_hides_cut_contour_only) |
| S2-08 | Layers / selection | Hidden points and hidden contour lines could still be picked. | Points are not pickable while "Grade / Curve Points" is off. Sections are not pickable while both contour layers are off. Box select ignores hidden points. | AUTOMATED VERIFIED |
| S2-09 | Selection | Pick tolerances were fixed in mm: too large when zoomed in, too small when zoomed out. | Tolerances are given in screen pixels and divided by the zoom. Values at 100 % zoom are unchanged. | AUTOMATED VERIFIED (test_pick_tolerance_is_zoom_independent) |
| S2-10 | Selection | A click on an empty area did not deselect. Internal-line clicks did not clear the point / section selection. | Click order: point, then section, then internal line, then empty (clears and shows "Selection cleared."). Shift adds or removes points. | AUTOMATED VERIFIED |
| S2-11 | Visualisation | A selected straight internal line was green, and the selected piece was not distinguishable. | Selected straight section / internal line: **red**. Selected curve section / curved internal line: **magenta** (distinct). Selected piece: blue contour outline. Display only, no geometry change. | AUTOMATED VERIFIED (red / magenta items asserted) |
| S2-12 | Point drag | **A point could not be dragged.** The press selected the point, and the selection re-rendered the scene (`scene.clear`), which deleted the handle that was grabbing the mouse. | Selection is reported on release. The drag moves the point, or the whole multi-selection when dragging a selected member. | AUTOMATED VERIFIED |
| S2-13 | Selection | The handle hit-test used scene coordinates. Handles ignore the zoom transform, so a click several mm away "hit" a handle when zoomed in and fell through to box-select. | The hit-test now uses view coordinates. | AUTOMATED VERIFIED |
| S2-14 | Selection | A click on a bulging curve section measured the distance to its chord and missed the curve. | The distance is measured to the Bezier curve. | AUTOMATED VERIFIED (test_geom_curve_section_distinct_highlight) |
| S2-15 | Sub-tool box | The floating properties box showed fixed defaults (for example 10 for Set Segment Length) instead of the selected object. | Refreshes from the selection on every point / section / piece / line selection. Display only. | AUTOMATED VERIFIED |
| S2-16 | Seam / hem allowance | Edge Seam Allowance and Add Hem Allowance stored per-edge values that the cut-contour generator ignored. | New `generate_cut_contour_per_edge`: per-edge offsets, mitre / bevel corners, round only when both allowances are equal. It is used only when an edge differs from the piece allowance, so a uniform allowance gives byte-identical output. | AUTOMATED VERIFIED (bottom hem 25 mm gives a cut line at y = 275; undo restores 260) |
| S2-17 | Shape Generator | Draft Line (dX/dY), Drag Line to Curve, Trim Line and Extend to Line set a mode but had no event handling (did nothing). | Implemented (see section 2). Undo, ESC and the single-active-tool rule apply. | AUTOMATED VERIFIED, ENGINEERING INTERPRETATION |
| S2-18 | Grading | Right-click "Temporary Align" / "Permanent Align" crashed with a TypeError (negating a `[dx, dy]` list). | Component-wise arithmetic. | Code fix. Same logic verified through the Alignment dialog. |
| S2-19 | Grading | Temporary Alignment was stored on the piece but never drawn. | The graded nest is drawn shifted. Grading data is not changed. | AUTOMATED VERIFIED |
| S2-20 | Grading | "Grade Notches & Internals" toggled a flag that nothing used. | Graded notches and internal lines are drawn per size: delta interpolated along the nearest contour edge. | AUTOMATED VERIFIED (numeric), ENGINEERING INTERPRETATION |
| S2-21 | Grading undo | Ctrl+Z in Pattern Grading used a private grading-only stack. Toolbar grading actions (Cancel model grading, Rotate, Align, Modify One Size, Auto-Grade, Update Size Indexes) pushed the document stack and could not be undone with Ctrl+Z, and the two histories ran out of order. | One history: every grading change goes on the document undo stack. Ctrl+Z / Ctrl+Y in grading use it. | AUTOMATED VERIFIED |
| S2-22 | Grading | Rotate / Align / Auto-Grade with nothing selected silently changed point 0. | They require a selection and show a status message. | AUTOMATED VERIFIED |
| S2-23 | Grading | Update Size Indexes renamed the base size before normalising points (stray zero entry). Assigned-size markers kept the old names. | Points are normalised with the old names first, and all keys and markers are remapped. | AUTOMATED VERIFIED |
| S2-24 | Measurement | Assembly Pieces / Marry Pieces did nothing without the optional Gemini_Audit_Implementation add-on. | Native implementation (`ui/assembly_marry_native.py`, section 2). The add-on keeps priority when installed. | AUTOMATED VERIFIED, ENGINEERING INTERPRETATION |
| S2-25 | Settings | Editor Settings: only unit, grid step and background were applied. Nothing was stored, and most fields were decorative. | `core/app_settings.py`: validated, persisted (INI), restored at start-up and wired into the editor (section 3). | AUTOMATED VERIFIED |
| S2-26 | Set Segment Length | The click dialog proposed the chord on curves, and accepting it applied a straight-line length change. | Proposes the arc length. Curves use `modify_curve_length_exact`. An unchanged value creates no undo entry. | Code fix + suite |
| S2-27 | Shape Generator | Shutdown could raise RuntimeError (filter called after the canvas was deleted). | Guarded. | Clean exits in all runs |
| S2-28 | Grading | "Display / Hide graded sizes" and the global "Show/Hide Grading" toggle were not in step. | Synchronised. | Code fix |
| S2-29 | Shape Generator | Deprecated `QMouseEvent.pos()`. | `position().toPoint()`. | Warning gone |

## 2. Tools implemented or activated in stage 2

All entries in this section are **ENGINEERING INTERPRETATION**. The geometric result is AUTOMATED VERIFIED.

* **Draft Line (dX/dY)**: click the start point, then the end point (snaps to contour points and line ends). A dialog prefilled with dX / dY (current unit, Y up) creates the line. Cancel creates nothing.
* **Drag Line to Curve**: press on a straight internal line or contour section and drag. On release the section becomes a cubic Bezier passing through the release point at t = 0.5.
* **Trim Line**: click the part of a straight internal line to remove. It is cut at the nearest intersections on each side (other internal lines and the contour). The middle of a line splits it into two.
* **Extend to Line**: click near the end to extend, then the target internal line or contour section. The line is extended to the intersection.
* **Assembly Pieces**: fixed seam, then moving seam. The second piece is rotated and placed so that the seams lie as sewn (the end of B meets the start of A). Reports both seam lengths, the difference and the notch positions. Contour geometry is never changed.
* **Marry Pieces**: as Assembly, but start-to-start in the same direction (stacked comparison).
* **Grade Notches & Internals**, **Temporary Alignment display**: see S2-19 and S2-20.

## 3. Settings verified (Editor Settings dialog: Accept / Apply / Cancel / Reset to Defaults)

| Setting | Effect in the editor | Persisted and restored | Validation |
|---|---|---|---|
| Measurement unit | unit combo / all fields | yes (also when changed from the toolbar) | cm / mm / inch |
| Grid step | canvas grid | yes | 1–200 mm |
| Show grid | canvas grid + View > Toggle Grid state | yes (also from the menu) | bool |
| Pick / snap tolerance | all pick distances (geometry, Shape Generator, Assembly) | yes | 50–300 % |
| Background colour | canvas background | yes | #RRGGBB |
| Default seam allowance / corner finish | new pieces: Draw Rectangle, Draw Line/Polygon, Draft Block, Trace. Existing pieces unchanged. | yes | 0–100 cm; mitre / bevel / round |
| Default notch depth | notches from Distance / Percent / Corner / Multiple / Intersection notch and pleat notches | yes | 1–30 mm |
| Automatic backup + minutes | timer writes a rolling copy `<project folder>/autosave/autosave_<name>.spd` (overwritten, only when the project changed; the user's file is never touched) | yes | 1–120 min |
| Default project folder | start folder of Open / Save .SPD | yes | must not be a file |
| Export piece name & code / grainline & notches | File > Export > DXF / AAMA and "Export AAMA DXF" | yes | bool |
| Layers visibility (6 layers) | canvas and the Layers Visibility checkboxes | yes (also from the panel) | bool |
| Project Info (buyer / style) | project data (saved with the .SPD) | with the project | text |
| DXF format; DXF layer numbers | shown read-only: the exporter has no format choice here, and the AAMA layer table is fixed. The values shown are the ones actually written (Piece Text is layer 8; 15 was shown before). | n/a | n/a |
| Keyboard shortcuts | read-only list of the shortcuts that exist (adds Save As, Esc, F3, F4, F5) | n/a | n/a |

Invalid stored values fall back to their defaults and are reported in the status bar. One invalid field blocks Apply, and nothing is changed. Settings file: `<user config>/SmartPatternDesignStudio/spd_settings.ini`. The `SPD_SETTINGS_FILE` environment variable overrides it, and the tests use a temporary file.

## 4. Tests

| Run | Result |
|---|---|
| `tests/` (stage-1 suites 41 + 48, legacy 11, **new stage-2 suite 64**) | **164 passed**, 0 failed |
| Whole project (`pytest --continue-on-collection-errors`) | 250 passed, 2 failed, 3 errors. The same 2 failures + 3 collection errors occur on the unmodified stage-1 baseline (186 passed there). They are pre-existing scaffold metadata tests and a test-module basename collision (R-08). |
| GUI audit of every Sub Tool (`tests/tool_audit.py`) | 95 tools: 0 activation / click / ESC exceptions, 0 tools left running, start-up errors 0 |
| Start-up check (`tests/startup_check.py`) | STARTUP_OK, exit code 0 |
| Syntax (compileall) | 0 errors |
| Line endings / BOM of changed files | identical to the stage-1 originals (CRLF/BOM files kept as such) |

The stage-2 suite covers: Geometry selection (click, Shift multi-select, deselect, section, curve), highlight colours, point types, Move to / by / dL, invalid input, section length, Select all geom, drag and undo, every layer toggle (no geometry change), hidden layers not selectable, zoom-independent tolerance, temporary box refresh, the four Shape Generator tools (+ snapping, ESC, cancel, single active tool), per-edge seam / hem allowance, all 10 Pattern Grading actions (numeric), Assembly / Marry, and settings (apply, persistence, restart, invalid values, cancel / reset, auto-backup, DXF options).

## 5. Files changed in stage 2

New: `core/app_settings.py`, `ui/assembly_marry_native.py`, `tests/test_upgrade_2026_stage2.py`.
Changed (18): `main.py`, `ui/main_window.py`, `ui/properties_panel.py`, `canvas/cad_canvas.py`, `ui/subtool_temp_props.py`, `core/tool_lifecycle_manager.py`, `core/seam_engine.py`, `models/project.py`, `ui/dialogs.py`, `ui/master_gc_interceptor.py`, `ui/cad_event_fix.py`, `ui/cad_drafting_addon.py`, `Tools/Shape_Generator/sub_tools/ShapeGen_2026_Studio/module.py`, `Tools/Grading/sub_tools/Gemini_X9_Exact_Grading/module.py`, `Tools/Grading/sub_tools/Pro_Grading_Rules_And_Alignment/module.py`, `Tools/Pattern_Management/sub_tools/Export_AAMA_DXF/module.py`, `tests/gui_harness.py`, `tests/test_upgrade_2026_tools.py`.
SHA256 before / after for each file: `SHA256_CHANGE_MANIFEST_STAGE2.txt`.
