import math
from shapely.geometry import Polygon, LineString
from shapely.ops import polygonize, unary_union
from PySide6.QtWidgets import QInputDialog, QMessageBox, QToolBar
from models.project import PatternPiece, PatternPoint, DrillHole
from core.units import to_mm, from_mm
from core.shape_ops import distance_mm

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

def extract_closed_piece_from_interlines(win):
    if not win._require_piece():
        return
    p = win.selected_piece
    ils = list(getattr(p, "internal_lines", list()))
    if not ils:
        QMessageBox.information(win, "Extract Piece", "Draw construction or parallel lines inside the block first to form a closed shape.")
        return
    lines = list()
    n = len(p.points)
    for i in range(n):
        a, b = p.points[i], p.points[(i + 1) % n]
        lines.append(LineString([(a.x, a.y), (b.x, b.y)]))
    for il in ils:
        dx, dy = il.x2 - il.x1, il.y2 - il.y1
        ln = math.hypot(dx, dy)
        if ln > 1e-6:
            ux, uy = dx / ln, dy / ln
            lines.append(LineString([(il.x1 - ux * 2.0, il.y1 - uy * 2.0), (il.x2 + ux * 2.0, il.y2 + uy * 2.0)]))
    merged = unary_union(lines)
    polys = [g for g in polygonize(merged) if g.area > 200.0]
    if not polys:
        QMessageBox.warning(win, "Extract Piece", "No closed contour found. Make sure lines touch boundary or intersect cleanly.")
        return
    polys.sort(key=lambda g: g.area)
    # Pick the largest interior sub-region (or whole extracted contour if multiple exist)
    target_poly = polys[-2] if len(polys) >= 2 else polys
    coords = list(target_poly.exterior.coords)[:-1]
    xs = [c for c in coords]
    ys = [c for c in coords]
    mx, my, xx, xy = min(xs), min(ys), max(xs), max(ys)
    pts = [PatternPoint(round(cx - mx, 2), round(cy - my, 2), "corner", True) for cx, cy in coords]
    win.undo_stack.push_state("Extract Pattern Piece", win.project)
    idx = len(win.project.pieces) + 1
    px, py = p.position
    new_p = PatternPiece(
        f"Extracted-{idx}", f"EXT-0{idx}", points=pts,
        seam_allowance_mm=p.seam_allowance_mm,
        grainline=((round((xx - mx) * 0.2, 2), round((xy - my) * 0.5, 2)), (round((xx - mx) * 0.8, 2), round((xy - my) * 0.5, 2))),
        position=(round(px + mx, 2), round(py + my + (xy - my) + 40.0, 2))
    )
    win.project.pieces.append(new_p)
    win.selected_piece = new_p
    win.canvas.selected_piece_id = new_p.id
    win.right_panel.set_piece(new_p)
    win.canvas.render_project(win.project)

def attach_gemini_extract_tools(win):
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
                    a2.triggered.connect(lambda: extract_closed_piece_from_interlines(win))
                    break
    win._update_toolbar = wrapped_tb
    wrapped_tb(getattr(win, "current_category", "Pattern Management"))
