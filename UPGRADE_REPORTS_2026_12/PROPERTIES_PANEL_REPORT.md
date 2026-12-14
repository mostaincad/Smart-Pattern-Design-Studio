# PROPERTIES PANEL REPORT

Smart Pattern Design Studio — 2026-12 zero-regression upgrade
Date: 2026-12-13  |  Project root: C:\Users\Mostain\SmartPatternDesignStudio  |  Backup: _backups/pre_upgrade_20261213_1830
Evidence base: automated runs on PySide6 6.12.1 / Python 3.13 (Qt offscreen platform).

## Ownership model

ui/properties_context_manager.py (PropertiesContextManager, owned by the lifecycle manager) records who owns the Properties Panel: ('main', <Main Tool>) or ('sub', <Sub Tool>). An 'Active Tool Context' header at the top of the panel shows the owner, its state and a hint. Existing widgets are re-used: RightPropertiesPanel (piece / point-curve / notch pages), SubToolTemporaryPropertiesBox (temporary Sub Tool fields), the Grain & Symmetry box and the Interline box. Titles come from ToolModeController.MODE_CONTEXT_LABELS.

| Directive requirement | Implementation | Test |
|---|---|---|
| 1. Inactive Main Tool shows its default properties | show_main(group, active=False) after cancel / completion: header "Main Tool ready", piece page (or point/curve page for Geometry Editing) | test_B1, test_B2 |
| 2. Activated Main Tool shows its main properties | switch_main_tool -> show_main(group, active=True) | test_B3 |
| 3. Sub Tool shows temporary properties | show_sub(tool): temporary box with the tool's fields, header "Sub Tool active - temporary properties" | test_B1 |
| 4. Sub Tool completed / cancelled / deactivated restores Main Tool properties | restore_main() inside every deactivation path | test_B1 (ESC), test_B2 (completion), test_A6 (exit paths) |
| 5. Main Tool switch updates immediately, no stale or mixed properties | All Sub Tool panels hidden before the new Main Tool's page is shown | test_B3 |
| 6. Temporary values never overwrite the document without confirmation | Values live only in the temporary widgets; written only by its Apply button (with an undo step); hiding/switching/ESC never applies them | test_B4 |

## Temporary properties per Sub Tool

The fields shown for each Sub Tool are listed in COMPLETE_TOOL_INVENTORY.md (column 'Temporary properties'). Tools whose temporary box offers editable values (e.g. Rotate Piece, Uniform Seam Allowance, Draw Rectangle) stay the active property-driven Sub Tool until they are completed or cancelled; one-shot tools complete immediately and return to the Main Tool properties.

## Repairs in this area

* Notch type from the temporary box was passed as a list (`split()` without index) -> fixed (D08).
* Pattern Grading keeps its own X9 grading docks: the original hides the right panel for that Main Tool; this is unchanged.
