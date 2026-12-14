import math

from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (
    QApplication,
    QGraphicsEllipseItem,
    QGraphicsLineItem,
    QGraphicsPathItem,
    QGraphicsPolygonItem,
    QGraphicsRectItem,
    QGraphicsScene,
    QGraphicsSimpleTextItem,
    QGraphicsView,
)

from core.shape_ops import compute_segment_arc_length_mm, find_nearest_edge_info
from core.units import LengthUnit, from_mm
from models.project import PatternPiece, SPDProject


def _notify_edit_start(item, label):
    """Tell the canvas that an interactive edit is about to change the document."""
    try:
        sc = item.scene()
        if sc is not None and sc.views():
            sig = getattr(sc.views()[0], "edit_about_to_start", None)
            if sig is not None:
                sig.emit(label)
    except RuntimeError:
        pass


class CurveControlHandle(QGraphicsEllipseItem):
    def __init__(self, piece: PatternPiece, seg_idx: int, handle_num: int, parent_item, on_curve_moved, tangent_line=None):
        pt = piece.points[seg_idx]
        super().__init__(-4.5, -4.5, 9.0, 9.0, parent_item)
        self.setFlag(QGraphicsEllipseItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
        self.piece, self.seg_idx, self.handle_num, self.on_curve_moved = piece, seg_idx, handle_num, on_curve_moved
        self.tangent_line = tangent_line
        self.setPos(pt.ctrl_x if handle_num == 1 else pt.ctrl2_x, pt.ctrl_y if handle_num == 1 else pt.ctrl2_y)
        self.setBrush(QBrush(QColor("#1D4ED8")))
        pen = QPen(QColor("#FFFFFF"), 1.3); pen.setCosmetic(True); self.setPen(pen)
        self.setZValue(60.0)
        self.setFlags(self.flags() | QGraphicsEllipseItem.GraphicsItemFlag.ItemIsMovable | QGraphicsEllipseItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mousePressEvent(self, event):
        _notify_edit_start(self, "Curve Handle")
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        pos = self.pos()
        if self.handle_num == 1:
            self.piece.points[self.seg_idx].ctrl_x, self.piece.points[self.seg_idx].ctrl_y = round(pos.x(), 2), round(pos.y(), 2)
            if self.tangent_line is not None:
                a = self.piece.points[self.seg_idx]
                self.tangent_line.setLine(a.x, a.y, pos.x(), pos.y())
        else:
            self.piece.points[self.seg_idx].ctrl2_x, self.piece.points[self.seg_idx].ctrl2_y = round(pos.x(), 2), round(pos.y(), 2)
            if self.tangent_line is not None:
                n = len(self.piece.points)
                b = self.piece.points[(self.seg_idx + 1) % n]
                self.tangent_line.setLine(b.x, b.y, pos.x(), pos.y())

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        pos = self.pos()
        if self.handle_num == 1:
            self.piece.points[self.seg_idx].ctrl_x, self.piece.points[self.seg_idx].ctrl_y = round(pos.x(), 2), round(pos.y(), 2)
        else:
            self.piece.points[self.seg_idx].ctrl2_x, self.piece.points[self.seg_idx].ctrl2_y = round(pos.x(), 2), round(pos.y(), 2)
        if self.on_curve_moved: self.on_curve_moved(self.piece, self.seg_idx)

class DraggablePointHandle(QGraphicsRectItem):
    def __init__(self, piece: PatternPiece, pt_index: int, is_selected: bool, selected_set: set, parent_item, on_pt_select, on_point_moved):
        pt = piece.points[pt_index]
        r = 5.0 if is_selected else (4.4 if pt.is_grade_point else 2.6)
        super().__init__(-r, -r, r * 2, r * 2, parent_item)
        self.setFlag(QGraphicsRectItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
        self.piece, self.pt_index, self.selected_set = piece, pt_index, selected_set
        self.is_selected = is_selected
        self.on_pt_select, self.on_point_moved = on_pt_select, on_point_moved
        self._orig_x, self._orig_y = pt.x, pt.y
        self.setPos(pt.x, pt.y)
        self.setBrush(QBrush(Qt.BrushStyle.NoBrush))
        self.setPen(QPen(Qt.PenStyle.NoPen))
        self.setFlags(self.flags() | QGraphicsRectItem.GraphicsItemFlag.ItemIsMovable | QGraphicsRectItem.GraphicsItemFlag.ItemSendsGeometryChanges)
        self.setCursor(Qt.CursorShape.CrossCursor)

    def paint(self, painter, option, widget=None):
        pt = self.piece.points[self.pt_index]
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        if getattr(pt, "is_grade_point", False):
            # Crisp '*' star for Grade Point (NO green box unless selected!)
            col = QColor("#15803D") if self.is_selected else QColor("#B91C1C")
            pen = QPen(col, 1.8 if self.is_selected else 1.6)
            pen.setCosmetic(True)
            painter.setPen(pen)
            r_s = 4.5 if self.is_selected else 4.0
            d_s = 3.2 if self.is_selected else 2.8
            painter.drawLine(QPointF(-r_s, 0.0), QPointF(r_s, 0.0))
            painter.drawLine(QPointF(0.0, -r_s), QPointF(0.0, r_s))
            painter.drawLine(QPointF(-d_s, -d_s), QPointF(d_s, d_s))
            painter.drawLine(QPointF(-d_s, d_s), QPointF(d_s, -d_s))
            if self.is_selected:
                box_pen = QPen(QColor("#16A34A"), 1.3)
                box_pen.setCosmetic(True)
                painter.setPen(box_pen)
                painter.setBrush(QBrush(Qt.BrushStyle.NoBrush))
                painter.drawRect(QRectF(-5.5, -5.5, 11.0, 11.0))
        else:
            # Curve Point: clean small '.' dot; becomes BOLD when selected!
            if self.is_selected:
                painter.setBrush(QBrush(QColor("#1D4ED8")))
                b_pen = QPen(QColor("#0F172A"), 1.4)
                b_pen.setCosmetic(True)
                painter.setPen(b_pen)
                painter.drawEllipse(QPointF(0.0, 0.0), 3.8, 3.8)
            else:
                painter.setBrush(QBrush(QColor("#0284C7")))
                painter.setPen(QPen(Qt.PenStyle.NoPen))
                painter.drawEllipse(QPointF(0.0, 0.0), 2.0, 2.0)

    def mousePressEvent(self, event):
        try:
            from Tools.Shape_Generator.sub_tools.ShapeGen_2026_Studio.module import _GLOBAL_TOOL as _bp_t
            if _bp_t is not None and getattr(_bp_t, "is_active", False):
                sc = self.mapToScene(event.position().toPoint() if hasattr(event, "position") else event.pos())
                if event.button() == Qt.MouseButton.RightButton:
                    event.accept()
                    if not _bp_t.selected_face_indices and _bp_t.planar_graph:
                        fi = _bp_t.planar_graph.find_face_under_point((sc.x(), sc.y()))
                        if fi is not None:
                            _bp_t.selected_face_indices.append(fi)
                    if _bp_t.selected_face_indices:
                        _bp_t.confirm_build()
                    return
                elif event.button() == Qt.MouseButton.LeftButton:
                    event.accept()
                    _bp_t.on_mouse_press((sc.x(), sc.y()), Qt.MouseButton.LeftButton, event.modifiers())
                    return
        except Exception:
            pass
        self._orig_x, self._orig_y = self.piece.points[self.pt_index].x, self.piece.points[self.pt_index].y
        _notify_edit_start(self, "Drag Point")
        super().mousePressEvent(event)
        # 2026-12 stage 2: selection is reported on RELEASE. Selecting on press re-rendered the
        # scene (scene.clear) while this handle was the mouse grabber, so a point could never
        # be dragged in one press-drag-release.
        self._press_shift = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        pos = self.pos()
        dx, dy = round(pos.x() - self._orig_x, 2), round(pos.y() - self._orig_y, 2)
        moved = abs(dx) > 1e-9 or abs(dy) > 1e-9
        piece, idx = self.piece, self.pt_index
        if moved:
            from core.shape_ops import move_points_with_handles
            targets = self.selected_set if (idx in self.selected_set and len(self.selected_set) > 1) else {idx}
            move_points_with_handles(piece.points, targets, dx, dy)
        keep_group = moved and idx in self.selected_set and len(self.selected_set) > 1
        if self.on_pt_select and not keep_group:
            self.on_pt_select(piece, idx, bool(getattr(self, "_press_shift", False)))
        if moved and self.on_point_moved:
            self.on_point_moved(piece, idx)

def _safe_xy(pos):
    while isinstance(pos, (tuple, list)) and len(pos) > 0 and isinstance(pos[0], (tuple, list)):
        pos = pos[0]
    if isinstance(pos, (tuple, list)) and len(pos) >= 2:
        return float(pos[0]), float(pos[1])
    return 0.0, 0.0

class PieceGraphicsItem(QGraphicsPolygonItem):
    def __init__(self, piece: PatternPiece, layer_vis: dict, point_edit_mode: bool, selected_pts: set, selected_seg_idx: int, selected_il_idx: int, display_unit: LengthUnit, show_dims: bool, show_handles: bool, show_ghost: bool, ghost_map: dict, on_select_cb, on_move_cb, on_pt_select_cb, on_pt_edit_cb, show_curve_points_mode: bool = False, on_alt_snap_cb=None):
        super().__init__()
        self.piece, self.layer_vis, self.point_edit_mode = piece, layer_vis, point_edit_mode
        self._show_curve_points_mode = bool(show_curve_points_mode)
        self.selected_pts, self.selected_seg_idx, self.selected_il_idx = selected_pts, selected_seg_idx, selected_il_idx
        self.display_unit, self.show_dims, self.show_handles, self.show_ghost, self.ghost_map = display_unit, show_dims, show_handles, show_ghost, ghost_map
        self.on_select_cb, self.on_move_cb = on_select_cb, on_move_cb
        self.on_alt_snap_cb = on_alt_snap_cb
        self.on_pt_select_cb, self.on_pt_edit_cb = on_pt_select_cb, on_pt_edit_cb
        px, py = _safe_xy(getattr(piece, 'position', (0.0, 0.0)))
        self._start_pos = QPointF(px, py)
        flags = QGraphicsPolygonItem.GraphicsItemFlag.ItemIsSelectable | QGraphicsPolygonItem.GraphicsItemFlag.ItemSendsGeometryChanges
        if not point_edit_mode: flags |= QGraphicsPolygonItem.GraphicsItemFlag.ItemIsMovable
        self.setFlags(flags); self.setPos(px, py); self.setRotation(piece.rotation_deg)
        self.rebuild_geometry()

    def rebuild_geometry(self):
        _sc = self.scene()
        for child in self.childItems():
            # Detaching alone left the old child items in the scene as orphan top-level
            # items (stale handles / labels and an unbounded leak on every rebuild).
            if _sc is not None:
                _sc.removeItem(child)
            else:
                child.setParentItem(None)
        seam_coords = self.piece.get_seam_coords()
        cut_coords, _, _ = self.piece.get_cut_coords()
        self.setBrush(QBrush(QColor("#FBE49B")))
        _sel_piece = bool(getattr(self, "is_selected_piece", False))
        if self.layer_vis.get("seam_allowance", True) and self.layer_vis.get("cut_line", True) and len(cut_coords) >= 3:
            self.setPolygon(QPolygonF([QPointF(x, y) for x, y in cut_coords]))
            pen = QPen(QColor("#1A1A1A"), 1.3); pen.setCosmetic(True); self.setPen(pen)
        else:
            self.setPolygon(QPolygonF([QPointF(x, y) for x, y in seam_coords]))
            pen = QPen(QColor("#1A1A1A"), 1.3); pen.setCosmetic(True)
            self.setPen(pen if self.layer_vis.get("cut_line", True) else QPen(Qt.PenStyle.NoPen))
        if self.show_ghost and self.piece.id in self.ghost_map:
            g_pts = self.ghost_map[self.piece.id]
            if len(g_pts) >= 3:
                gi = QGraphicsPolygonItem(QPolygonF([QPointF(x, y) for x, y in g_pts]), self)
                gp = QPen(QColor("#EF4444"), 1.2, Qt.PenStyle.SolidLine); gp.setCosmetic(True); gi.setPen(gp)
        if self.layer_vis.get("seam_line", True) and len(seam_coords) >= 3:
            si = QGraphicsPolygonItem(QPolygonF([QPointF(x, y) for x, y in seam_coords]), self)
            sp = QPen(QColor("#1E5AA8"), 1.0, Qt.PenStyle.SolidLine); sp.setCosmetic(True); si.setPen(sp)
        if _sel_piece and len(seam_coords) >= 3:
            # Selected contour: identifiable outline (does not change geometry)
            ci = QGraphicsPolygonItem(QPolygonF([QPointF(x, y) for x, y in seam_coords]), self)
            cp = QPen(QColor(37, 99, 235, 150), 2.6, Qt.PenStyle.SolidLine); cp.setCosmetic(True)
            ci.setPen(cp); ci.setBrush(QBrush(Qt.BrushStyle.NoBrush))
            ci.setAcceptedMouseButtons(Qt.MouseButton.NoButton); ci.setZValue(1.0)
        n = len(self.piece.points)
        if self.point_edit_mode and 0 <= self.selected_seg_idx < n:
            sa, sb = self.piece.points[self.selected_seg_idx], self.piece.points[(self.selected_seg_idx + 1) % n]
            # Selected straight line: red. Selected curve: distinct magenta highlight.
            is_curve_seg = sa.ctrl_x is not None and sa.ctrl_y is not None
            h_pen = QPen(QColor("#C026D3") if is_curve_seg else QColor("#E11D48"), 3.0 if is_curve_seg else 2.5); h_pen.setCosmetic(True)
            if sa.ctrl_x is not None and sa.ctrl_y is not None:
                c1x, c1y = sa.ctrl_x, sa.ctrl_y
                c2x = sa.ctrl2_x if sa.ctrl2_x is not None else c1x
                c2y = sa.ctrl2_y if sa.ctrl2_y is not None else c1y
                px, py = sa.x, sa.y
                for s in range(1, 17):
                    t = s / 16.0; mt = 1.0 - t
                    qx = (mt**3)*sa.x + 3*(mt**2)*t*c1x + 3*mt*(t**2)*c2x + (t**3)*sb.x
                    qy = (mt**3)*sa.y + 3*(mt**2)*t*c1y + 3*mt*(t**2)*c2y + (t**3)*sb.y
                    QGraphicsLineItem(px, py, qx, qy, self).setPen(h_pen); px, py = qx, qy
            else:
                QGraphicsLineItem(sa.x, sa.y, sb.x, sb.y, self).setPen(h_pen)
        if self.layer_vis.get("points", True):
            from PySide6.QtGui import QPainterPath as _QPP
            from PySide6.QtWidgets import QGraphicsPathItem as _QGPI
            show_curve_dots = bool(self.point_edit_mode) or bool(getattr(self, "_show_curve_points_mode", False))
            for idx, pt in enumerate(self.piece.points):
                if not pt.is_grade_point:
                    if show_curve_dots:
                        if self.point_edit_mode:
                            DraggablePointHandle(self.piece, idx, idx in self.selected_pts, self.selected_pts, self, self.on_pt_select_cb, self.on_pt_edit_cb)
                        else:
                            cdot = QGraphicsEllipseItem(-2.0, -2.0, 4.0, 4.0, self)
                            cdot.setPos(pt.x, pt.y)
                            cdot.setFlag(QGraphicsEllipseItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
                            cdot.setBrush(QBrush(QColor("#0284C7")))
                            cdot.setPen(QPen(Qt.PenStyle.NoPen))
                            cdot.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
                            cdot.setZValue(9.0)
                    continue
                is_curve_tab = getattr(self, "_handles_tab_ok", True)
                if pt.ctrl_x is not None and pt.ctrl_y is not None and self.point_edit_mode and self.show_handles and is_curve_tab:
                    nxt = self.piece.points[(idx + 1) % n]
                    t_pen1 = QPen(QColor("#1D4ED8"), 1.2, Qt.PenStyle.DashLine); t_pen1.setCosmetic(True)
                    l1 = QGraphicsLineItem(pt.x, pt.y, pt.ctrl_x, pt.ctrl_y, self)
                    l1.setPen(t_pen1)
                    CurveControlHandle(self.piece, idx, 1, self, self.on_pt_edit_cb, tangent_line=l1)
                    if pt.ctrl2_x is not None and pt.ctrl2_y is not None:
                        t_pen2 = QPen(QColor("#1D4ED8"), 1.2, Qt.PenStyle.DashLine); t_pen2.setCosmetic(True)
                        l2 = QGraphicsLineItem(nxt.x, nxt.y, pt.ctrl2_x, pt.ctrl2_y, self)
                        l2.setPen(t_pen2)
                        CurveControlHandle(self.piece, idx, 2, self, self.on_pt_edit_cb, tangent_line=l2)
                if self.point_edit_mode:
                    DraggablePointHandle(self.piece, idx, idx in self.selected_pts, self.selected_pts, self, self.on_pt_select_cb, self.on_pt_edit_cb)
                star_p = _QPP()
                star_p.moveTo(-4.2, 0.0); star_p.lineTo(4.2, 0.0)
                star_p.moveTo(0.0, -4.2); star_p.lineTo(0.0, 4.2)
                star_p.moveTo(-3.0, -3.0); star_p.lineTo(3.0, 3.0)
                star_p.moveTo(-3.0, 3.0); star_p.lineTo(3.0, -3.0)
                star_it = _QGPI(star_p, self)
                star_it.setPos(pt.x, pt.y)
                star_it.setFlag(_QGPI.GraphicsItemFlag.ItemIgnoresTransformations, True)
                s_pen = QPen(QColor("#B91C1C"), 1.6)
                s_pen.setCosmetic(True)
                star_it.setPen(s_pen)
                star_it.setAcceptedMouseButtons(Qt.MouseButton.NoButton)
                star_it.setZValue(10.0)
        if self.layer_vis.get("notches", True):
            np_ = QPen(QColor("#B71C1C"), 1.6); np_.setCosmetic(True)
            for nt in self.piece.notches:
                d = max(4.0, float(getattr(nt, "depth_mm", 5.0) or 5.0)); w2 = max(2.0, float(getattr(nt, "width_mm", 3.0) or 3.0) / 2.0)
                if "V" in nt.notch_type:
                    QGraphicsLineItem(nt.x - w2, nt.y - d, nt.x, nt.y + 2, self).setPen(np_)
                    QGraphicsLineItem(nt.x + w2, nt.y - d, nt.x, nt.y + 2, self).setPen(np_)
                else:
                    QGraphicsLineItem(nt.x, nt.y - d, nt.x, nt.y + d, self).setPen(np_)
        if getattr(self.piece, "show_nested", False) and len(self.piece.points) >= 3:
            from core.grading_engine import SIZE_COLORS, compute_graded_polygons
            nested = compute_graded_polygons(self.piece)
            for sz, pts_xy in nested.items():
                if sz == getattr(self.piece, "base_size", "M"): continue
                qp = QPolygonF([QPointF(x, y) for x, y in pts_xy])
                n_pen = QPen(QColor(SIZE_COLORS.get(sz, "#6366F1")), 1.1); n_pen.setCosmetic(True)
                g_item = QGraphicsPolygonItem(qp, self); g_item.setPen(n_pen)
        sym_e = getattr(self.piece, "symmetry_edge_idx", -1)
        if 0 <= sym_e < len(self.piece.points):
            sa, sb = self.piece.points[sym_e], self.piece.points[(sym_e + 1) % len(self.piece.points)]
            sp = QPen(QColor("#2563EB"), 2.2, Qt.PenStyle.DashLine); sp.setCosmetic(True)
            QGraphicsLineItem(sa.x, sa.y, sb.x, sb.y, self).setPen(sp)
        if self.layer_vis.get("grain_line", True):
            (gx1, gy1), (gx2, gy2) = self.piece.grainline
            is_gsel = bool(getattr(self.piece, 'grain_selected', False))
            g_col = QColor('#DC2626') if is_gsel else QColor('#1E293B')
            g_pen = QPen(g_col, 1.8 if is_gsel else 1.3)
            g_pen.setCosmetic(True)
            g_path = QPainterPath()
            g_path.moveTo(float(gx1), float(gy1))
            g_path.lineTo(float(gx2), float(gy2))
            gdx, gdy = float(gx1) - float(gx2), float(gy1) - float(gy2)
            gln = math.hypot(gdx, gdy)
            if gln > 6.0:
                ux, uy = gdx / gln, gdy / gln
                px_n, py_n = -uy, ux
                alen = min(13.0, gln * 0.22)
                awid = alen * 0.45
                # Filled triangular arrowhead at (gx1, gy1) direction
                g_path.moveTo(float(gx1), float(gy1))
                g_path.lineTo(float(gx1) - ux * alen + px_n * awid, float(gy1) - uy * alen + py_n * awid)
                g_path.lineTo(float(gx1) - ux * alen - px_n * awid, float(gy1) - uy * alen - py_n * awid)
                g_path.closeSubpath()
                # Classic feather tail fletching at (gx2, gy2)
                tlen = alen * 1.15
                twid = awid * 0.85
                for off in (0.0, tlen * 0.42):
                    bx = float(gx2) + ux * off
                    by = float(gy2) + uy * off
                    g_path.moveTo(bx + ux * (tlen * 0.45), by + uy * (tlen * 0.45))
                    g_path.lineTo(bx - ux * (tlen * 0.35) + px_n * twid, by - uy * (tlen * 0.35) + py_n * twid)
                    g_path.moveTo(bx + ux * (tlen * 0.45), by + uy * (tlen * 0.45))
                    g_path.lineTo(bx - ux * (tlen * 0.35) - px_n * twid, by - uy * (tlen * 0.35) - py_n * twid)
            g_item = QGraphicsPathItem(g_path, self)
            g_item.setPen(g_pen)
            g_item.setBrush(QBrush(g_col))
            dh_pen = QPen(QColor("#7C3AED"), 1.5); dh_pen.setCosmetic(True)
            for dh in getattr(self.piece, "drill_holes", []):
                r = max(2.5, dh.diameter_mm / 2.0)
                QGraphicsEllipseItem(dh.x - r, dh.y - r, r * 2, r * 2, self).setPen(dh_pen)
        # Render all Internal Lines (Parallel lines, Symmetry fold lines, Darts, Pleats, Drawn lines)
        for idx_il, il in enumerate(getattr(self.piece, "internal_lines", list())):
            if getattr(il, "ctrl_x", None) is not None and getattr(il, "ctrl_y", None) is not None:
                c1x, c1y = float(il.ctrl_x), float(il.ctrl_y)
                c2x = float(il.ctrl2_x) if getattr(il, "ctrl2_x", None) is not None else c1x
                c2y = float(il.ctrl2_y) if getattr(il, "ctrl2_y", None) is not None else c1y
                cpath = _QPP(QPointF(il.x1, il.y1))
                cpath.cubicTo(QPointF(c1x, c1y), QPointF(c2x, c2y), QPointF(il.x2, il.y2))
                citem = _QGPI(cpath, self)
                if idx_il == getattr(self, 'selected_il_idx', -1):
                    ipen = QPen(QColor("#C026D3"), 2.6)   # selected curve: distinct highlight
                else:
                    ipen = QPen(QColor("#0F766E"), 1.45)
                ipen.setCosmetic(True)
                citem.setPen(ipen)
                from PySide6.QtWidgets import QApplication
                _win = QApplication.activeWindow()
                _tab_ok = (getattr(_win, "_active_tool_group", "Geometry Editing") in ("Geometry Editing", "Shape Generator")) if _win is not None else False
                if getattr(self, "show_handles", True) and _tab_ok:
                    tp = QPen(QColor("#1D4ED8"), 1.2, Qt.PenStyle.DashLine); tp.setCosmetic(True)
                    QGraphicsLineItem(il.x1, il.y1, c1x, c1y, self).setPen(tp)
                    QGraphicsLineItem(il.x2, il.y2, c2x, c2y, self).setPen(tp)
                    for hx, hy in ((c1x, c1y), (c2x, c2y)):
                        hd = QGraphicsEllipseItem(-4.5, -4.5, 9.0, 9.0, self)
                        hd.setFlag(QGraphicsEllipseItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
                        hd.setPos(hx, hy); hd.setBrush(QBrush(QColor("#1D4ED8")))
                        hp = QPen(QColor("#FFFFFF"), 1.3); hp.setCosmetic(True); hd.setPen(hp); hd.setZValue(60.0)
                continue
            ltype = getattr(il, "line_type", "internal")
            is_il_sel = (idx_il == getattr(self, 'selected_il_idx', getattr(self, 'sel_il', -1)))
            if is_il_sel:
                # Selected line is highlighted red (status bar already said "selected (Red)";
                # it was drawn green).
                il_pen = QPen(QColor("#DC2626"), 2.4, Qt.PenStyle.SolidLine)
            elif ltype == "symmetry_fold":
                il_pen = QPen(QColor("#2563EB"), 1.5, Qt.PenStyle.DashLine)
            elif ltype == "parallel":
                il_pen = QPen(QColor("#0F766E"), 1.5, Qt.PenStyle.SolidLine)
            else:
                il_pen = QPen(QColor("#1E3A8A"), 1.3, Qt.PenStyle.SolidLine)
            il_pen.setCosmetic(True)
            QGraphicsLineItem(float(il.x1), float(il.y1), float(il.x2), float(il.y2), self).setPen(il_pen)
            if getattr(il, "label", ""):
                il_lbl = QGraphicsSimpleTextItem(str(il.label), self)
                il_lbl.setFont(QFont("Segoe UI", 7))
                il_lbl.setBrush(QBrush(QColor("#0F766E")))
                il_lbl.setPos((float(il.x1) + float(il.x2)) * 0.5, (float(il.y1) + float(il.y2)) * 0.5 - 10.0)
        if self.show_dims and n >= 3:
            g_idxs = [i for i, p_it in enumerate(self.piece.points) if getattr(p_it, "is_grade_point", False)]
            if len(g_idxs) >= 2:
                for gk in range(len(g_idxs)):
                    i0, i1 = g_idxs[gk], g_idxs[(gk + 1) % len(g_idxs)]
                    span = list()
                    cur_i = i0
                    while True:
                        span.append(cur_i)
                        if cur_i == i1: break
                        cur_i = (cur_i + 1) % n
                    arc_mm = sum(compute_segment_arc_length_mm(self.piece.points[span[q]], self.piece.points[span[q + 1]]) for q in range(len(span) - 1))
                    if arc_mm > 5.0:
                        val = from_mm(arc_mm, self.display_unit)
                        mp = self.piece.points[span[len(span) // 2]]
                        if len(span) == 2:
                            pa, pb = self.piece.points[i0], self.piece.points[i1]
                            lx, ly = (pa.x + pb.x) / 2.0 + 3, (pa.y + pb.y) / 2.0 - 12
                            col_hex = "#1F2937"
                        else:
                            pa_c, pb_c = self.piece.points[i0], self.piece.points[i1]
                            cdx, cdy = pb_c.x - pa_c.x, pb_c.y - pa_c.y
                            cln = max(1e-6, math.hypot(cdx, cdy))
                            lx, ly = mp.x + (-cdy / cln) * 10.0, mp.y + (cdx / cln) * 10.0 - 6.0
                            col_hex = "#0F766E"
                        d_lbl = QGraphicsSimpleTextItem(f"{val:.2f}", self)
                        d_lbl.setFont(QFont("Segoe UI", 8)); d_lbl.setBrush(QBrush(QColor(col_hex)))
                        d_lbl.setPos(lx, ly)
        lbl = QGraphicsSimpleTextItem(f"{self.piece.name} [{self.piece.code}]", self)
        lbl.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold)); lbl.setBrush(QBrush(QColor("#3E2723")))
        rect = self.boundingRect(); lbl.setPos(rect.center().x() - lbl.boundingRect().width() / 2, rect.center().y() - 8)

    # Shadowed duplicate kept for reference (the later mousePressEvent definition is the active one).
    def _legacy_mousePressEvent_v1(self, event):
        if event.button() == Qt.MouseButton.RightButton and (event.buttons() & Qt.MouseButton.LeftButton) and not self.point_edit_mode:
            # Manual Sec 1.4 (p.18): Left-Drag + Right-Click instant piece duplication
            import copy, uuid
            cur_x, cur_y = float(self.pos().x()), float(self.pos().y())
            orig_x = float(self._start_pos.x()) if self._start_pos is not None else cur_x
            orig_y = float(self._start_pos.y()) if self._start_pos is not None else cur_y
            self.setPos(orig_x, orig_y)
            self.piece.position = (orig_x, orig_y)
            dup = copy.deepcopy(self.piece)
            dup.id = str(uuid.uuid4())[:8]
            dup.name = f"{self.piece.name} (Copy)"
            dx = cur_x - orig_x if abs(cur_x - orig_x) > 2.0 else 30.0
            dy = cur_y - orig_y if abs(cur_y - orig_y) > 2.0 else 30.0
            dup.position = (orig_x + dx, orig_y + dy)
            sc = self.scene()
            if sc is not None and sc.views():
                mw = sc.views()[0].window()
                if hasattr(mw, "undo_stack") and hasattr(mw, "project"):
                    mw.undo_stack.push_state("Fast Duplicate Piece", mw.project)
                    mw.project.pieces.append(dup)
                    mw.selected_piece = dup
                    mw.canvas.selected_piece_id = dup.id
                    mw.statusBar().showMessage(f"Duplicated '{dup.name}' (Left-Drag + Right-Click)!", 4000)
                    from PySide6.QtCore import QTimer
                    QTimer.singleShot(0, lambda: mw.canvas.render_project(mw.project))
            self._dup_done = True
            event.accept()
            return
        self._dup_done = False
        self._start_pos = self.pos(); super().mousePressEvent(event)
        if self.on_select_cb: self.on_select_cb(self.piece)

    # Shadowed duplicate kept for reference (the later mouseReleaseEvent definition is the active one).
    def _legacy_mouseReleaseEvent_v1(self, event):
        if getattr(self, "_dup_done", False):
            self._dup_done = False
            super().mouseReleaseEvent(event)
            return
        # Capture ALT & CTRL from the release event before Qt clears the modifier state.
        alt_held = bool(event.modifiers() & Qt.KeyboardModifier.AltModifier)
        try:
            alt_held = alt_held or bool(QApplication.keyboardModifiers() & Qt.KeyboardModifier.AltModifier)
        except Exception:
            pass
        super().mouseReleaseEvent(event)
        if not self.point_edit_mode and self.pos() != self._start_pos:
            nx, ny = float(self.pos().x()), float(self.pos().y())
            from PySide6.QtWidgets import QApplication
            ctrl_held = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier) or bool(QApplication.keyboardModifiers() & Qt.KeyboardModifier.ControlModifier)
            if ctrl_held and self._start_pos is not None:
                sx0, sy0 = float(self._start_pos.x()), float(self._start_pos.y())
                if abs(nx - sx0) >= abs(ny - sy0):
                    ny = sy0
                else:
                    nx = sx0
                self.setPos(nx, ny)
            if alt_held:
                sc = self.scene()
                if sc is not None:
                    best_dx, best_dy, best_d = 0.0, 0.0, 55.0
                    snapped = False
                    for other_it in sc.items():
                        if isinstance(other_it, PieceGraphicsItem) and other_it is not self:
                            opx, opy = float(other_it.pos().x()), float(other_it.pos().y())
                            for opt in getattr(other_it.piece, "points", list()):
                                tx, ty = opx + float(opt.x), opy + float(opt.y)
                                for my_pt in getattr(self.piece, "points", list()):
                                    mx, my = nx + float(my_pt.x), ny + float(my_pt.y)
                                    d = math.hypot(tx - mx, ty - my)
                                    if d < best_d:
                                        best_d = d
                                        best_dx, best_dy = tx - mx, ty - my
                                        snapped = True
                    if not snapped:
                        gx = round(nx / 100.0) * 100.0
                        gy = round(ny / 100.0) * 100.0
                        if math.hypot(gx - nx, gy - ny) < 40.0:
                            best_dx, best_dy = gx - nx, gy - ny
                            snapped = True
                    if snapped:
                        nx += best_dx
                        ny += best_dy
                        self.setPos(nx, ny)
                        self.piece.position = (nx, ny)
            new_pos = (nx, ny)
            if self.on_move_cb:
                self.on_move_cb(self.piece, new_pos)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.RightButton and (event.buttons() & Qt.MouseButton.LeftButton) and not self.point_edit_mode:
            import copy, uuid
            cur_x, cur_y = float(self.pos().x()), float(self.pos().y())
            orig_x = float(self._start_pos.x()) if getattr(self, '_start_pos', None) is not None else cur_x
            orig_y = float(self._start_pos.y()) if getattr(self, '_start_pos', None) is not None else cur_y
            self.setPos(orig_x, orig_y)
            self.piece.position = (orig_x, orig_y)
            dup = copy.deepcopy(self.piece)
            dup.id = str(uuid.uuid4())[:8]
            dup.name = f'{self.piece.name} (Copy)'
            dx = cur_x - orig_x if abs(cur_x - orig_x) > 2.0 else 30.0
            dy = cur_y - orig_y if abs(cur_y - orig_y) > 2.0 else 30.0
            dup.position = (orig_x + dx, orig_y + dy)
            sc = self.scene()
            if sc is not None and sc.views():
                mw = sc.views()[0].window()
                if hasattr(mw, 'undo_stack') and hasattr(mw, 'project'):
                    mw.undo_stack.push_state('Fast Duplicate Piece', mw.project)
                    mw.project.pieces.append(dup)
                    mw.selected_piece = dup
                    mw.canvas.selected_piece_id = dup.id
                    mw.statusBar().showMessage(f"Duplicated '{dup.name}'!", 4000)
                    from PySide6.QtCore import QTimer
                    QTimer.singleShot(0, lambda: mw.canvas.render_project(mw.project))
            self._dup_done = True
            event.accept()
            return
        self._dup_done = False
        self._start_pos = self.pos()
        super().mousePressEvent(event)
        if self.on_select_cb: self.on_select_cb(self.piece)

    def mouseReleaseEvent(self, event):
        if getattr(self, '_dup_done', False):
            self._dup_done = False
            super().mouseReleaseEvent(event)
            return
        from PySide6.QtWidgets import QApplication
        mods = event.modifiers() | QApplication.keyboardModifiers()
        alt_held = bool(mods & Qt.KeyboardModifier.AltModifier)
        ctrl_held = bool(mods & Qt.KeyboardModifier.ControlModifier)
        super().mouseReleaseEvent(event)
        if not self.point_edit_mode and self.pos() != self._start_pos:
            nx, ny = float(self.pos().x()), float(self.pos().y())
            if ctrl_held and self._start_pos is not None:
                sx0, sy0 = float(self._start_pos.x()), float(self._start_pos.y())
                if abs(nx - sx0) >= abs(ny - sy0): ny = sy0
                else: nx = sx0
                self.setPos(nx, ny)
            if alt_held and self.scene() is not None:
                best_dx, best_dy, best_d, snapped = 0.0, 0.0, 55.0, False
                for other_it in self.scene().items():
                    if isinstance(other_it, PieceGraphicsItem) and other_it is not self:
                        opx, opy = float(other_it.pos().x()), float(other_it.pos().y())
                        for opt in getattr(other_it.piece, 'points', list()):
                            tx, ty = opx + float(opt.x), opy + float(opt.y)
                            for my_pt in getattr(self.piece, 'points', list()):
                                mx, my = nx + float(my_pt.x), ny + float(my_pt.y)
                                d = math.hypot(tx - mx, ty - my)
                                if d < best_d:
                                    best_d, best_dx, best_dy, snapped = d, tx - mx, ty - my, True
                if not snapped:
                    gx, gy = round(nx / 100.0) * 100.0, round(ny / 100.0) * 100.0
                    if math.hypot(gx - nx, gy - ny) < 40.0:
                        best_dx, best_dy, snapped = gx - nx, gy - ny, True
                if snapped:
                    nx += best_dx; ny += best_dy
                    self.setPos(nx, ny)
            self.piece.position = (nx, ny)
            if self.on_move_cb: self.on_move_cb(self.piece, (nx, ny))

    def mouseMoveEvent(self, event):
        super().mouseMoveEvent(event)
        from PySide6.QtWidgets import QApplication
        ctrl_held = bool(event.modifiers() & Qt.KeyboardModifier.ControlModifier) or bool(QApplication.keyboardModifiers() & Qt.KeyboardModifier.ControlModifier)
        if ctrl_held and not self.point_edit_mode and getattr(self, '_start_pos', None) is not None:
            sx0, sy0 = float(self._start_pos.x()), float(self._start_pos.y())
            nx, ny = float(self.pos().x()), float(self.pos().y())
            if abs(nx - sx0) >= abs(ny - sy0): self.setPos(nx, sy0)
            else: self.setPos(sx0, ny)

class CADCanvas(QGraphicsView):
    cursor_moved = Signal(float, float); piece_selected = Signal(object); piece_moved = Signal(object, tuple)
    piece_alt_snap_requested = Signal(object, tuple)
    point_selected = Signal(object, int, bool); multi_points_selected = Signal(object, list)
    segment_selected = Signal(object, int); point_edited = Signal(object, int)
    canvas_clicked = Signal(float, float); polygon_finished = Signal(list); internal_chain_finished = Signal(list); zoom_changed = Signal(float)
    parallel_drag_finished = Signal(tuple, tuple, float)
    internal_line_double_clicked = Signal(int); internal_line_selected = Signal(int)
    # emitted when a point / curve handle drag starts, before the document is changed (undo snapshot)
    edit_about_to_start = Signal(str)

    def __init__(self):
        super().__init__()
        self.scene = QGraphicsScene(-5000, -5000, 10000, 10000); self.setScene(self.scene)
        self.setRenderHint(QPainter.RenderHint.Antialiasing); self.setBackgroundBrush(QBrush(QColor("#FFFFFF")))
        self.setMouseTracking(True); self.setFocusPolicy(Qt.FocusPolicy.StrongFocus); self.setContextMenuPolicy(Qt.ContextMenuPolicy.NoContextMenu); self.setDragMode(QGraphicsView.DragMode.RubberBandDrag)
        self.show_grid, self.grid_step_mm, self.zoom_factor = True, 50.0, 1.0
        self.interaction_mode = "SELECT"; self.temp_points = list(); self.display_unit = LengthUnit.CM
        self._show_curve_points_mode = False
        self.show_measurements = True; self.show_handles = True; self.show_ghost = True; self.ghost_map = {}; self.selected_piece_id = None
        self.selected_pt_idx = -1; self.selected_pt_indices = set(); self.selected_seg_idx = -1
        self.selected_il_idx = -1
        self.layer_visibility = {"cut_line": True, "seam_line": True, "notches": True, "grain_line": True, "points": True}
        self._panning, self._pan_start = False, QPointF()
        self._box_selecting = False; self._box_start_scene = None; self._box_item = None
        self._par_ref = None; self._par_preview_line = None; self._par_preview_txt = None

    def _snap_to_nearest(self, pt: QPointF, snap_px: float = 24.0) -> tuple[float, float, bool]:
        bx, by, ok = round(pt.x(), 2), round(pt.y(), 2), False
        bd = float(snap_px) / max(0.05, self.zoom_factor)
        for it in self.scene.items():
            if isinstance(it, PieceGraphicsItem):
                px, py = it.piece.position
                pts_all = [(p.x, p.y) for p in it.piece.points]
                ils = list(getattr(it.piece, "internal_lines", list()))
                for il in ils:
                    pts_all.append((il.x1, il.y1)); pts_all.append((il.x2, il.y2))
                for idx_a, l1 in enumerate(ils):
                    for idx_b, l2 in enumerate(ils):
                        if idx_b <= idx_a: continue
                        dx1, dy1 = l1.x2 - l1.x1, l1.y2 - l1.y1
                        dx2, dy2 = l2.x2 - l2.x1, l2.y2 - l2.y1
                        den = dx1 * dy2 - dy1 * dx2
                        if abs(den) > 1e-6:
                            t = ((l2.x1 - l1.x1) * dy2 - (l2.y1 - l1.y1) * dx2) / den
                            u = ((l2.x1 - l1.x1) * dy1 - (l2.y1 - l1.y1) * dx1) / den
                            if -1e-4 <= t <= 1.0 + 1e-4 and -1e-4 <= u <= 1.0 + 1e-4:
                                pts_all.append((round(l1.x1 + t * dx1, 2), round(l1.y1 + t * dy1, 2)))
                for sx, sy in pts_all:
                    wx, wy = sx + px, sy + py
                    d = math.hypot(pt.x() - wx, pt.y() - wy)
                    if d < bd: bd, bx, by, ok = d, round(wx, 2), round(wy, 2), True
        return bx, by, ok

    def set_mode(self, mode: str):
        self.interaction_mode = mode; self.temp_points.clear()
        self._show_curve_points_mode = mode in ("POINT_EDIT", "ADD_POINT", "SPLIT_EDGE", "DRAW_POLY", "DRAW_LINE", "DRAW_CURVE", "SHAPE_GEN")
        self.setDragMode(QGraphicsView.DragMode.NoDrag if mode != "SELECT" else QGraphicsView.DragMode.RubberBandDrag)
        cur = Qt.CursorShape.CrossCursor if mode != "SELECT" else Qt.CursorShape.ArrowCursor
        self.setCursor(cur); self.viewport().setCursor(cur)

    def zoom_to_piece(self, piece: PatternPiece | None):
        if not piece or not piece.points:
            self.fitInView(self.scene.itemsBoundingRect(), Qt.AspectRatioMode.KeepAspectRatio); return
        px, py = _safe_xy(getattr(piece, 'position', (0.0, 0.0)))
        xs = [pt.x + px for pt in piece.points]; ys = [pt.y + py for pt in piece.points]
        self.fitInView(QRectF(min(xs) - 50, min(ys) - 50, (max(xs) - min(xs)) + 100, (max(ys) - min(ys)) + 100), Qt.AspectRatioMode.KeepAspectRatio)

    def render_project(self, project: SPDProject):
        self.scene.clear(); self._box_item = None
        pt_mode = (self.interaction_mode == "POINT_EDIT")
        for piece in project.pieces:
            sel_set = self.selected_pt_indices if piece.id == self.selected_piece_id else set()
            sel_sg = self.selected_seg_idx if piece.id == self.selected_piece_id else -1; sel_il = self.selected_il_idx if piece.id == self.selected_piece_id else -1
            pgi = PieceGraphicsItem(piece, self.layer_visibility, pt_mode, sel_set, sel_sg, sel_il, self.display_unit, self.show_measurements, self.show_handles, self.show_ghost, self.ghost_map, self.piece_selected.emit, self.piece_moved.emit, self.point_selected.emit, self.point_edited.emit, self._show_curve_points_mode, self.piece_alt_snap_requested.emit); pgi._handles_tab_ok = getattr(self, "_handles_tab_ok", True); pgi.is_selected_piece = (piece.id == self.selected_piece_id); pgi.rebuild_geometry(); self.scene.addItem(pgi)
        if len(self.temp_points) >= 1:
            pen = QPen(QColor("#D32F2F"), 1.5, Qt.PenStyle.DashLine); pen.setCosmetic(True)
            for i in range(len(self.temp_points) - 1):
                (x1, y1), (x2, y2) = self.temp_points[i], self.temp_points[i + 1]; self.scene.addLine(x1, y1, x2, y2, pen)


    def drawBackground(self, painter: QPainter, rect):
        super().drawBackground(painter, rect)
        if not self.show_grid: return
        step = self.grid_step_mm
        left, top = int(rect.left()) - (int(rect.left()) % int(step)), int(rect.top()) - (int(rect.top()) % int(step))
        minor, major = QPen(QColor("#F0F2F5"), 0.8), QPen(QColor("#DCE1E8"), 1.1)
        x = left
        while x < rect.right():
            painter.setPen(major if (x % (step * 5) == 0) else minor); painter.drawLine(int(x), int(rect.top()), int(x), int(rect.bottom())); x += step
        y = top
        while y < rect.bottom():
            painter.setPen(major if (y % (step * 5) == 0) else minor); painter.drawLine(int(rect.left()), int(y), int(rect.right()), int(y)); y += step

    def wheelEvent(self, event):
        factor = 1.15 if event.angleDelta().y() > 0 else 1 / 1.15
        self.scale(factor, factor)

    def _sync_zoom_factor(self):
        """zoom_factor is used for pick / snap tolerances. It is derived from the actual view
        transform so fitInView(), F3/F4/F5 and zoom-window keep snapping accurate."""
        m = self.transform()
        self.zoom_factor = max(1e-6, math.hypot(m.m11(), m.m12()))
        self.zoom_changed.emit(self.zoom_factor * 100.0)

    def scale(self, sx, sy):
        super().scale(sx, sy)
        self._sync_zoom_factor()

    def fitInView(self, *args, **kwargs):
        super().fitInView(*args, **kwargs)
        self._sync_zoom_factor()

    def scene_pos_f(self, view_pos) -> QPointF:
        """Sub-pixel exact viewport -> scene conversion (mapToScene(QPoint) rounds to whole
        logical pixels, which is up to ~1 mm error when zoomed out)."""
        inv, ok = self.viewportTransform().inverted()
        return inv.map(QPointF(view_pos)) if ok else QPointF(self.mapToScene(view_pos.toPoint()))

    def _core_mousePressEvent(self, event):
        # Original press handler. A later duplicate definition of mousePressEvent replaced it
        # completely, which silently disabled middle-button panning and the CLICK_ACTION
        # canvas_clicked signal. It is now called explicitly from mousePressEvent below.
        if event.button() == Qt.MouseButton.MiddleButton:
            self._panning, self._pan_start = True, event.position(); self.viewport().setCursor(Qt.CursorShape.ClosedHandCursor); event.accept(); return
        if event.button() == Qt.MouseButton.RightButton and self.interaction_mode == "DRAW_POLY":
            if len(self.temp_points) >= 2:
                pts = list(self.temp_points); self.temp_points.clear(); self.internal_chain_finished.emit(pts)
            else:
                self.temp_points.clear()
            event.accept(); return
        if event.button() == Qt.MouseButton.LeftButton:
            pt = self.mapToScene(event.position().toPoint())
            if self.interaction_mode == "DRAW_POLY":
                self.temp_points.append((round(pt.x(), 2), round(pt.y(), 2)))
                self.scene.addEllipse(pt.x() - 3, pt.y() - 3, 6, 6, QPen(QColor("#16A34A")), QBrush(QColor("#16A34A")))
                if len(self.temp_points) >= 2:
                    (x1, y1), (x2, y2) = self.temp_points[-2], self.temp_points[-1]
                    self.scene.addLine(x1, y1, x2, y2, QPen(QColor("#16A34A"), 1.6, Qt.PenStyle.DashLine))
                self.canvas_clicked.emit(pt.x(), pt.y()); event.accept(); return
            elif self.interaction_mode == "PARALLEL_DRAG":
                from core.shape_ops import project_point_on_segment
                for item in self.scene.items():
                    if isinstance(item, PieceGraphicsItem):
                        p_obj = item.piece; px, py = p_obj.position; lx, ly = pt.x() - px, pt.y() - py
                        best_seg, best_d = None, 28.0; n = len(p_obj.points)
                        for i in range(n):
                            a, b = p_obj.points[i], p_obj.points[(i + 1) % n]
                            _, d = project_point_on_segment((lx, ly), (a.x, a.y), (b.x, b.y))
                            if d < best_d: best_d, best_seg = d, ((a.x + px, a.y + py), (b.x + px, b.y + py))
                        for il in p_obj.internal_lines:
                            _, d = project_point_on_segment((lx, ly), (il.x1, il.y1), (il.x2, il.y2))
                            if d < best_d: best_d, best_seg = d, ((il.x1 + px, il.y1 + py), (il.x2 + px, il.y2 + py))
                        if best_seg is not None:
                            self._par_ref = (p_obj, best_seg[0], best_seg[1]); p_pen = QPen(QColor("#16A34A"), 1.6, Qt.PenStyle.DashLine); p_pen.setCosmetic(True); self._par_preview_line = self.scene.addLine(best_seg[0][0], best_seg[0][1], best_seg[1][0], best_seg[1][1], p_pen)
                            self._par_preview_txt = self.scene.addSimpleText("0.00", QFont("Segoe UI", 9, QFont.Weight.Bold))
                            self._par_preview_txt.setBrush(QBrush(QColor("#16A34A"))); self._par_preview_txt.setPos(pt.x() + 8, pt.y() - 18)
                            event.accept(); return
            elif self.interaction_mode == "CLICK_ACTION":
                self.canvas_clicked.emit(pt.x(), pt.y()); event.accept(); return
            elif self.interaction_mode == "POINT_EDIT":
                self.setFocus()
                clicked_handles = [it for it in self.items(event.position().toPoint()) if isinstance(it, (DraggablePointHandle, CurveControlHandle))]
                if not clicked_handles:
                    self._box_selecting = True
                    self._box_start_scene = pt
                    if self._box_item is not None:
                        try: self.scene.removeItem(self._box_item)
                        except Exception: pass
                    b_pen = QPen(QColor("#2563EB"), 1.4, Qt.PenStyle.DashLine); b_pen.setCosmetic(True)
                    self._box_item = self.scene.addRect(QRectF(pt, pt), b_pen, QBrush(QColor(37, 99, 235, 35)))
                    self._box_item.setZValue(99999)
                    event.accept(); return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event):
        pt = self.mapToScene(event.position().toPoint())
        for item in self.scene.items():
            if isinstance(item, PieceGraphicsItem):
                from core.modaris_drafting import find_nearest_internal_line
                il_idx = find_nearest_internal_line(item.piece, (pt.x() - item.piece.position[0], pt.y() - item.piece.position[1]), 15.0)
                if il_idx >= 0: self.selected_piece_id = item.piece.id; self.internal_line_double_clicked.emit(il_idx); event.accept(); return
        if self.interaction_mode == "DRAW_POLY" and len(self.temp_points) >= 3:
            pts = list(self.temp_points); self.temp_points.clear(); self.polygon_finished.emit(pts); event.accept(); return
        super().mouseDoubleClickEvent(event)

    def mouseMoveEvent(self, event):
        pt = self.mapToScene(event.position().toPoint())
        ptf = self.scene_pos_f(event.position()); self.cursor_moved.emit(ptf.x(), ptf.y())
        if self.interaction_mode == "DRAW_POLY":
            sx, sy, snapped = self._snap_to_nearest(pt)
            if getattr(self, "_snap_vis", None) is not None:
                try: self.scene.removeItem(self._snap_vis)
                except Exception: pass
                self._snap_vis = None
            if snapped:
                sv = self.scene.addRect(-6.0, -6.0, 12.0, 12.0, QPen(QColor("#15803D"), 2.0), QBrush(QColor(34, 197, 94, 120)))
                sv.setPos(sx, sy); sv.setZValue(9999)
                sv.setFlag(QGraphicsRectItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
                self._snap_vis = sv
            if getattr(self, "_rb_line", None) is not None:
                try: self.scene.removeItem(self._rb_line)
                except Exception: pass
                self._rb_line = None
            if len(self.temp_points) >= 1:
                lx, ly = self.temp_points[-1]
                rp = QPen(QColor("#16A34A"), 1.8, Qt.PenStyle.DashLine); rp.setCosmetic(True)
                self._rb_line = self.scene.addLine(lx, ly, sx, sy, rp)
                self._rb_line.setZValue(9998)
        if self.interaction_mode == "DRAW_POLY":
            sx, sy, snapped = self._snap_to_nearest(pt, 28.0 if (event.modifiers() & Qt.KeyboardModifier.AltModifier) else 16.0)
            if getattr(self, "_snap_vis", None) is not None:
                try: self.scene.removeItem(self._snap_vis)
                except Exception: pass
                self._snap_vis = None
            if snapped:
                sv = self.scene.addRect(-5.5, -5.5, 11.0, 11.0, QPen(QColor("#16A34A"), 1.8), QBrush(QColor(34, 197, 94, 90)))
                sv.setPos(sx, sy); sv.setFlag(QGraphicsRectItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
                self._snap_vis = sv
            if getattr(self, "_rb_line", None) is not None:
                try: self.scene.removeItem(self._rb_line)
                except Exception: pass
                self._rb_line = None
            if len(self.temp_points) >= 1:
                lx, ly = self.temp_points[-1]
                r_pen = QPen(QColor("#16A34A"), 1.6, Qt.PenStyle.DashLine); r_pen.setCosmetic(True)
                self._rb_line = self.scene.addLine(lx, ly, sx, sy, r_pen)
        if self.interaction_mode == "PARALLEL_DRAG" and self._par_ref is not None and self._par_preview_line is not None:
            _, (x1, y1), (x2, y2) = self._par_ref; dx, dy = x2 - x1, y2 - y1; ln = max(1e-6, math.hypot(dx, dy)); nx, ny = -dy / ln, dx / ln
            s_dist = (pt.x() - x1) * nx + (pt.y() - y1) * ny
            self._par_preview_line.setLine(x1 + nx * s_dist, y1 + ny * s_dist, x2 + nx * s_dist, y2 + ny * s_dist)
            if self._par_preview_txt is not None:
                self._par_preview_txt.setText(f"{from_mm(abs(s_dist), self.display_unit):.2f} {self.display_unit.value}"); self._par_preview_txt.setPos(pt.x() + 10, pt.y() - 20)
            event.accept(); return
        if self._box_selecting and self._box_start_scene is not None and self._box_item is not None:
            self._box_item.setRect(QRectF(self._box_start_scene, pt).normalized()); event.accept(); return
        if self._panning:
            d = event.position() - self._pan_start; self._pan_start = event.position()
            self.horizontalScrollBar().setValue(self.horizontalScrollBar().value() - int(d.x()))
            self.verticalScrollBar().setValue(self.verticalScrollBar().value() - int(d.y())); event.accept(); return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.MouseButton.MiddleButton:
            self._panning = False; self.viewport().setCursor(Qt.CursorShape.ArrowCursor if self.interaction_mode == "SELECT" else Qt.CursorShape.CrossCursor); event.accept(); return
        if event.button() == Qt.MouseButton.LeftButton and self.interaction_mode == "PARALLEL_DRAG" and self._par_ref is not None:
            p_obj, p1_sc, p2_sc = self._par_ref; end_pt = self.mapToScene(event.position().toPoint())
            dx, dy = p2_sc[0] - p1_sc[0], p2_sc[1] - p1_sc[1]; ln = max(1e-6, math.hypot(dx, dy)); nx, ny = -dy / ln, dx / ln; s_dist = (end_pt.x() - p1_sc[0]) * nx + (end_pt.y() - p1_sc[1]) * ny
            if self._par_preview_line is not None: self.scene.removeItem(self._par_preview_line); self._par_preview_line = None
            if self._par_preview_txt is not None: self.scene.removeItem(self._par_preview_txt); self._par_preview_txt = None
            self._par_ref = None; px, py = p_obj.position
            self.parallel_drag_finished.emit((p1_sc[0] - px, p1_sc[1] - py), (p2_sc[0] - px, p2_sc[1] - py), s_dist); event.accept(); return
        if event.button() == Qt.MouseButton.LeftButton and self._box_selecting:
            self._box_selecting = False; end_scene = self.mapToScene(event.position().toPoint()); box_rect = QRectF(self._box_start_scene, end_scene).normalized()
            if self._box_item is not None: self.scene.removeItem(self._box_item); self._box_item = None
            if box_rect.width() > 2.0 or box_rect.height() > 2.0:
                piece_items = [it for it in self.scene.items() if isinstance(it, PieceGraphicsItem)]
                piece_items.sort(key=lambda it: 0 if it.piece.id == self.selected_piece_id else 1)
                for item in piece_items:
                    if True:
                        p_obj = item.piece; px, py = p_obj.position
                        hits = [i for i, v in enumerate(p_obj.points) if box_rect.adjusted(-6, -6, 6, 6).contains(QPointF(v.x + px, v.y + py))]
                        if hits:
                            self.selected_piece_id = p_obj.id; self.selected_pt_indices = set(hits); self.selected_pt_idx = hits.__getitem__(0); self.selected_seg_idx = -1
                            self.multi_points_selected.emit(p_obj, hits)
                            # Refresh piece graphics immediately so selected '*' get green box & selected '.' become BOLD!
                            for _it in self.scene.items():
                                if isinstance(_it, PieceGraphicsItem) and _it.piece.id == p_obj.id:
                                    _it.selected_pts = set(hits)
                                    _it.rebuild_geometry()
                            break
            else:
                self.selected_pt_indices.clear(); self.selected_pt_idx = -1
                for _it in self.scene.items():
                    if isinstance(_it, PieceGraphicsItem) and _it.selected_pts:
                        _it.selected_pts = set()
                        _it.rebuild_geometry()
                for item in self.scene.items():
                    if isinstance(item, PieceGraphicsItem):
                        p_obj = item.piece; px, py = p_obj.position
                        e_idx, dist, _, _ = find_nearest_edge_info(p_obj.points, (end_scene.x() - px, end_scene.y() - py))
                        if e_idx >= 0 and dist <= 18.0:
                            self.selected_piece_id = p_obj.id; self.selected_seg_idx = e_idx; self.selected_pt_idx = -1; self.selected_pt_indices.clear()
                            self.segment_selected.emit(p_obj, e_idx); break
            event.accept(); return
        super().mouseReleaseEvent(event)














    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and self.interaction_mode in ("POINT_EDIT", "SELECT", "CLICK_ACTION"):
            pt = self.mapToScene(event.position().toPoint())
            from core.modaris_drafting import find_nearest_internal_line
            for it in self.scene.items():
                if isinstance(it, PieceGraphicsItem):
                    px, py = it.piece.position
                    hi = find_nearest_internal_line(it.piece, (pt.x() - px, pt.y() - py), 14.0)
                    if hi >= 0:
                        self.selected_piece_id = it.piece.id
                        self.selected_il_idx = hi
                        self.internal_line_selected.emit(hi)
                        break
        if event.button() == Qt.MouseButton.MiddleButton or self.interaction_mode in ("DRAW_POLY", "PARALLEL_DRAG", "CLICK_ACTION"):
            return self._core_mousePressEvent(event)
        return super().mousePressEvent(event)












    def _handle_gemini_piece_keys(self, event) -> bool:
        key = event.key()
        mods = event.modifiers()
        mw = self.window() if hasattr(self, "window") else None
        if key == Qt.Key.Key_F3:
            self.scale(0.8, 0.8)
            if mw and hasattr(mw, "statusBar"): mw.statusBar().showMessage("F3: Zoom Out", 2500)
            return True
        if key == Qt.Key.Key_F4:
            p = getattr(mw, "selected_piece", None) if mw else None
            if p and getattr(p, "points", None):
                px, py = float(p.position[0]), float(p.position[1])
                xs = [px + float(pt.x) for pt in p.points]
                ys = [py + float(pt.y) for pt in p.points]
                self.fitInView(QRectF(min(xs) - 35.0, min(ys) - 35.0, (max(xs) - min(xs)) + 70.0, (max(ys) - min(ys)) + 70.0), Qt.AspectRatioMode.KeepAspectRatio)
                if hasattr(mw, "statusBar"): mw.statusBar().showMessage(f"F4: Zoomed to '{p.name}'", 2500)
            return True
        if key == Qt.Key.Key_F5:
            pieces = list(getattr(getattr(mw, "project", None), "pieces", list())) if mw else list()
            if pieces:
                xs, ys = list(), list()
                for p in pieces:
                    px, py = float(p.position[0]), float(p.position[1])
                    for pt in getattr(p, "points", list()):
                        xs.append(px + float(pt.x)); ys.append(py + float(pt.y))
                if xs and ys:
                    self.fitInView(QRectF(min(xs) - 45.0, min(ys) - 45.0, (max(xs) - min(xs)) + 90.0, (max(ys) - min(ys)) + 90.0), Qt.AspectRatioMode.KeepAspectRatio)
                    if hasattr(mw, "statusBar"): mw.statusBar().showMessage("F5: Zoomed to Whole Project", 2500)
            return True
        if key == Qt.Key.Key_F7:
            rp = getattr(mw, "right_panel", None) if mw else None
            if rp is not None:
                rp.setVisible(True); rp.show(); rp.raise_()
                if hasattr(mw, "statusBar"): mw.statusBar().showMessage("F7: Piece Properties Panel Opened", 2500)
            return True
        if self.interaction_mode == "SELECT" and key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            p = getattr(mw, "selected_piece", None) if mw else None
            if p is not None:
                step = 1.0 if (mods & Qt.KeyboardModifier.ControlModifier) else 10.0
                dx = -step if key == Qt.Key.Key_Left else (step if key == Qt.Key.Key_Right else 0.0)
                dy = -step if key == Qt.Key.Key_Up else (step if key == Qt.Key.Key_Down else 0.0)
                if hasattr(mw, "undo_stack"): mw.undo_stack.push_state("Nudge Piece", mw.project)
                p.position = (float(p.position[0]) + dx, float(p.position[1]) + dy)
                self.render_project(mw.project)
                if hasattr(mw, "statusBar"): mw.statusBar().showMessage(f"Moved piece ({dx:+.1f} mm, {dy:+.1f} mm)", 2500)
                return True
        return False

    # Shadowed duplicate kept for reference (the later keyPressEvent definition is active).
    def _legacy_keyPressEvent_v1(self, event):
        if self._handle_gemini_piece_keys(event):
            event.accept(); return
        super().keyPressEvent(event)

    def keyPressEvent(self, event):
        key = event.key()
        mods = event.modifiers()
        mw = self.window() if hasattr(self, 'window') else None
        if key == Qt.Key.Key_F3:
            self.scale(0.8, 0.8); event.accept(); return
        if key == Qt.Key.Key_F4:
            p = getattr(mw, 'selected_piece', None) if mw else None
            if p and getattr(p, 'points', None):
                px, py = float(p.position[0]), float(p.position[1])
                xs = [px + float(pt.x) for pt in p.points]
                ys = [py + float(pt.y) for pt in p.points]
                self.fitInView(QRectF(min(xs)-35.0, min(ys)-35.0, (max(xs)-min(xs))+70.0, (max(ys)-min(ys))+70.0), Qt.AspectRatioMode.KeepAspectRatio)
            event.accept(); return
        if key == Qt.Key.Key_F5:
            pieces = list(getattr(getattr(mw, 'project', None), 'pieces', list())) if mw else list()
            if pieces:
                xs = [float(p.position[0])+float(pt.x) for p in pieces for pt in getattr(p, 'points', list())]
                ys = [float(p.position[1])+float(pt.y) for p in pieces for pt in getattr(p, 'points', list())]
                if xs and ys:
                    self.fitInView(QRectF(min(xs)-45.0, min(ys)-45.0, (max(xs)-min(xs))+90.0, (max(ys)-min(ys))+90.0), Qt.AspectRatioMode.KeepAspectRatio)
            event.accept(); return
        if key == Qt.Key.Key_F7:
            rp = getattr(mw, 'right_panel', None) if mw else None
            if rp is not None: rp.setVisible(True); rp.show(); rp.raise_()
            event.accept(); return
        if self.interaction_mode == 'SELECT' and key in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            p = getattr(mw, 'selected_piece', None) if mw else None
            if p is not None:
                step = 1.0 if (mods & Qt.KeyboardModifier.ControlModifier) else 10.0
                dx = -step if key == Qt.Key.Key_Left else (step if key == Qt.Key.Key_Right else 0.0)
                dy = -step if key == Qt.Key.Key_Up else (step if key == Qt.Key.Key_Down else 0.0)
                if hasattr(mw, 'undo_stack'): mw.undo_stack.push_state('Nudge Piece', mw.project)
                p.position = (float(p.position[0]) + dx, float(p.position[1]) + dy)
                self.render_project(mw.project)
                event.accept(); return
        super().keyPressEvent(event)
