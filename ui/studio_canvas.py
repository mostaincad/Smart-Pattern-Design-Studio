import math

from PySide6.QtCore import QPointF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QGraphicsEllipseItem, QGraphicsScene, QGraphicsView

from core.spd_model import PatternNode, PatternPiece, SPDProject


class CADNodeItem(QGraphicsEllipseItem):
    def __init__(self, idx: int, node: PatternNode, move_cb, click_cb):
        super().__init__(-5, -5, 10, 10)
        self.idx = idx
        self.node = node
        self.move_cb = move_cb
        self.click_cb = click_cb
        self.setPos(node.x, node.y)
        self.setBrush(QBrush(QColor("#FF6600") if node.is_curve else QColor("#0055FF")))
        self.setPen(QPen(Qt.GlobalColor.white, 1.5))
        self.setFlag(QGraphicsEllipseItem.GraphicsItemFlag.ItemIsMovable, True)
        self.setFlag(QGraphicsEllipseItem.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        self.setZValue(20)

    def itemChange(self, change, value):
        if change == QGraphicsEllipseItem.GraphicsItemChange.ItemPositionHasChanged:
            self.move_cb(self.idx, value.x(), value.y())
        return super().itemChange(change, value)

    def mousePressEvent(self, event):
        self.click_cb(self.idx, event.button())
        super().mousePressEvent(event)

class StudioCanvas(QGraphicsView):
    cursor_moved = Signal(float, float)
    status_log = Signal(str)
    piece_list_changed = Signal()

    def __init__(self, project: SPDProject):
        super().__init__()
        self.project = project
        self.scene = QGraphicsScene(self)
        self.scene.setBackgroundBrush(QBrush(QColor("#FFFFFF")))
        self.setScene(self.scene)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setMouseTracking(True)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.AnchorUnderMouse)

        self._panning = False
        self._pan_start = QPointF()
        self.active_tool = "PIECE_SELECT"
        self.active_piece_idx = 0
        self.show_grading = False
        self.temp_nodes = list()
        self.measure_p1 = None
        self.grain_p1 = None

        self.init_default_garment()
        self.rebuild_scene()

    def init_default_garment(self):
        if not self.project.pieces:
            front = PatternPiece(
                name="FRONT BODY", code="F-01", fabric="100% COTTON JERSEY",
                nodes=[
                    PatternNode(0, 0, False, True, 0, -6),
                    PatternNode(90, 28, True, True, 4, -6),
                    PatternNode(195, 48, False, True, 10, -6),
                    PatternNode(170, 195, True, True, 12, 0),
                    PatternNode(260, 235, False, True, 16, 0),
                    PatternNode(260, 540, False, True, 16, 18),
                    PatternNode(0, 540, False, True, 0, 18)
                ],
                grainline=((70, 110), (70, 440))
            )
            back = PatternPiece(
                name="BACK BODY", code="B-01", fabric="100% COTTON JERSEY",
                nodes=[
                    PatternNode(340, 0, False, True, 0, -6),
                    PatternNode(430, 12, True, True, 4, -6),
                    PatternNode(535, 48, False, True, 10, -6),
                    PatternNode(515, 195, True, True, 12, 0),
                    PatternNode(600, 235, False, True, 16, 0),
                    PatternNode(600, 540, False, True, 16, 18),
                    PatternNode(340, 540, False, True, 0, 18)
                ],
                grainline=((410, 110), (410, 440))
            )
            self.project.pieces = [front, back]

    @property
    def current_piece(self) -> PatternPiece:
        return self.project.pieces[self.active_piece_idx]

    def set_tool(self, tool_id: str):
        self.active_tool = tool_id
        self.temp_nodes.clear()
        self.measure_p1 = None
        self.grain_p1 = None
        self.status_log.emit(f"Active Tool: {tool_id}")

    def rebuild_scene(self):
        self.scene.clear()
        grade_palette = [QColor("#009933"), QColor("#0033CC"), QColor("#CC0099"), QColor("#008899"), QColor("#CC6600")]

        for idx, piece in enumerate(self.project.pieces):
            is_active = (idx == self.active_piece_idx)
            pts = piece.evaluate_contour(0)
            if len(pts) < 3:
                continue

            fill = QColor("#F5DE8C") if is_active else QColor("#ECE8D9")
            pen = QPen(Qt.GlobalColor.black, 2.2 if is_active else 1.2)
            self.scene.addPolygon(QPolygonF([QPointF(x, y) for x, y in pts]), pen, QBrush(fill))

            if piece.is_mirrored:
                xs = [p[0] for p in pts]
                axis_x = min(xs)
                sym_pts = [(2 * axis_x - x, y) for x, y in pts]
                self.scene.addPolygon(QPolygonF([QPointF(x, y) for x, y in sym_pts]),
                                      QPen(QColor("#555555"), 1.2, Qt.PenStyle.DotLine), QBrush(QColor(245, 222, 140, 110)))

            sa = piece.get_seam_contour()
            if sa:
                self.scene.addPolygon(QPolygonF([QPointF(x, y) for x, y in sa]),
                                      QPen(Qt.GlobalColor.red, 1.4, Qt.PenStyle.DashLine))

            if self.show_grading:
                for i, step in enumerate([-2, -1, 1, 2, 3]):
                    g_pts = piece.evaluate_contour(step)
                    self.scene.addPolygon(QPolygonF([QPointF(x, y) for x, y in g_pts]),
                                          QPen(grade_palette[i % len(grade_palette)], 1.1))

            (gx1, gy1), (gx2, gy2) = piece.grainline
            self.scene.addLine(gx1, gy1, gx2, gy2, QPen(QColor("#008000"), 2.4))

            for nx, ny, ntype in piece.notches:
                self.scene.addEllipse(nx - 4, ny - 4, 8, 8, QPen(Qt.GlobalColor.darkRed, 2), QBrush(Qt.GlobalColor.red))

            if is_active:
                for n_idx, node in enumerate(piece.nodes):
                    self.scene.addItem(CADNodeItem(n_idx, node, self.on_node_moved, self.on_node_clicked))

    def on_node_moved(self, idx: int, x: float, y: float):
        self.current_piece.nodes[idx].x = round(x, 2)
        self.current_piece.nodes[idx].y = round(y, 2)

    def on_node_clicked(self, idx: int, button):
        if button == Qt.MouseButton.RightButton and len(self.current_piece.nodes) > 3:
            self.current_piece.nodes.pop(idx)
            self.rebuild_scene()
            self.status_log.emit("Point deleted.")
        elif self.active_tool == "SHAPE_CURVE":
            n = self.current_piece.nodes[idx]
            n.is_curve = not n.is_curve
            self.rebuild_scene()
            self.status_log.emit(f"Node {idx} toggled to {'Curve' if n.is_curve else 'Corner'}")

    def wheelEvent(self, event):
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self.scale(factor, factor)

    def mousePressEvent(self, event):
        pt = self.mapToScene(event.pos())
        x, y = round(pt.x(), 2), round(pt.y(), 2)

        if event.button() == Qt.MouseButton.MiddleButton:
            self._panning = True
            self._pan_start = event.pos()
            self.setCursor(Qt.CursorShape.ClosedHandCursor)
            return

        if self.active_tool == "DRAW_CONTOUR":
            if event.button() == Qt.MouseButton.LeftButton:
                self.temp_nodes.append(PatternNode(x, y, False))
                if len(self.temp_nodes) > 1:
                    p1, p2 = self.temp_nodes[-2], self.temp_nodes[-1]
                    self.scene.addLine(p1.x, p1.y, p2.x, p2.y, QPen(Qt.GlobalColor.blue, 2))
                self.status_log.emit(f"Contour points: {len(self.temp_nodes)} (Right-click to finish)")
            elif event.button() == Qt.MouseButton.RightButton and len(self.temp_nodes) >= 3:
                npiece = PatternPiece(
                    name=f"PIECE_{len(self.project.pieces)+1}",
                    nodes=list(self.temp_nodes),
                    grainline=((self.temp_nodes[0].x + 25, self.temp_nodes[0].y + 25),
                               (self.temp_nodes[0].x + 25, self.temp_nodes[0].y + 180))
                )
                self.project.pieces.append(npiece)
                self.active_piece_idx = len(self.project.pieces) - 1
                self.temp_nodes.clear()
                self.active_tool = "PIECE_SELECT"
                self.rebuild_scene()
                self.piece_list_changed.emit()
                self.status_log.emit("New Pattern Piece Created.")
            return

        if self.active_tool == "DRAW_INSERT_PT" and event.button() == Qt.MouseButton.LeftButton:
            self.current_piece.insert_point_on_edge(x, y)
            self.rebuild_scene()
            self.status_log.emit(f"Point inserted at ({x}, {y})")
            return

        if self.active_tool == "GARMENT_NOTCH" and event.button() == Qt.MouseButton.LeftButton:
            self.current_piece.notches.append((x, y, "V"))
            self.rebuild_scene()
            self.status_log.emit(f"V-Notch placed at ({x}, {y})")
            return

        if self.active_tool == "GARMENT_GRAIN" and event.button() == Qt.MouseButton.LeftButton:
            if not self.grain_p1:
                self.grain_p1 = (x, y)
                self.status_log.emit("Click end point for Grainline...")
            else:
                self.current_piece.grainline = (self.grain_p1, (x, y))
                self.grain_p1 = None
                self.active_tool = "PIECE_SELECT"
                self.rebuild_scene()
                self.status_log.emit("Grainline set.")
            return

        if self.active_tool == "MEASURE_DIST" and event.button() == Qt.MouseButton.LeftButton:
            if not self.measure_p1:
                self.measure_p1 = (x, y)
                self.status_log.emit("Select second point to measure distance...")
            else:
                d = math.hypot(x - self.measure_p1[0], y - self.measure_p1[1])
                self.status_log.emit(f"Measured Distance: {d:.2f} mm")
                self.measure_p1 = None
            return

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        pt = self.mapToScene(event.pos())
        self.cursor_moved.emit(pt.x(), pt.y())
        if self._panning:
            delta = event.pos() - self._pan_start
            self._pan_start = event.pos()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - delta.x())
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - delta.y())
        else:
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.MiddleButton:
            self._panning = False
            self.setCursor(Qt.CursorShape.ArrowCursor)
        else:
            self.rebuild_scene()
            super().mouseReleaseEvent(event)
