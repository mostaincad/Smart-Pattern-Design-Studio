# MOUSE CURSOR REPORT

Smart Pattern Design Studio — 2026-12 zero-regression upgrade
Date: 2026-12-13  |  Project root: C:\Users\Mostain\SmartPatternDesignStudio  |  Backup: _backups/pre_upgrade_20261213_1830
Evidence base: automated runs on PySide6 6.12.1 / Python 3.13 (Qt offscreen platform).

## Cursor authority

ui/tool_cursor_manager.py (ToolCursorManager) is the single place that decides the canvas pointer:

| Tool state | Pointer |
|---|---|
| Neutral selection tool (Select Pattern, Select & Drag Point) or no tool | Normal arrow |
| Any other active tool | Transparent precision crosshair (white halo + tool colour, 3 px gap, 1 px centre dot) with the tool's own toolbar icon in the lower-right quadrant |
| After deactivation / cancel / completion | Normal arrow restored; no tool cursor left behind |

* Colours re-use TOOL_UNIFORMS from ui/dynamic_tool_cursor_2026.py; other tools use #1D4ED8.
* The cursor pixmap is rendered at the screen's devicePixelRatio (32 logical px; 40/48/64 device px at 125/150/200 %), so it is crisp on scaled Windows displays.
* Hotspot (16,16) in device-independent pixels = the crosshair centre at every scale (no offset).
* Background fully transparent (alpha 0 outside the glyph).
* No duplicate cursor: the master engine re-asserts its cursor on every mouse move; it is now given the same QCursor object.
* No flicker / no permanent state: temporary pointers (middle-button pan, handle drag, engine resets) are replaced by the active tool's pointer after the gesture (mouse release / enter), never during a drag.
* The existing floating tool badge (master engine) is still shown for the interactive tools it knows.

## Coordinate accuracy

* Screen-to-document: CADCanvas.scene_pos_f() maps the exact floating-point mouse position through the inverted viewport transform (zoom, pan and scroll included). The status-bar X/Y uses it (D25).
* Zoom: zoom_factor now follows the real view transform after every scale()/fitInView(), so pick and snap tolerances in scene units stay correct after F3/F4/F5, zoom-window and fit (D24).
* Device pixel ratio: Qt delivers logical coordinates; the mapping above is DPR-independent.
* Middle-button panning restored (D07).

## Evidence

| Test | Checks |
|---|---|
| test_C1_tool_cursor_transparent_hotspot_and_restore | Draw tool -> bitmap cursor, hotspot (16,16), alpha channel, transparent corner; selection -> arrow; different tools -> different cursors; ESC -> arrow |
| test_C2_high_dpi_cursor | DPR 1.0/1.25/1.5/2.0: pixmap DPR and size, hotspot, opaque crosshair centre at the hotspot |
| test_C3_cursor_survives_engine_reassert_and_pan | Master engine mouse-move re-assert and middle-button pan keep the tool cursor |
| test_A5 (8 tools) | Arrow restored after ESC |
| test_status_coordinates_subpixel | Sub-pixel mapping equals the inverted viewport transform |

Limit: tests run on the Qt offscreen platform (DPR 1). The high-DPI rendering is verified on the cursor objects; a visual check on a physical 150 %/200 % Windows display is listed in REMAINING_ISSUES (R-09).
