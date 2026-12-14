"""Runtime tool audit: drives every Main Tool and every Sub Tool through the real GUI path
(left panel button -> toolbar QToolButton click -> canvas mouse clicks -> Escape) and
records what actually happened. Used to classify tools in TOOL_FUNCTIONALITY_REPORT.md.

Usage:  QT_QPA_PLATFORM=offscreen python tests/tool_audit.py OUTPUT.json
"""
from __future__ import annotations

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

from tests import gui_harness as H  # noqa: E402
from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QToolButton  # noqa: E402


def active_engines(w):
    """Every place in the application that can hold an 'active interactive tool' state."""
    out = []
    cv = w.canvas
    mode = getattr(cv, "interaction_mode", "SELECT")
    if mode not in ("SELECT", "POINT_EDIT"):
        out.append(f"canvas:{mode}")
    mgc = getattr(w, "_master_gc_interceptor", None)
    if mgc is not None and (getattr(mgc, "mode", None) or getattr(mgc, "active_tool", None)):
        out.append(f"master_gc:{mgc.active_tool}/{mgc.mode}")
    flt = getattr(w, "_cad_tool_filter", None)
    if flt is not None and (flt.draw_pts or flt.par_ref is not None):
        out.append("cad_tool_filter:pending")
    gs = getattr(w, "_grain_sym_ctrl", None)
    if gs is not None and getattr(gs, "mode", None):
        out.append(f"grain_sym:{gs.mode}")
    sg = getattr(w, "_sg26", None)
    if sg is not None and getattr(sg, "active_tool", ""):
        out.append(f"shapegen:{sg.active_tool}")
    scm = getattr(w, "_single_curve_mgr", None)
    if scm is not None and scm.handle_items:
        out.append("single_curve_handles")
    gf = getattr(w, "_geom_vp_filter", None)
    if gf is not None and (gf._drag_start_sc is not None or gf._active_handle_drag is not None):
        out.append("geom_filter:drag")
    return out


def toolbar_actions(w):
    acts = []
    for tb in (w.ctx_tb, w.ctx_tb2):
        for a in tb.actions():
            if a.text() and not a.isSeparator():
                acts.append((tb, a))
    return acts


def click_action_button(tb, act):
    btn = tb.widgetForAction(act)
    if isinstance(btn, QToolButton) and btn.isVisible():
        H.guarded(QTest.mouseClick, btn, Qt.MouseButton.LeftButton)
        return "toolbutton"
    H.guarded(act.trigger)
    return "action.trigger"


def reset_document(w):
    from models.project import create_default_sample_project
    w.project = create_default_sample_project()
    w.undo_stack._undo_stack.clear()
    w.undo_stack._redo_stack.clear()
    p = H.select_first_piece(w)
    w.canvas.selected_pt_idx = -1
    w.canvas.selected_pt_indices = set()
    w.canvas.selected_seg_idx = -1
    w.canvas.selected_il_idx = -1
    w.canvas.render_project(w.project)
    H.fit_project(w)
    return p


def snapshot(w):
    return {
        "fp": H.project_fingerprint(w.project),
        "undo": len(w.undo_stack._undo_stack),
        "pieces": len(w.project.pieces),
        "mode": w.canvas.interaction_mode,
        "active_command": getattr(w, "active_command", ""),
        "engines": active_engines(w),
        "cursor": int(w.canvas.viewport().cursor().shape().value),
        "temp_box": bool(getattr(w, "subtool_temp_box", None) and w.subtool_temp_box.isVisible()),
        "lifecycle_active": getattr(getattr(w, "tool_lifecycle", None), "active_tool_id", None),
    }


def run(out_path):
    w = H.build_window()
    report = {"groups": {}, "menus": {}, "startup_errors": list(H.LOG.errors)}
    H.LOG.reset()
    for a in w.menuBar().actions():
        m = a.menu()
        report["menus"][a.text()] = [x.text() for x in m.actions()] if m else []

    for grp, btn in list(w.left_panel.buttons.items()):
        H.LOG.reset()
        H.guarded(QTest.mouseClick, btn, Qt.MouseButton.LeftButton)
        H.pump(80)
        g = {"switch_errors": list(H.LOG.errors), "switch_dialogs": list(H.LOG.dialogs),
             "label": w.lbl_tool.text(), "tools": {}}
        names = [a.text() for _, a in toolbar_actions(w)]
        g["toolbar"] = names
        for name in names:
            reset_document(w)
            # return to the group's neutral state before each tool
            H.LOG.reset()
            acts = {a.text(): (tb, a) for tb, a in toolbar_actions(w)}
            if name not in acts:
                g["tools"][name] = {"missing_after_reset": True}
                continue
            tb, act = acts[name]
            before = snapshot(w)
            how = click_action_button(tb, act)
            H.pump(60)
            after_activate = snapshot(w)
            act_errors, act_dialogs = list(H.LOG.errors), list(H.LOG.dialogs)
            H.LOG.reset()
            p = H.first_piece(w)
            clicks = []
            if p is not None:
                # three canvas clicks: left-edge midpoint, bottom-edge midpoint, piece interior
                pts = [H.edge_midpoint_local(p, 0), H.edge_midpoint_local(p, 1),
                       (sum(q.x for q in p.points) / len(p.points) * 0.6, sum(q.y for q in p.points) / len(p.points) * 0.8)]
                for lx in pts:
                    H.click_scene(w, H.piece_scene_point(w, p, lx))
                    clicks.append(snapshot(w)["fp"])
            after_clicks = snapshot(w)
            click_errors, click_dialogs = list(H.LOG.errors), list(H.LOG.dialogs)
            H.LOG.reset()
            H.guarded(QTest.keyClick, w.canvas.viewport(), Qt.Key.Key_Escape)
            H.pump(30)
            after_esc = snapshot(w)
            esc_errors = list(H.LOG.errors)
            g["tools"][name] = {
                "trigger": how,
                "before": before,
                "after_activate": after_activate,
                "activate_errors": act_errors,
                "activate_dialogs": act_dialogs,
                "after_clicks": after_clicks,
                "click_errors": click_errors,
                "click_dialogs": click_dialogs,
                "after_escape": after_esc,
                "escape_errors": esc_errors,
                "doc_changed_on_activate": before["fp"] != after_activate["fp"],
                "doc_changed_on_click": after_activate["fp"] != after_clicks["fp"],
            }
        report["groups"][grp] = g
    report["loaded_modules"] = sorted(m for m in sys.modules if m.split(".")[0] in ("Tools", "ui", "core", "canvas", "models", "persistence", "modules"))
    lc = getattr(w, "tool_lifecycle", None)
    if lc is not None:
        report["lifecycle"] = {"invariant_violations": list(lc.invariant_violations),
                               "shortcut_conflicts": list(lc.shortcut_conflicts),
                               "events": len(lc.events)}
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=1)
    H.shutdown(w)
    print("wrote", out_path)


if __name__ == "__main__":
    run(sys.argv[1] if len(sys.argv) > 1 else "tool_audit.json")
    os._exit(0)
