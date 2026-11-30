from PySide6.QtCore import QObject, QEvent, Qt, QPoint
from PySide6.QtGui import QPixmap, QPainter, QPen, QColor, QFont, QCursor
from PySide6.QtWidgets import QToolBar

TOOL_UNIFORMS = {
    "Parallel": ("#0F766E", "PARALLEL", "parallel"),
    "Edit Parallel": ("#DC2626", "INTERLINE", "cross"),
    "Draw Line / Polygon": ("#1D4ED8", "DRAW LINE", "pencil"),
    "Draw Smooth Curve": ("#7C3AED", "CURVE", "pencil"),
    "Draw Rectangle": ("#0369A1", "RECTANGLE", "cross"),
    "Create Grain Axis": ("#15803D", "GRAIN AXIS", "grain"),
    "Text Line": ("#1E40AF", "TEXT LINE", "text"),
    "Define Symmetry Axis": ("#2563EB", "SYMMETRY", "mirror"),
    "Create Distance Notch": ("#B45309", "NOTCH", "notch"),
    "Create Percent Notch": ("#B45309", "% NOTCH", "notch"),
    "Intersection Notch": ("#B45309", "INT NOTCH", "notch"),
    "Corner Notch": ("#B45309", "CORNER NOTCH", "notch"),
    "Add Multiple Notches": ("#B45309", "MULTI NOTCH", "notch"),
    "Add Drill Hole": ("#BE123C", "DRILL HOLE", "drill"),
    "Add Internal Line": ("#0F766E", "INT LINE", "pencil"),
    "Create Dart": ("#9333EA", "DART", "dart"),
    "Add Dart": ("#9333EA", "DART", "dart"),
    "Add Pleat (Knife/Box)": ("#C2410C", "PLEAT", "dart"),
    "Add Point on Edge": ("#047857", "ADD POINT", "point"),
    "Line -> Curve": ("#0F766E", "TO CURVE", "pencil"),
    "Curve -> Line": ("#1D4ED8", "TO LINE", "pencil"),
    "Cut / Split Piece": ("#DC2626", "CUT / SPLIT", "scissors"),
    "Edge / Curve Length Measure": ("#0284C7", "MEASURE", "ruler"),
    "Point-to-Point Distance": ("#0284C7", "DISTANCE", "ruler"),
}

def build_custom_tool_cursor(color_hex: str, badge_text: str, icon_kind: str) -> QCursor:
    w, h = 116, 40
    pm = QPixmap(w, h)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)

    col = QColor(color_hex)
    # 1. Precision hotspot crosshair at (12, 12)
    p.setPen(QPen(QColor("#FFFFFF"), 3.0))
    p.drawLine(4, 12, 20, 12); p.drawLine(12, 4, 12, 20)
    p.setPen(QPen(col, 1.8))
    p.drawLine(4, 12, 20, 12); p.drawLine(12, 4, 12, 20)

    # 2. Mini tool symbol near hotspot
    if icon_kind == "parallel":
        p.drawLine(16, 4, 24, 12); p.drawLine(19, 2, 27, 10)
    elif icon_kind == "grain":
        p.drawLine(16, 8, 28, 8); p.drawLine(16, 8, 19, 5); p.drawLine(28, 8, 25, 5)
    elif icon_kind == "drill":
        p.drawEllipse(16, 3, 8, 8)
    elif icon_kind == "notch":
        p.drawLine(16, 3, 20, 10); p.drawLine(20, 10, 24, 3)
    elif icon_kind == "dart":
        p.drawLine(16, 10, 20, 2); p.drawLine(20, 2, 24, 10)
    elif icon_kind == "scissors":
        p.drawEllipse(16, 2, 4, 4); p.drawEllipse(16, 8, 4, 4); p.drawLine(20, 4, 26, 9); p.drawLine(20, 9, 26, 4)
    elif icon_kind == "ruler":
        p.drawRect(16, 3, 12, 6)

    # 3. Sleek 2026 CAD floating badge pill next to cursor
    badge_x, badge_y = 22, 16
    badge_w = max(54, len(badge_text) * 7 + 14)
    p.setBrush(col)
    p.setPen(QPen(QColor("#FFFFFF"), 1.2))
    p.drawRoundedRect(badge_x, badge_y, badge_w, 19, 5, 5)

    p.setPen(QColor("#FFFFFF"))
    f = QFont("Segoe UI", 8, QFont.Weight.Bold)
    p.setFont(f)
    p.drawText(badge_x + 7, badge_y + 13, badge_text)
    p.end()

    return QCursor(pm, 12, 12)

class DynamicToolCursor2026(QObject):
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.canvas = main_win.canvas
        self.active_tool = None
        self._cursor_cache = dict()
        self.canvas.viewport().installEventFilter(self)

    def set_tool_uniform(self, tool_name: str):
        if tool_name in TOOL_UNIFORMS:
            self.active_tool = tool_name
            if tool_name not in self._cursor_cache:
                c_hex, b_txt, kind = TOOL_UNIFORMS[tool_name]
                self._cursor_cache[tool_name] = build_custom_tool_cursor(c_hex, b_txt, kind)
            cur = self._cursor_cache[tool_name]
            self.canvas.setCursor(cur)
            self.canvas.viewport().setCursor(cur)
            self.mw.statusBar().showMessage(f"ACTIVE TOOL: {tool_name} (Press ESC to return to Select)", 8000)
        elif tool_name in ("Geometry Editing", "Point Edit"):
            self.active_tool = "POINT EDIT"
            cur = build_custom_tool_cursor("#059669", "POINT EDIT", "point")
            self.canvas.setCursor(cur)
            self.canvas.viewport().setCursor(cur)
        else:
            self.reset_to_select()

    def reset_to_select(self):
        self.active_tool = None
        self.canvas.unsetCursor()
        self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self.reset_to_select()
            return False
        if event.type() == QEvent.Type.MouseMove and self.active_tool in self._cursor_cache:
            self.canvas.viewport().setCursor(self._cursor_cache[self.active_tool])
        return False

def attach_dynamic_cursor_2026(main_win):
    mgr = DynamicToolCursor2026(main_win)
    main_win._cursor_uniform_mgr = mgr

    orig_cat = main_win._update_toolbar
    def wrapped_cat(cat_name: str):
        if cat_name == "Geometry Editing":
            mgr.set_tool_uniform("Geometry Editing")
        else:
            mgr.reset_to_select()
        return orig_cat(cat_name)
    main_win._update_toolbar = wrapped_cat

    for tb in main_win.findChildren(QToolBar):
        tb.actionTriggered.connect(lambda act: mgr.set_tool_uniform(act.text()))

