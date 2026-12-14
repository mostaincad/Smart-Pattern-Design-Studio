import math

from PySide6.QtCore import QPointF
from PySide6.QtGui import QBrush, QColor, QPen
from PySide6.QtWidgets import QGraphicsEllipseItem, QInputDialog, QToolBar

from core.shape_ops import distance_mm
from core.units import from_mm, to_mm
from models.project import DrillHole, PatternPiece, PatternPoint


def compute_all_cross_points(piece: PatternPiece) -> list:
    ils = list(getattr(piece, "internal_lines", list()))
    pts = list()
    for i, l1 in enumerate(ils):
        for j, l2 in enumerate(ils):
            if j <= i:
                continue
            dx1, dy1 = l1.x2 - l1.x1, l1.y2 - l1.y1
            dx2, dy2 = l2.x2 - l2.x1, l2.y2 - l2.y1
            den = dx1 * dy2 - dy1 * dx2
            if abs(den) > 1e-6:
                t = ((l2.x1 - l1.x1) * dy2 - (l2.y1 - l1.y1) * dx2) / den
                u = ((l2.x1 - l1.x1) * dy1 - (l2.y1 - l1.y1) * dx1) / den
                if -1e-4 <= t <= 1.0 + 1e-4 and -1e-4 <= u <= 1.0 + 1e-4:
                    ix = round(l1.x1 + t * dx1, 2)
                    iy = round(l1.y1 + t * dy1, 2)
                    if not any(distance_mm((ix, iy), (px, py)) < 0.5 for px, py in pts):
                        pts.append((ix, iy))
    return pts

def draw_cross_points_overlay(canvas):
    for it in list(canvas.scene.items()):
        if getattr(it, "_is_cross_dot", False):
            try:
                canvas.scene.removeItem(it)
            except Exception:
                pass
    pen = QPen(QColor("#047857"), 1.6)
    pen.setCosmetic(True)
    brush = QBrush(QColor("#6EE7B7"))
    from canvas.cad_canvas import PieceGraphicsItem
    for item in list(canvas.scene.items()):
        if isinstance(item, PieceGraphicsItem):
            px, py = item.piece.position
            for cx, cy in compute_all_cross_points(item.piece):
                dot = canvas.scene.addEllipse(-3.5, -3.5, 7.0, 7.0, pen, brush)
                dot.setPos(cx + px, cy + py)
                dot.setZValue(500)
                dot.setFlag(QGraphicsEllipseItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
                dot._is_cross_dot = True

def create_rectangle_piece_clean(main_win):
    u = main_win.current_unit.value
    w_u, ok1 = QInputDialog.getDouble(main_win, "Draw Rectangle", f"Width ({u}):", round(from_mm(250.0, main_win.current_unit), 2), 0.5, 5000.0, 2)
    if not ok1:
        return
    h_u, ok2 = QInputDialog.getDouble(main_win, "Draw Rectangle", f"Height ({u}):", round(from_mm(400.0, main_win.current_unit), 2), 0.5, 5000.0, 2)
    if not ok2:
        return
    w_m, h_m = to_mm(w_u, main_win.current_unit), to_mm(h_u, main_win.current_unit)
    main_win.undo_stack.push_state("Draw Rectangle", main_win.project)
    idx = len(main_win.project.pieces) + 1
    pts_r = [
        PatternPoint(0.0, 0.0, "corner", True),
        PatternPoint(0.0, round(h_m, 2), "corner", True),
        PatternPoint(round(w_m, 2), round(h_m, 2), "corner", True),
        PatternPoint(round(w_m, 2), 0.0, "corner", True)
    ]
    new_r = PatternPiece(
        f"Rect-{idx}", f"RCT-0{idx}", points=pts_r,
        grainline=((20.0, round(h_m / 2.0, 2)), (max(30.0, round(w_m - 20.0, 2)), round(h_m / 2.0, 2))),
        position=(140.0 + idx * 20.0, 140.0 + idx * 20.0)
    )
    from core.app_settings import apply_new_piece_defaults
    apply_new_piece_defaults(main_win, new_r)   # Editor Settings > Defaults (stage 2)
    main_win.project.pieces.append(new_r)
    main_win.selected_piece = new_r
    main_win.canvas.selected_piece_id = new_r.id
    main_win.right_panel.set_piece(new_r)
    main_win.canvas.set_mode("SELECT")
    main_win.canvas.render_project(main_win.project)

def add_internal_point_prompt(main_win):
    if not main_win._require_piece():
        return
    p = main_win.selected_piece
    u = main_win.current_unit.value
    x_u, ok1 = QInputDialog.getDouble(main_win, "Add Internal Point", f"X Position from Left ({u}):", 5.0, -5000.0, 5000.0, 2)
    if not ok1:
        return
    y_u, ok2 = QInputDialog.getDouble(main_win, "Add Internal Point", f"Y Position from Top ({u}):", 5.0, -5000.0, 5000.0, 2)
    if not ok2:
        return
    main_win.undo_stack.push_state("Add Internal Point", main_win.project)
    p.drill_holes.append(DrillHole(round(to_mm(x_u, main_win.current_unit), 2), round(to_mm(y_u, main_win.current_unit), 2), 4.0, "cross"))
    main_win.canvas.render_project(main_win.project)

def install_drafting_addon(main_win):
    orig_render = main_win.canvas.render_project
    def wrapped_render(project):
        orig_render(project)
        draw_cross_points_overlay(main_win.canvas)
    main_win.canvas.render_project = wrapped_render

    orig_snap = getattr(main_win.canvas, "_snap_to_nearest", None)
    if orig_snap is not None:
        def wrapped_snap(pt: QPointF):
            bx, by, ok = orig_snap(pt)
            bd = 22.0 / max(0.05, main_win.canvas.zoom_factor)
            from canvas.cad_canvas import PieceGraphicsItem
            for it in main_win.canvas.scene.items():
                if isinstance(it, PieceGraphicsItem):
                    px, py = it.piece.position
                    for cx, cy in compute_all_cross_points(it.piece):
                        wx, wy = cx + px, cy + py
                        d = math.hypot(pt.x() - wx, pt.y() - wy)
                        if d < bd:
                            bd, bx, by, ok = d, round(wx, 2), round(wy, 2), True
            return bx, by, ok
        main_win.canvas._snap_to_nearest = wrapped_snap

    def on_tb_action(act):
        txt = act.text().strip()
        if txt == "Draw Rectangle":
            create_rectangle_piece_clean(main_win)
        elif txt == "Add Internal Point":
            add_internal_point_prompt(main_win)
        elif txt == "Draw Line / Polygon":
            main_win.canvas.set_mode("DRAW_POLY")
            main_win.statusBar().showMessage("Draw Line: Left-Click points (snaps to green cross points), Right-Click to save line.", 6000)

    for tb in main_win.findChildren(QToolBar): tb.actionTriggered.connect(on_tb_action)
    draw_cross_points_overlay(main_win.canvas)


