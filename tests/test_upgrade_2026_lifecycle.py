"""Automated tests for the 2026-12 zero-regression upgrade (directive Phase 8, A-F).

Run:  QT_QPA_PLATFORM=offscreen python -m pytest -q tests/test_upgrade_2026_lifecycle.py
"""
from __future__ import annotations

import copy
import os
import sys
import tempfile

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from tests import gui_harness as H  # noqa: E402
from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent, QShortcut  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QToolButton  # noqa: E402

# Toolbar sizes recorded from the ORIGINAL project (baseline audit) - must never shrink.
BASELINE_TOOLBAR_COUNTS = {
    "Pattern Management": 12, "Geometry Editing": 19, "Drafting Tools": 11,
    "Garment Construction": 20, "Pattern Grading": 10, "Measurement & Verification": 8,
    "Shape Generator": 15,
}
BASELINE_MENU_COUNTS = {"File": 7, "Edit": 2, "View": 1, "Settings": 4}


@pytest.fixture(scope="module")
def w():
    win = H.build_window()
    yield win
    H.shutdown(win)


# ----------------------------------------------------------------------------- helpers
def mgr(win):
    return win.tool_lifecycle


def reset(win, group=None):
    from models.project import create_default_sample_project
    m = mgr(win)
    if group and m.active_main_tool != group:
        switch_group(win, group)
    m.cancel_active_tool("test reset")
    win.project = create_default_sample_project()
    win.undo_stack._undo_stack.clear()
    win.undo_stack._redo_stack.clear()
    H.select_first_piece(win)
    cv = win.canvas
    cv.selected_pt_idx, cv.selected_pt_indices, cv.selected_seg_idx, cv.selected_il_idx = -1, set(), -1, -1
    cv.render_project(win.project)
    H.fit_project(win)
    H.LOG.reset()
    return H.first_piece(win)


def switch_group(win, group):
    btn = win.left_panel.buttons[group]
    H.guarded(QTest.mouseClick, btn, Qt.MouseButton.LeftButton)
    H.pump(60)


def actions(win):
    out = {}
    for tb in (win.ctx_tb, win.ctx_tb2):
        for a in tb.actions():
            if a.text():
                out[a.text()] = (tb, a)
    return out


def click_tool(win, name, via="button"):
    tb, act = actions(win)[name]
    btn = tb.widgetForAction(act)
    if via == "button" and isinstance(btn, QToolButton) and btn.isVisible():
        H.guarded(QTest.mouseClick, btn, Qt.MouseButton.LeftButton)
    else:
        H.guarded(act.trigger)
    H.pump(60)


def click_local(win, piece, lx, ly, button=Qt.MouseButton.LeftButton):
    H.click_scene(win, H.piece_scene_point(win, piece, (lx, ly)), button=button)
    H.pump(30)


def esc(win):
    H.guarded(QTest.keyClick, win.canvas.viewport(), Qt.Key.Key_Escape)
    H.pump(40)


def no_errors():
    assert H.LOG.errors == [], "\n".join(H.LOG.errors)


# ============================================================================ A. LIFECYCLE
def test_A1_switch_tool_deactivates_previous(w):
    p = reset(w, "Drafting Tools")
    click_tool(w, "Draw Line / Polygon")
    click_local(w, p, 100, 50)
    click_local(w, p, 300, 80)
    assert mgr(w).get_active_tool() == "Draw Line / Polygon"
    assert len(w._cad_tool_filter.draw_pts) == 2
    preview_items = list(w._cad_tool_filter.draw_items)
    click_tool(w, "Parallel")
    m = mgr(w)
    assert m.get_active_tool() == "Parallel"
    assert w._cad_tool_filter.draw_pts == []
    assert all(it.scene() is None for it in preview_items), "previous tool left preview items in the scene"
    assert w.canvas.interaction_mode == "PARALLEL_DRAG"
    assert m.active_interactive_tool_count() == 1
    assert m.interactive_tool_owners() == {"Parallel"}
    no_errors()


@pytest.mark.parametrize("group,first,second", [
    ("Garment Construction", "Create Distance Notch", "Add Drill Hole"),
    ("Garment Construction", "Create Grain Axis", "Define Symmetry Axis"),
    ("Garment Construction", "Add Internal Line", "Create Dart"),
    ("Shape Generator", "Draft Line (dX/dY)", "Line Symmetry"),
    ("Shape Generator", "Trim Line", "Extend to Line"),
    ("Geometry Editing", "Add New Point", "Convert Line to Curve"),
    ("Measurement & Verification", "Measure Distance (2-Pt)", "Measure Angle (3-Pt)"),
    ("Drafting Tools", "Text Line", "Edit Parallel"),
])
def test_A2_only_one_interactive_tool_across_engines(w, group, first, second):
    reset(w, group)
    click_tool(w, first)
    m = mgr(w)
    assert m.get_active_tool() == first
    assert m.active_interactive_tool_count() == 1, m.active_engine_states()
    click_tool(w, second)
    assert m.get_active_tool() == second
    owners = m.interactive_tool_owners()
    assert owners == {second}, f"{first} still active after switching: {m.active_engine_states()}"
    assert m.active_interactive_tool_count() == 1
    no_errors()


def test_A3_toolbar_overflow_path_same_as_button(w):
    """A tool started from the toolbar overflow (>>) menu triggers the QAction directly.
    Before the upgrade that path skipped the master engine and behaved differently."""
    for via in ("button", "action"):
        reset(w, "Garment Construction")
        click_tool(w, "Add Pleat (Knife/Box)", via=via)
        assert w._master_gc_interceptor.mode == "PLEAT_EDGE", via
        assert mgr(w).get_active_tool() == "Add Pleat (Knife/Box)"
    no_errors()


def test_A4_reclick_active_tool_cancels(w):
    reset(w, "Drafting Tools")
    click_tool(w, "Draw Line / Polygon")
    assert mgr(w).get_active_tool() == "Draw Line / Polygon"
    click_tool(w, "Draw Line / Polygon")
    assert mgr(w).get_active_tool() == "Select Pattern"
    assert w.canvas.interaction_mode == "SELECT"
    assert mgr(w).active_engine_states() == []


@pytest.mark.parametrize("group,tool", [
    ("Drafting Tools", "Draw Line / Polygon"), ("Drafting Tools", "Parallel"),
    ("Garment Construction", "Create Distance Notch"), ("Garment Construction", "Create Grain Axis"),
    ("Shape Generator", "Draft Line (dX/dY)"), ("Geometry Editing", "Add New Point"),
    ("Measurement & Verification", "Measure Angle (3-Pt)"), ("Pattern Management", "Rotate Piece (deg)"),
])
def test_A5_escape_terminates_tool(w, group, tool):
    p = reset(w, group)
    click_tool(w, tool)
    click_local(w, p, 120, 60)
    esc(w)
    m = mgr(w)
    assert m.get_active_tool() in ("Select Pattern", "Select & Drag Point")
    assert m.active_engine_states() == [], m.active_engine_states()
    assert w.subtool_temp_box.isHidden()
    assert w.canvas.viewport().cursor().shape() == Qt.CursorShape.ArrowCursor


def test_A6_right_click_exit_and_exit_button(w):
    reset(w, "Garment Construction")
    click_tool(w, "Add Drill Hole")
    w._drafting_rmenu_filter._disable_running_subtool()
    assert mgr(w).get_active_tool() == "Select Pattern"
    assert mgr(w).active_engine_states() == []
    click_tool(w, "Add Hem Allowance")
    w.subtool_temp_box.btn_close.click()
    H.pump(20)
    assert mgr(w).get_active_tool() == "Select Pattern"
    assert mgr(w).active_engine_states() == []


def test_A7_main_tool_switch_releases_tool(w):
    reset(w, "Drafting Tools")
    click_tool(w, "Draw Line / Polygon")
    switch_group(w, "Garment Construction")
    m = mgr(w)
    assert m.active_main_tool == "Garment Construction"
    assert m.get_active_tool() == "Select Pattern"
    assert m.active_engine_states() == []
    assert w.left_panel.buttons["Garment Construction"].isChecked()
    assert not w.left_panel.buttons["Drafting Tools"].isChecked()


def test_A8_api_surface(w):
    m = mgr(w)
    for fn in ("activate_tool", "deactivate_tool", "deactivate_current_tool", "get_active_tool",
               "switch_tool", "cancel_active_tool"):
        assert callable(getattr(m, fn))
    reset(w, "Drafting Tools")
    m.activate_tool("Parallel")
    assert m.get_active_tool() == "Parallel"
    m.deactivate_tool("Parallel")
    assert m.get_active_tool() == "Select Pattern"
    m.switch_tool("Edit Parallel")
    assert m.get_active_tool() == "Edit Parallel"
    m.deactivate_current_tool()
    assert m.get_active_tool() is None and m.active_engine_states() == []
    m.cancel_active_tool()
    assert m.get_active_tool() == "Select Pattern"


def test_A9_invariant_over_every_toolbar_tool(w):
    """Click every tool of every Main Tool in sequence without resetting in between."""
    m = mgr(w)
    m.invariant_violations.clear()
    for group in BASELINE_TOOLBAR_COUNTS:
        reset(w, group)
        for name in list(actions(w)):
            if name not in actions(w):
                continue
            click_tool(w, name)
            assert m.active_interactive_tool_count() <= 1, (group, name, m.active_engine_states())
    assert m.invariant_violations == []
    no_errors()


def test_A10_single_dispatch_no_double_execution(w):
    from Tools.Garment_Construction.sub_tools.Gemini_Batch2_Suite.module import apply_slash_and_spread
    p = reset(w, "Garment Construction")
    expected = copy.deepcopy(p)
    apply_slash_and_spread(expected, 40.0)   # dialog default = 4.00 cm
    click_tool(w, "Slash & Spread")
    H.pump(80)
    assert len(w.undo_stack._undo_stack) == 1, "Slash & Spread must be applied exactly once"
    assert [(round(q.x, 4), round(q.y, 4)) for q in H.first_piece(w).points] == \
           [(round(q.x, 4), round(q.y, 4)) for q in expected.points]
    reset(w, "Pattern Management")
    click_tool(w, "Uniform Seam Allowance")
    assert sum(1 for d in H.LOG.dialogs if d.startswith("QInputDialog")) == 1
    reset(w, "Garment Construction")
    click_tool(w, "Align Grain H")
    assert len(w.undo_stack._undo_stack) == 1
    reset(w, "Garment Construction")
    click_tool(w, "Intersection Notch")
    assert sum(1 for d in H.LOG.dialogs if d.startswith("QMessageBox")) == 1


# ============================================================================ B. PROPERTIES
def test_B1_subtool_properties_show_and_restore(w):
    reset(w, "Pattern Management")
    pc = mgr(w).properties
    assert pc.owner == ("main", "Pattern Management")
    click_tool(w, "Rotate Piece (deg)")
    assert pc.owner == ("sub", "Rotate Piece (deg)")
    assert not w.subtool_temp_box.isHidden()
    assert w.subtool_temp_box.title().startswith("Rotate Piece (deg)")
    esc(w)
    assert pc.owner == ("main", "Pattern Management")
    assert w.subtool_temp_box.isHidden()


def test_B2_subtool_completion_restores_main(w):
    p = reset(w, "Measurement & Verification")
    click_tool(w, "Measure Distance (2-Pt)")
    assert mgr(w).properties.owner == ("sub", "Measure Distance (2-Pt)")
    click_local(w, p, 0, 0)
    click_local(w, p, 300, 0)
    H.pump(40)
    assert any("Distance" in m for m in H.LOG.messages)
    assert mgr(w).get_active_tool() == "Select Pattern"
    assert mgr(w).properties.owner == ("main", "Measurement & Verification")
    assert w.subtool_temp_box.isHidden()


def test_B3_main_switch_removes_stale_properties(w):
    reset(w, "Garment Construction")
    click_tool(w, "Add Hem Allowance")
    assert not w.subtool_temp_box.isHidden()
    switch_group(w, "Geometry Editing")
    pc = mgr(w).properties
    assert pc.owner == ("main", "Geometry Editing")
    assert w.subtool_temp_box.isHidden()
    assert w.right_panel.stack.currentIndex() == 1           # point/curve properties
    assert "Geometry Editing" in pc.lbl_title.text()
    switch_group(w, "Pattern Management")
    assert w.right_panel.stack.currentIndex() == 0           # piece properties
    assert [c for c in pc.visible_contexts() if c.startswith("sub:")] == []


def test_B4_temporary_values_never_written_without_apply(w):
    p = reset(w, "Pattern Management")
    click_tool(w, "Rotate Piece (deg)")
    before = H.project_fingerprint(w.project)
    w.subtool_temp_box.spin_a.setValue(33.0)
    click_tool(w, "Select Pattern")
    assert H.project_fingerprint(w.project) == before
    assert p.rotation_deg == 0.0
    click_tool(w, "Rotate Piece (deg)")
    w.subtool_temp_box.spin_a.setValue(33.0)
    w.subtool_temp_box.btn_apply.click()
    assert H.first_piece(w).rotation_deg == 33.0
    assert w.undo_stack._undo_stack[-1][0] == "Rotate Piece"


# ============================================================================ C. CURSOR
def test_C1_tool_cursor_transparent_hotspot_and_restore(w):
    reset(w, "Drafting Tools")
    click_tool(w, "Draw Line / Polygon")
    cur = w.canvas.viewport().cursor()
    assert cur.shape() == Qt.CursorShape.BitmapCursor
    assert (cur.hotSpot().x(), cur.hotSpot().y()) == (16, 16)
    img = cur.pixmap().toImage()
    assert img.hasAlphaChannel()
    assert img.pixelColor(0, 0).alpha() == 0, "cursor background must be transparent"
    mgr(w).activate_tool("Select Pattern")      # Drafting's neutral selection tool
    H.pump(20)
    assert w.canvas.viewport().cursor().shape() == Qt.CursorShape.ArrowCursor
    click_tool(w, "Parallel")
    par = w.canvas.viewport().cursor()
    assert par.shape() == Qt.CursorShape.BitmapCursor
    assert par.pixmap().cacheKey() != cur.pixmap().cacheKey(), "each tool has its own cursor"
    esc(w)
    assert w.canvas.viewport().cursor().shape() == Qt.CursorShape.ArrowCursor


def test_C2_high_dpi_cursor():
    from ui.tool_cursor_manager import build_tool_cursor
    for dpr in (1.0, 1.25, 1.5, 2.0):
        cur = build_tool_cursor("Draw Line / Polygon", dpr)
        pm = cur.pixmap()
        assert abs(pm.devicePixelRatio() - dpr) < 1e-6
        assert pm.width() == int(round(32 * dpr))
        assert (cur.hotSpot().x(), cur.hotSpot().y()) == (16, 16)
        img = pm.toImage()
        cx = cy = int(round(16 * dpr))
        assert img.pixelColor(cx, cy).alpha() > 0, "hotspot must sit on the crosshair centre"


def test_C3_cursor_survives_engine_reassert_and_pan(w):
    p = reset(w, "Garment Construction")
    click_tool(w, "Create Distance Notch")
    expected = mgr(w).cursors.expected_cursor()
    H.move_scene(w, H.piece_scene_point(w, p, (200, 100)))   # master engine re-asserts on move
    assert w.canvas.viewport().cursor().pixmap().cacheKey() == expected.pixmap().cacheKey()
    vp = w.canvas.viewport()
    pos = H.scene_to_viewport(w, H.piece_scene_point(w, p, (200, 100)))
    H.guarded(QTest.mousePress, vp, Qt.MouseButton.MiddleButton, Qt.KeyboardModifier.NoModifier, pos)
    H.guarded(QTest.mouseRelease, vp, Qt.MouseButton.MiddleButton, Qt.KeyboardModifier.NoModifier, pos)
    H.pump(30)
    assert w.canvas.viewport().cursor().pixmap().cacheKey() == expected.pixmap().cacheKey()
    esc(w)


# ============================================================================ D. INDEPENDENT INTEGRITY
def test_D1_no_tool_removed_or_disabled(w):
    for group, n in BASELINE_TOOLBAR_COUNTS.items():
        reset(w, group)
        acts = actions(w)
        assert len(acts) >= n, (group, len(acts), n)
        assert all(a.isEnabled() for _, a in acts.values()), group
    counts = {a.text(): len(a.menu().actions()) for a in w.menuBar().actions() if a.menu()}
    for menu, n in BASELINE_MENU_COUNTS.items():
        assert counts.get(menu, 0) >= n, (menu, counts.get(menu))


def test_D2_repairing_one_tool_keeps_others_working(w):
    # Tool A (Text Line) was repaired; Tool B (Parallel) and Tool C (Draw Line) must still work.
    p = reset(w, "Drafting Tools")
    click_tool(w, "Text Line")
    click_local(w, p, 100, 100)
    click_local(w, p, 400, 100)
    assert any(il.line_type == "text" for il in H.first_piece(w).internal_lines)
    p = reset(w, "Drafting Tools")
    click_tool(w, "Parallel")
    vp = w.canvas.viewport()
    a = H.scene_to_viewport(w, H.piece_scene_point(w, p, (375, 0)))
    b = H.scene_to_viewport(w, H.piece_scene_point(w, p, (375, 40)))
    H.guarded(QTest.mousePress, vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, a)
    H.guarded(QTest.mouseMove, vp, b)
    H.guarded(QTest.mouseRelease, vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, b)
    H.pump(40)
    assert len(H.first_piece(w).internal_lines) >= 1
    p = reset(w, "Drafting Tools")
    click_tool(w, "Draw Line / Polygon")
    for x, y in ((100, 50), (300, 50), (300, 200)):
        click_local(w, p, x, y)
    click_local(w, p, 300, 200, button=Qt.MouseButton.RightButton)   # right-click -> End Line / Exit menu
    no_errors()


# ============================================================================ E. DOCUMENT INTEGRITY
def _rich_project(w):
    """A document exercising curves, notches, internal lines, drill holes and two pieces."""
    from models.project import DrillHole, InternalLine, Notch, PatternPiece, PatternPoint, create_default_sample_project
    proj = create_default_sample_project()
    p = proj.pieces[0]
    p.points[1].ctrl_x, p.points[1].ctrl_y = 250.0, 300.0
    p.points[1].ctrl2_x, p.points[1].ctrl2_y = 500.0, 300.0
    p.notches.append(Notch(375.0, 0.0, 0.0, 6.0, 3.0, "V", edge_idx=3))
    p.internal_lines.append(InternalLine(100.0, 20.0, 100.0, 230.0, "construction"))
    p.drill_holes.append(DrillHole(375.0, 125.0, 4.0))
    q = PatternPiece("Sleeve", "SLV-01", points=[PatternPoint(0, 80), PatternPoint(60, 400), PatternPoint(300, 400), PatternPoint(360, 80), PatternPoint(180, 0)], position=(950.0, 100.0))
    proj.pieces.append(q)
    return proj


def test_E1_spd_save_reopen_roundtrip(w):
    from persistence.spd_format import load_spd_project, save_spd_project
    proj = _rich_project(w)
    fp0 = H.project_fingerprint(proj)
    with tempfile.TemporaryDirectory() as d:
        f1 = os.path.join(d, "a.spd")
        ok, msg = save_spd_project(proj, f1)
        assert ok, msg
        p2, ok2, msg2 = load_spd_project(f1)
        assert ok2, msg2
        assert H.project_fingerprint(p2) == fp0, "geometry/coordinates changed by save + reopen"
        f2 = os.path.join(d, "b.spd")
        save_spd_project(p2, f2)
        p3, _, _ = load_spd_project(f2)
        assert H.project_fingerprint(p3) == fp0


def test_E2_open_does_not_modify_geometry(w):
    from persistence.spd_format import load_spd_project, save_spd_project
    proj = _rich_project(w)
    with tempfile.TemporaryDirectory() as d:
        f1 = os.path.join(d, "doc.spd")
        save_spd_project(proj, f1)
        raw_before = open(f1, "rb").read()
        loaded, ok, _ = load_spd_project(f1)
        assert ok
        reset(w, "Pattern Management")
        w.project = loaded
        w.current_file_path = f1
        w.selected_piece = loaded.pieces[0]
        w.canvas.render_project(w.project)
        fp = H.project_fingerprint(w.project)
        # switch through every main tool and its neutral tool: no geometry may change
        for group in BASELINE_TOOLBAR_COUNTS:
            switch_group(w, group)
        assert H.project_fingerprint(w.project) == fp
        assert open(f1, "rb").read() == raw_before, "opening/viewing must never rewrite the file"


def test_E3_undo_redo_integrity_and_selection(w):
    reset(w, "Pattern Management")
    fp0 = H.project_fingerprint(w.project)
    click_tool(w, "Flip Horizontal")
    fp1 = H.project_fingerprint(w.project)
    assert fp1 != fp0
    w._undo()
    assert H.project_fingerprint(w.project) == fp0
    assert w.selected_piece in w.project.pieces, "selection must follow the restored document"
    w._redo()
    assert H.project_fingerprint(w.project) == fp1
    assert w.selected_piece in w.project.pieces
    # an edit after undo must reach the document
    w._undo()
    click_tool(w, "Duplicate Piece")
    assert len(w.project.pieces) == 2


def test_E4_dimensions_precision(w):
    """Distance notch placed at the clicked position; measurements exact."""
    p = reset(w, "Garment Construction")
    click_tool(w, "Create Distance Notch")
    click_local(w, p, 0, 100)      # left edge, 100 mm from the top corner
    nts = H.first_piece(w).notches
    assert len(nts) == 1
    assert abs(nts[0].x - 0.0) < 0.6 and abs(nts[0].y - 100.0) < 1.5, (nts[0].x, nts[0].y)


# ============================================================================ F. GUI REGRESSION
def test_F1_every_toolbar_button_runs_without_exception(w):
    for group in BASELINE_TOOLBAR_COUNTS:
        reset(w, group)
        for name in list(actions(w)):
            reset(w, group)
            if name not in actions(w):
                continue
            click_tool(w, name)
            p = H.first_piece(w)
            if p is not None:
                click_local(w, p, 0, 125)
            esc(w)
            assert H.LOG.errors == [], (group, name, H.LOG.errors[:1])


def test_F2_menus_and_shortcuts(w):
    reset(w, "Pattern Management")
    for a in w.menuBar().actions():
        m = a.menu()
        if m is None:
            continue
        for act in m.actions():
            if act.menu() is None and act.text() and not act.isSeparator() and "Exit" not in act.text():
                H.guarded(act.trigger)
                H.pump(10)
    no_errors()
    keys = {}
    for sc in w.findChildren(QShortcut):
        if sc.isEnabled() and sc.key().toString():
            keys.setdefault(sc.key().toString(), 0)
            keys[sc.key().toString()] += 1
    dup = {k: v for k, v in keys.items() if v > 1}
    assert dup == {}, f"ambiguous shortcuts: {dup}"
    reset(w, "Pattern Management")
    w.canvas.setFocus()
    t0 = w.canvas.transform().m11()
    H.guarded(QTest.keyClick, w.canvas, Qt.Key.Key_F3)
    H.pump(20)
    assert abs(w.canvas.transform().m11() - t0 * 0.8) < 1e-6, "F3 must zoom out exactly once"
    assert abs(w.canvas.zoom_factor - w.canvas.transform().m11()) < 1e-9
    H.guarded(QTest.keyClick, w.canvas, Qt.Key.Key_F5)
    H.pump(20)
    assert abs(w.canvas.transform().m11() - t0) > 1e-6


def test_F3_mouse_drag_moves_piece_and_middle_pan(w):
    p = reset(w, "Pattern Management")
    vp = w.canvas.viewport()
    # (375, 125) lies on the grainline, where a click selects the grain axis by design
    start = H.scene_to_viewport(w, H.piece_scene_point(w, p, (375, 60)))
    end = start + type(start)(40, 30)
    pos0 = p.position
    H.guarded(QTest.mousePress, vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, start)
    for k in range(1, 6):
        H.guarded(QTest.mouseMove, vp, start + type(start)(8 * k, 6 * k))
    H.guarded(QTest.mouseRelease, vp, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, end)
    H.pump(30)
    assert H.first_piece(w).position != pos0
    assert len(w.undo_stack._undo_stack) == 1
    # middle-button pan (was disabled by a shadowed mousePressEvent)
    w.canvas.scale(4.0, 4.0)
    hs = w.canvas.horizontalScrollBar().value()
    H.guarded(QTest.mousePress, vp, Qt.MouseButton.MiddleButton, Qt.KeyboardModifier.NoModifier, start)
    ev = QMouseEvent(QEvent.Type.MouseMove, QPointF(start.x() + 60, start.y()), QPointF(vp.mapToGlobal(start)) + QPointF(60, 0),
                     Qt.MouseButton.NoButton, Qt.MouseButton.MiddleButton, Qt.KeyboardModifier.NoModifier)
    QApplication.sendEvent(vp, ev)
    H.guarded(QTest.mouseRelease, vp, Qt.MouseButton.MiddleButton, Qt.KeyboardModifier.NoModifier, start)
    assert w.canvas.horizontalScrollBar().value() != hs
    no_errors()


def test_F4_startup_and_missing_dependency_report(w):
    deps = getattr(w, "_spd_missing_dependencies", [])
    if not os.path.isdir(os.path.join(os.path.dirname(HERE), "Gemini_Audit_Implementation")):
        assert any("piece_gui_integration" in d for d in deps)
        assert any("measure_check_gui" in d for d in deps)
    assert hasattr(w, "tool_lifecycle")
