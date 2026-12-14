"""Context-sensitive Properties Panel ownership (2026-12 upgrade, Phase 3).

Exactly one context owns the Properties Panel at a time:

* ("main", <Main Tool>)   - the selected Main Tool's default / main properties
* ("sub",  <Sub Tool>)    - a Sub Tool's temporary properties, shown while that Sub Tool is
                            the active tool and removed when it completes, is cancelled or
                            is deactivated.

When a Sub Tool ends, ownership returns to the Main Tool that is still the selected context.
When the Main Tool changes, every panel belonging to the previous tool is hidden before the
new tool's properties are shown, so properties of two unrelated tools are never visible
together.

Temporary Sub Tool values live only in the temporary box widgets. They are written to the
CAD document exclusively by that box's explicit "Apply" button (which also records an undo
step); hiding / switching / cancelling never applies them.

The existing widgets are re-used: RightPropertiesPanel (main properties),
SubToolTemporaryPropertiesBox (temporary sub tool properties) and the context titles from
core.tool_mode_controller.ToolModeController.MODE_CONTEXT_LABELS.
"""
from __future__ import annotations

from PySide6.QtWidgets import QGroupBox, QLabel, QScrollArea, QVBoxLayout

try:
    from core.tool_mode_controller import ToolModeController
    MODE_CONTEXT_LABELS = dict(ToolModeController.MODE_CONTEXT_LABELS)
except Exception:  # pragma: no cover
    MODE_CONTEXT_LABELS = {}

GEOMETRY_PANEL_GROUPS = {"Geometry Editing"}


class PropertiesContextManager:
    def __init__(self, main_win):
        self.mw = main_win
        self.owner: tuple[str, str] = ("main", getattr(main_win, "_active_tool_group", "Pattern Management"))
        self.main_tool = self.owner[1]
        self.sub_tool: str | None = None
        self.history: list[tuple[str, str]] = []
        self.banner = None
        self._build_banner()
        self.show_main(self.main_tool, active=False)

    # ------------------------------------------------------------------ widgets
    def _build_banner(self):
        rp = getattr(self.mw, "right_panel", None)
        if rp is None:
            return
        box = QGroupBox("Active Tool Context")
        box.setObjectName("spdActiveToolContext")
        box.setStyleSheet(
            "QGroupBox { font-weight: bold; color: #1E3A8A; border: 1px solid #BFDBFE; border-radius: 5px;"
            " margin-top: 6px; padding-top: 10px; background: #EFF6FF; }"
        )
        lay = QVBoxLayout(box)
        lay.setContentsMargins(8, 4, 8, 6)
        lay.setSpacing(2)
        self.lbl_title = QLabel("")
        self.lbl_title.setObjectName("spdContextTitle")
        self.lbl_title.setStyleSheet("font-weight: bold; color: #1E40AF; font-size: 11px;")
        self.lbl_state = QLabel("")
        self.lbl_state.setObjectName("spdContextState")
        self.lbl_state.setStyleSheet("color: #0F766E; font-size: 10px; font-weight: bold;")
        self.lbl_hint = QLabel("")
        self.lbl_hint.setWordWrap(True)
        self.lbl_hint.setStyleSheet("color: #334155; font-size: 10px; font-weight: normal;")
        lay.addWidget(self.lbl_title)
        lay.addWidget(self.lbl_state)
        lay.addWidget(self.lbl_hint)
        inserted = False
        for sa in rp.findChildren(QScrollArea):
            if sa.widget() is not None and sa.widget().layout() is not None:
                sa.widget().layout().insertWidget(0, box)
                inserted = True
                break
        if not inserted and rp.layout() is not None:
            rp.layout().insertWidget(0, box)
        self.banner = box

    def _set_banner(self, title: str, state: str, hint: str):
        if self.banner is None:
            return
        self.lbl_title.setText(title)
        self.lbl_state.setText(state)
        self.lbl_hint.setText(hint)

    def _temp_box(self):
        return getattr(self.mw, "subtool_temp_box", None)

    def _hide_subtool_panels(self):
        """Remove every temporary panel that belongs to a Sub Tool."""
        box = self._temp_box()
        if box is not None:
            box.current_tool = ""
            box.setVisible(False)
        for attr in ("il_box",):
            w = getattr(self.mw, attr, None)
            if w is not None:
                w.setVisible(False)
        gs = getattr(self.mw, "_grain_sym_ctrl", None)
        if gs is not None and hasattr(gs, "right_box"):
            gs.right_box.setVisible(False)

    # ------------------------------------------------------------------ ownership API
    def show_main(self, main_tool: str, active: bool = False):
        """Main Tool context: default properties (inactive) or main properties (active)."""
        prev = self.owner
        self._hide_subtool_panels()
        self.main_tool = main_tool
        self.sub_tool = None
        self.owner = ("main", main_tool)
        if prev != self.owner:
            self.history.append(self.owner)
        rp = getattr(self.mw, "right_panel", None)
        if rp is not None and hasattr(rp, "show_shape_mode"):
            rp.show_shape_mode(main_tool in GEOMETRY_PANEL_GROUPS)
        title, hint = MODE_CONTEXT_LABELS.get(main_tool, (f"{main_tool} Properties", "Active workspace ready."))
        state = "Main Tool active" if active else "Main Tool ready (no sub tool running)"
        self._set_banner(f"{main_tool} — {title}", state, hint)

    def show_sub(self, sub_tool: str):
        """Temporary Sub Tool context. The legacy SubToolTemporaryPropertiesBox decides the
        fields; this manager records ownership and keeps the banner in sync."""
        self.sub_tool = sub_tool
        self.owner = ("sub", sub_tool)
        self.history.append(self.owner)
        box = self._temp_box()
        if box is not None and getattr(box, "current_tool", "") != sub_tool:
            box.show_for_subtool(sub_tool)
        title, _hint = MODE_CONTEXT_LABELS.get(self.main_tool, (f"{self.main_tool} Properties", ""))
        self._set_banner(
            f"{self.main_tool} › {sub_tool}",
            "Sub Tool active — temporary properties",
            "Temporary values are applied to the pattern only when you press Apply. "
            "ESC, right-click Exit or choosing another tool discards them.",
        )

    def restore_main(self):
        """Sub Tool completed / cancelled / deactivated -> main properties come back."""
        self.show_main(self.main_tool, active=False)

    def subtool_has_editable_fields(self) -> bool:
        box = self._temp_box()
        if box is None or box.isHidden():
            return False
        return not box.btn_apply.isHidden()

    def visible_contexts(self) -> list[str]:
        """Which tool-owned property panels are visible right now (used by tests)."""
        out = []
        box = self._temp_box()
        if box is not None and box.isVisible():
            out.append(f"sub:{getattr(box, 'current_tool', '')}")
        rp = getattr(self.mw, "right_panel", None)
        if rp is not None and rp.isVisible():
            out.append(f"main:{self.main_tool}")
        return out
