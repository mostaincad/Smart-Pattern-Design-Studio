"""Stage-2 (2026-12-14) functional verification: Geometry Editing main tool, panel edits with
undo, layer visibility, Shape Generator draft tools, per-edge seam allowance, grading,
assembly / marry pieces and settings persistence.

Every test drives the real window (offscreen) and checks the resulting document data.

Run:  QT_QPA_PLATFORM=offscreen python -m pytest -q tests/test_upgrade_2026_stage2.py
"""
from __future__ import annotations

import math
import os
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from tests import gui_harness as H  # noqa: E402
from tests.test_upgrade_2026_lifecycle import (  # noqa: E402
    click_local, click_tool, esc, mgr, no_errors, reset,
)
from PySide6.QtCore import QPointF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402


@pytest.fixture(scope="module")
def w():
    win = H.build_window()
    yield win
    H.shutdown(win)


def piece(w):
    return H.first_piece(w)


@pytest.fixture
def accept_dialogs():
    H.POLICY.accept_custom_dialogs = True
    yield
    H.POLICY.accept_custom_dialogs = False


def drag_local(win, pc, a, b, steps=6):
    vp = win.canvas.viewport()
    pa = H.scene_to_viewport(win, H.piece_scene_point(win, pc, a))
    pb = H.scene_to_viewport(win, H.piece_scene_point(win, pc, b))
    H.guarded(QTest.mouseMove, vp, pa)
    H.guarded(QTest.mousePress, vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pa)
    for k in range(1, steps + 1):
        x = pa.x() + (pb.x() - pa.x()) * k / steps
        y = pa.y() + (pb.y() - pa.y()) * k / steps
        from PySide6.QtCore import QPoint
        H.guarded(QTest.mouseMove, vp, QPoint(int(round(x)), int(round(y))))
        H.pump(8)
    H.guarded(QTest.mouseRelease, vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pb)
    H.pump(40)


def add_line(win, *coords, lt="internal"):
    from models.project import InternalLine
    il = InternalLine(*coords, lt)
    piece(win).internal_lines.append(il)
    win.canvas.render_project(win.project)
    H.pump(20)
    return il


def undo(win):
    win._undo()
    H.pump(30)


# ===================================================================== Shape Generator
def test_sg_draft_line_two_clicks(w, accept_dialogs):
    p = reset(w, "Shape Generator")
    click_tool(w, "Draft Line (dX/dY)")
    assert w._sg26.active_tool == "DRAFT_LINE"
    click_local(w, p, 100, 100)
    click_local(w, p, 400, 100)
    ils = piece(w).internal_lines
    assert len(ils) == 1
    il = ils[0]
    assert abs(il.x1 - 100) < 1.5 and abs(il.y1 - 100) < 1.5
    assert abs(il.x2 - 400) < 1.5 and abs(il.y2 - 100) < 1.5
    assert len(w.undo_stack._undo_stack) == 1
    undo(w)
    assert piece(w).internal_lines == []
    no_errors()


def test_sg_draft_line_dialog_cancel_creates_nothing(w):
    p = reset(w, "Shape Generator")
    click_tool(w, "Draft Line (dX/dY)")
    click_local(w, p, 100, 100)
    click_local(w, p, 400, 100)
    assert piece(w).internal_lines == [] and len(w.undo_stack._undo_stack) == 0
    no_errors()


def test_sg_draft_line_snaps_to_corner(w, accept_dialogs):
    p = reset(w, "Shape Generator")
    click_tool(w, "Draft Line (dX/dY)")
    click_local(w, p, 2, 3)        # near corner (0,0)
    click_local(w, p, 748, 248)    # near corner (750,250)
    il = piece(w).internal_lines[0]
    assert (il.x1, il.y1, il.x2, il.y2) == (0.0, 0.0, 750.0, 250.0)
    no_errors()


def test_sg_draft_line_esc_cancels(w):
    p = reset(w, "Shape Generator")
    click_tool(w, "Draft Line (dX/dY)")
    click_local(w, p, 100, 100)
    assert w._sg26._draft_start is not None
    esc(w)
    assert w._sg26._draft_start is None
    assert piece(w).internal_lines == []
    no_errors()


def test_sg_drag_line_to_curve(w):
    p = reset(w, "Shape Generator")
    il = add_line(w, 100.0, 125.0, 600.0, 125.0)
    click_tool(w, "Drag Line to Curve")
    assert w._sg26.active_tool == "CURVE_DRAG"
    drag_local(w, p, (350, 125), (350, 60))
    il = piece(w).internal_lines[0]
    assert il.ctrl_x is not None
    # curve passes through the release point at t = 0.5
    mt = 0.5
    my = mt**3 * il.y1 + 3 * mt**3 * il.ctrl_y + 3 * mt**3 * il.ctrl2_y + mt**3 * il.y2
    assert abs(my - 60) < 3.0
    assert len(w.undo_stack._undo_stack) == 1
    no_errors()


def test_sg_drag_contour_edge_to_curve(w):
    p = reset(w, "Shape Generator")
    click_tool(w, "Drag Line to Curve")
    drag_local(w, p, (375, 0), (375, -40))      # top edge 750,0 -> 0,0 is edge 3
    pts = piece(w).points
    curved = [i for i, q in enumerate(pts) if q.ctrl_x is not None]
    assert curved == [3]
    no_errors()


def test_sg_trim_line(w):
    p = reset(w, "Shape Generator")
    add_line(w, 100.0, 125.0, 600.0, 125.0)
    add_line(w, 300.0, 20.0, 300.0, 230.0)
    click_tool(w, "Trim Line")
    click_local(w, p, 200, 125)      # portion left of the vertical line
    ils = piece(w).internal_lines
    horiz = [l for l in ils if abs(l.y1 - l.y2) < 1e-6]
    assert len(horiz) == 1
    assert abs(min(horiz[0].x1, horiz[0].x2) - 300) < 0.01 and abs(max(horiz[0].x1, horiz[0].x2) - 600) < 0.01
    undo(w)
    horiz = [l for l in piece(w).internal_lines if abs(l.y1 - l.y2) < 1e-6]
    assert abs(horiz[0].x1 - 100) < 1e-6 and abs(horiz[0].x2 - 600) < 1e-6
    no_errors()


def test_sg_trim_middle_splits(w):
    p = reset(w, "Shape Generator")
    add_line(w, 100.0, 125.0, 600.0, 125.0)
    add_line(w, 250.0, 20.0, 250.0, 230.0)
    add_line(w, 450.0, 20.0, 450.0, 230.0)
    click_tool(w, "Trim Line")
    click_local(w, p, 350, 125)
    horiz = sorted([l for l in piece(w).internal_lines if abs(l.y1 - l.y2) < 1e-6], key=lambda l: l.x1)
    assert len(horiz) == 2
    assert abs(horiz[0].x2 - 250) < 0.01 and abs(horiz[1].x1 - 450) < 0.01
    no_errors()


def test_sg_extend_to_line(w):
    p = reset(w, "Shape Generator")
    add_line(w, 100.0, 125.0, 300.0, 125.0)
    add_line(w, 500.0, 20.0, 500.0, 230.0)
    click_tool(w, "Extend to Line")
    click_local(w, p, 290, 125)      # near end 2
    click_local(w, p, 500, 200)      # target vertical line
    il = piece(w).internal_lines[0]
    assert abs(il.x2 - 500) < 0.01 and abs(il.y2 - 125) < 0.01
    assert len(w.undo_stack._undo_stack) == 1
    no_errors()


def test_sg_extend_to_contour_edge(w):
    p = reset(w, "Shape Generator")
    add_line(w, 100.0, 125.0, 300.0, 125.0)
    click_tool(w, "Extend to Line")
    click_local(w, p, 110, 125)      # near end 1
    click_local(w, p, 0, 60)         # left contour edge
    il = piece(w).internal_lines[0]
    assert abs(il.x1 - 0) < 0.01 and abs(il.x2 - 300) < 0.01
    no_errors()


def test_sg_tools_single_active(w):
    reset(w, "Shape Generator")
    click_tool(w, "Trim Line")
    click_tool(w, "Extend to Line")
    assert w._sg26.active_tool == "EXTEND_LINE"
    assert mgr(w).get_active_tool() == "Extend to Line"
    esc(w)
    assert w._sg26.active_tool == ""
    no_errors()


# ===================================================== per-edge seam / hem allowance
def _cut_bounds(pc):
    cut, ok, _ = pc.get_cut_coords()
    xs, ys = [c[0] for c in cut], [c[1] for c in cut]
    return ok, (min(xs), min(ys), max(xs), max(ys))


def test_hem_allowance_changes_cut_line_on_that_edge_only(w):
    p = reset(w, "Garment Construction")
    ok, b0 = _cut_bounds(p)
    assert ok and b0 == pytest.approx((-10, -10, 760, 260), abs=0.01)
    click_tool(w, "Add Hem Allowance")
    click_local(w, p, 375, 250)                    # bottom edge = edge 1
    assert piece(w).edge_sa_overrides == {"1": 25.0}
    ok, b1 = _cut_bounds(piece(w))
    assert ok and b1 == pytest.approx((-10, -10, 760, 275), abs=0.01)
    undo(w)
    ok, b2 = _cut_bounds(piece(w))
    assert b2 == pytest.approx(b0, abs=0.01)
    no_errors()


def test_edge_seam_allowance_left_edge(w):
    p = reset(w, "Garment Construction")
    click_tool(w, "Edge Seam Allowance")
    click_local(w, p, 0, 125)                      # left edge = edge 0
    assert "0" in piece(w).edge_sa_overrides
    piece(w).edge_sa_overrides["0"] = 30.0
    ok, b = _cut_bounds(piece(w))
    assert ok and b == pytest.approx((-30, -10, 760, 260), abs=0.01)
    no_errors()


def test_uniform_allowance_output_unchanged_by_per_edge_engine():
    from core.seam_engine import generate_cut_contour
    from models.project import create_default_sample_project
    pc = create_default_sample_project().pieces[0]
    pc.edge_sa_overrides = {"0": 10.0, "2": 10.0}        # equal to piece SA -> legacy path
    assert pc.get_cut_coords() == generate_cut_contour(pc.get_seam_coords(), 10.0, pc.join_style, pc.mitre_limit)


# ================================================================== Pattern Grading
from tests.test_upgrade_2026_lifecycle import actions  # noqa: E402


def g_reset(w):
    p = reset(w, "Pattern Grading")
    w.canvas.selected_pts = set()
    w.canvas._x9_multi_sel = {}
    w._x9_modify_one_size = None
    H.pump(30)
    return p


def g_ss(w):
    from Tools.Grading.sub_tools.Gemini_X9_Exact_Grading.module import ensure_size_set
    return ensure_size_set(w.project)


def g_set(w, pi, deltas):
    """deltas: {size: (dx, dy)} written straight into the point grading."""
    from Tools.Grading.sub_tools.Gemini_X9_Exact_Grading.module import ensure_point_grading
    ss = g_ss(w)
    gd = ensure_point_grading(piece(w).points[pi], ss)
    for sz, v in deltas.items():
        gd[sz] = [float(v[0]), float(v[1])]


def g_get(w, pi, sz):
    return tuple(piece(w).points[pi].x9_grade[sz])


def g_select(w, *idxs):
    p = piece(w)
    w.selected_piece = p
    w.canvas.selected_piece_id = p.id
    w.canvas.selected_pts = set(idxs)
    w.canvas._x9_multi_sel = {p.id: set(idxs)}


def trigger(w, name):
    tb, act = actions(w)[name]
    H.guarded(act.trigger)
    H.pump(40)


def ctrl_key(w, key):
    H.guarded(QTest.keyClick, w.canvas.viewport(), key, Qt.KeyboardModifier.ControlModifier)
    H.pump(40)


def test_grading_toolbar_has_all_ten_actions(w):
    g_reset(w)
    names = set(actions(w))
    for n in ("Create Style Size", "Display / Hide graded sizes", "Cancel model grading", "Modify One Size",
              "Alignment (Perm / Temp)", "Rotate Grading", "Auto-Grade Nearby", "Grade Notches & Internals",
              "Update Size Indexes", "Grading Grid"):
        assert n in names, n


def test_grading_table_apply_and_ctrl_z(w):
    p = g_reset(w)
    click_local(w, p, 750, 250)                       # select grade point 2 on the canvas
    assert w.canvas.selected_pts == {2}
    td = w._x9_grading_table_dlg
    ss = g_ss(w)
    r_xl = ss["sizes"].index("XL")
    td._updating_ui = True
    for r in range(td.table.rowCount()):
        if ss["sizes"][r] != ss["base_size"]:
            td.table.item(r, 1).setText("0")
            td.table.item(r, 2).setText("0")
    td.table.item(r_xl, 1).setText("10")
    td.table.item(r_xl, 2).setText("5")
    td._updating_ui = False
    td._dirty_x = td._dirty_y = True
    td._apply_to_selected_points()
    # table values are in the current unit (cm) -> stored in mm
    assert w.current_unit.value == "cm"
    assert g_get(w, 2, "XL") == (100.0, 50.0)
    ctrl_key(w, Qt.Key.Key_Z)
    assert g_get(w, 2, "XL") == (0.0, 0.0)
    ctrl_key(w, Qt.Key.Key_Y)
    assert g_get(w, 2, "XL") == (100.0, 50.0)
    no_errors()


def test_cancel_model_grading_and_undo(w):
    g_reset(w)
    g_set(w, 2, {"XL": (10, 5), "S": (-10, -5)})
    trigger(w, "Cancel model grading")
    assert g_get(w, 2, "XL") == (0.0, 0.0) and g_get(w, 2, "S") == (0.0, 0.0)
    ctrl_key(w, Qt.Key.Key_Z)
    assert g_get(w, 2, "XL") == (10.0, 5.0)
    no_errors()


def test_display_hide_graded_sizes(w):
    from PySide6.QtWidgets import QGraphicsPathItem
    g_reset(w)
    g_set(w, 2, {"XL": (10, 5)})
    w.canvas.render_project(w.project)
    n_on = sum(isinstance(i, QGraphicsPathItem) and i.zValue() == 60 for i in w.canvas._x9_nest_items)
    assert n_on == 1
    trigger(w, "Display / Hide graded sizes")
    assert g_ss(w)["visible"] is False
    n_off = sum(isinstance(i, QGraphicsPathItem) and i.zValue() == 60 for i in w.canvas._x9_nest_items)
    assert n_off == 0
    trigger(w, "Display / Hide graded sizes")
    assert g_ss(w)["visible"] is True
    no_errors()


def test_rotate_grading_90(w):
    from Tools.Grading.sub_tools.Pro_Grading_Rules_And_Alignment.module import RotateGradingDialog
    g_reset(w)
    g_set(w, 2, {"XL": (10, 0)})
    g_select(w, 2)
    dlg = RotateGradingDialog(w, w)
    dlg.sp_ang.setValue(90.0)
    dlg._apply_rot()
    dx, dy = g_get(w, 2, "XL")
    assert abs(dx) < 1e-3 and abs(dy - 10) < 1e-3
    assert len(w.undo_stack._undo_stack) == 1
    no_errors()


def test_rotate_grading_without_selection_changes_nothing(w):
    from Tools.Grading.sub_tools.Pro_Grading_Rules_And_Alignment.module import RotateGradingDialog
    g_reset(w)
    g_set(w, 0, {"XL": (10, 0)})
    dlg = RotateGradingDialog(w, w)
    dlg.sp_ang.setValue(90.0)
    dlg._apply_rot()
    assert g_get(w, 0, "XL") == (10.0, 0.0)
    assert len(w.undo_stack._undo_stack) == 0
    no_errors()


def test_alignment_temporary_and_permanent(w):
    from Tools.Grading.sub_tools.Pro_Grading_Rules_And_Alignment.module import PermanentAndTemporaryAlignmentDialog
    g_reset(w)
    g_set(w, 2, {"XL": (10, 5)})
    g_set(w, 3, {"XL": (10, 0)})
    g_select(w, 2)
    dlg = PermanentAndTemporaryAlignmentDialog(w, w)
    dlg.rb_temp.setChecked(True)
    dlg._apply_alignment()
    assert piece(w)._x9_temp_align_shift["XL"] == (-10.0, -5.0)
    assert g_get(w, 3, "XL") == (10.0, 0.0)                # data untouched
    dlg._reset_temp_alignment()
    assert piece(w)._x9_temp_align_shift == {}
    dlg.rb_perm.setChecked(True)
    dlg._apply_alignment()
    assert g_get(w, 2, "XL") == (0.0, 0.0)
    assert g_get(w, 3, "XL") == (0.0, -5.0)
    no_errors()


def test_temporary_alignment_is_drawn(w):
    from PySide6.QtWidgets import QGraphicsPathItem
    g_reset(w)
    g_set(w, 2, {"XL": (10, 5)})
    w.canvas.render_project(w.project)

    def nest_rect():
        its = [i for i in w.canvas._x9_nest_items if isinstance(i, QGraphicsPathItem) and i.zValue() == 60]
        return its[0].path().boundingRect()
    r0 = nest_rect()
    piece(w)._x9_temp_align_shift = {"XL": (-10.0, -5.0)}
    w.canvas.render_project(w.project)
    r1 = nest_rect()
    assert abs((r0.left() - r1.left()) - 10.0) < 1e-6 and abs((r0.top() - r1.top()) - 5.0) < 1e-6


def test_modify_one_size_arrow_keys(w):
    g_reset(w)
    g_set(w, 2, {"XL": (10, 5), "2XL": (20, 10)})
    g_select(w, 2)
    w._x9_modify_one_size = "XL"
    H.guarded(QTest.keyClick, w.canvas.viewport(), Qt.Key.Key_Right)
    H.pump(30)
    H.guarded(QTest.keyClick, w.canvas.viewport(), Qt.Key.Key_Down, Qt.KeyboardModifier.ShiftModifier)
    H.pump(30)
    assert g_get(w, 2, "XL") == (11.0, 10.0)
    assert g_get(w, 2, "2XL") == (20.0, 10.0)
    ctrl_key(w, Qt.Key.Key_Z)
    assert g_get(w, 2, "XL") == (11.0, 5.0)
    w._x9_modify_one_size = None
    no_errors()


def test_auto_grade_nearby_arc_length(w):
    from Tools.Grading.sub_tools.Pro_Grading_Rules_And_Alignment.module import AutoGradeNearbyDialog
    from models.project import PatternPoint
    g_reset(w)
    pc = piece(w)
    pc.points.insert(2, PatternPoint(250.0, 250.0, "corner", True))   # on bottom edge, 250 from (0,250)
    w.canvas.render_project(w.project)
    g_set(w, 1, {"XL": (0, 10)})        # (0,250)
    g_set(w, 3, {"XL": (30, 10)})       # (750,250)
    g_set(w, 0, {"XL": (0, 0)})
    g_set(w, 4, {"XL": (0, 0)})
    g_select(w, 2)
    dlg = AutoGradeNearbyDialog(w, w)
    dlg._accept_commit()
    dx, dy = g_get(w, 2, "XL")
    assert abs(dx - 10.0) < 1e-3 and abs(dy - 10.0) < 1e-3   # 250 / 750 of the way
    no_errors()


def test_grade_notches_and_internals(w):
    from Tools.Grading.sub_tools.Gemini_X9_Exact_Grading.module import graded_internal_geometry
    from models.project import InternalLine, Notch
    g_reset(w)
    pc = piece(w)
    pc.notches.append(Notch(375.0, 250.0, 90.0, 6.0, edge_idx=1))
    pc.internal_lines.append(InternalLine(375.0, 0.0, 375.0, 250.0))
    g_set(w, 1, {"XL": (0, 10)})
    g_set(w, 2, {"XL": (20, 10)})
    g = graded_internal_geometry(pc, "XL", g_ss(w))
    nx, ny, _, _ = g["notches"][0]
    assert abs(nx - 385.0) < 1e-6 and abs(ny - 260.0) < 1e-6
    x1, y1, x2, y2 = g["lines"][0]
    assert (x1, y1) == (375.0, 0.0) and abs(x2 - 385.0) < 1e-6 and abs(y2 - 260.0) < 1e-6
    w.selected_piece = pc
    trigger(w, "Grade Notches & Internals")
    assert pc._x9_grade_internals is True
    assert any(i.zValue() == 61 for i in w.canvas._x9_nest_items)
    trigger(w, "Grade Notches & Internals")
    assert pc._x9_grade_internals is False
    no_errors()


def test_update_size_indexes_preserves_data(w):
    from Tools.Grading.sub_tools.Pro_Grading_Rules_And_Alignment.module import UpdateSizeIndexesDialog
    g_reset(w)
    g_set(w, 2, {"S": (-10, -5), "XL": (10, 5)})
    dlg = UpdateSizeIndexesDialog(w, w)
    ss = g_ss(w)
    dlg.tbl.item(ss["sizes"].index("S"), 1).setText("XS")
    dlg.tbl.item(ss["sizes"].index("L"), 1).setText("LG")
    dlg._commit()
    ss = g_ss(w)
    assert ss["sizes"][0] == "XS" and ss["base_size"] == "LG"
    gd = piece(w).points[2].x9_grade
    assert tuple(gd["XS"]) == (-10.0, -5.0) and tuple(gd["XL"]) == (10.0, 5.0)
    assert "S" not in gd and "L" not in gd and tuple(gd["LG"]) == (0.0, 0.0)
    ctrl_key(w, Qt.Key.Key_Z)
    assert g_ss(w)["sizes"][0] == "S"
    no_errors()


def test_grading_grid_toggle(w):
    g_reset(w)
    n0 = len(w.canvas._x9_nest_items)
    trigger(w, "Grading Grid")
    assert g_ss(w)["show_grid"] is True
    assert len(w.canvas._x9_nest_items) > n0 + 50
    trigger(w, "Grading Grid")
    assert g_ss(w)["show_grid"] is False
    no_errors()


def test_create_style_size_dialog_opens(w):
    g_reset(w)
    trigger(w, "Create Style Size")
    assert any("Create Style Size" in d for d in H.LOG.dialogs)
    no_errors()


# =========================================================== Assembly / Marry Pieces
def _two_pieces(w):
    from models.project import Notch, PatternPiece, PatternPoint
    p = reset(w, "Measurement & Verification")
    b = PatternPiece(name="Panel B", code="B-01",
                     points=[PatternPoint(0, 0, "corner", True), PatternPoint(0, 250, "corner", True),
                             PatternPoint(300, 250, "corner", True), PatternPoint(300, 0, "corner", True)],
                     position=(1100.0, 100.0))
    b.notches.append(Notch(0.0, 100.0, 180.0, 6.0, edge_idx=0))
    w.project.pieces.append(b)
    w.canvas.render_project(w.project)
    H.fit_project(w)
    return p, b


def _click_scene_xy(w, x, y):
    H.click_scene(w, QPointF(x, y))
    H.pump(30)


def test_assembly_pieces_native(w):
    if hasattr(w, "_measure_check_ctrl"):
        pytest.skip("optional Measure & Check add-on installed - it owns the tool")
    a, b = _two_pieces(w)
    click_tool(w, "Assembly Pieces")
    assert w._assembly_native.mode == "Assembly Pieces"
    assert mgr(w).get_active_tool() == "Assembly Pieces"
    geom_before = [(q.x, q.y) for q in b.points]
    _click_scene_xy(w, 830, 225)          # right edge of the fixed piece
    _click_scene_xy(w, 1100, 225)         # left edge of the piece to move
    assert b.position == pytest.approx((830.0, 100.0), abs=1e-3)
    assert abs(b.rotation_deg) < 1e-6
    assert [(q.x, q.y) for q in b.points] == geom_before        # contour untouched
    rep = w._assembly_native.last_report
    assert rep["len_a"] == pytest.approx(250) and rep["diff"] == pytest.approx(0)
    assert rep["notches_b"] == [100.0]
    assert w.undo_stack._undo_stack[-1][0] == "Assembly Pieces"
    undo(w)
    assert w.project.pieces[1].position == (1100.0, 100.0)
    esc(w)
    assert w._assembly_native.mode == ""
    no_errors()


def test_marry_pieces_native_rotates(w):
    if hasattr(w, "_measure_check_ctrl"):
        pytest.skip("optional Measure & Check add-on installed")
    a, b = _two_pieces(w)
    click_tool(w, "Marry Pieces")
    _click_scene_xy(w, 80, 225)           # left edge of fixed piece (runs down)
    _click_scene_xy(w, 1400, 225)         # right edge of B (runs up)
    assert abs(abs(b.rotation_deg) - 180.0) < 1e-6
    assert b.position == pytest.approx((380.0, 350.0), abs=1e-3)
    from ui.assembly_marry_native import piece_to_scene
    assert piece_to_scene(b, 300, 250) == pytest.approx((80.0, 100.0), abs=1e-3)
    no_errors()


def test_assembly_tool_switch_releases(w):
    if hasattr(w, "_measure_check_ctrl"):
        pytest.skip("optional Measure & Check add-on installed")
    _two_pieces(w)
    click_tool(w, "Assembly Pieces")
    _click_scene_xy(w, 830, 225)
    assert w._assembly_native.first is not None
    click_tool(w, "Marry Pieces")
    assert w._assembly_native.mode == "Marry Pieces" and w._assembly_native.first is None
    click_tool(w, "Measure Distance (2-Pt)")
    assert w._assembly_native.mode == ""
    assert mgr(w).active_interactive_tool_count() <= 1
    no_errors()


# ============================================================ P0 Geometry Editing
def ge_reset(w):
    p = reset(w, "Geometry Editing")
    for cb in w.right_panel.layer_checks.values():
        cb.setChecked(True)
    H.pump(20)
    return p


def rp(w):
    return w.right_panel


def test_geom_click_selects_point_and_panel_shows_it(w):
    p = ge_reset(w)
    click_local(w, p, 750, 250)
    assert w.canvas.selected_pt_idx == 2
    assert rp(w).pt_x_edit.text() == "75.00" and rp(w).pt_y_edit.text() == "-25.00"
    assert rp(w).sec_len_edit.text() == "25"                     # 750,250 -> 750,0
    assert "Point 3 of 4" in rp(w).lbl_geom_info.text()
    no_errors()


def test_geom_click_empty_clears_selection(w):
    p = ge_reset(w)
    click_local(w, p, 750, 250)
    assert w.canvas.selected_pt_idx == 2
    click_local(w, p, 1400, 900)                                 # far away from everything
    assert w.canvas.selected_pt_idx == -1 and w.canvas.selected_seg_idx == -1
    no_errors()


def test_geom_shift_click_multi_select(w):
    p = ge_reset(w)
    click_local(w, p, 750, 250)
    vp = w.canvas.viewport()
    pos = H.scene_to_viewport(w, H.piece_scene_point(w, p, (750, 0)))
    H.guarded(QTest.mouseClick, vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.ShiftModifier, pos)
    H.pump(40)
    assert w.canvas.selected_pt_indices == {2, 3}
    no_errors()


def test_geom_edge_select_red_highlight(w):
    from PySide6.QtWidgets import QGraphicsLineItem
    from canvas.cad_canvas import PieceGraphicsItem
    p = ge_reset(w)
    click_local(w, p, 375, 250)                                  # bottom edge
    assert w.canvas.selected_seg_idx == 1
    assert w.canvas.selected_pt_indices == {1, 2}                # a section selects its two end points
    pgi = [i for i in w.canvas.scene.items() if isinstance(i, PieceGraphicsItem)][0]
    reds = [c for c in pgi.childItems() if isinstance(c, QGraphicsLineItem) and c.pen().color().name().upper() == "#E11D48"]
    assert reds, "selected straight section must be drawn red"
    no_errors()


def test_geom_curve_section_distinct_highlight(w):
    from PySide6.QtWidgets import QGraphicsLineItem
    from canvas.cad_canvas import PieceGraphicsItem
    p = ge_reset(w)
    a = piece(w).points[1]
    a.ctrl_x, a.ctrl_y, a.ctrl2_x, a.ctrl2_y = 250.0, 320.0, 500.0, 320.0
    w.canvas.render_project(w.project)
    click_local(w, p, 375, 302.5)                                # on the curve (t=0.5 -> y=302.5)
    assert w.canvas.selected_seg_idx == 1
    pgi = [i for i in w.canvas.scene.items() if isinstance(i, PieceGraphicsItem)][0]
    mag = [c for c in pgi.childItems() if isinstance(c, QGraphicsLineItem) and c.pen().color().name().upper() == "#C026D3"]
    assert len(mag) == 16
    no_errors()


def test_point_type_radio_changes_data_with_undo(w):
    p = ge_reset(w)
    click_local(w, p, 750, 250)
    assert piece(w).points[2].is_grade_point is True
    rp(w).rb_geom.setChecked(True)
    H.pump(20)
    assert piece(w).points[2].is_grade_point is False and piece(w).points[2].point_type == "corner"
    rp(w).rb_curve.setChecked(True)
    H.pump(20)
    assert piece(w).points[2].point_type == "curve"
    undo(w)
    undo(w)
    assert piece(w).points[2].is_grade_point is True and piece(w).points[2].point_type == "corner"
    no_errors()


def test_move_point_to_and_undo(w):
    p = ge_reset(w)
    click_local(w, p, 750, 250)
    rp(w).pt_x_edit.setText("80")
    rp(w).pt_y_edit.setText("-30")
    rp(w).btn_move_to.click()
    H.pump(20)
    q = piece(w).points[2]
    assert (q.x, q.y) == (800.0, 300.0)
    assert len(w.undo_stack._undo_stack) == 1
    undo(w)
    q = piece(w).points[2]
    assert (q.x, q.y) == (750.0, 250.0)                         # undo restores the BEFORE state
    no_errors()


def test_move_point_invalid_input_changes_nothing(w):
    p = ge_reset(w)
    click_local(w, p, 750, 250)
    rp(w).pt_x_edit.setText("abc")
    rp(w).btn_move_to.click()
    rp(w).pt_dx_edit.setText("1e9")
    rp(w).btn_move_by.click()
    H.pump(20)
    q = piece(w).points[2]
    assert (q.x, q.y) == (750.0, 250.0)
    assert len(w.undo_stack._undo_stack) == 0
    assert "#DC2626" in rp(w).pt_x_edit.styleSheet()
    assert "Invalid input" in w.statusBar().currentMessage()
    no_errors()


def test_move_point_by_dx_dy_dl(w):
    p = ge_reset(w)
    click_local(w, p, 750, 250)
    rp(w).pt_dx_edit.setText("1")
    rp(w).pt_dy_edit.setText("2")                                # +Y is up
    rp(w).btn_move_by.click()
    H.pump(20)
    q = piece(w).points[2]
    assert (q.x, q.y) == (760.0, 230.0)
    click_local(w, p, 0, 250)                                    # point 1, next point is 2
    rp(w).pt_dl_edit.setText("-5")                               # move 5 cm back along the section
    rp(w).btn_move_by.click()
    H.pump(20)
    q1 = piece(w).points[1]
    assert q1.x < 0 and abs(q1.y - 250 - (230 - 250) / math.hypot(760, -20) * -50) < 0.05
    no_errors()


def test_section_length_edit(w):
    p = ge_reset(w)
    click_local(w, p, 0, 250)                                    # section 1 -> 2 (750 mm)
    assert rp(w).sec_len_edit.text() == "75"
    rp(w).sec_len_edit.setText("60")
    QTest.keyClick(rp(w).sec_len_edit, Qt.Key.Key_Return)
    H.pump(30)
    a, b = piece(w).points[1], piece(w).points[2]
    assert abs(math.hypot(b.x - a.x, b.y - a.y) - 600.0) < 0.05
    undo(w)
    a, b = piece(w).points[1], piece(w).points[2]
    assert abs(math.hypot(b.x - a.x, b.y - a.y) - 750.0) < 1e-6
    rp(w).sec_len_edit.setText("0")
    QTest.keyClick(rp(w).sec_len_edit, Qt.Key.Key_Return)
    assert abs(math.hypot(b.x - a.x, b.y - a.y) - 750.0) < 1e-6
    no_errors()


def test_select_all_geom(w):
    p = ge_reset(w)
    click_local(w, p, 750, 250)
    rp(w).btn_sel_all.click()
    H.pump(20)
    assert w.canvas.selected_pt_indices == {0, 1, 2, 3}
    assert "4 points selected" in rp(w).lbl_geom_info.text()
    no_errors()


def test_drag_point_undo_restores_original(w):
    p = ge_reset(w)
    click_local(w, p, 750, 250)
    drag_local(w, p, (750, 250), (800, 300))
    q = piece(w).points[2]
    moved = (q.x, q.y)
    assert moved != (750.0, 250.0)
    undo(w)
    q = piece(w).points[2]
    assert (q.x, q.y) == (750.0, 250.0)
    no_errors()


@pytest.mark.parametrize("key", ["seam_allowance", "cut_line", "seam_line", "notches", "grain_line", "points"])
def test_layer_toggle_never_changes_geometry(w, key):
    ge_reset(w)
    fp = H.project_fingerprint(w.project)
    rp(w).layer_checks[key].setChecked(False)
    H.pump(20)
    assert w.canvas.layer_visibility[key] is False
    assert H.project_fingerprint(w.project) == fp
    assert len(w.undo_stack._undo_stack) == 0
    rp(w).layer_checks[key].setChecked(True)
    no_errors()


def test_seam_allowance_layer_hides_cut_contour_only(w):
    from canvas.cad_canvas import PieceGraphicsItem
    ge_reset(w)
    pgi = lambda: [i for i in w.canvas.scene.items() if isinstance(i, PieceGraphicsItem)][0]
    assert pgi().polygon().boundingRect().width() == pytest.approx(770.0)
    rp(w).layer_checks["seam_allowance"].setChecked(False)
    H.pump(20)
    assert pgi().polygon().boundingRect().width() == pytest.approx(750.0)
    rp(w).layer_checks["seam_allowance"].setChecked(True)


def test_hidden_points_layer_not_selectable(w):
    p = ge_reset(w)
    rp(w).layer_checks["points"].setChecked(False)
    H.pump(20)
    gf = w._geom_vp_filter
    assert gf._find_nearest_piece_point(H.piece_scene_point(w, p, (750, 250))) is None
    click_local(w, p, 375, 125)                                  # inside, away from edges
    assert w.canvas.selected_pt_idx == -1 and w.canvas.selected_seg_idx == -1
    click_local(w, p, 750, 250)                                  # corner: only a section can be picked
    assert w.canvas.selected_seg_idx in (1, 2)
    rp(w).layer_checks["points"].setChecked(True)
    no_errors()


def test_hidden_contour_layers_edges_not_selectable(w):
    p = ge_reset(w)
    rp(w).layer_checks["seam_line"].setChecked(False)
    rp(w).layer_checks["cut_line"].setChecked(False)
    H.pump(20)
    click_local(w, p, 375, 250)
    assert w.canvas.selected_seg_idx == -1
    no_errors()


def test_pick_tolerance_is_zoom_independent(w):
    p = ge_reset(w)
    gf = w._geom_vp_filter
    z0 = w.canvas.zoom_factor
    t0 = gf._tol(18)
    w.canvas.scale(4.0, 4.0)
    w.canvas._sync_zoom_factor()
    H.pump(20)
    assert gf._tol(18) == pytest.approx(t0 / 4.0, rel=1e-3)
    w.canvas.centerOn(H.piece_scene_point(w, p, (750, 250)))
    H.pump(20)
    # 10 screen pixels off the point still selects it at the higher zoom
    vp = w.canvas.viewport()
    pos = H.scene_to_viewport(w, H.piece_scene_point(w, p, (750, 250)))
    pos.setX(pos.x() - 10)
    H.guarded(QTest.mouseClick, vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, pos)
    H.pump(40)
    assert w.canvas.selected_pt_idx == 2
    H.fit_project(w)
    assert z0 > 0
    no_errors()


def test_temp_props_box_refreshes_with_selection(w):
    p = ge_reset(w)
    click_tool(w, "Set Segment Length")
    box = w.subtool_temp_box
    click_local(w, p, 375, 250)                                  # bottom edge 750 mm
    H.pump(30)
    assert box.spin_a.value() == pytest.approx(75.0)
    click_local(w, p, 0, 125)                                    # left edge 250 mm
    H.pump(30)
    assert box.spin_a.value() == pytest.approx(25.0)
    esc(w)
    no_errors()


# ================================================================ P4 Settings
def _settings_dialog(w):
    from ui.dialogs import EditorSettingsDialog
    return EditorSettingsDialog(w, w)


def test_settings_dialog_prefilled_from_current_state(w):
    reset(w, "Pattern Management")
    d = _settings_dialog(w)
    assert d.cb_unit.currentText() == w.current_unit.value
    assert d.sp_grid.value() == pytest.approx(w.canvas.grid_step_mm)
    assert d.sp_sa.value() == pytest.approx(1.0) and d.sp_notch.value() == pytest.approx(6.0)
    assert d.kb_table.editTriggers() == d.kb_table.EditTrigger.NoEditTriggers
    assert all(sp.isReadOnly() for sp in d.layer_number_spins.values())


def test_settings_apply_affects_editor_and_persists(w, tmp_path):
    from core.app_settings import AppSettings
    reset(w, "Pattern Management")
    d = _settings_dialog(w)
    d.cb_unit.setCurrentText("mm")
    d.sp_grid.setValue(25.0)
    d.cb_grid.setChecked(False)
    d._set_bg("#EEF2FF")
    d.sp_sa.setValue(1.5)
    d.sp_notch.setValue(9.0)
    d.cb_corner.setCurrentText("bevel")
    d.sp_auto.setValue(7)
    d.path_proj.setText(str(tmp_path))
    d.cb_layers["notches"].setChecked(False)
    d.sp_pick.setValue(200)
    assert d._apply()
    # live effect
    assert w.current_unit.value == "mm"
    assert w.canvas.grid_step_mm == 25.0 and w.canvas.show_grid is False
    assert w._act_toggle_grid.isChecked() is False
    assert w.canvas.backgroundBrush().color().name().upper() == "#EEF2FF"
    assert w.canvas.layer_visibility["notches"] is False
    assert w.right_panel.layer_checks["notches"].isChecked() is False
    assert w._spd_autobackup_timer.isActive() and w._spd_autobackup_timer.interval() == 7 * 60000
    assert w._geom_vp_filter._tol(10) == pytest.approx(20.0 / w.canvas.zoom_factor)
    # persisted: a fresh reader (= next start-up) sees the same values
    s2 = AppSettings(w._spd_settings.path).load()
    assert s2.get("unit") == "mm" and s2.get("grid_step_mm") == 25.0 and s2.get("show_grid") is False
    assert s2.get("default_sa_mm") == 15.0 and s2.get("default_notch_depth_mm") == 9.0
    assert s2.get("default_corner") == "bevel" and s2.get("background") == "#EEF2FF"
    assert s2.get("layer/notches") is False and s2.get("auto_backup_min") == 7
    assert s2.get("project_folder") == str(tmp_path) and s2.get("pick_tolerance_pct") == 200
    assert w._default_dir() == str(tmp_path)


def test_settings_defaults_used_by_new_pieces_and_notches(w):
    reset(w, "Drafting Tools")
    st = w._spd_settings
    snap = dict(st.values)
    st.update({"default_sa_mm": 15.0, "default_corner": "bevel", "default_notch_depth_mm": 9.0})
    try:
        n0 = len(w.project.pieces)
        click_tool(w, "Draw Rectangle")
        assert len(w.project.pieces) == n0 + 1
        newp = w.project.pieces[-1]
        assert newp.seam_allowance_mm == 15.0 and newp.join_style == "bevel"
        reset(w, "Garment Construction")
        click_tool(w, "Create Percent Notch")
        click_local(w, piece(w), 375, 250)
        assert piece(w).notches, "percent notch not created"
        assert piece(w).notches[-1].depth_mm == 9.0
        assert piece(w).seam_allowance_mm == 10.0          # existing piece untouched
    finally:
        st.values = snap
    no_errors()


def test_settings_restored_on_restart(w):
    """A second window built from the same settings file starts with the stored values."""
    w._spd_settings.update({"unit": "inch", "grid_step_mm": 12.5, "show_grid": True, "layer/points": False})
    assert w._spd_settings.save()
    w2 = H.build_window(fresh_settings=False)
    try:
        assert w2.current_unit.value == "inch"
        assert w2.canvas.grid_step_mm == 12.5
        assert w2.canvas.layer_visibility["points"] is False
        assert w2.right_panel.layer_checks["points"].isChecked() is False
    finally:
        H.shutdown(w2)
        w._spd_settings.update({"unit": "cm", "grid_step_mm": 50.0, "layer/points": True})
        w._spd_settings.save()
        from core.app_settings import apply_to_window
        apply_to_window(w)


def test_settings_invalid_values_rejected(w):
    from core.app_settings import AppSettings, validate
    assert validate("grid_step_mm", 0.0)[0] is False
    assert validate("grid_step_mm", "abc")[0] is False
    assert validate("unit", "furlong")[0] is False
    assert validate("background", "red")[0] is False
    assert validate("auto_backup_min", 500)[0] is False
    s = w._spd_settings
    before = dict(s.values)
    assert s.update({"grid_step_mm": 25.0, "unit": "furlong"}) == ["unit"]
    assert s.values == before                          # nothing applied when one value is invalid
    # corrupt file -> defaults, reported
    import os
    bad = os.path.join(os.path.dirname(s.path), "bad.ini")
    with open(bad, "w") as fh:
        fh.write("[General]\ngrid_step_mm=-5\nunit=xx\nshow_grid=true\n")
    s3 = AppSettings(bad).load()
    assert s3.get("grid_step_mm") == 50.0 and s3.get("unit") == "cm"
    assert set(s3.invalid_on_load) == {"grid_step_mm", "unit"}


def test_settings_cancel_and_reset(w):
    reset(w, "Pattern Management")
    s = w._spd_settings
    snap = dict(s.values)
    d = _settings_dialog(w)
    d.sp_grid.setValue(99.0)
    d.reject()
    assert s.values == snap and w.canvas.grid_step_mm == snap["grid_step_mm"]
    d = _settings_dialog(w)
    d.sp_grid.setValue(99.0)
    d._reset_fields()
    assert d.sp_grid.value() == 50.0 and d.sp_sa.value() == 1.0
    assert s.values == snap                            # reset only refills the fields


def test_settings_invalid_folder_blocks_apply(w, tmp_path):
    reset(w, "Pattern Management")
    f = tmp_path / "afile.txt"
    f.write_text("x")
    d = _settings_dialog(w)
    d.path_proj.setText(str(f))
    snap = dict(w._spd_settings.values)
    assert d._apply() is False
    assert "file, not a folder" in d.lbl_err.text()
    assert w._spd_settings.values == snap


def test_autobackup_writes_rolling_copy(w, tmp_path):
    from core.app_settings import run_autobackup
    reset(w, "Pattern Management")
    w._spd_settings.update({"project_folder": str(tmp_path), "auto_backup": True})
    path = run_autobackup(w)
    assert path and os.path.isfile(path) and path.startswith(str(tmp_path))
    assert run_autobackup(w) is None                   # unchanged project -> no rewrite
    piece(w).points[0].x = 5.0
    assert run_autobackup(w) == path                   # same rolling file, overwritten
    from persistence.spd_format import load_spd_project
    res = load_spd_project(path)
    proj = res[0] if isinstance(res, tuple) else res
    assert any(abs(pc.points[0].x - 5.0) < 1e-6 for pc in proj.pieces)


def test_grid_toggle_and_unit_combo_persist(w):
    from core.app_settings import AppSettings
    reset(w, "Pattern Management")
    w._act_toggle_grid.trigger()
    s2 = AppSettings(w._spd_settings.path).load()
    assert s2.get("show_grid") == w.canvas.show_grid
    w._act_toggle_grid.trigger()
    w.unit_combo.setCurrentText("mm")
    assert AppSettings(w._spd_settings.path).load().get("unit") == "mm"
    w.unit_combo.setCurrentText("cm")


def test_dxf_export_options(w, tmp_path):
    import ezdxf
    from Tools.Pattern_Management.sub_tools.Export_AAMA_DXF.module import export_project_to_aama_dxf
    reset(w, "Pattern Management")
    from models.project import Notch
    piece(w).notches.append(Notch(375.0, 250.0))
    f1, f2 = str(tmp_path / "a.dxf"), str(tmp_path / "b.dxf")
    export_project_to_aama_dxf(w.project, f1, True, True)
    export_project_to_aama_dxf(w.project, f2, False, False)

    def layers(fp):
        doc = ezdxf.readfile(fp)
        out = []
        for b in doc.blocks:
            if b.name.startswith("*"):
                continue
            out += [(e.dxftype(), e.dxf.layer) for e in b]
        return out
    l1, l2 = layers(f1), layers(f2)
    assert ("TEXT", "8") in l1 and ("TEXT", "8") not in l2
    assert ("LINE", "7") in l1 and ("LINE", "7") not in l2
    assert ("LINE", "4") in l1 and ("LINE", "4") not in l2
    assert ("LWPOLYLINE", "1") in l1 and ("LWPOLYLINE", "1") in l2
