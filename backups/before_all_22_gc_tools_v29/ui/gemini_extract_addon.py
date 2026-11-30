import math
from shapely.geometry import Polygon, LineString, Point
from shapely.ops import polygonize, unary_union
from PySide6.QtCore import QObject, QEvent, Qt
from PySide6.QtGui import QPen, QBrush, QColor, QPolygonF
from PySide6.QtWidgets import QInputDialog, QMessageBox, QToolBar
from models.project import PatternPiece, PatternPoint, DrillHole
from core.units import to_mm, from_mm
from core.shape_ops import distance_mm

def _extract_sub_polygons(piece: PatternPiece) -> list:
    lines = list()
    n = len(piece.points)
    for i in range(n):
        a, b = piece.points[i], piece.points[(i + 1) % n]
        lines.append(LineString([(a.x, a.y), (b.x, b.y)]))
    for il in list(getattr(piece, "internal_lines", list())):
        dx, dy = il.x2 - il.x1, il.y2 - il.y1
        ln = math.hypot(dx, dy)
        if ln > 1e-6:
            ux, uy = dx / ln, dy / ln
            lines.append(LineString([(il.x1 - ux * 3.0, il.y1 - uy * 3.0), (il.x2 + ux * 3.0, il.y2 + uy * 3.0)]))
    merged = unary_union(lines)
    return [g for g in polygonize(merged) if g.area > 150.0]

class InteractiveExtractFilter(QObject):
    def __init__(self, win):
        super().__init__(win.canvas.viewport())
        self.win = win
        self.cv = win.canvas
        self.active = False
        self.hl_item = None
        self.hover_data = None

    def activate(self):
        self.active = True
        self.cv.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        self.win.statusBar().showMessage("Extract Piece Active: Hover inside any closed region (Cyan highlight) and Left-Click to extract piece. Right-Click to exit.", 7000)

    def deactivate(self):
        self.active = False
        self._clear_hl()
        self.cv.viewport().setCursor(Qt.CursorShape.ArrowCursor)

    def _clear_hl(self):
        if self.hl_item is not None:
            try:
                self.cv.scene.removeItem(self.hl_item)
            except Exception:
                pass
            self.hl_item = None
        self.hover_data = None

    def eventFilter(self, obj, event):
        if not self.active:
            return False
        from canvas.cad_canvas import PieceGraphicsItem
        if event.type() == QEvent.Type.MouseMove:
            pt = self.cv.mapToScene(event.position().toPoint())
            self._clear_hl()
            for item in self.cv.scene.items():
                if isinstance(item, PieceGraphicsItem):
                    px, py = item.piece.position
                    loc_pt = Point(pt.x() - px, pt.y() - py)
                    subs = _extract_sub_polygons(item.piece)
                    hits = [g for g in subs if g.contains(loc_pt)]
                    if hits:
                        hits.sort(key=lambda g: g.area)
                        best = next(iter(hits))
                        coords = list(best.exterior.coords)[:-1]
                        qpoly = QPolygonF()
                        for cx, cy in coords:
                            qpoly.append(self.cv.mapToScene(0, 0) * 0)
                        qpoly = QPolygonF([item.mapToScene(cx, cy) for cx, cy in coords])
                        pen = QPen(QColor("#0284C7"), 2.2)
                        pen.setCosmetic(True)
                        self.hl_item = self.cv.scene.addPolygon(qpoly, pen, QBrush(QColor(6, 182, 212, 115)))
                        self.hl_item.setZValue(800)
                        self.hover_data = (item.piece, best)
                        return True
            return True

        elif event.type() == QEvent.Type.MouseButtonPress:
            if event.button() == Qt.MouseButton.RightButton:
                self.deactivate()
                return True
            if event.button() == Qt.MouseButton.LeftButton and self.hover_data is not None:
                base_p, sub_poly = self.hover_data
                coords = list(sub_poly.exterior.coords)[:-1]
                xs = [c for c in coords]
                ys = [c for c in coords]
                mx, my, xx, xy = min(xs), min(ys), max(xs), max(ys)
                pts = [PatternPoint(round(cx - mx, 2), round(cy - my, 2), "corner", True) for cx, cy in coords]
                self.win.undo_stack.push_state("Extract Pattern Piece", self.win.project)
                idx = len(self.win.project.pieces) + 1
                px, py = base_p.position
                new_p = PatternPiece(
                    f"Extracted-{idx}", f"EXT-0{idx}", points=pts,
                    seam_allowance_mm=base_p.seam_allowance_mm,
                    grainline=((round((xx - mx) * 0.2, 2), round((xy - my) * 0.5, 2)), (round((xx - mx) * 0.8, 2), round((xy - my) * 0.5, 2))),
                    position=(round(px + mx, 2), round(py + (xy - my) + 280.0, 2))
                )
                self.win.project.pieces.append(new_p)
                self.win.selected_piece = new_p
                self.cv.selected_piece_id = new_p.id
                self.win.right_panel.set_piece(new_p)
                self.deactivate()
                self.cv.render_project(self.win.project)
                return True
        return False

def add_point_at_distance_on_interline(win):
    if not win._require_piece():
        return
    p = win.selected_piece
    ils = list(getattr(p, "internal_lines", list()))
    if not ils:
        QMessageBox.information(win, "Add Point on Line", "Create a parallel or drawn line first.")
        return
    idx = win.canvas.selected_il_idx if (0 <= getattr(win.canvas, "selected_il_idx", -1) < len(ils)) else (len(ils) - 1)
    il = ils[idx]
    ln = distance_mm((il.x1, il.y1), (il.x2, il.y2))
    if ln < 1e-6:
        return
    u = win.current_unit.value
    max_u = round(from_mm(ln, win.current_unit), 2)
    dist_u, ok = QInputDialog.getDouble(win, "Add Point on Line", f"Distance from Start (0 to {max_u} {u}):", round(max_u / 2.0, 2), 0.0, max_u, 2)
    if not ok:
        return
    t = max(0.0, min(1.0, to_mm(dist_u, win.current_unit) / ln))
    px = round(il.x1 + t * (il.x2 - il.x1), 2)
    py = round(il.y1 + t * (il.y2 - il.y1), 2)
    win.undo_stack.push_state("Add Point on Interline", win.project)
    p.drill_holes.append(DrillHole(px, py, 3.8, "cross"))
    win.canvas.render_project(win.project)

def attach_gemini_extract_tools(win):
    ext_flt = InteractiveExtractFilter(win)
    win.canvas.viewport().installEventFilter(ext_flt)
    win._interactive_extract_filter = ext_flt

    orig_tb = win._update_toolbar
    def wrapped_tb(cat_name: str):
        orig_tb(cat_name)
        if cat_name == "Drafting Tools":
            for tb in win.findChildren(QToolBar):
                existing = [a.text() for a in tb.actions()]
                if "Parallel" in existing and "Extract Piece" not in existing:
                    a1 = tb.addAction("Add Point on Line")
                    a1.triggered.connect(lambda: add_point_at_distance_on_interline(win))
                    a2 = tb.addAction("Extract Piece")
                    a2.triggered.connect(ext_flt.activate)
                    break
    win._update_toolbar = wrapped_tb
    wrapped_tb(getattr(win, "current_category", "Pattern Management"))
