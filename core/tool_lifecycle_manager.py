"""Centralized Tool Lifecycle Manager (2026-12 upgrade, Phase 2).

Invariant enforced here:   ACTIVE_INTERACTIVE_TOOL_COUNT <= 1

Smart Pattern Design Studio grew several independent "tool engines" over time (canvas
interaction modes, the master Garment-Construction interceptor, the drafting event filter,
the Grain & Symmetry controller, the ShapeGen 2026 controller, the geometry-editing viewport
filter, curve-handle managers ...). Each engine could be switched on by its own entry path,
and several of them listened to the same toolbar click, so one click could run two or three
implementations, and old tools stayed alive in the background after a new tool was chosen.

This manager is now the single authority:

* every Sub Tool activation (toolbar button, toolbar overflow menu, right-click menu,
  programmatic call) goes through activate_tool() / switch_tool();
* every Main Tool change goes through switch_main_tool();
* before a tool starts, the previous tool is deactivated: its mouse/temporary state,
  preview items, event-filter state, temporary properties and cursor are released;
* each tool is executed by exactly ONE implementation (ownership table below);
* ESC, the right-click "Exit" entry, the temporary panel's "Exit Tool" button and
  clicking the active tool's button again all use the same cancel policy;
* one authoritative active_tool_id is kept.

The legacy engines are not replaced - they are orchestrated. Their own reset code
(ui.subtool_temp_props.reset_all_active_subtools) is reused for deactivation.
"""
from __future__ import annotations

import time

from PySide6.QtCore import QEvent, QObject, Qt, QTimer, Signal
from PySide6.QtGui import QShortcut
from PySide6.QtWidgets import QApplication, QWidget

NEUTRAL_TOOLS = ("Select Pattern", "Select & Drag Point")

# Tools whose single implementation is the master Garment-Construction engine
# (ui.master_gc_interceptor.SelfContainedGCAndCursorEngine.activate_tool). Before the upgrade
# these were ALSO executed by MainWindow._run_cmd and/or Gemini_Batch2's toolbar hook
# (double / triple execution, e.g. "Slash & Spread" applied twice).
MASTER_OWNED_TOOLS = frozenset({
    "Text Line", "Create Distance Notch", "Create Percent Notch", "Corner Notch",
    "Add Multiple Notches", "Delete Notch", "Add Internal Line", "Add Drill Hole",
    "Create Dart", "Add Dart", "Add Pleat (Knife/Box)", "Set Fold Line", "Add Hem Allowance",
    "Edge Seam Allowance", "Define Symmetry Axis",
    "Align Grain H", "Align Grain V", "Uniform Seam Allowance",
    "Slash & Spread", "Unfold Symmetric Piece", "Symmetric Piece (Fold)", "Symmetric Piece Fold",
    "Fold / Unfold",
})

# Tools implemented only by Gemini_Batch2_Suite.unified_dispatch.
BATCH2_OWNED_TOOLS = frozenset({"Seam Walk", "Fabric Shrinkage"})

TOOL_ALIASES = {
    "Line to Curve": "Convert Line to Curve",
    "Curve to Line": "Convert Curve to Line",
}

# Actions that finish the running tool instead of replacing it.
COMPLETION_ACTIONS = {
    "Finish Drawing": ("Draw Line / Polygon", "Draw Smooth Curve"),
}

SHAPEGEN_MODE_TOOLS = {
    "DRAFT_LINE": "Draft Line (dX/dY)",
    "CURVE_DRAG": "Drag Line to Curve",
    "TRIM_LINE": "Trim Line",
    "EXTEND_LINE": "Extend to Line",
    "BUILD_PIECE": "Build Piece (Extract)",
}


def default_tool_for(main_tool: str) -> str:
    return "Select & Drag Point" if main_tool == "Geometry Editing" else "Select Pattern"


def canonical(name):
    return TOOL_ALIASES.get(name, name)


class ToolLifecycleManager(QObject):
    tool_activated = Signal(str)
    tool_deactivated = Signal(str, str)      # tool, reason
    main_tool_changed = Signal(str)

    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.active_main_tool = getattr(main_win, "_active_tool_group", "Pattern Management") or "Pattern Management"
        self.active_tool_id = default_tool_for(self.active_main_tool)
        self.active_tool_interactive = False
        self.events: list[tuple[float, str, str, str]] = []   # (t, event, tool, detail)
        self.invariant_violations: list[str] = []
        self.shortcut_conflicts: list[str] = []
        self._dispatching = 0
        self._esc_pending = False
        self._post_check_pending = False
        self._shut_down = False

        from ui.properties_context_manager import PropertiesContextManager
        from ui.tool_cursor_manager import ToolCursorManager
        self.properties = PropertiesContextManager(main_win)
        self.cursors = ToolCursorManager(main_win)

        self._legacy_subtool = main_win._on_subtool_triggered
        self._legacy_run_cmd = main_win._run_cmd
        main_win._on_subtool_triggered = self.activate_tool
        main_win._run_cmd = self._run_cmd_entry

        self._take_over_main_tool_signal()
        self._take_over_toolbar_hooks()
        self._hook_exit_paths()
        self._hook_canvas_mode_changes()
        self._dedupe_shortcuts()
        self._hook_selection_sync()

        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)
            app.aboutToQuit.connect(self.shutdown)
        main_win.tool_lifecycle = self
        self._log("init", self.active_tool_id, self.active_main_tool)

    # =================================================================== public API
    def get_active_tool(self):
        return self.active_tool_id

    def activate_tool(self, tool_id: str):
        """Toolbar / menu entry point. Clicking the active tool again cancels it."""
        if self._dispatching:
            # nested activation requested by legacy code while a tool is being dispatched
            return self._legacy_subtool(tool_id)
        targets = COMPLETION_ACTIONS.get(tool_id)
        if targets and self.active_tool_id in targets:
            # e.g. "Finish Drawing" closes the polygon of the running Draw tool; the draw
            # tool must not be deactivated first (that would discard its points).
            self._log("finish_action", tool_id, f"completes {self.active_tool_id}")
            self._dispatching += 1
            self.mw._spd_finish_target = self.active_tool_id
            try:
                self._legacy_run_cmd(tool_id)
            finally:
                self._dispatching -= 1
                self.mw._spd_finish_target = None
            return self.complete_active_tool(reason=tool_id)
        if (tool_id == self.active_tool_id and tool_id not in NEUTRAL_TOOLS
                and (self.active_tool_interactive or self._has_tool_ui())):
            return self.cancel_active_tool(reason="re-click")
        return self.switch_tool(tool_id)

    def switch_tool(self, tool_id: str):
        prev = self.active_tool_id
        self.deactivate_current_tool(reason=f"switch -> {tool_id}")
        self.active_tool_id = tool_id
        self._log("activate", tool_id, f"from {prev}")
        self._dispatch_subtool(tool_id)
        self._finish_activation(tool_id)
        return None

    def deactivate_tool(self, tool_id: str, reason: str = "deactivate"):
        if tool_id == self.active_tool_id:
            return self.cancel_active_tool(reason=reason)
        return None

    def deactivate_current_tool(self, reason: str = "deactivate"):
        tool = self.active_tool_id
        mw = self.mw
        grp = self.active_main_tool
        try:
            from ui.subtool_temp_props import reset_all_active_subtools
            reset_all_active_subtools(mw, keep_group=grp)
        except Exception as exc:  # pragma: no cover - reported, never silent
            self._log("error", str(tool), f"legacy reset failed: {exc!r}")
        self._release_extra_engines()
        mw.active_command = default_tool_for(grp)
        self.properties.restore_main()
        self.cursors.restore_default()
        if tool is not None:
            self.tool_deactivated.emit(str(tool), reason)
            self._log("deactivate", str(tool), reason)
        self.active_tool_id = None
        self.active_tool_interactive = False

    def cancel_active_tool(self, reason: str = "cancel"):
        prev = self.active_tool_id
        self.deactivate_current_tool(reason=reason)
        self._enter_default_tool()
        if prev not in (None,) + NEUTRAL_TOOLS:
            try:
                self.mw.statusBar().showMessage(f"{prev}: cancelled ({reason}) → {self.active_tool_id}", 3000)
            except Exception:
                pass
        self._check_invariant("cancel")

    def complete_active_tool(self, reason: str = "completed"):
        prev = self.active_tool_id
        self.deactivate_current_tool(reason=reason)
        self._enter_default_tool()
        self._log("complete", str(prev), reason)
        self._check_invariant("complete")

    def switch_main_tool(self, main_tool: str):
        self.deactivate_current_tool(reason=f"main tool -> {main_tool}")
        self.active_main_tool = main_tool
        # Dispatch through the instance attribute so that every add-on wrapper of
        # _update_toolbar (e.g. Gemini X9 grading docks, grading step-2 buttons) keeps running,
        # exactly as the original left-panel connection did.
        self.mw._update_toolbar(main_tool)
        self.active_main_tool = getattr(self.mw, "_active_tool_group", main_tool) or main_tool
        self._enter_default_tool(main_active=True)
        self._sync_left_panel()
        self.main_tool_changed.emit(self.active_main_tool)
        self._log("main_tool", self.active_main_tool, "")
        self._check_invariant("main switch")

    # ------------------------------------------------------------------ introspection
    def active_engine_states(self) -> list[tuple[str, str]]:
        """Every engine that currently holds interactive state, with the tool that owns it."""
        mw, cv = self.mw, self.mw.canvas
        cmd = canonical(getattr(mw, "active_command", "") or "")
        out = []
        mode = getattr(cv, "interaction_mode", "SELECT")
        if mode not in ("SELECT", "POINT_EDIT"):
            out.append((f"canvas:{mode}", cmd))
        mgc = getattr(mw, "_master_gc_interceptor", None)
        if mgc is not None and (getattr(mgc, "mode", None) or getattr(mgc, "active_tool", None)):
            out.append((f"master_gc:{mgc.mode}", canonical(mgc.active_tool or cmd)))
        flt = getattr(mw, "_cad_tool_filter", None)
        if flt is not None and (getattr(flt, "draw_pts", None) or getattr(flt, "par_ref", None) is not None):
            out.append(("cad_tool_filter", cmd))
        gs = getattr(mw, "_grain_sym_ctrl", None)
        gmode = getattr(gs, "mode", None) if gs is not None else None
        if gmode:
            owner = "Create Grain Axis" if "GRAIN" in str(gmode).upper() else ("Define Symmetry Axis" if "SYM" in str(gmode).upper() else cmd)
            out.append((f"grain_sym:{gmode}", owner))
        sg = getattr(mw, "_sg26", None)
        if sg is not None and getattr(sg, "active_tool", ""):
            out.append((f"shapegen:{sg.active_tool}", SHAPEGEN_MODE_TOOLS.get(sg.active_tool, sg.active_tool)))
        amn = getattr(mw, "_assembly_native", None)
        if amn is not None and getattr(amn, "mode", ""):
            out.append((f"assembly_native:{amn.mode}", amn.mode))
        scm = getattr(mw, "_single_curve_mgr", None)
        if scm is not None and getattr(scm, "handle_items", None):
            out.append(("single_curve_handles", cmd))
        gf = getattr(mw, "_geom_vp_filter", None)
        if gf is not None:
            if getattr(gf, "_drag_start_sc", None) is not None or getattr(gf, "_active_handle_drag", None) is not None:
                out.append(("geom_filter:drag", cmd))
            interactive = getattr(type(gf), "INTERACTIVE_GEOM_TOOLS", set())
            raw_cmd = getattr(mw, "active_command", "") or ""
            if raw_cmd in interactive or cmd in interactive:
                out.append(("geom_filter:tool", cmd))
        if getattr(mw, "_active_tool", ""):
            out.append(("canvas_click_tool", canonical(mw._active_tool)))
        return out

    def interactive_tool_owners(self) -> set:
        return {owner for _eng, owner in self.active_engine_states() if owner and owner not in NEUTRAL_TOOLS}

    def active_interactive_tool_count(self) -> int:
        return len(self.interactive_tool_owners())

    # =================================================================== internals
    def _log(self, event, tool, detail=""):
        self.events.append((time.time(), event, str(tool), str(detail)))
        if len(self.events) > 2000:
            del self.events[:500]

    def _check_invariant(self, where: str):
        owners = self.interactive_tool_owners()
        if len(owners) > 1:
            msg = f"{where}: {len(owners)} interactive tools active {sorted(owners)}"
            self.invariant_violations.append(msg)
            self._log("invariant_violation", ",".join(sorted(owners)), where)
        elif owners and canonical(self.active_tool_id) not in owners:
            msg = f"{where}: engine owned by {sorted(owners)} while active tool is {self.active_tool_id}"
            self.invariant_violations.append(msg)
            self._log("invariant_violation", str(self.active_tool_id), msg)

    def _master(self):
        return getattr(self.mw, "_master_gc_interceptor", None)

    def _dispatch_subtool(self, tool_id: str):
        self._dispatching += 1
        try:
            self._legacy_subtool(tool_id)
        except Exception:
            self._log("error", tool_id, "exception in tool implementation")
            raise
        finally:
            self._dispatching -= 1

    def _run_cmd_entry(self, name: str):
        """Replacement for MainWindow._run_cmd."""
        if self._dispatching:
            return self._routed_run_cmd(name)
        return self.run_command(name)

    def run_command(self, name: str):
        """_run_cmd called from outside a toolbar activation (unit toolbar, properties
        panel buttons, Delete key ...). Same lifecycle: previous tool is released first."""
        if name in NEUTRAL_TOOLS:
            return self.switch_tool(name)
        self.deactivate_current_tool(reason=f"command -> {name}")
        self.active_tool_id = name
        self._log("command", name, "")
        self._dispatching += 1
        try:
            self._routed_run_cmd(name)
        finally:
            self._dispatching -= 1
        self._finish_activation(name, from_command=True)

    def _routed_run_cmd(self, name: str):
        """Exactly one implementation per tool."""
        mgc = self._master()
        if mgc is not None and name in MASTER_OWNED_TOOLS:
            self.mw.active_command = name
            return mgc.activate_tool(name)
        batch2 = getattr(self.mw, "_batch2_unified_dispatch", None)
        if batch2 is not None and name in BATCH2_OWNED_TOOLS:
            self.mw.active_command = name
            return batch2(name, self._legacy_run_cmd)
        return self._legacy_run_cmd(name)

    def _finish_activation(self, tool_id: str, from_command: bool = False):
        mw = self.mw
        if tool_id in NEUTRAL_TOOLS:
            self.active_tool_id = tool_id
            self.active_tool_interactive = False
            self._sync_toolbar_checks(tool_id)
            self.properties.show_main(self.active_main_tool, active=True)
            self.cursors.apply(None)
            self._check_invariant(f"activate {tool_id}")
            self.tool_activated.emit(tool_id)
            return
        live = bool(self.active_engine_states())
        self.active_tool_interactive = live
        if live or self._has_tool_ui():
            self.active_tool_id = tool_id
            self._sync_toolbar_checks(tool_id)
            self.properties.show_sub(tool_id)
            if live:
                self._show_floating_badge(tool_id)
            self.cursors.apply(tool_id if live else None)
            self._check_invariant(f"activate {tool_id}")
            self.tool_activated.emit(tool_id)
        else:
            # one-shot command finished during activation -> tool completed
            self.tool_activated.emit(tool_id)
            self.complete_active_tool(reason="one-shot finished")
        try:
            mw.lbl_tool.setText(f"Group: {self.active_main_tool}")
        except Exception:
            pass

    def _show_floating_badge(self, tool_id: str):
        """Keep the existing floating tool badge (master engine) for interactive tools that
        it knows; previously it was triggered by its own toolbar hook."""
        mgc = self._master()
        if mgc is None or tool_id in MASTER_OWNED_TOOLS:
            return
        try:
            from ui.master_gc_interceptor import BADGE_STYLES
        except Exception:
            return
        if tool_id in BADGE_STYLES and not getattr(mgc, "active_tool", None):
            mgc._set_badge(tool_id)

    def _has_tool_ui(self) -> bool:
        """A sub tool whose temporary properties box offers editable values stays the
        active (property-driven) sub tool until it is completed or cancelled."""
        box = getattr(self.mw, "subtool_temp_box", None)
        if box is None or box.isHidden():
            return False
        return not box.btn_apply.isHidden()

    def _enter_default_tool(self, main_active: bool = False):
        mw = self.mw
        default = default_tool_for(self.active_main_tool)
        self.active_tool_id = default
        self.active_tool_interactive = False
        mw.active_command = default
        target_mode = "POINT_EDIT" if self.active_main_tool == "Geometry Editing" else "SELECT"
        if getattr(mw.canvas, "interaction_mode", "SELECT") != target_mode:
            mw.canvas.set_mode(target_mode)
        self._sync_toolbar_checks(default)
        self.properties.show_main(self.active_main_tool, active=main_active)
        self.cursors.apply(None)

    def _sync_toolbar_checks(self, tool_id: str):
        try:
            from core.cad_icons import make_cad_icon
        except Exception:  # pragma: no cover
            make_cad_icon = None
        for t_name, act in list(getattr(self.mw, "sub_actions", {}).items()):
            try:
                is_act = (t_name == tool_id) or (canonical(t_name) == canonical(tool_id))
                act.setChecked(is_act)
                if make_cad_icon is not None:
                    act.setIcon(make_cad_icon(t_name, active=is_act, size=16))
            except RuntimeError:
                continue

    def _sync_left_panel(self):
        lp = getattr(self.mw, "left_panel", None)
        if lp is None:
            return
        try:
            from core.cad_icons import make_cad_icon
            for name, btn in lp.buttons.items():
                on = (name == self.active_main_tool)
                if btn.isChecked() != on:
                    btn.setChecked(on)
                btn.setIcon(make_cad_icon(name, active=on, size=20))
        except Exception:
            pass

    def _release_extra_engines(self):
        """Engines that the legacy reset function does not know about."""
        mw, cv = self.mw, self.mw.canvas
        amn = getattr(mw, "_assembly_native", None)
        if amn is not None:
            try:
                amn.cancel()
            except Exception:
                pass
        sg = getattr(mw, "_sg26", None)
        if sg is not None:
            try:
                if getattr(sg, "active_tool", ""):
                    sg.set_tool("")
                else:
                    sg.clear_prev(True)
            except Exception:
                pass
        gf = getattr(mw, "_geom_vp_filter", None)
        if gf is not None:
            gf._drag_start_sc = None
            gf._active_handle_drag = None
            try:
                gf._clear_rb_rect()
            except Exception:
                pass
        cv._box_selecting = False
        cv._box_start_scene = None
        cv._par_ref = None
        for attr in ("_box_item", "_par_preview_line", "_par_preview_txt", "_rb_line", "_snap_vis"):
            item = getattr(cv, attr, None)
            if item is not None:
                try:
                    if item.scene() is not None:
                        item.scene().removeItem(item)
                except RuntimeError:
                    pass
                setattr(cv, attr, None)
        am = getattr(mw, "_arrange_4zoom", None)
        if am is not None and getattr(am, "_zoom_box_mode", False):
            am._zoom_box_mode = False
            rect = getattr(am, "_zb_rect_item", None)
            if rect is not None:
                try:
                    if rect.scene() is not None:
                        rect.scene().removeItem(rect)
                except RuntimeError:
                    pass
                am._zb_rect_item = None
            am._zb_start = None
        mw._active_tool = ""
        mw._line_sym_state = {}

    # ------------------------------------------------------------------ wiring
    def _take_over_main_tool_signal(self):
        lp = getattr(self.mw, "left_panel", None)
        if lp is None:
            return
        try:
            lp.group_selected.disconnect()
        except (RuntimeError, TypeError):
            pass
        lp.group_selected.connect(self.switch_main_tool)

    def _take_over_toolbar_hooks(self):
        mgc = self._master()
        if mgc is not None:
            # the engine's own QToolButton-release hook would activate the tool a second time
            mgc._spd_lifecycle_owner = self
        for tb in (getattr(self.mw, "ctx_tb", None), getattr(self.mw, "ctx_tb2", None)):
            if tb is not None:
                tb.actionTriggered.connect(self._on_toolbar_action)

    def _on_toolbar_action(self, act):
        """Actions placed on the sub tool rows by add-ons (e.g. Gemini X9 grading) do not go
        through _on_subtool_triggered; record them and release any previous tool."""
        try:
            known = set(id(a) for a in getattr(self.mw, "sub_actions", {}).values())
        except RuntimeError:
            known = set()
        if id(act) in known:
            return
        name = act.text()
        if self.active_tool_id not in NEUTRAL_TOOLS and self.active_tool_id is not None:
            self.deactivate_current_tool(reason=f"add-on action {name}")
            self._enter_default_tool()
        self._log("addon_action", name, "")

    def _hook_exit_paths(self):
        mw = self.mw
        rc = getattr(mw, "_drafting_rmenu_filter", None)
        if rc is not None and hasattr(rc, "_disable_running_subtool"):
            orig_disable = rc._disable_running_subtool

            def _disable_and_sync():
                orig_disable()
                self.cancel_active_tool(reason="right-click exit")
            rc._disable_running_subtool = _disable_and_sync

            orig_end_line = rc._end_line_keep_tool_active

            def _end_line_and_sync():
                orig_end_line()
                self.cursors.apply(self.active_tool_id)
            rc._end_line_keep_tool_active = _end_line_and_sync
        box = getattr(mw, "subtool_temp_box", None)
        if box is not None:
            try:
                box.btn_close.clicked.disconnect()
            except (RuntimeError, TypeError):
                pass
            orig_exit = box._on_exit_tool

            def _exit_and_sync():
                orig_exit()
                self.cancel_active_tool(reason="exit button")
            box._on_exit_tool = _exit_and_sync
            box.btn_close.clicked.connect(_exit_and_sync)

    def _hook_selection_sync(self):
        """Temporary properties follow the selected object (stage 2)."""
        box = getattr(self.mw, "subtool_temp_box", None)
        if box is None or not hasattr(box, "refresh_from_selection"):
            return
        cv = self.mw.canvas
        for sig in (cv.point_selected, cv.segment_selected, cv.piece_selected, cv.multi_points_selected, cv.internal_line_selected):
            sig.connect(lambda *a, _b=box: _b.refresh_from_selection())

    def _hook_canvas_mode_changes(self):
        cv = self.mw.canvas
        orig_set_mode = cv.set_mode

        def _set_mode_and_cursor(mode):
            res = orig_set_mode(mode)
            self.cursors.schedule_reapply()
            return res
        cv.set_mode = _set_mode_and_cursor

    def _dedupe_shortcuts(self):
        """One QShortcut per key sequence. F3/F4/F5 were registered three times
        (MainWindow management shortcuts, MainWindow application shortcuts and main.py),
        which Qt treats as ambiguous: none of them fired."""
        preferred = {}
        for attr in ("_sc_f3", "_sc_f4", "_sc_f5"):
            sc = getattr(self.mw, attr, None)
            if isinstance(sc, QShortcut):
                preferred[sc.key().toString()] = sc
        groups: dict[str, list] = {}
        for sc in self.mw.findChildren(QShortcut):
            key = sc.key().toString()
            if key:
                groups.setdefault(key, []).append(sc)
        for key, lst in groups.items():
            if len(lst) < 2:
                continue
            keep = preferred.get(key, lst[-1])
            for sc in lst:
                if sc is not keep and sc.isEnabled():
                    sc.setEnabled(False)
            self.shortcut_conflicts.append(f"{key}: {len(lst)} QShortcut objects -> kept 1, disabled {len(lst) - 1}")

    # ------------------------------------------------------------------ events
    def eventFilter(self, obj, event):
        if self._shut_down:
            return False
        et = event.type()
        if et == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            if QApplication.activeModalWidget() is None and QApplication.activePopupWidget() is None:
                win = obj.window() if isinstance(obj, QWidget) else None
                if win is self.mw and not self._esc_pending:
                    self._esc_pending = True
                    QTimer.singleShot(0, self._on_escape)
            return False
        if et in (QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick, QEvent.Type.KeyRelease):
            try:
                vp = self.mw.canvas.viewport()
            except RuntimeError:
                return False
            if obj is vp and not self._post_check_pending:
                self._post_check_pending = True
                QTimer.singleShot(0, self._post_interaction_check)
        return False

    def _on_escape(self):
        self._esc_pending = False
        self.cancel_active_tool(reason="escape")

    def _post_interaction_check(self):
        """An interactive tool whose engine finished by itself (e.g. the grain axis was
        placed, a measurement was taken) is completed so nothing stays half-active."""
        self._post_check_pending = False
        if self._shut_down:
            return
        tool = self.active_tool_id
        if tool in NEUTRAL_TOOLS or tool is None:
            # an engine left running without an owning tool would be a hidden active tool
            if self.active_engine_states():
                self._log("adopt_orphan_engine", str(self.active_engine_states()), "")
                self._check_invariant("post-interaction")
            return
        if self.active_tool_interactive and not self.active_engine_states() and not self._has_tool_ui():
            self.complete_active_tool(reason="tool finished")
        else:
            self.cursors.schedule_reapply()
            self._check_invariant("post-interaction")

    # ------------------------------------------------------------------ teardown
    def shutdown(self):
        """Detach every application-wide event filter owned by the main window before Qt
        and Python tear the objects down (prevents the crash-on-exit seen in the original)."""
        if self._shut_down:
            return
        self._shut_down = True
        app = QApplication.instance()
        if app is None:
            return
        try:
            objs = [self.mw] + self.mw.findChildren(QObject)
        except RuntimeError:
            objs = []
        for obj in objs:
            try:
                app.removeEventFilter(obj)
            except RuntimeError:
                pass
        try:
            vp = self.mw.canvas.viewport()
            for obj in objs:
                try:
                    vp.removeEventFilter(obj)
                except RuntimeError:
                    pass
        except RuntimeError:
            pass


def attach_tool_lifecycle_manager(main_win):
    mgr = getattr(main_win, "tool_lifecycle", None)
    if isinstance(mgr, ToolLifecycleManager):
        return mgr
    return ToolLifecycleManager(main_win)
