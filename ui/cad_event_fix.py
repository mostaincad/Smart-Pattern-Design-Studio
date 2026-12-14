import math

from PySide6.QtCore import QEvent, QObject, QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPen
from PySide6.QtWidgets import QGraphicsEllipseItem, QInputDialog

from core.modaris_drafting import (
    create_modaris_parallel_with_edge_points,
    find_nearest_internal_line,
)
from core.shape_ops import project_point_on_segment
from core.units import from_mm, to_mm
from models.project import InternalLine, PatternPiece, PatternPoint


class SingleCurveApexHandle(QGraphicsEllipseItem):
    """Draggable 'X' Tangent Control Handle with dashed tangent arm."""
    def __init__(self, x: float, y: float, mgr, handle_idx: int = 1):
        super().__init__(-6.0, -6.0, 12.0, 12.0)
        self.mgr = mgr
        self.handle_idx = handle_idx
        self.setPos(x, y)
        self.setZValue(99999)
        self.setFlag(QGraphicsEllipseItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
        self.setFlag(QGraphicsEllipseItem.GraphicsItemFlag.ItemIsMovable, True)
        self.setFlag(QGraphicsEllipseItem.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        self.setBrush(QBrush(QColor(255, 255, 255, 10)))
        self.setPen(QPen(Qt.PenStyle.NoPen))
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def paint(self, painter, option, widget=None):
        painter.setRenderHint(painter.RenderHint.Antialiasing, True)
        pen = QPen(QColor("#B91C1C") if self.handle_idx == 1 else QColor("#0F766E"), 1.8)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.drawLine(QPointF(-4.2, -4.2), QPointF(4.2, 4.2))
        painter.drawLine(QPointF(-4.2, 4.2), QPointF(4.2, -4.2))

    def itemChange(self, change, value):
        if change == QGraphicsEllipseItem.GraphicsItemChange.ItemPositionHasChanged and not self.mgr._busy:
            self.mgr.move_handle(self.handle_idx, value)
        return super().itemChange(change, value)

class SingleCurveManager:
    def __init__(self, win):
        self.win = win
        self.cv = win.canvas
        self.piece = None
        self.x1 = self.y1 = self.x2 = self.y2 = 0.0
        self.c1x = self.c1y = 0.0
        self.c2x = self.c2y = 0.0
        self.tag = None
        self.handle_items = list()
        self.arm_items = list()
        self._busy = False

    def clear(self):
        for it in list(getattr(self, "handle_items", list())) + list(getattr(self, "arm_items", list())):
            try: self.cv.scene.removeItem(it)
            except Exception: pass
        self.handle_items.clear()
        self.arm_items.clear()
        self.piece = None
        self.tag = None

    def _eval_cubic(self, t: float):
        mt = 1.0 - t
        qx = (mt**3)*self.x1 + 3*(mt**2)*t*self.c1x + 3*mt*(t**2)*self.c2x + (t**3)*self.x2
        qy = (mt**3)*self.y1 + 3*(mt**2)*t*self.c1y + 3*mt*(t**2)*self.c2y + (t**3)*self.y2
        return qx, qy

    def convert_selected_line(self, il_idx: int, force_90_deg: bool = True) -> bool:
        p = getattr(self.win, "selected_piece", None)
        ils = getattr(p, "internal_lines", None) if p else None
        if not p or ils is None or il_idx < 0 or il_idx >= len(ils):
            return False
        il = ils[il_idx]
        existing_tag = getattr(il, "_sc_tag", "")
        if existing_tag:
            return self.activate_existing_curve_by_tag(p, existing_tag)

        self.clear()
        self.x1, self.y1, self.x2, self.y2 = il.x1, il.y1, il.x2, il.y2
        dx, dy = self.x2 - self.x1, self.y2 - self.y1
        ln = math.hypot(dx, dy)
        if ln < 2.0:
            return False
        mid_x = sum(pt.x for pt in p.points) / max(1, len(p.points))
        mid_y = sum(pt.y for pt in p.points) / max(1, len(p.points))
        opt_a = (self.x1, self.y2)
        opt_b = (self.x2, self.y1)
        corner_x, corner_y = opt_a if math.hypot(opt_a.__getitem__(0) - mid_x, opt_a.__getitem__(1) - mid_y) <= math.hypot(opt_b.__getitem__(0) - mid_x, opt_b.__getitem__(1) - mid_y) else opt_b
        if abs(dx) < 1.0 or abs(dy) < 1.0:
            nx, ny = -dy / ln, dx / ln
            s = 1.0 if ((self.x1 + self.x2)/2 + nx*10 - mid_x)**2 + ((self.y1 + self.y2)/2 + ny*10 - mid_y)**2 < ((self.x1 + self.x2)/2 - nx*10 - mid_x)**2 + ((self.y1 + self.y2)/2 - ny*10 - mid_y)**2 else -1.0
            corner_x = (self.x1 + self.x2)/2 + nx * s * (ln * 0.32)
            corner_y = (self.y1 + self.y2)/2 + ny * s * (ln * 0.32)

        self.c1x = round(self.x1 + 0.5523 * (corner_x - self.x1), 3)
        self.c1y = round(self.y1 + 0.5523 * (corner_y - self.y1), 3)
        self.c2x = round(self.x2 + 0.5523 * (corner_x - self.x2), 3)
        self.c2y = round(self.y2 + 0.5523 * (corner_y - self.y2), 3)

        self.piece = p
        self.tag = f"sc_{id(il)}"
        self.win.undo_stack.push_state("Convert Line to Curve", self.win.project)
        ils.pop(il_idx)
        self._rebuild()
        self.win.canvas.selected_il_idx = -1
        if hasattr(self.win, "il_box"):
            try: self.win.il_box.hide_and_restore()
            except Exception: pass
        self.cv.render_project(self.win.project)
        self._spawn_handles()
        return True

    def activate_existing_curve_by_tag(self, piece, tag: str) -> bool:
        ils = getattr(piece, "internal_lines", list())
        chain = [il for il in ils if getattr(il, "_sc_tag", "") == tag]
        if not chain:
            return False
        self.clear()
        self.piece = piece
        self.tag = tag
        first_seg = chain.__getitem__(0)
        last_seg = chain[-1]
        self.x1, self.y1 = first_seg.x1, first_seg.y1
        self.x2, self.y2 = last_seg.x2, last_seg.y2
        c_meta = getattr(first_seg, "_sc_ctrl", None)
        if isinstance(c_meta, (list, tuple)) and len(c_meta) == 4:
            self.c1x, self.c1y, self.c2x, self.c2y = c_meta
        else:
            mid_seg = chain[len(chain) // 2]
            self.c1x, self.c1y = mid_seg.x1, mid_seg.y1
            self.c2x, self.c2y = mid_seg.x2, mid_seg.y2
        self._spawn_handles()
        return True

    def straighten_selected_curve(self) -> bool:
        if not self.piece or not self.tag:
            return False
        ils = getattr(self.piece, "internal_lines", list())
        removed = False
        for k in range(len(ils) - 1, -1, -1):
            if getattr(ils[k], "_sc_tag", "") == self.tag:
                ils.pop(k)
                removed = True
        if not removed:
            return False
        self.win.undo_stack.push_state("Curve to Line", self.win.project)
        ils.append(InternalLine(round(self.x1, 2), round(self.y1, 2), round(self.x2, 2), round(self.y2, 2), "construction"))
        p_ref = self.piece
        self.clear()
        self.cv.selected_il_idx = len(p_ref.internal_lines) - 1
        self.cv.render_project(self.win.project)
        return True

    def _rebuild(self):
        if not self.piece: return
        ils = getattr(self.piece, "internal_lines", list())
        for k in range(len(ils) - 1, -1, -1):
            if getattr(ils[k], "_sc_tag", "") == self.tag:
                ils.pop(k)
        px_prev, py_prev = round(self.x1, 2), round(self.y1, 2)
        for s in range(1, 17):
            t = s / 16.0
            qx_f, qy_f = self._eval_cubic(t)
            qx, qy = round(qx_f, 2), round(qy_f, 2)
            seg = InternalLine(px_prev, py_prev, qx, qy, "curve")
            seg._sc_tag = self.tag
            seg._sc_ctrl = (self.c1x, self.c1y, self.c2x, self.c2y)
            ils.append(seg)
            px_prev, py_prev = qx, qy

    def _spawn_handles(self):
        for it in list(self.handle_items) + list(self.arm_items):
            try: self.cv.scene.removeItem(it)
            except Exception: pass
        self.handle_items.clear()
        self.arm_items.clear()
        if not self.piece: return
        px, py = self.piece.position
        # Dashed tangent arms from endpoints (x1,y1)->(c1x,c1y) and (x2,y2)->(c2x,c2y)
        arm_pen = QPen(QColor("#475569"), 1.2, Qt.PenStyle.DashLine)
        arm_pen.setCosmetic(True)
        l1 = self.cv.scene.addLine(self.x1 + px, self.y1 + py, self.c1x + px, self.c1y + py, arm_pen)
        l2 = self.cv.scene.addLine(self.x2 + px, self.y2 + py, self.c2x + px, self.c2y + py, arm_pen)
        l1.setZValue(99998); l2.setZValue(99998)
        self.arm_items = [l1, l2]

        # Two draggable 'X' tangent control handles at C1 and C2
        h1 = SingleCurveApexHandle(self.c1x + px, self.c1y + py, self, handle_idx=1)
        h2 = SingleCurveApexHandle(self.c2x + px, self.c2y + py, self, handle_idx=2)
        self.cv.scene.addItem(h1)
        self.cv.scene.addItem(h2)
        self.handle_items = [h1, h2]

    def move_handle(self, handle_idx: int, scene_pos: QPointF):
        if not self.piece: return
        self._busy = True
        px, py = self.piece.position
        if handle_idx == 1:
            self.c1x = round(scene_pos.x() - px, 3)
            self.c1y = round(scene_pos.y() - py, 3)
        else:
            self.c2x = round(scene_pos.x() - px, 3)
            self.c2y = round(scene_pos.y() - py, 3)
        if len(self.arm_items) == 2:
            self.arm_items.__getitem__(0).setLine(self.x1 + px, self.y1 + py, self.c1x + px, self.c1y + py)
            self.arm_items.__getitem__(1).setLine(self.x2 + px, self.y2 + py, self.c2x + px, self.c2y + py)
        self._rebuild()
        self.cv.render_project(self.win.project)
        # Re-add tangent arms & handles cleanly on top after scene render
        self._spawn_handles()
        self._busy = False

class CanvasToolFilter(QObject):
    def __init__(self, win, sc_mgr):
        super().__init__(win.canvas.viewport())
        self.win = win
        self.cv = win.canvas
        self.scm = sc_mgr
        self.par_ref = None
        self.par_line = None
        self.par_txt = None
        self.draw_pts = list()
        self.draw_items = list()
        self.rb_line = None

    def _clear_draw(self):
        for it in self.draw_items:
            try: self.cv.scene.removeItem(it)
            except Exception: pass
        self.draw_items.clear()
        if self.rb_line is not None:
            try: self.cv.scene.removeItem(self.rb_line)
            except Exception: pass
            self.rb_line = None

    def _snap(self, pt: QPointF):
        bx, by = round(pt.x(), 2), round(pt.y(), 2)
        bd = 20.0 / max(0.05, self.cv.zoom_factor)
        from canvas.cad_canvas import PieceGraphicsItem
        for it in self.cv.scene.items():
            if isinstance(it, PieceGraphicsItem):
                px, py = it.piece.position
                cands = [(p.x, p.y) for p in it.piece.points]
                ils = list(getattr(it.piece, "internal_lines", list()))
                for il in ils:
                    cands.append((il.x1, il.y1)); cands.append((il.x2, il.y2))
                for i, l1 in enumerate(ils):
                    for j, l2 in enumerate(ils):
                        if j <= i: continue
                        dx1, dy1 = l1.x2 - l1.x1, l1.y2 - l1.y1
                        dx2, dy2 = l2.x2 - l2.x1, l2.y2 - l2.y1
                        den = dx1 * dy2 - dy1 * dx2
                        if abs(den) > 1e-6:
                            t = ((l2.x1 - l1.x1) * dy2 - (l2.y1 - l1.y1) * dx2) / den
                            u = ((l2.x1 - l1.x1) * dy1 - (l2.y1 - l1.y1) * dx1) / den
                            if -1e-4 <= t <= 1.0 + 1e-4 and -1e-4 <= u <= 1.0 + 1e-4:
                                cands.append((round(l1.x1 + t * dx1, 2), round(l1.y1 + t * dy1, 2)))
                for sx, sy in cands:
                    wx, wy = sx + px, sy + py
                    d = math.hypot(pt.x() - wx, pt.y() - wy)
                    if d < bd:
                        bd, bx, by = d, round(wx, 2), round(wy, 2)
        return bx, by

    def eventFilter(self, obj, event):
        mode = getattr(self.cv, "interaction_mode", "SELECT")
        from canvas.cad_canvas import PieceGraphicsItem

        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            if mode in ("POINT_EDIT", "INTERLINE_SELECT"):
                if any(isinstance(g, SingleCurveApexHandle) for g in self.cv.items(event.position().toPoint())):
                    return False
                pt = self.cv.mapToScene(event.position().toPoint())
                for it in self.cv.scene.items():
                    if isinstance(it, PieceGraphicsItem):
                        px, py = it.piece.position
                        hi = find_nearest_internal_line(it.piece, (pt.x() - px, pt.y() - py), 12.0)
                        if hi >= 0:
                            self.scm.clear()
                            self.win.selected_piece = it.piece
                            self.cv.selected_piece_id = it.piece.id
                            self.cv.selected_il_idx = hi
                            self.cv.selected_seg_idx = -1
                            if mode == "INTERLINE_SELECT" and hasattr(self.win, "il_box"):
                                self.win.il_box.show_line(hi)
                            self.cv.render_project(self.win.project)
                            return True

        if mode not in ("PARALLEL_DRAG", "DRAW_POLY"):
            return False

        if event.type() == QEvent.Type.MouseButtonPress:
            pt = self.cv.mapToScene(event.position().toPoint())
            if mode == "PARALLEL_DRAG" and event.button() == Qt.MouseButton.LeftButton:
                for it in self.cv.scene.items():
                    if isinstance(it, PieceGraphicsItem):
                        p_obj = it.piece; px, py = p_obj.position
                        lx, ly = pt.x() - px, pt.y() - py
                        best_seg, best_d = None, 28.0
                        n = len(p_obj.points)
                        for i in range(n):
                            a, b = p_obj.points[i], p_obj.points[(i + 1) % n]
                            _, d = project_point_on_segment((lx, ly), (a.x, a.y), (b.x, b.y))
                            if d < best_d:
                                best_d, best_seg = d, ((a.x + px, a.y + py), (b.x + px, b.y + py))
                        for il in list(getattr(p_obj, "internal_lines", list())):
                            _, d = project_point_on_segment((lx, ly), (il.x1, il.y1), (il.x2, il.y2))
                            if d < best_d:
                                best_d, best_seg = d, ((il.x1 + px, il.y1 + py), (il.x2 + px, il.y2 + py))
                        if best_seg is not None:
                            self.win.selected_piece = p_obj
                            self.cv.selected_piece_id = p_obj.id
                            self.par_ref = (p_obj, best_seg)
                            p_pen = QPen(QColor("#DC2626"), 1.8, Qt.PenStyle.DashLine); p_pen.setCosmetic(True)
                            (x1, y1), (x2, y2) = best_seg
                            self.par_line = self.cv.scene.addLine(x1, y1, x2, y2, p_pen)
                            self.par_txt = self.cv.scene.addSimpleText("0.00", QFont("Segoe UI", 9, QFont.Weight.Bold))
                            self.par_txt.setBrush(QBrush(QColor("#DC2626")))
                            self.par_txt.setPos(pt.x() + 8, pt.y() - 18)
                            return True

            if mode == "DRAW_POLY":
                if event.button() == Qt.MouseButton.LeftButton:
                    sx, sy = self._snap(pt)
                    if self.draw_pts:
                        lx, ly = self.draw_pts[-1]
                        ln = self.cv.scene.addLine(lx, ly, sx, sy, QPen(QColor("#16A34A"), 1.8))
                        self.draw_items.append(ln)
                    self.draw_pts.append((sx, sy))
                    dot = self.cv.scene.addEllipse(sx - 3.5, sy - 3.5, 7.0, 7.0, QPen(QColor("#064E3B")), QBrush(QColor("#22C55E")))
                    self.draw_items.append(dot)
                    return True
                elif event.button() == Qt.MouseButton.RightButton:
                    if len(self.draw_pts) >= 2:
                        target = self.win.selected_piece if self.win.selected_piece else (next(iter(self.win.project.pieces)) if self.win.project.pieces else None)
                        if target is not None:
                            px, py = target.position
                            self.win.undo_stack.push_state("Draw Line/Curve", self.win.project)
                            loc_pts = [(round(x - px, 2), round(y - py, 2)) for x, y in self.draw_pts]
                            it = iter(loc_pts)
                            x1, y1 = next(it)
                            for x2, y2 in it:
                                target.internal_lines.append(InternalLine(x1, y1, x2, y2, "construction"))
                                x1, y1 = x2, y2
                            self.cv.render_project(self.win.project)
                    self.draw_pts.clear(); self._clear_draw()
                    return True

        elif event.type() == QEvent.Type.MouseMove:
            pt = self.cv.mapToScene(event.position().toPoint())
            if mode == "PARALLEL_DRAG" and self.par_ref is not None:
                p_obj, ((x1, y1), (x2, y2)) = self.par_ref
                dx, dy = x2 - x1, y2 - y1
                ln = max(1e-6, math.hypot(dx, dy))
                nx, ny = -dy / ln, dx / ln
                signed_mm = (pt.x() - x1) * nx + (pt.y() - y1) * ny
                if self.par_line is not None:
                    self.par_line.setLine(x1 + nx * signed_mm, y1 + ny * signed_mm, x2 + nx * signed_mm, y2 + ny * signed_mm)
                if self.par_txt is not None:
                    self.par_txt.setText(f"{from_mm(abs(signed_mm), self.win.current_unit):.2f} {self.win.current_unit.value}")
                    self.par_txt.setPos(pt.x() + 10, pt.y() - 20)
                return True
            if mode == "DRAW_POLY" and self.draw_pts:
                sx, sy = self._snap(pt)
                lx, ly = self.draw_pts[-1]
                if self.rb_line is not None:
                    try: self.cv.scene.removeItem(self.rb_line)
                    except Exception: pass
                rp = QPen(QColor("#DC2626"), 1.6, Qt.PenStyle.DashLine); rp.setCosmetic(True)
                self.rb_line = self.cv.scene.addLine(lx, ly, sx, sy, rp)
                return True

        elif event.type() == QEvent.Type.MouseButtonRelease and mode == "PARALLEL_DRAG" and self.par_ref is not None:
            pt = self.cv.mapToScene(event.position().toPoint())
            p_obj, ((x1, y1), (x2, y2)) = self.par_ref
            self.par_ref = None
            if self.par_line is not None:
                try: self.cv.scene.removeItem(self.par_line)
                except Exception: pass
                self.par_line = None
            if self.par_txt is not None:
                try: self.cv.scene.removeItem(self.par_txt)
                except Exception: pass
                self.par_txt = None
            dx, dy = x2 - x1, y2 - y1
            ln = max(1e-6, math.hypot(dx, dy))
            nx, ny = -dy / ln, dx / ln
            dragged_mm = (pt.x() - x1) * nx + (pt.y() - y1) * ny
            pts = p_obj.points; n = len(pts)
            area2 = sum(pts[i].x * pts[(i + 1) % n].y - pts[(i + 1) % n].x * pts[i].y for i in range(n))
            inward_sign = 1.0 if area2 > 0 else -1.0
            if abs(dragged_mm) > 3.0:
                inward_sign = 1.0 if dragged_mm >= 0 else -1.0
            u = self.win.current_unit.value
            def_s = f"{from_mm(abs(dragged_mm), self.win.current_unit):.2f}" if abs(dragged_mm) > 3.0 else "2"
            raw, ok = QInputDialog.getText(self.win, "Parallel", f"Parallel Distance ({u}) [e.g. 2 or 2 8 22 or -3]:", text=def_s)
            if ok and raw.strip():
                vals = list()
                for tok in raw.replace(",", " ").split():
                    try: vals.append(float(tok))
                    except ValueError: pass
                if vals:
                    px, py = p_obj.position
                    self.win.undo_stack.push_state("Parallel", self.win.project)
                    before_il = len(getattr(p_obj, "internal_lines", list()))
                    for val_u in vals:
                        if abs(val_u) > 0.001:
                            d_signed = (inward_sign if val_u >= 0 else -inward_sign) * to_mm(abs(val_u), self.win.current_unit)
                            create_modaris_parallel_with_edge_points(p_obj, (x1 - px, y1 - py), (x2 - px, y2 - py), d_signed, True)
                    if len(getattr(p_obj, "internal_lines", list())) == before_il:
                        from models.project import InternalLine
                        lx1, ly1 = float(x1) - float(px), float(y1) - float(py)
                        lx2, ly2 = float(x2) - float(px), float(y2) - float(py)
                        ddx, ddy = lx2 - lx1, ly2 - ly1
                        lln = math.hypot(ddx, ddy)
                        if lln > 1e-6:
                            nnx, nny = -ddy / lln, ddx / lln
                            for val_u in vals:
                                if abs(val_u) > 0.001:
                                    d_s = (inward_sign if val_u >= 0 else -inward_sign) * to_mm(abs(val_u), self.win.current_unit)
                                    il = InternalLine(lx1 + nnx * d_s, ly1 + nny * d_s, lx2 + nnx * d_s, ly2 + nny * d_s, "parallel")
                                    il.label = f"PAR {val_u:.2f}{u}"
                                    p_obj.internal_lines.append(il)
                    self.cv.set_mode("PARALLEL_DRAG")
                    self.cv.render_project(self.win.project)
            return True

        elif event.type() == QEvent.Type.MouseButtonDblClick and mode == "DRAW_POLY":
            if len(self.draw_pts) >= 3:
                pts = list(self.draw_pts)
                self.draw_pts.clear(); self._clear_draw()
                self.win._on_polygon_finished(pts)
            return True

        return False

def apply_clean_cad_fixes(win):
    orig_cmd = win._run_cmd
    scm = SingleCurveManager(win)
    flt = CanvasToolFilter(win, scm)
    win.canvas.viewport().installEventFilter(flt)
    win._cad_tool_filter = flt
    win._single_curve_mgr = scm

    def _rect_75_27():
        u = win.current_unit.value
        w_u, ok1 = QInputDialog.getDouble(win, "Draw Rectangle", f"Width ({u}):", round(from_mm(750.0, win.current_unit), 2), 0.5, 5000.0, 2)
        if not ok1: return
        h_u, ok2 = QInputDialog.getDouble(win, "Draw Rectangle", f"Height ({u}):", round(from_mm(270.0, win.current_unit), 2), 0.5, 5000.0, 2)
        if not ok2: return
        w_m, h_m = to_mm(w_u, win.current_unit), to_mm(h_u, win.current_unit)
        win.undo_stack.push_state("Draw Rectangle", win.project)
        idx = len(win.project.pieces) + 1
        pts_r = [PatternPoint(0.0, 0.0, "corner", True), PatternPoint(0.0, round(h_m, 2), "corner", True), PatternPoint(round(w_m, 2), round(h_m, 2), "corner", True), PatternPoint(round(w_m, 2), 0.0, "corner", True)]
        new_r = PatternPiece(f"Rect-{idx}", f"RCT-0{idx}", points=pts_r, grainline=((20.0, round(h_m / 2.0, 2)), (max(30.0, round(w_m - 20.0, 2)), round(h_m / 2.0, 2))), position=(120.0 + idx * 15.0, 120.0 + idx * 15.0))
        from core.app_settings import apply_new_piece_defaults
        apply_new_piece_defaults(win, new_r)   # Editor Settings > Defaults (stage 2)
        win.project.pieces.append(new_r); win.selected_piece = new_r; win.canvas.selected_piece_id = new_r.id
        win.right_panel.set_piece(new_r); win.canvas.set_mode("SELECT"); win.canvas.render_project(win.project)

    def fixed_run_cmd(name: str):
        win.active_command = name
        if name == "Draw Rectangle":
            scm.clear(); _rect_75_27(); return
        if name == "Parallel":
            scm.clear(); win.canvas.set_mode("PARALLEL_DRAG")
            win.statusBar().showMessage("Parallel Active: Drag any boundary or internal line.", 5000); return
        if name in ("Draw Line / Polygon", "Draw Smooth Curve"):
            scm.clear(); flt.draw_pts.clear(); flt._clear_draw()
            win.canvas.set_mode("DRAW_POLY")
            win.statusBar().showMessage(f"{name} Active: Left-Click points, Right-Click to save line, Double-Click to create piece.", 5000); return
        if name == "Edit Parallel":
            scm.clear(); win.canvas.set_mode("INTERLINE_SELECT")
            win.statusBar().showMessage("Edit Parallel Active: Click any line to open X/Y/Text/Cut/Delete on right panel.", 5000); return
        if name in ("Convert line to curve", "Tangent 90 deg", "Smooth Bezier Curve"):
            cur_i = getattr(win.canvas, "selected_il_idx", -1)
            if cur_i >= 0 and scm.convert_selected_line(cur_i):
                win.statusBar().showMessage("90° Curve created! Drag the single blue-white handle on the curve to adjust shape.", 6000)
                return
        return orig_cmd(name)

    win._run_cmd = fixed_run_cmd
