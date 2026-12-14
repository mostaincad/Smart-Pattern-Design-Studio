# COMPLETE TOOL INVENTORY

Smart Pattern Design Studio — 2026-12 zero-regression upgrade
Date: 2026-12-13  |  Project root: C:\Users\Mostain\SmartPatternDesignStudio  |  Backup: _backups/pre_upgrade_20261213_1830
Evidence base: automated runs on PySide6 6.12.1 / Python 3.13 (Qt offscreen platform).

Icons are generated procedurally by core.cad_icons.make_cad_icon(<tool name>) (active and inactive variants); no icon files are used for tools. The same glyph now also appears beside the tool cursor.

## Main Tools (left panel)

| # | Main Tool | Tooltip / function | Icon | Shortcut | Default sub tool | Sub tools |
|---|---|---|---|---|---|---|
| 1 | Pattern Management | Manage pattern pieces, properties, symmetry, shrinkage & arrangement | make_cad_icon("Pattern Management") | - | Select Pattern | 12 |
| 2 | Geometry Editing | Edit points, bezier curves, tangent handles, corners & origins | make_cad_icon("Geometry Editing") | - | Select & Drag Point | 19 |
| 3 | Drafting Tools | Draft rectangles, circles, arcs, polygons & intersection contours | make_cad_icon("Drafting Tools") | - | Select Pattern | 11 |
| 4 | Garment Construction | Add notches, seam allowances, grainlines & construction marks | make_cad_icon("Garment Construction") | - | Select Pattern | 20 |
| 5 | Pattern Grading | Multi-size grade tables, size sets & nested grading | make_cad_icon("Pattern Grading") | - | Select Pattern | 10 |
| 6 | Measurement & Verification | Measurement table, 2-point distance, angles, area & validation | make_cad_icon("Measurement & Verification") | - | Select Pattern | 8 |
| 7 | Shape Generator | Generate parametric basic, geometric & garment shapes with live preview | make_cad_icon("Shape Generator") | - | Select Pattern | 15 |

The seven menus with the same names in the menu bar are empty in the original and remain unchanged (no actions were ever added to them); see REMAINING_ISSUES R-07.

## Pattern Management (12 sub tools)

| # | Sub Tool | Icon | Shortcut | Function | Temporary properties | Implementation (single owner) | Dependencies | Status |
|---|---|---|---|---|---|---|---|---|
| 1 | Select Pattern | make_cad_icon("Select Pattern") | - | Select / move pieces | - | MainWindow._run_cmd / GeometryEditingViewportFilter | core.shape_ops, models.project | FUNCTIONAL |
| 2 | Duplicate Piece | make_cad_icon("Duplicate Piece") | - | Copy the selected piece (+40 mm offset) | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | core.shape_ops, models.project | FUNCTIONAL |
| 3 | Rotate Piece (deg) | make_cad_icon("Rotate Piece (deg)") | - | Set piece rotation | Angle, [Apply] | MainWindow._run_cmd / GeometryEditingViewportFilter | core.shape_ops, models.project | FUNCTIONAL |
| 4 | Flip Horizontal | make_cad_icon("Flip Horizontal") | - | Mirror piece about its vertical centre | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | core.shape_ops, models.project | FUNCTIONAL |
| 5 | Flip Vertical | make_cad_icon("Flip Vertical") | - | Mirror piece about its horizontal centre | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | core.shape_ops, models.project | FUNCTIONAL |
| 6 | Piece Shrinkage (%) | make_cad_icon("Piece Shrinkage (%)") | - | Scale points by X/Y shrinkage % | Shrink X, Shrink Y, [Apply] | MainWindow._run_cmd / GeometryEditingViewportFilter | core.shape_ops, models.project | FUNCTIONAL |
| 7 | Extract Seam Line | make_cad_icon("Extract Seam Line") | - | New piece from the seam line | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | core.shape_ops, models.project | FUNCTIONAL |
| 8 | Uniform Seam Allowance | make_cad_icon("Uniform Seam Allowance") | - | Set all-round seam allowance | Allowance (cm), Corner, [Apply] | master GC engine (ui/master_gc_interceptor.py) | core.shape_ops, models.project, symmetry_fold_engine | FUNCTIONAL |
| 9 | Align Pieces (Top) | make_cad_icon("Align Pieces (Top)") | - | Align piece tops | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | core.shape_ops, models.project | FUNCTIONAL |
| 10 | Arrange Patterns | make_cad_icon("Arrange Patterns") | - | Auto-arrange pieces | (status/hint only) | Arrange_And_4Zoom_Pro | core.shape_ops, models.project | FUNCTIONAL |
| 11 | Piece Properties Table | make_cad_icon("Piece Properties Table") | - | Tabular piece properties editor | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | core.shape_ops, models.project | FUNCTIONAL |
| 12 | Delete Piece | make_cad_icon("Delete Piece") | - | Delete the selected piece | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | core.shape_ops, models.project | FUNCTIONAL |

## Geometry Editing (19 sub tools)

| # | Sub Tool | Icon | Shortcut | Function | Temporary properties | Implementation (single owner) | Dependencies | Status |
|---|---|---|---|---|---|---|---|---|
| 1 | Select & Drag Point | make_cad_icon("Select & Drag Point") | - | Select / drag points and handles | - | MainWindow._run_cmd / GeometryEditingViewportFilter | Tools.Geometry_Editing.gemini_15_geometry_engine, core.shape_ops | FUNCTIONAL |
| 2 | Add New Point | make_cad_icon("Add New Point") | - | Insert point(s) at distance(s) on an edge | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | Tools.Geometry_Editing.gemini_15_geometry_engine, core.shape_ops | FUNCTIONAL |
| 3 | Delete Selected Point | make_cad_icon("Delete Selected Point") | - | Delete a contour point | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | Tools.Geometry_Editing.gemini_15_geometry_engine, core.shape_ops | FUNCTIONAL |
| 4 | Cusp Point | make_cad_icon("Cusp Point") | - | Make point a cusp | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | Tools.Geometry_Editing.gemini_15_geometry_engine, core.shape_ops | FUNCTIONAL |
| 5 | Smooth Point (R) | make_cad_icon("Smooth Point (R)") | - | Make point smooth | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | Tools.Geometry_Editing.gemini_15_geometry_engine, core.shape_ops | FUNCTIONAL |
| 6 | 90° Defined Cusp (V) | make_cad_icon("90° Defined Cusp (V)") | - | 90° tangent cusp / curve on edge | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | Tools.Geometry_Editing.gemini_15_geometry_engine, core.shape_ops | FUNCTIONAL |
| 7 | Curve Bulge | make_cad_icon("Curve Bulge") | - | Bulge an edge into a curve | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | Tools.Geometry_Editing.gemini_15_geometry_engine, core.shape_ops | FUNCTIONAL |
| 8 | Divide Segment | make_cad_icon("Divide Segment") | - | Divide edge into equal parts | Equal Parts, [Apply] | MainWindow._run_cmd / GeometryEditingViewportFilter | Tools.Geometry_Editing.gemini_15_geometry_engine, core.shape_ops | FUNCTIONAL |
| 9 | Set Segment Length | make_cad_icon("Set Segment Length") | - | Set edge length | Length (cm), [Apply] | MainWindow._run_cmd / GeometryEditingViewportFilter | Tools.Geometry_Editing.gemini_15_geometry_engine, core.shape_ops | FUNCTIONAL |
| 10 | Convert Line to Curve | make_cad_icon("Convert Line to Curve") | - | Edge to 90° Bezier curve | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | Tools.Geometry_Editing.gemini_15_geometry_engine, core.shape_ops | FUNCTIONAL |
| 11 | Convert Curve to Line | make_cad_icon("Convert Curve to Line") | - | Curve to straight edge | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | Tools.Geometry_Editing.gemini_15_geometry_engine, core.shape_ops | FUNCTIONAL |
| 12 | Modify Curve Length | make_cad_icon("Modify Curve Length") | - | Exact arc length with 10 deformation modes | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | Tools.Geometry_Editing.gemini_15_geometry_engine, core.shape_ops | FUNCTIONAL |
| 13 | Curve Offset | make_cad_icon("Curve Offset") | - | Offset an edge | Offset (cm), [Apply] | MainWindow._run_cmd / GeometryEditingViewportFilter | Tools.Geometry_Editing.gemini_15_geometry_engine, core.shape_ops | FUNCTIONAL |
| 14 | Round Selected Corner | make_cad_icon("Round Selected Corner") | - | Fillet a corner | Radius (cm), [Apply] | MainWindow._run_cmd / GeometryEditingViewportFilter | Tools.Geometry_Editing.gemini_15_geometry_engine, core.shape_ops | FUNCTIONAL |
| 15 | Align Points Horizontal | make_cad_icon("Align Points Horizontal") | - | Align selected points (Y) | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | Tools.Geometry_Editing.gemini_15_geometry_engine, core.shape_ops | FUNCTIONAL |
| 16 | Align Points Vertical | make_cad_icon("Align Points Vertical") | - | Align selected points (X) | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | Tools.Geometry_Editing.gemini_15_geometry_engine, core.shape_ops | FUNCTIONAL |
| 17 | Split / Break Contour | make_cad_icon("Split / Break Contour") | - | Split edge at midpoint | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | Tools.Geometry_Editing.gemini_15_geometry_engine, core.shape_ops | FUNCTIONAL |
| 18 | Join / Merge Points | make_cad_icon("Join / Merge Points") | - | Merge selected points | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | Tools.Geometry_Editing.gemini_15_geometry_engine, core.shape_ops | FUNCTIONAL |
| 19 | Set Piece Origin | make_cad_icon("Set Piece Origin") | - | Make a point the first point | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | Tools.Geometry_Editing.gemini_15_geometry_engine, core.shape_ops | FUNCTIONAL |

## Drafting Tools (11 sub tools)

| # | Sub Tool | Icon | Shortcut | Function | Temporary properties | Implementation (single owner) | Dependencies | Status |
|---|---|---|---|---|---|---|---|---|
| 1 | Parallel | make_cad_icon("Parallel") | - | Drag parallel lines (Modaris style) | Distance (cm), [Apply] | cad_event_fix (CanvasToolFilter) + MainWindow | core.shape_ops, models.project | FUNCTIONAL |
| 2 | Edit Parallel | make_cad_icon("Edit Parallel") | - | Select line for X/Y/cut/delete panel | (status/hint only) | cad_event_fix (CanvasToolFilter) + MainWindow | core.shape_ops, models.project | FUNCTIONAL |
| 3 | Delete Parallel Line | make_cad_icon("Delete Parallel Line") | - | Delete selected internal line | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | core.shape_ops, models.project | FUNCTIONAL |
| 4 | Text Line | make_cad_icon("Text Line") | - | 2-click text line | (status/hint only) | master GC engine (ui/master_gc_interceptor.py) | core.shape_ops, models.project, symmetry_fold_engine | FUNCTIONAL |
| 5 | Draw Rectangle | make_cad_icon("Draw Rectangle") | - | Rectangle piece by size | Width (cm), Height (cm), [Apply] | cad_event_fix (CanvasToolFilter) + MainWindow | core.shape_ops, models.project | FUNCTIONAL |
| 6 | Draw Circle | make_cad_icon("Draw Circle") | - | Circle piece by radius | Radius (cm), [Apply] | MainWindow._run_cmd / GeometryEditingViewportFilter | core.shape_ops, models.project | FUNCTIONAL |
| 7 | Draw Arc | make_cad_icon("Draw Arc") | - | Arc sector piece | Radius (cm), Angle, [Apply] | MainWindow._run_cmd / GeometryEditingViewportFilter | core.shape_ops, models.project | FUNCTIONAL |
| 8 | Draw Line / Polygon | make_cad_icon("Draw Line / Polygon") | - | Click points; right-click End Line / Exit; double-click closes | (status/hint only) | cad_event_fix (CanvasToolFilter) + MainWindow | core.shape_ops, models.project | FUNCTIONAL |
| 9 | Draw Smooth Curve | make_cad_icon("Draw Smooth Curve") | - | Same with smoothing | (status/hint only) | cad_event_fix (CanvasToolFilter) + MainWindow | core.shape_ops, models.project | FUNCTIONAL |
| 10 | Trace Intersection Contour | make_cad_icon("Trace Intersection Contour") | - | Piece from overlap of last two pieces | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | core.shape_ops, models.project | FUNCTIONAL |
| 11 | Finish Drawing | make_cad_icon("Finish Drawing") | - | Close the running drawing into a piece | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | core.shape_ops, models.project | FUNCTIONAL |

## Garment Construction (20 sub tools)

| # | Sub Tool | Icon | Shortcut | Function | Temporary properties | Implementation (single owner) | Dependencies | Status |
|---|---|---|---|---|---|---|---|---|
| 1 | Create Grain Axis | make_cad_icon("Create Grain Axis") | - | 2-click grain axis | - | GeminiGrainSymController | core.garment_ops | FUNCTIONAL |
| 2 | Create Grain Axis to All | make_cad_icon("Create Grain Axis to All") | - | Grain direction for all pieces | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | core.garment_ops | FUNCTIONAL |
| 3 | Align Grain H | make_cad_icon("Align Grain H") | - | Rotate piece so grain is horizontal | - | master GC engine (ui/master_gc_interceptor.py) | core.shape_ops, models.project, symmetry_fold_engine | FUNCTIONAL |
| 4 | Align Grain V | make_cad_icon("Align Grain V") | - | Rotate piece so grain is vertical | - | master GC engine (ui/master_gc_interceptor.py) | core.shape_ops, models.project, symmetry_fold_engine | FUNCTIONAL |
| 5 | Define Symmetry Axis | make_cad_icon("Define Symmetry Axis") | - | 2-click symmetry axis | (status/hint only) | master GC engine (ui/master_gc_interceptor.py) | core.shape_ops, models.project, symmetry_fold_engine | FUNCTIONAL |
| 6 | Unfold Symmetric Piece | make_cad_icon("Unfold Symmetric Piece") | - | Fold / unfold about the axis | - | master GC engine (ui/master_gc_interceptor.py) | core.shape_ops, models.project, symmetry_fold_engine | FUNCTIONAL |
| 7 | Set Fold Line | make_cad_icon("Set Fold Line") | - | Click edge to set fold line | (status/hint only) | master GC engine (ui/master_gc_interceptor.py) | core.shape_ops, models.project, symmetry_fold_engine | FUNCTIONAL |
| 8 | Create Dart | make_cad_icon("Create Dart") | - | 3-click dart (2 legs + apex) | Width (cm), Length (cm), [Apply] | master GC engine (ui/master_gc_interceptor.py) | core.shape_ops, models.project, symmetry_fold_engine | FUNCTIONAL |
| 9 | Slash & Spread | make_cad_icon("Slash & Spread") | - | Hem spread / fullness | (status/hint only) | master GC engine (ui/master_gc_interceptor.py) | core.shape_ops, models.project, symmetry_fold_engine | FUNCTIONAL |
| 10 | Add Pleat (Knife/Box) | make_cad_icon("Add Pleat (Knife/Box)") | - | Click edge to add pleat marks | Depth (cm), Style, [Apply] | master GC engine (ui/master_gc_interceptor.py) | core.shape_ops, models.project, symmetry_fold_engine | FUNCTIONAL |
| 11 | Create Distance Notch | make_cad_icon("Create Distance Notch") | - | Click edge, enter distance | Offset (cm), Depth (cm), Type, [Apply] | master GC engine (ui/master_gc_interceptor.py) | core.shape_ops, models.project, symmetry_fold_engine | FUNCTIONAL |
| 12 | Create Percent Notch | make_cad_icon("Create Percent Notch") | - | Click edge, enter % | Offset (cm), Depth (cm), Type, [Apply] | master GC engine (ui/master_gc_interceptor.py) | core.shape_ops, models.project, symmetry_fold_engine | FUNCTIONAL |
| 13 | Intersection Notch | make_cad_icon("Intersection Notch") | - | Notches where internal lines cross the contour | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | core.garment_ops | FUNCTIONAL |
| 14 | Corner Notch | make_cad_icon("Corner Notch") | - | Click corner | Offset (cm), Depth (cm), Type, [Apply] | master GC engine (ui/master_gc_interceptor.py) | core.shape_ops, models.project, symmetry_fold_engine | FUNCTIONAL |
| 15 | Add Multiple Notches | make_cad_icon("Add Multiple Notches") | - | Evenly spaced notches on clicked edge | Offset (cm), Depth (cm), Type, [Apply] | master GC engine (ui/master_gc_interceptor.py) | core.shape_ops, models.project, symmetry_fold_engine | FUNCTIONAL |
| 16 | Delete Notch | make_cad_icon("Delete Notch") | - | Click notch to delete | (status/hint only) | master GC engine (ui/master_gc_interceptor.py) | core.shape_ops, models.project, symmetry_fold_engine | FUNCTIONAL |
| 17 | Add Internal Line | make_cad_icon("Add Internal Line") | - | 2-click internal line | (status/hint only) | master GC engine (ui/master_gc_interceptor.py) | core.shape_ops, models.project, symmetry_fold_engine | FUNCTIONAL |
| 18 | Add Drill Hole | make_cad_icon("Add Drill Hole") | - | Click to place drill hole | (status/hint only) | master GC engine (ui/master_gc_interceptor.py) | core.shape_ops, models.project, symmetry_fold_engine | FUNCTIONAL |
| 19 | Add Hem Allowance | make_cad_icon("Add Hem Allowance") | - | Per-edge hem allowance | Hem (cm), [Apply] | master GC engine (ui/master_gc_interceptor.py) | core.shape_ops, models.project, symmetry_fold_engine | PARTIALLY_FUNCTIONAL |
| 20 | Edge Seam Allowance | make_cad_icon("Edge Seam Allowance") | - | Per-edge seam allowance | Allowance (cm), Corner, [Apply] | master GC engine (ui/master_gc_interceptor.py) | core.shape_ops, models.project, symmetry_fold_engine | PARTIALLY_FUNCTIONAL |

## Pattern Grading (10 sub tools)

| # | Sub Tool | Icon | Shortcut | Function | Temporary properties | Implementation (single owner) | Dependencies | Status |
|---|---|---|---|---|---|---|---|---|
| 1 | Create Style Size | make_cad_icon("Create Style Size") | - | Gemini X9 grading action | (status/hint only) | Gemini X9 grading add-on (own toolbar action) | Tools.Grading.sub_tools.Gemini_X9_Exact_Grading | NOT_VERIFIED |
| 2 | Display / Hide graded sizes | make_cad_icon("Display / Hide graded sizes") | - | Gemini X9 grading action | (status/hint only) | Gemini X9 grading add-on (own toolbar action) | Tools.Grading.sub_tools.Gemini_X9_Exact_Grading | NOT_VERIFIED |
| 3 | Cancel model grading | make_cad_icon("Cancel model grading") | - | Gemini X9 grading action | (status/hint only) | Gemini X9 grading add-on (own toolbar action) | Tools.Grading.sub_tools.Gemini_X9_Exact_Grading | NOT_VERIFIED |
| 4 | Modify One Size | make_cad_icon("Modify One Size") | - | Gemini X9 grading action | (status/hint only) | Gemini X9 grading add-on (own toolbar action) | Tools.Grading.sub_tools.Gemini_X9_Exact_Grading | NOT_VERIFIED |
| 5 | Alignment (Perm / Temp) | make_cad_icon("Alignment (Perm / Temp)") | - | Gemini X9 grading action | (status/hint only) | Gemini X9 grading add-on (own toolbar action) | Tools.Grading.sub_tools.Gemini_X9_Exact_Grading | NOT_VERIFIED |
| 6 | Rotate Grading | make_cad_icon("Rotate Grading") | - | Gemini X9 grading action | (status/hint only) | Gemini X9 grading add-on (own toolbar action) | Tools.Grading.sub_tools.Gemini_X9_Exact_Grading | NOT_VERIFIED |
| 7 | Auto-Grade Nearby | make_cad_icon("Auto-Grade Nearby") | - | Gemini X9 grading action | (status/hint only) | Gemini X9 grading add-on (own toolbar action) | Tools.Grading.sub_tools.Gemini_X9_Exact_Grading | NOT_VERIFIED |
| 8 | Grade Notches & Internals | make_cad_icon("Grade Notches & Internals") | - | Gemini X9 grading action | (status/hint only) | Gemini X9 grading add-on (own toolbar action) | Tools.Grading.sub_tools.Gemini_X9_Exact_Grading | NOT_VERIFIED |
| 9 | Update Size Indexes | make_cad_icon("Update Size Indexes") | - | Gemini X9 grading action | (status/hint only) | Gemini X9 grading add-on (own toolbar action) | Tools.Grading.sub_tools.Gemini_X9_Exact_Grading | NOT_VERIFIED |
| 10 | Grading Grid | make_cad_icon("Grading Grid") | - | Gemini X9 grading action | (status/hint only) | Gemini X9 grading add-on (own toolbar action) | Tools.Grading.sub_tools.Gemini_X9_Exact_Grading | NOT_VERIFIED |

## Measurement & Verification (8 sub tools)

| # | Sub Tool | Icon | Shortcut | Function | Temporary properties | Implementation (single owner) | Dependencies | Status |
|---|---|---|---|---|---|---|---|---|
| 1 | Assembly Pieces | make_cad_icon("Assembly Pieces") | - | Assemble pieces (Measure & Check add-on) | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | Gemini_Audit_Implementation (MISSING) | BLOCKED_BY_DEPENDENCY |
| 2 | Marry Pieces | make_cad_icon("Marry Pieces") | - | Marry seams (Measure & Check add-on) | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | Gemini_Audit_Implementation (MISSING) | BLOCKED_BY_DEPENDENCY |
| 3 | Seam Walk | make_cad_icon("Seam Walk") | - | Compare two seam lengths | (status/hint only) | Gemini_Batch2_Suite.unified_dispatch | Gemini_Batch2_Suite | FUNCTIONAL |
| 4 | Measurement Table | make_cad_icon("Measurement Table") | - | Measurement log window | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | core.shape_ops, models.project | FUNCTIONAL |
| 5 | Measure Distance (2-Pt) | make_cad_icon("Measure Distance (2-Pt)") | - | 2-click distance | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | core.shape_ops, models.project | FUNCTIONAL |
| 6 | Measure Angle (3-Pt) | make_cad_icon("Measure Angle (3-Pt)") | - | 3-click angle | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | core.shape_ops, models.project | FUNCTIONAL |
| 7 | Piece Perimeter & Area | make_cad_icon("Piece Perimeter & Area") | - | Perimeter and area | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | core.shape_ops, models.project | FUNCTIONAL |
| 8 | Validate Geometry | make_cad_icon("Validate Geometry") | - | Contour validation | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | core.shape_ops, models.project | FUNCTIONAL |

## Shape Generator (15 sub tools)

| # | Sub Tool | Icon | Shortcut | Function | Temporary properties | Implementation (single owner) | Dependencies | Status |
|---|---|---|---|---|---|---|---|---|
| 1 | Basic Shape Generator | make_cad_icon("Basic Shape Generator") | - | Parametric shape dialog with live preview | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | ui.dialogs.ShapeGeneratorDialog, core.shape_generator | FUNCTIONAL |
| 2 | Geometric Shape Generator | make_cad_icon("Geometric Shape Generator") | - | Parametric shape dialog with live preview | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | ui.dialogs.ShapeGeneratorDialog, core.shape_generator | FUNCTIONAL |
| 3 | Garment Shape Generator | make_cad_icon("Garment Shape Generator") | - | Parametric shape dialog with live preview | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | ui.dialogs.ShapeGeneratorDialog, core.shape_generator | FUNCTIONAL |
| 4 | Measurement-Based Shape Generator | make_cad_icon("Measurement-Based Shape Generator") | - | Parametric shape dialog with live preview | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | ui.dialogs.ShapeGeneratorDialog, core.shape_generator | FUNCTIONAL |
| 5 | Curve & Contour Generator | make_cad_icon("Curve & Contour Generator") | - | Parametric shape dialog with live preview | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | core.shape_ops, models.project | FUNCTIONAL |
| 6 | Custom Shape Generator | make_cad_icon("Custom Shape Generator") | - | Parametric shape dialog with live preview | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | ui.dialogs.ShapeGeneratorDialog, core.shape_generator | FUNCTIONAL |
| 7 | Shape Library | make_cad_icon("Shape Library") | - | Parametric shape dialog with live preview | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | ui.dialogs.ShapeGeneratorDialog, core.shape_generator | FUNCTIONAL |
| 8 | Draft Block (Rect) | make_cad_icon("Draft Block (Rect)") | - | Block by width/height | Width (cm), Height (cm), [Apply] | ShapeGen2026Controller | core.shape_ops, models.project | FUNCTIONAL |
| 9 | Draft Line (dX/dY) | make_cad_icon("Draft Line (dX/dY)") | - | Line by dX/dY | (status/hint only) | ShapeGen2026Controller | core.shape_ops, models.project | NOT_IMPLEMENTED |
| 10 | Drag Line to Curve | make_cad_icon("Drag Line to Curve") | - | Drag line into curve | (status/hint only) | ShapeGen2026Controller | core.shape_ops, models.project | NOT_IMPLEMENTED |
| 11 | Trim Line | make_cad_icon("Trim Line") | - | Trim line | (status/hint only) | ShapeGen2026Controller | core.shape_ops, models.project | NOT_IMPLEMENTED |
| 12 | Extend to Line | make_cad_icon("Extend to Line") | - | Extend line to line | (status/hint only) | ShapeGen2026Controller | core.shape_ops, models.project | NOT_IMPLEMENTED |
| 13 | Build Piece (Extract) | make_cad_icon("Build Piece (Extract)") | - | Build piece from enclosed faces | (status/hint only) | ShapeGen2026Controller | core.shape_ops, models.project | FUNCTIONAL |
| 14 | Line Symmetry | make_cad_icon("Line Symmetry") | - | Mirror an internal line about an axis line (live) | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | ShapeGen_2026_Studio.handle_line_symmetry_click | FUNCTIONAL |
| 15 | Delete Shape / Line | make_cad_icon("Delete Shape / Line") | - | Delete selected line or shape | (status/hint only) | MainWindow._run_cmd / GeometryEditingViewportFilter | core.shape_ops, models.project | FUNCTIONAL |

## Other commands

| Command | Where | Shortcut | Status |
|---|---|---|---|
| New Sample / Open Project (Live Preview) / Save .SPD / Save .SPD As | File menu | Ctrl+N / Ctrl+O / Ctrl+S / Ctrl+Shift+S | FUNCTIONAL (menus triggered in test_F2; SPD round trip in test_E1) |
| Import / Export submenus (DXF, AAMA, PDF 1:1, PLT, Gemini .gem) | File menu (add-ons) | - | Open their dialogs without exceptions (test_F2); file output not exercised (no file chosen in tests) |
| Undo / Redo | Edit menu, unit toolbar | Ctrl+Z / Ctrl+Y | FUNCTIONAL (test_E3) |
| Toggle Grid; Unit cm/mm/inch; Editor Settings... | View / Settings | - | FUNCTIONAL (Editor Settings repaired, D30) |
| Delete, Zoom Selected, Arrange, Measurements, Curve Handles, Ghost, Reset Ghost | Unit toolbar | Del | FUNCTIONAL |
| Zoom out / zoom piece / zoom all | keyboard | F3 / F4 / F5 | FUNCTIONAL (were ambiguous and dead, D23) |
| Properties panel | keyboard | F7 | FUNCTIONAL |
| Nudge piece 10 mm / 1 mm | keyboard | Arrows / Ctrl+Arrows | FUNCTIONAL (arrow keys still edit text in property fields) |
| Arrange J, Zoom all (Ctrl+0, Home, F), Zoom selected (Shift+Z), Zoom in/out (Ctrl+= / Ctrl++ / Ctrl+-), Zoom window (Alt+Z) | Arrange_And_4Zoom add-on | as listed | FUNCTIONAL |
| ESC | anywhere in the main window | Esc | Cancels the active tool (single policy) |
| Right-click on canvas | canvas | - | Draw tools: End Line / Exit menu; other running tool: exit; idle: Sub Tool menu of the Main Tool |
| Edit Grade Table, Show/Hide Graded Sizes, Copy Grading | Right-click tool menu of Pattern Grading (legacy SUBTOOLS list) | - | NOT_IMPLEMENTED (no handler; the toolbar shows the X9 grading actions instead) - R-06 |

## Tool modules in Tools/

109 module.py files in 13 tool families; Tools/module_manifest.json lists 7 tools with 91 sub tool modules. Loaded by the running application:

* Tools.Garment_Construction.sub_tools.Gemini_Batch2_Suite.module
* Tools.Garment_Construction.sub_tools.Grain_Symmetry_Suite.module
* Tools.Garment_Construction.sub_tools.Pro_CAD_Symmetry_Suite.module
* Tools.Grading.sub_tools.Gemini_X9_Exact_Grading.module
* Tools.Grading.sub_tools.Pro_Grading_Rules_And_Alignment.module
* Tools.Measurement_Verification.sub_tools.Pro_Self_Intersection_Validator.module
* Tools.Pattern_Management.sub_tools.Arrange_And_4Zoom_Pro.module
* Tools.Pattern_Management.sub_tools.Export_1to1_PDF.module
* Tools.Pattern_Management.sub_tools.Export_AAMA_DXF.module
* Tools.Pattern_Management.sub_tools.Pro_File_Preview_Import_Export.module
* Tools.Pattern_Management.sub_tools.Pro_Industrial_Pattern_Print_System.module
* Tools.Pattern_Management.sub_tools.Pro_SPD_Container_And_Technical_Suite.module
* Tools.Shape_Generator.sub_tools.ShapeGen_2026_Studio.module

All other Tools/*/sub_tools/*/module.py files are INACTIVE (not wired). They import and their own unit tests run (97 legacy tests pass); see ROOT_PROJECT_AUDIT section 4.
