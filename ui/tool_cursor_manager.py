"""Tool cursor management (2026-12 upgrade, Phase 4).

One authority decides which mouse pointer the canvas shows:

* neutral selection tools ("Select Pattern", "Select & Drag Point") -> the normal arrow;
* every other active tool -> a transparent CAD crosshair whose hotspot is the exact
  crosshair centre, with the tool's own toolbar icon drawn beside it.

Cursors are rendered at the screen's device pixel ratio (crisp on 125 % / 150 % / 200 %
Windows scaling) with a transparent background. The hotspot is given in device-independent
pixels, so it sits on the crosshair centre at every scale. When the tool is deactivated the
normal pointer is restored and no tool cursor is left behind.

The colour/glyph table is re-used from ui.dynamic_tool_cursor_2026 (TOOL_UNIFORMS), which
was present in the project but never attached.
"""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QPen, QPixmap

try:
    from ui.dynamic_tool_cursor_2026 import TOOL_UNIFORMS
except Exception:  # pragma: no cover - table is optional
    TOOL_UNIFORMS = {}

NEUTRAL_TOOLS = {"", None, "Select Pattern", "Select & Drag Point"}
CURSOR_LOGICAL_SIZE = 32
HOTSPOT = (16, 16)
DEFAULT_TOOL_COLOR = "#1D4ED8"


def tool_color(tool_name: str) -> str:
    entry = TOOL_UNIFORMS.get(tool_name)
    if entry:
        return entry[0]
    return DEFAULT_TOOL_COLOR


def _screen_dpr(widget=None) -> float:
    try:
        if widget is not None and widget.screen() is not None:
            return max(1.0, float(widget.screen().devicePixelRatio()))
    except Exception:
        pass
    scr = QGuiApplication.primaryScreen()
    return max(1.0, float(scr.devicePixelRatio())) if scr is not None else 1.0


def build_tool_cursor(tool_name: str, dpr: float = 1.0) -> QCursor:
    """Transparent precision crosshair + tool icon. Hotspot = crosshair centre."""
    dpr = max(1.0, float(dpr))
    size = CURSOR_LOGICAL_SIZE
    pm = QPixmap(int(round(size * dpr)), int(round(size * dpr)))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    hx, hy = float(HOTSPOT[0]), float(HOTSPOT[1])
    col = QColor(tool_color(tool_name))
    gap, arm = 3.0, 11.0
    segs = [
        (QPointF(hx - arm, hy), QPointF(hx - gap, hy)),
        (QPointF(hx + gap, hy), QPointF(hx + arm, hy)),
        (QPointF(hx, hy - arm), QPointF(hx, hy - gap)),
        (QPointF(hx, hy + gap), QPointF(hx, hy + arm)),
    ]
    halo = QPen(QColor(255, 255, 255, 230), 3.0)
    halo.setCapStyle(Qt.PenCapStyle.RoundCap)
    p.setPen(halo)
    for a, b in segs:
        p.drawLine(a, b)
    core = QPen(col, 1.4)
    core.setCapStyle(Qt.PenCapStyle.FlatCap)
    p.setPen(core)
    for a, b in segs:
        p.drawLine(a, b)
    # 1-px centre dot marks the exact pick point
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(col)
    p.drawEllipse(QPointF(hx, hy), 0.9, 0.9)
    # Tool icon beside the cursor (bottom-right quadrant, clear of the crosshair arms)
    try:
        from core.cad_icons import make_cad_icon
        icon = make_cad_icon(tool_name, active=True, size=14)
        icon_pm = icon.pixmap(14, 14)
        p.setOpacity(0.95)
        p.drawPixmap(QRectF(size - 14.5, size - 14.5, 14.0, 14.0), icon_pm, QRectF(icon_pm.rect()))
    except Exception:
        pass
    p.end()
    return QCursor(pm, HOTSPOT[0], HOTSPOT[1])


class ToolCursorManager(QObject):
    """Applies the active tool's cursor to the canvas and restores the normal pointer."""

    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.canvas = main_win.canvas
        self.current_tool = None
        self._cache: dict[tuple[str, float], QCursor] = {}
        self._reapply_pending = False
        self.canvas.viewport().installEventFilter(self)

    # ------------------------------------------------------------------ public API
    def cursor_for(self, tool_name):
        if tool_name in NEUTRAL_TOOLS:
            return None
        dpr = _screen_dpr(self.canvas)
        key = (str(tool_name), round(dpr, 3))
        cur = self._cache.get(key)
        if cur is None:
            cur = build_tool_cursor(str(tool_name), dpr)
            self._cache[key] = cur
        return cur

    def apply(self, tool_name):
        """Set the cursor for tool_name (None / neutral -> normal pointer)."""
        self.current_tool = tool_name
        cur = self.cursor_for(tool_name)
        vp = self.canvas.viewport()
        if cur is None:
            self.restore_default()
            return
        # Engines that re-assert their own cursor on every mouse move are given the same
        # cursor object, so there is never a second, competing cursor.
        mgc = getattr(self.mw, "_master_gc_interceptor", None)
        if mgc is not None and hasattr(mgc, "_cursors"):
            mgc._cursors[str(tool_name)] = cur
        self.canvas.setCursor(cur)
        vp.setCursor(cur)

    def restore_default(self):
        self.current_tool = None
        self.canvas.unsetCursor()
        self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)

    def expected_cursor(self):
        return self.cursor_for(self.current_tool)

    def reapply(self):
        self._reapply_pending = False
        if QGuiApplication.mouseButtons() != Qt.MouseButton.NoButton:
            return  # never fight a cursor shown during an in-progress drag
        exp = self.expected_cursor()
        vp = self.canvas.viewport()
        if exp is None:
            if vp.cursor().shape() != Qt.CursorShape.ArrowCursor:
                vp.setCursor(Qt.CursorShape.ArrowCursor)
            return
        if vp.cursor().shape() != Qt.CursorShape.BitmapCursor or vp.cursor().pixmap().cacheKey() != exp.pixmap().cacheKey():
            self.canvas.setCursor(exp)
            vp.setCursor(exp)

    def schedule_reapply(self):
        if not self._reapply_pending:
            self._reapply_pending = True
            QTimer.singleShot(0, self.reapply)

    # ------------------------------------------------------------------ event filter
    def eventFilter(self, obj, event):
        et = event.type()
        if et in (QEvent.Type.MouseButtonRelease, QEvent.Type.Enter):
            # Panning, handle drags and engine resets set temporary pointers; put the active
            # tool's pointer back once the gesture is finished.
            self.schedule_reapply()
        return False
