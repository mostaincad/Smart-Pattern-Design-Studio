# Build Piece (Extract) — 2026 Industrial CAD Engineering Prompt & Specification

Role: Senior CAD / Apparel Pattern Engineering Software Architect (Python 3.11 + PySide6).
Project: Smart Pattern Design Studio (2026 Industrial CAD Standard).
Target Module: Shape Generator -> Build Piece (Extract) (`Tools/Shape_Generator/sub_tools/ShapeGen_2026_Studio/module.py`).

## Objective
Implement a modern, 2026-standard interactive "Build Piece (Extract)" engine that converts selected sub-regions of a drafted block pattern into an independent, production-ready pattern piece while preserving all interior construction lines, curves, seam allowances, and grainline metadata.

## Core Functional Requirements
1. **Exact Planar Face & Bezier Curve Detection:**
   - Subdivide both outer contour cubic Bezier curves and curved internal lines (`ctrl_x, ctrl_y, ctrl2_x, ctrl2_y`) into high-resolution chord segments (20–24 steps) so closed-region detection accurately follows curved armholes, necklines, and style lines rather than straight chords.
   - Build a planar half-edge graph with vertex snapping (`<= 0.45 mm`) to extract the tightest enclosing closed polygon under the cursor.

2. **Interactive Multi-Region Selection & Visual Feedback:**
   - **Ribbon Activation:** Highlight the active "Build Piece (Extract)" button in crisp blue (`#DBEAFE` fill, `#2563EB` border) and set the viewport cursor to `CrossCursor`.
   - **Live Hover Preview:** On `MouseMove`, render a translucent sky-cyan polygon preview (`#38BDF8`, alpha 105) over the closed region directly beneath the cursor.
   - **Multi-Part Toggle (`Left-Click` or `Shift + Left-Click`):** Clicking a closed region locks it in deep cyan-teal (`#0E7490`, alpha 175). Clicking an already-selected region toggles/removes it cleanly without deleting C++ scene objects twice.
   - **Instant Build Confirmation (`Right-Click` or `Enter`):** Suppress default canvas zoom-out/context-menu behavior during `BUILD_PIECE` mode. On `Right-Click`, immediately open a clean "New Pattern Piece Name" input dialog.

3. **Full Pattern Extraction & Preservation:**
   - Merge all selected adjacent regions into a single outer contour via directed half-edge cancellation while retaining shared interior seam lines as internal lines.
   - Decimate dense curve-sampled vertices (`< 1.8 mm` / `< 2.0°` collinear threshold) while marking sharp corners (`>= 28°`) as Grade Points (`*`) and smooth segments as curve points.
   - Transfer all internal lines and cubic Bezier curves falling inside or across the extracted boundary into `new_piece.internal_lines` (translated to the new piece's local coordinates).
   - Inherit the source block's `seam_allowance_mm`, generate a centered horizontal grainline axis, push an Undo state, and render the extracted piece cleanly below the source block.

## Constraints
- Zero regression to existing tabs (`Pattern Management`, `Geometry Editing`, `Drafting Tools`, `Garment Construction`, `Pattern Grading`, `Measurement & Verification`).
- Keep free Bezier tangent handles isolated strictly to `Geometry Editing` and `Shape Generator` tabs.
- Validate all modified Python files with `ast.parse()` before execution.