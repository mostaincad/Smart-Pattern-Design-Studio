import math
from PySide6.QtCore import QObject, QEvent, Qt
from PySide6.QtGui import QPen, QColor, QBrush, QPolygonF
from PySide6.QtCore import QPointF

class InteractiveGrainAxisTool(QObject):
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.canvas = main_win.canvas
        self.active = False
        self.p1_scene = None
        self.preview_line = None
        self.canvas.viewport().installEventFilter(self)

    def start(self):
        self.active = True
        self.p1_scene = None
        self._clear_preview()
        self.canvas.set_mode("SELECT")
        self.canvas.viewport().setCursor(Qt.CursorShape.CrossCursor)
        self.mw.statusBar().showMessage("Create Grain Axis: Click inside the piece on the FIRST point defining grain axis.", 8000)

    def _clear_preview(self):
        if self.preview_line is not None:
            try: self.canvas.scene.removeItem(self.preview_line)
            except Exception: pass
            self.preview_line = None

    def eventFilter(self, obj, event):
        if not self.active:
            return False
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self.active = False
            self._clear_preview()
            self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
            return True
        if event.type() == QEvent.Type.MouseMove and self.p1_scene is not None:
            pt = self.canvas.mapToScene(event.position().toPoint())
            self._clear_preview()
            pen = QPen(QColor("#15803D"), 1.8, Qt.PenStyle.DashLine)
            pen.setCosmetic(True)
            self.preview_line = self.canvas.scene.addLine(self.p1_scene.x(), self.p1_scene.y(), pt.x(), pt.y(), pen)
            return True
        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            pt = self.canvas.mapToScene(event.position().toPoint())
            if self.p1_scene is None:
                # Pick piece under cursor
                from canvas.cad_canvas import PieceGraphicsItem
                for it in self.canvas.items(event.position().toPoint()):
                    if isinstance(it, PieceGraphicsItem):
                        self.mw.selected_piece = it.piece
                        self.canvas.selected_piece_id = it.piece.id
                        break
                if not getattr(self.mw, "selected_piece", None):
                    return True
                self.p1_scene = pt
                self.mw.statusBar().showMessage("Create Grain Axis: Click on the SECOND point defining grain axis.", 8000)
                return True
            else:
                p = self.mw.selected_piece
                px, py = p.position
                gx1, gy1 = round(self.p1_scene.x() - px, 2), round(self.p1_scene.y() - py, 2)
                gx2, gy2 = round(pt.x() - px, 2), round(pt.y() - py, 2)
                if math.hypot(gx2 - gx1, gy2 - gy1) > 2.0:
                    self.mw.undo_stack.push_state("Create Grain Axis", self.mw.project)
                    p.grainline = ((gx1, gy1), (gx2, gy2))
                    self.canvas.render_project(self.mw.project)
                self._clear_preview()
                self.p1_scene = None
                self.active = False
                self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
                self.mw.statusBar().showMessage("Grain Axis created successfully!", 4000)
                return True
        return False

def attach_grain_axis_tool(main_win):
    tool = InteractiveGrainAxisTool(main_win)
    main_win._grain_axis_tool = tool
    orig_run = main_win._run_cmd
    def wrapped_run(name: str):
        if name == "Create Grain Axis":
            tool.start()
            return
        return orig_run(name)
    main_win._run_cmd = wrapped_run
