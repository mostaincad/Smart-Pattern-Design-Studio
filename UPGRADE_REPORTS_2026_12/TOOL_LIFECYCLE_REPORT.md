# TOOL LIFECYCLE REPORT

Smart Pattern Design Studio — 2026-12 zero-regression upgrade
Date: 2026-12-13  |  Project root: C:\Users\Mostain\SmartPatternDesignStudio  |  Backup: _backups/pre_upgrade_20261213_1830
Evidence base: automated runs on PySide6 6.12.1 / Python 3.13 (Qt offscreen platform).

## Design

core/tool_lifecycle_manager.py adds ToolLifecycleManager, attached last in main.build_main_window() so it wraps every add-on hook. It orchestrates the existing engines instead of replacing them, and re-uses their own reset code (ui.subtool_temp_props.reset_all_active_subtools).

### API

| Method | Behaviour |
|---|---|
| activate_tool(tool_id) | Entry point for toolbar, overflow menu, right-click menu and programmatic calls. Clicking the active tool again cancels it. |
| switch_tool(tool_id) | Deactivates the current tool, then dispatches the new one to exactly one implementation. |
| deactivate_tool(tool_id) | Cancels the tool if it is the active one. |
| deactivate_current_tool(reason) | Releases every engine state, preview item, temporary property panel and cursor; active_tool_id becomes None. |
| cancel_active_tool(reason) | deactivate + return to the Main Tool's neutral tool (Select Pattern, or Select & Drag Point in Geometry Editing). |
| get_active_tool() | The single authoritative active_tool_id. |
| switch_main_tool(group) | Deactivates the tool, runs the (add-on wrapped) _update_toolbar, enters the group's default tool, syncs the left panel. |
| complete_active_tool(reason) | Used when a one-shot tool finishes or an interactive engine finishes by itself. |
| active_engine_states() / active_interactive_tool_count() | Introspection used by the invariant check and the tests. |

### Invariant

ACTIVE_INTERACTIVE_TOOL_COUNT <= 1 is checked after every activation, cancel, completion, main-tool switch and canvas interaction. Every engine that holds interactive state reports the tool that owns it; more than one owner, or an owner different from active_tool_id, is recorded in invariant_violations.

Result: invariant_violations after the full audit of all 95 tools and after the whole test suite = 0.

### Single implementation per tool (ownership)

| Owner | Tools |
|---|---|
| Master GC engine | Add Dart, Add Drill Hole, Add Hem Allowance, Add Internal Line, Add Multiple Notches, Add Pleat (Knife/Box), Align Grain H, Align Grain V, Corner Notch, Create Dart, Create Distance Notch, Create Percent Notch, Define Symmetry Axis, Delete Notch, Edge Seam Allowance, Fold / Unfold, Set Fold Line, Slash & Spread, Symmetric Piece (Fold), Symmetric Piece Fold, Text Line, Unfold Symmetric Piece, Uniform Seam Allowance |
| Gemini_Batch2 unified_dispatch | Fabric Shrinkage, Seam Walk |
| Gemini X9 grading add-on | its own toolbar actions; the manager records them and releases any previous tool |
| MainWindow._run_cmd chain (incl. ShapeGen, cad_event_fix wrappers) | all other tools |

The master engine's own toolbar-button hook and Gemini_Batch2's toolbar hook now defer to the manager when it is attached (their original behaviour is kept when it is not).

### Deactivation steps (every switch, cancel and completion)

1. Legacy reset: grain/symmetry controller, master engine (mode, points, rubber bands, badge), drafting filter (points, previews), curve handles, interline and temporary boxes, measuring points, canvas temporary points and mode.
2. Engines the legacy reset did not know: ShapeGen tool and previews, geometry-filter box/handle drag, canvas box-select and parallel previews, rubber band and snap markers, zoom-window mode, Line Symmetry state.
3. active_command back to the neutral tool, properties back to the Main Tool, normal pointer.

### Cancel / completion policy

| Trigger | Result |
|---|---|
| ESC (no dialog or popup open, focus in the main window) | cancel_active_tool |
| Clicking the active tool button again | cancel_active_tool |
| Right-click "Exit" / right-click while a tool runs | legacy exit + cancel_active_tool |
| "Exit Tool (ESC)" button of the temporary properties box | legacy exit + cancel_active_tool |
| Another Sub Tool or Main Tool | deactivate, then start the new one |
| One-shot tool finished (no interactive state, no editable temporary properties) | complete_active_tool |
| Interactive engine finished by itself (e.g. grain axis placed, measurement taken) | complete_active_tool after the mouse release |
| "Finish Drawing" while a draw tool runs | closes the drawing, then completes the draw tool |
| Application quit | shutdown(): all window-owned application/viewport filters removed |

### Shortcut conflicts resolved

* F3: 2 QShortcut objects -> kept 1, disabled 1
* F4: 3 QShortcut objects -> kept 1, disabled 2
* F5: 3 QShortcut objects -> kept 1, disabled 2

## Evidence

| Test | What it proves |
|---|---|
| test_A1_switch_tool_deactivates_previous | Draw Line -> Parallel: points and preview items released, exactly one active tool |
| test_A2 (8 pairs across 6 engines) | Switching between tools of different engines leaves only the new tool's engine active |
| test_A3_toolbar_overflow_path_same_as_button | Overflow menu and button run the same implementation |
| test_A4_reclick_active_tool_cancels | Re-click policy |
| test_A5_escape_terminates_tool (8 tools) | ESC releases engine state, temporary properties and cursor |
| test_A6_right_click_exit_and_exit_button | Both exit paths synchronise the manager |
| test_A7_main_tool_switch_releases_tool | Main Tool change releases the Sub Tool, left panel in sync |
| test_A8_api_surface | All required API functions |
| test_A9_invariant_over_every_toolbar_tool | All 95 tools clicked in sequence: count <= 1 at every step, no violations |
| test_A10_single_dispatch_no_double_execution | Slash & Spread applied once, one Uniform SA dialog, one Align Grain undo entry, one Intersection Notch message |

GUI audit: tools still running after ESC 17 (original) -> 0 (upgraded).
