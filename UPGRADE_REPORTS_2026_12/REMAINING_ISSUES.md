# REMAINING ISSUES

Smart Pattern Design Studio — 2026-12 zero-regression upgrade
Date: 2026-12-13  |  Project root: C:\Users\Mostain\SmartPatternDesignStudio  |  Backup: _backups/pre_upgrade_20261213_1830
Evidence base: automated runs on PySide6 6.12.1 / Python 3.13 (Qt offscreen platform).

Items that were found but deliberately not changed, with the reason. None of them was introduced by the upgrade.

| ID | Issue | Why not changed / risk | Suggested next step |
|---|---|---|---|
| R-01 | Gemini_Audit_Implementation package is not in the delivered project (Piece Tool GUI integration, Measure & Check: Assembly Pieces, Marry Pieces, Walking Pieces). | Code not available. The application now starts without it and reports it. | Copy the package into the project root; it is attached automatically on next start. |
| R-02 | Draft Line (dX/dY), Drag Line to Curve, Trim Line, Extend to Line: the ShapeGen controller sets the mode but has no event handling for these modes. | Implementing new geometry would be speculative and outside "repair"; the tools now activate/cancel cleanly and show their state. | Specify the intended interaction (Gemini/Modaris reference) and implement in ShapeGen2026Controller.eventFilter. |
| R-03 | Per-edge seam allowance / hem allowance (edge_sa_overrides) is stored and saved but not used by the cut-contour generator (core/seam_engine.generate_cut_contour). | Changing the cut contour alters production geometry (directive rule 4); needs an approved specification. | Extend generate_cut_contour to honour per-edge offsets, with geometry tests. |
| R-04 | Dormant modules with import errors: ui/central_dispatcher_addon.py (missing sub-tool package), ui/modaris_dialog.py (missing function add_parallel_internal_line). | Not attached by the application; fixing would require writing missing code. | Remove from the build or supply the missing pieces. |
| R-05 | Add Multiple Notches: the distance-list variant in MainWindow._run_cmd no longer fires in addition to the interactive evenly-spaced variant (it was a second implementation of the same click). Create Dart: the dialog variant of Gemini_Batch2 likewise. Both code paths are kept; numeric dart creation stays available through the temporary properties Apply. | One implementation per click is required; both variants are kept in code. | Decide which UX is preferred; if both are wanted, expose the second as its own toolbar action. |
| R-06 | Legacy Pattern Grading names (Edit Grade Table, Show/Hide Graded Sizes, Copy Grading) still appear in the right-click tool menu but have no handler; "Grading Table" imports Tools.Grading.sub_tools.Grade_Table, which does not exist. | The toolbar uses the X9 grading actions; removing menu entries is not allowed. | Map these names to the X9 actions or remove them from SUBTOOLS with approval. |
| R-07 | The seven Main Tool menus in the menu bar (and Help) are empty in the original. | No actions existed to put there; adding menus is UI redesign. | Populate from the toolbar actions if desired (route through ToolLifecycleManager.activate_tool). |
| R-08 | 4 pre-existing scaffold tests fail identically before and after (get_metadata missing in Import_DXF / Save_Project modules; isolated flag False in Set_Fold_Line / Symmetric_Piece_Fold). | Metadata only; no functional effect. | Align the scaffold tests with the modules. |
| R-09 | Visual cursor check on a physical high-DPI Windows display not possible in this environment. | Verified on cursor objects at DPR 1.0-2.0 only. | Open the app at 150 %/200 % scaling and confirm crosshair sharpness and hotspot. |
| R-10 | Pattern Grading actions (X9 add-on) classified NOT_VERIFIED: they run without error, but grading results were not verified numerically. | Needs graded reference documents. | Add grading fixtures (size set + rules) and expected coordinates. |
| R-11 | The Grain & Symmetry controller selects the grainline/internal line on a click while a neutral tool is active; a click on the grainline therefore selects it instead of starting a piece drag. | Existing design, unchanged. | Product decision. |
| R-12 | Several add-ons still re-install their filters on top 0.4-1.5 s after start. The lifecycle manager orchestrates them, but filter order remains timing-based. | Rewriting the add-on architecture is outside scope (rule 3). | Migrate engines to register with ToolLifecycleManager instead of installing filters directly. |
| R-13 | Two shadowed duplicate method definitions remain in canvas/cad_canvas.py (renamed _legacy_*_v1) and a dead "elif False" block in MainWindow._run_cmd (Edit Parallel) that still contains a lost-subscript bug. | Unreachable code kept to avoid removing anything. | Delete after review. |

## Stage 2 update (2026-12-14)

Status of the stage-1 items:

| ID | Status after stage 2 |
|---|---|
| R-01 | Partly resolved: Assembly Pieces and Marry Pieces now have a native implementation (ENGINEERING INTERPRETATION). Walking Pieces and the Piece Tool GUI integration still need the Gemini_Audit_Implementation package. |
| R-02 | Resolved: Draft Line, Drag Line to Curve, Trim Line and Extend to Line implemented (ENGINEERING INTERPRETATION). |
| R-03 | Resolved: per-edge seam / hem allowance is used by the cut contour. Uniform allowance output is unchanged. |
| R-08 | Unchanged. Correction: the whole-project run shows 3 collection errors, not 2. The third is a pytest basename collision (Flip_Horizontal/test_module.py vs Align_Grain_Axis/test_module.py, neither has `__init__.py`). It is identical on the stage-1 baseline. |
| R-10 | Resolved: the 10 Pattern Grading actions were verified numerically, and 6 defects were fixed (S2-18 to S2-23). |
| Others | Unchanged. |

New items found in stage 2 (not changed, with the reason):

| ID | Issue | Why not changed | Suggested next step |
|---|---|---|---|
| R-14 | The AAMA DXF exporter (File > Export > DXF / AAMA) writes the **seam** contour on layer 1 (AAMA cut boundary) and no sew line (layer 14). When the seam allowance is above 0 the cut line is not exported. | It changes production output and needs your approval and a reference file from the cutting room / CAD importer. | Confirm the expected layer content, then export the cut contour on layer 1 and the seam on layer 14. |
| R-15 | Picking in Geometry Editing ignores piece rotation (`rotation_deg` is a display rotation), so points of a rotated piece are picked at their unrotated position. | Pre-existing. A fix touches every pick routine. | Convert scene to local coordinates with the piece transform in GeometryEditingViewportFilter. |
| R-16 | While a point is dragged only the handle moves. The contour follows on release. | Pre-existing design. | Live re-shaping during the drag, if wanted. |
| R-17 | Set Segment Length and some other Geometry tools open a dialog on click while the floating sub-tool box is also shown (two ways to enter the value). | Pre-existing. Both work, and the box now shows the selected value. | Product decision: keep one. |
| R-18 | Rotate Grading uses the Qt screen convention (positive angle = clockwise on screen). | The Gemini convention is not documented in the material provided. | Confirm the sign with a Gemini reference. |
| R-19 | The legacy "Add V-Notch" command (MainWindow) still uses a fixed 5 mm depth. The notch tools use the new default setting (6 mm, as before). | Kept to avoid changing that command's output. | Switch it to the setting if wanted. |
| R-20 | The running build in your screenshots differs from the uploaded zip (for example, the Seam Allowance layer checkbox exists there but not in the zip). Stage 2 is built on the uploaded zip plus stage 1. | Source of the running build not provided. | Compare the two builds before replacing files. |
| R-21 | Visual check on a physical Windows display (colours, HiDPI cursor, dialog layout) was not possible here. | No display: NOT VERIFIED. | Open the app and check the Geometry Editing highlights and the Editor Settings tabs. |
| R-22 | Excluded by your scope: Digitize, MTM, Parametrical Design. | Out of scope. | - |
