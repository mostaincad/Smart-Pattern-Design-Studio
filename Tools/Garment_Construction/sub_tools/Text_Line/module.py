from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QInputDialog

from models.project import InternalLine


class InteractiveTextLineTool(QObject):
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.canvas = main_win.canvas
        self.active = False
        self.p1 = None
        self.canvas.viewport().installEventFilter(self)

    def start(self):
        self.active = True
        self.p1 = None
        self.canvas.set_mode("SELECT")
        self.canvas.viewport().setCursor(Qt.CursorShape.IBeamCursor)
        self.mw.statusBar().showMessage("Text Line: Click start point inside the pattern piece (or click anywhere to place text).", 8000)

    def eventFilter(self, obj, event):
        if not self.active:
            return False
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self.active = False
            self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
            return True
        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            pt = self.canvas.mapToScene(event.position().toPoint())
            from canvas.cad_canvas import PieceGraphicsItem
            for it in self.canvas.items(event.position().toPoint()):
                if isinstance(it, PieceGraphicsItem):
                    self.mw.selected_piece = it.piece
                    self.canvas.selected_piece_id = it.piece.id
                    break
            p = getattr(self.mw, "selected_piece", None)
            if not p:
                return True
            if self.p1 is None:
                self.p1 = pt
                self.mw.statusBar().showMessage("Text Line: Click second point to define text angle/length.", 8000)
                return True
            else:
                px, py = p.position
                x1, y1 = round(self.p1.x() - px, 2), round(self.p1.y() - py, 2)
                x2, y2 = round(pt.x() - px, 2), round(pt.y() - py, 2)
                self.active = False
                self.p1 = None
                self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
                txt, ok = QInputDialog.getText(self.mw, "Pattern Text Line", "Enter Text Label:", text=f"{p.name} 1X1")
                if ok and txt.strip():
                    self.mw.undo_stack.push_state("Add Text Line", self.mw.project)
                    il = InternalLine(x1, y1, x2, y2, "text")
                    il.label = txt.strip()
                    p.internal_lines.append(il)
                    self.canvas.render_project(self.mw.project)
                return True
        return False

def attach_text_line_tool(main_win):
    tl = InteractiveTextLineTool(main_win)
    main_win._text_line_tool = tl
    orig_run = main_win._run_cmd
    def wrapped_run(name: str):
        if name == "Text Line":
            tl.start()
            return
        return orig_run(name)
    main_win._run_cmd = wrapped_run
