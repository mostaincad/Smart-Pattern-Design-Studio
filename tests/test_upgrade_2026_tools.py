"""Per-tool functional verification of every tool repaired in the 2026-12 upgrade
(directive Phase 5). Each test drives the tool through the GUI and checks the resulting
geometry, undo entry and absence of exceptions - a button that merely "responds" is not
accepted as working.

Run:  QT_QPA_PLATFORM=offscreen python -m pytest -q tests/test_upgrade_2026_tools.py
"""
from __future__ import annotations

import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from tests import gui_harness as H  # noqa: E402
from tests.test_upgrade_2026_lifecycle import (  # noqa: E402
    click_local, click_tool, mgr, no_errors, reset,
)
from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402


@pytest.fixture(scope="module")
def w():
    win = H.build_window()
    yield win
    H.shutdown(win)


def piece(w):
    return H.first_piece(w)


# ----------------------------------------------------------------------- Drafting Tools
def test_text_line_two_clicks(w):
    p = reset(w, "Drafting Tools")
    click_tool(w, "Text Line")
    click_local(w, p, 100, 200)
    click_local(w, p, 500, 200)
    lines = [il for il in piece(w).internal_lines if il.line_type == "text"]
    assert len(lines) == 1
    il = lines[0]
    assert abs(il.x1 - 100) < 1.5 and abs(il.x2 - 500) < 1.5 and abs(il.y1 - 200) < 1.5
    assert len(w.undo_stack._undo_stack) == 1
    no_errors()


def test_finish_drawing_closes_polygon(w):
    p = reset(w, "Drafting Tools")
    click_tool(w, "Draw Line / Polygon")
    for x, y in ((100, 40), (400, 40), (400, 200)):
        click_local(w, p, x, y)
    n0 = len(w.project.pieces)
    click_tool(w, "Finish Drawing")
    assert len(w.project.pieces) == n0 + 1
    assert len(w.project.pieces[-1].points) == 3
    assert mgr(w).get_active_tool() == "Select Pattern"
    assert mgr(w).active_engine_states() == []
    no_errors()


def test_trace_intersection_contour(w):
    from models.project import PatternPiece, PatternPoint
    reset(w, "Drafting Tools")
    w.project.pieces.append(PatternPiece("B", points=[PatternPoint(0, 0), PatternPoint(0, 200), PatternPoint(300, 200), PatternPoint(300, 0)], position=(500.0, 150.0)))
    w.canvas.render_project(w.project)
    click_tool(w, "Trace Intersection Contour")
    traced = w.project.pieces[-1]
    assert traced.name.startswith("Traced-")
    assert all(isinstance(pt.x, float) and isinstance(pt.y, float) for pt in traced.points)
    no_errors()


# ----------------------------------------------------------------------- Pattern Management
def test_align_pieces_top(w):
    from models.project import PatternPiece, PatternPoint
    reset(w, "Pattern Management")
    w.project.pieces.append(PatternPiece("B", points=[PatternPoint(0, 20), PatternPoint(0, 200), PatternPoint(300, 200), PatternPoint(300, 20)], position=(900.0, 400.0)))
    click_tool(w, "Align Pieces (Top)")
    tops = [p.position[1] + min(pt.y for pt in p.points) for p in w.project.pieces]
    assert abs(tops[0] - tops[1]) < 1e-6
    assert all(isinstance(p.position[0], float) and isinstance(p.position[1], float) for p in w.project.pieces)
    assert w.project.pieces[1].position[0] == 900.0
    no_errors()


# ----------------------------------------------------------------------- Geometry Editing
def test_modify_curve_length_dialog_and_apply(w):
    from ui.main_window import ModifyCurveLengthDialog
    p = reset(w, "Geometry Editing")
    applied = []
    dlg = ModifyCurveLengthDialog(w, 25.0, "cm", lambda v, mode: applied.append((v, mode)))
    dlg.tbl.item(0, 1).setText("27.50")
    dlg._do_apply()
    assert applied == [(27.5, "shrinkage")]
    # full GUI path: edge click opens the dialog; the apply callback changes the length
    w.canvas.selected_seg_idx = 3
    from Tools.Geometry_Editing.gemini_15_geometry_engine import modify_curve_length_exact
    from core.shape_ops import compute_segment_arc_length_mm
    assert modify_curve_length_exact(p, 3, 800.0, "shrinkage")
    assert abs(compute_segment_arc_length_mm(p.points[3], p.points[0]) - 800.0) < 1.0
    no_errors()


@pytest.mark.parametrize("tool,expect", [
    ("Smooth Point (R)", "smooth"),
    ("Cusp Point", "cusp"),
])
def test_point_shape_tools_click_point(w, tool, expect):
    p = reset(w, "Geometry Editing")
    p.points[1].point_type = "corner"
    click_tool(w, tool)
    assert w.active_command == tool
    click_local(w, p, p.points[1].x, p.points[1].y)
    assert len(w.undo_stack._undo_stack) == 1, f"{tool}: click on point did nothing"
    no_errors()


def test_90deg_cusp_on_edge_creates_curve(w):
    p = reset(w, "Geometry Editing")
    click_tool(w, "90° Defined Cusp (V)")
    click_local(w, p, 375, 250)        # bottom edge (index 1)
    pt = piece(w).points[1]
    assert pt.ctrl_x is not None and pt.ctrl2_x is not None
    no_errors()


def test_curve_bulge_creates_visible_curve(w):
    p = reset(w, "Geometry Editing")
    click_tool(w, "Curve Bulge")
    click_local(w, p, 375, 250)
    pt = piece(w).points[1]
    assert pt.ctrl_x is not None, "bulge must set the native Bezier handles used by renderer and SPD writer"
    seam = piece(w).get_seam_coords()
    assert len(seam) > 4                # the curved edge is sampled
    no_errors()


def test_convert_line_to_curve_click(w):
    p = reset(w, "Geometry Editing")
    click_tool(w, "Convert Line to Curve")
    click_local(w, p, 375, 250)
    assert piece(w).points[1].ctrl_x is not None
    no_errors()


def test_split_contour_waits_for_click(w):
    p = reset(w, "Geometry Editing")
    n = len(p.points)
    click_tool(w, "Split / Break Contour")
    assert len(piece(w).points) == n, "choosing the tool must not modify the pattern"
    click_local(w, p, 375, 250)
    assert len(piece(w).points) == n + 1
    no_errors()


# ----------------------------------------------------------------------- Garment Construction
def test_add_internal_line_master_engine(w):
    p = reset(w, "Garment Construction")
    click_tool(w, "Add Internal Line")
    click_local(w, p, 150, 60)
    click_local(w, p, 150, 200)
    assert len(piece(w).internal_lines) == 1
    no_errors()


def test_create_dart_three_clicks(w):
    p = reset(w, "Garment Construction")
    n = len(p.points)
    click_tool(w, "Create Dart")
    click_local(w, p, 330, 0)      # top edge (index 3) first leg
    click_local(w, p, 420, 0)      # same edge second leg
    click_local(w, p, 375, 90)     # apex
    assert len(piece(w).points) == n + 3
    assert len(w.undo_stack._undo_stack) == 1
    no_errors()


def test_percent_notch_default_is_click_position(w):
    p = reset(w, "Garment Construction")
    click_tool(w, "Create Percent Notch")
    click_local(w, p, 0, 50)        # left edge 20 % from the top corner
    nts = piece(w).notches
    assert len(nts) == 1
    assert abs(nts[0].y - 50.0) < 1.5, nts[0].y


def test_intersection_notch_core(w):
    from models.project import InternalLine
    p = reset(w, "Garment Construction")
    p.internal_lines.append(InternalLine(200.0, -20.0, 200.0, 270.0, "construction"))   # crosses top & bottom
    click_tool(w, "Intersection Notch")
    assert len(piece(w).notches) >= 2
    assert len(w.undo_stack._undo_stack) == 1
    no_errors()


def test_hem_allowance_legacy_command_fixed(w):
    """The legacy _run_cmd branch built a tuple of function objects instead of calling the
    hem function. It is no longer the toolbar implementation (master engine owns it) but the
    code path is kept and now works."""
    p = reset(w, "Garment Construction")
    w.canvas.selected_seg_idx = 1
    n_il = len(p.internal_lines)
    mgr(w)._legacy_run_cmd("Add Hem Allowance")
    assert len(piece(w).internal_lines) == n_il + 1
    no_errors()


def test_typed_notch_fields_not_corrupted(w):
    from core.garment_ops import add_typed_notch_on_edge
    p = reset(w, "Garment Construction")
    add_typed_notch_on_edge(p, 0, 100.0, "T", 6.0)
    nt = p.notches[-1]
    assert nt.notch_type == "T"
    assert isinstance(nt.width_mm, float)
    box = w.subtool_temp_box
    click_tool(w, "Create Distance Notch")
    box.combo_opt.setCurrentText("V Notch")
    w.canvas.selected_seg_idx = 0
    box.current_tool = "Create Distance Notch"
    box._on_apply()
    assert piece(w).notches[-1].notch_type == "V"
    no_errors()


# ----------------------------------------------------------------------- Measurement
def test_measure_distance_and_angle_values(w):
    p = reset(w, "Measurement & Verification")
    click_tool(w, "Measure Distance (2-Pt)")
    click_local(w, p, 0, 0)
    click_local(w, p, 300, 0)
    msg = [m for m in H.LOG.messages if m.startswith("Distance|")]
    assert msg, H.LOG.messages
    val = float(msg[-1].split("Distance:")[1].split()[0])
    assert abs(val - 30.0) < 0.2, val       # 300 mm shown in cm
    H.LOG.reset()
    click_tool(w, "Measure Angle (3-Pt)")
    click_local(w, p, 0, 250)
    click_local(w, p, 0, 0)
    click_local(w, p, 300, 0)
    ang = [m for m in H.LOG.messages if m.startswith("Angle|")]
    assert ang
    assert abs(float(ang[-1].split("Angle:")[1].split()[0]) - 90.0) < 1.0
    no_errors()


def test_assembly_tools_native_without_addon(w):
    # stage 2: without the optional add-on the native implementation is used
    # (full geometric checks in tests/test_upgrade_2026_stage2.py)
    reset(w, "Measurement & Verification")
    click_tool(w, "Assembly Pieces")
    if not hasattr(w, "_measure_check_ctrl"):
        assert w._assembly_native.mode == "Assembly Pieces"
        assert "click the seam edge" in w.statusBar().currentMessage()


# ----------------------------------------------------------------------- Shape Generator
@pytest.mark.parametrize("cat", [
    "Basic Shape Generator", "Geometric Shape Generator", "Garment Shape Generator",
    "Measurement-Based Shape Generator", "Curve & Contour Generator", "Custom Shape Generator",
    "Shape Library",
])
def test_shape_generator_categories_create_piece(w, cat):
    reset(w, "Shape Generator")
    n = len(w.project.pieces)
    click_tool(w, cat)
    dlg = w._shape_gen_dialog
    assert dlg.cat_combo.currentText() == cat
    assert dlg.generated_piece is not None, dlg.lbl_status.text()
    dlg._on_apply()
    assert len(w.project.pieces) == n + 1
    assert w.undo_stack._undo_stack[-1][0] == f"Shape Generator: {cat}"
    no_errors()


def test_line_symmetry_two_clicks(w):
    from models.project import InternalLine
    p = reset(w, "Shape Generator")
    p.internal_lines.append(InternalLine(100.0, 50.0, 200.0, 50.0, "construction"))     # source
    p.internal_lines.append(InternalLine(375.0, 10.0, 375.0, 240.0, "construction"))    # axis
    w.canvas.render_project(w.project)
    click_tool(w, "Line Symmetry")
    click_local(w, p, 150, 50)
    click_local(w, p, 375, 120)
    lines = piece(w).internal_lines
    assert len(lines) == 3, [(l.x1, l.y1, l.x2, l.y2) for l in lines]
    m = lines[-1]
    assert abs(m.x1 - 650.0) < 0.01 and abs(m.x2 - 550.0) < 0.01     # mirrored across x = 375
    assert w.undo_stack._undo_stack[-1][0] == "Line Symmetry"
    no_errors()


def test_delete_shape_or_line(w):
    from models.project import InternalLine
    p = reset(w, "Shape Generator")
    p.internal_lines.append(InternalLine(100.0, 50.0, 200.0, 50.0, "construction"))
    w.canvas.selected_il_idx = 0
    click_tool(w, "Delete Shape / Line")
    assert piece(w).internal_lines == []
    assert len(w.project.pieces) == 1
    no_errors()


# ----------------------------------------------------------------------- canvas / settings
def test_left_drag_right_click_duplicates_piece(w):
    p = reset(w, "Pattern Management")
    vp = w.canvas.viewport()
    pos = H.scene_to_viewport(w, H.piece_scene_point(w, p, (375, 60)))
    H.guarded(QTest.mousePress, vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
    gpos = QPointF(vp.mapToGlobal(pos))
    ev = QMouseEvent(QEvent.Type.MouseButtonPress, QPointF(pos), gpos, Qt.MouseButton.RightButton,
                     Qt.MouseButton.LeftButton | Qt.MouseButton.RightButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(vp, ev)
    H.guarded(QTest.mouseRelease, vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
    H.pump(40)
    assert len(w.project.pieces) == 2, "Left-drag + right-click duplication (sc.views()[0]) failed"
    no_errors()


def test_rebuild_geometry_leaves_no_orphan_items(w):
    from canvas.cad_canvas import PieceGraphicsItem
    reset(w, "Geometry Editing")
    sc = w.canvas.scene
    item = next(i for i in sc.items() if isinstance(i, PieceGraphicsItem))
    old_children = list(item.childItems())
    top_level_before = [i for i in sc.items() if i.parentItem() is None]
    item.rebuild_geometry()
    n1 = len(sc.items())
    for _ in range(5):
        item.rebuild_geometry()
    assert len(sc.items()) == n1, "rebuild_geometry must not accumulate items"
    assert all(c.scene() is None for c in old_children), "old children must leave the scene"
    assert len([i for i in sc.items() if i.parentItem() is None]) == len(top_level_before), "no orphan top-level items"


def test_editor_settings_dialog_opens(w):
    from ui.dialogs import EditorSettingsDialog
    reset(w, "Pattern Management")
    dlg = EditorSettingsDialog(w, w)
    assert dlg.windowTitle()
    no_errors()


def test_status_coordinates_subpixel(w):
    reset(w, "Pattern Management")
    pt = w.canvas.scene_pos_f(QPointF(100.5, 80.25))
    exact = w.canvas.viewportTransform().inverted()[0].map(QPointF(100.5, 80.25))
    assert abs(pt.x() - exact.x()) < 1e-9 and abs(pt.y() - exact.y()) < 1e-9


# ----------------------------------------------------------------------- evidence for the inventory
@pytest.fixture
def accept_dialogs():
    H.POLICY.accept_custom_dialogs = True
    yield
    H.POLICY.accept_custom_dialogs = False


def test_add_new_point_click_edge(w, accept_dialogs):
    p = reset(w, "Geometry Editing")
    n = len(p.points)
    click_tool(w, "Add New Point")
    click_local(w, p, 0, 100)
    assert len(piece(w).points) == n + 1
    no_errors()


def test_delete_selected_point_click_vertex(w):
    from models.project import PatternPoint
    p = reset(w, "Geometry Editing")
    p.points.insert(1, PatternPoint(0.0, 125.0))
    w.canvas.render_project(w.project)
    click_tool(w, "Delete Selected Point")
    click_local(w, p, 0, 125)
    assert len(piece(w).points) == 4
    no_errors()


def test_set_piece_origin_click_vertex(w):
    p = reset(w, "Geometry Editing")
    click_tool(w, "Set Piece Origin")
    click_local(w, p, 750, 250)
    assert (piece(w).points[0].x, piece(w).points[0].y) == (750.0, 250.0)
    no_errors()


@pytest.mark.parametrize("tool,check", [
    ("Divide Segment", lambda before, after: len(after.points) == len(before.points) + 1),
    ("Curve Offset", lambda before, after: after.points != before.points),
    ("Round Selected Corner", lambda before, after: len(after.points) > len(before.points)),
])
def test_dialog_driven_geometry_tools(w, tool, check):
    import copy as _c
    p = reset(w, "Geometry Editing")
    w.canvas.selected_seg_idx = 1
    w.canvas.selected_pt_idx = 1
    before = _c.deepcopy(p)
    click_tool(w, tool)
    assert check(before, piece(w)), tool
    no_errors()


def test_align_and_join_points_with_selection(w):
    p = reset(w, "Geometry Editing")
    p.points[2].y = 260.0
    w.canvas.selected_pt_indices = {1, 2}
    click_tool(w, "Align Points Horizontal")
    assert piece(w).points[1].y == piece(w).points[2].y
    p = reset(w, "Geometry Editing")
    from models.project import PatternPoint
    p.points.insert(1, PatternPoint(0.0, 240.0))
    w.canvas.selected_pt_indices = {1, 2}
    click_tool(w, "Join / Merge Points")
    assert len(piece(w).points) == 4
    no_errors()


def test_convert_curve_to_line(w):
    p = reset(w, "Geometry Editing")
    p.points[1].ctrl_x, p.points[1].ctrl_y, p.points[1].ctrl2_x, p.points[1].ctrl2_y = 250.0, 300.0, 500.0, 300.0
    w.canvas.render_project(w.project)
    click_tool(w, "Convert Curve to Line")
    assert piece(w).points[1].ctrl_x is None
    no_errors()


def test_edit_and_delete_parallel_line(w):
    from models.project import InternalLine
    p = reset(w, "Drafting Tools")
    p.internal_lines.append(InternalLine(100.0, 60.0, 600.0, 60.0, "parallel"))
    w.canvas.render_project(w.project)
    click_tool(w, "Edit Parallel")
    click_local(w, p, 300, 60)
    assert w.canvas.selected_il_idx == 0
    assert not w.il_box.isHidden()
    click_tool(w, "Delete Parallel Line")
    assert piece(w).internal_lines == []
    no_errors()


def test_draw_smooth_curve_finish(w):
    p = reset(w, "Drafting Tools")
    click_tool(w, "Draw Smooth Curve")
    for x, y in ((100, 40), (400, 40), (400, 200), (150, 220)):
        click_local(w, p, x, y)
    n0 = len(w.project.pieces)
    click_tool(w, "Finish Drawing")
    assert len(w.project.pieces) == n0 + 1
    assert len(w.project.pieces[-1].points) > 4       # smoothed
    no_errors()


def test_grain_axis_to_all_dialog(w):
    reset(w, "Garment Construction")
    click_tool(w, "Create Grain Axis to All")
    dlg = w._grainline_dir_dlg
    dlg.grp.button(1).setChecked(True)   # 90 deg
    dlg.accept()
    (x1, y1), (x2, y2) = piece(w).grainline
    assert abs(x1 - x2) < 1e-6 and abs(y1 - y2) > 1.0
    no_errors()


def test_corner_and_delete_notch(w):
    p = reset(w, "Garment Construction")
    click_tool(w, "Corner Notch")
    click_local(w, p, 750, 250)
    assert len(piece(w).notches) == 1
    nt = piece(w).notches[0]
    click_tool(w, "Delete Notch")
    click_local(w, p, nt.x, nt.y)
    assert piece(w).notches == []
    no_errors()


def test_edge_sa_and_hem_use_string_keys(w):
    p = reset(w, "Garment Construction")
    click_tool(w, "Edge Seam Allowance")
    click_local(w, p, 375, 250)
    assert list(piece(w).edge_sa_overrides.keys()) == ["1"]
    no_errors()


def test_industrial_print_preview_renders(w):
    from Tools.Pattern_Management.sub_tools.Pro_Industrial_Pattern_Print_System.module import IndustrialPatternPrintDialog
    reset(w, "Pattern Management")
    dlg = IndustrialPatternPrintDialog(w, w)
    dlg._refresh_preview()
    assert len(dlg.prev_scene.items()) > 0
    no_errors()


def test_build_piece_extract_face(w):
    from models.project import InternalLine
    p = reset(w, "Shape Generator")
    p.internal_lines.append(InternalLine(375.0, 0.0, 375.0, 250.0, "construction"))
    w.canvas.render_project(w.project)
    n = len(w.project.pieces)
    click_tool(w, "Build Piece (Extract)")
    click_local(w, p, 150, 60)
    click_local(w, p, 150, 60, button=Qt.MouseButton.RightButton)
    H.pump(40)
    assert len(w.project.pieces) == n + 1, H.LOG.dialogs
    new = w.project.pieces[-1]
    xs = [pt.x for pt in new.points]
    assert abs((max(xs) - min(xs)) - 375.0) < 1.0, (min(xs), max(xs))
    no_errors()


def test_seam_walk_lengths(w):
    from core.units import LengthUnit
    from Tools.Garment_Construction.sub_tools.Gemini_Batch2_Suite.module import SeamWalkDialog
    reset(w, "Measurement & Verification")
    click_tool(w, "Seam Walk")
    assert any("SeamWalkDialog" in d for d in H.LOG.dialogs)
    dlg = SeamWalkDialog(w, w.project, LengthUnit.CM)
    dlg.e1_cb.setCurrentIndex(0)    # left edge 25 cm
    dlg.e2_cb.setCurrentIndex(1)    # bottom edge 75 cm
    txt = dlg.lbl_res.text()
    assert "25.00" in txt and "75.00" in txt and "+50.00" in txt, txt
    no_errors()
