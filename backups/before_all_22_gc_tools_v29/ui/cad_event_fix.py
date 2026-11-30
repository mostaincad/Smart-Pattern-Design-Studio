import math
from PySide6.QtCore import QObject, QEvent, Qt, QPointF
from PySide6.QtGui import QPen, QBrush, QColor, QFont
from PySide6.QtWidgets import QInputDialog, QGraphicsEllipseItem
from models.project import PatternPiece, PatternPoint, InternalLine
from core.units import to_mm, from_mm
from core.shape_ops import project_point_on_segment
from core.modaris_drafting import create_modaris_parallel_with_edge_points, find_nearest_internal_line

class SingleCurveApexHandle(QGraphicsEllipseItem):
    def __init__(self, x: float, y: float, mgr):
        super().__init__(-4.5, -4.5, 9.0, 9.0)
        self.mgr = mgr
        self.setPos(x, y)
        self.setZValue(960)
        self.setFlag(QGraphicsEllipseItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
        self.setFlag(QGraphicsEllipseItem.GraphicsItemFlag.ItemIsMovable, True)
        self.setFlag(QGraphicsEllipseItem.GraphicsItemFlag.ItemSendsGeometryChanges, True)
        self.setBrush(QBrush(QColor("#FFFFFF")))
        pen = QPen(QColor("#2563EB"), 2.0); pen.setCosmetic(True)
        self.setPen(pen)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def itemChange(self, change, value):
        if change == QGraphicsEllipseItem.GraphicsItemChange.ItemPositionHasChanged and not self.mgr._busy:
            self.mgr.move_apex(value)
        return super().itemChange(change, value)

class SingleCurveManager:
    def __init__(self, win):
        self.win = win
        self.cv = win.canvas
        self.piece = None
        self.x1 = self.y1 = self.x2 = self.y2 = 0.0
        self.cx = self.cy = 0.0
        self.tag = None
        self.handle_item = None
        self._busy = False

    def clear(self):
        if self.handle_item is not None:
            try: self.cv.scene.removeItem(self.handle_item)
            except Exception: pass
            self.handle_item = None
        self.piece = None

    def convert_selected_line(self, il_idx: int) -> bool:
        p = getattr(self.win, "selected_piece", None)
        ils = getattr(p, "internal_lines", None) if p else None
        if not p or ils is None or il_idx < 0 or il_idx >= len(ils):
            return False
        self.clear()
        il = ils[il_idx]
        self.x1, self.y1, self.x2, self.y2 = il.x1, il.y1, il.x2, il.y2
        dx, dy = self.x2 - self.x1, self.y2 - self.y1
        ln = math.hypot(dx, dy)
        if ln < 2.0:
            return False
        mid_x = sum(pt.x for pt in p.points) / max(1, len(p.points))
        mid_y = sum(pt.y for pt in p.points) / max(1, len(p.points))
        c1x, c1y = self.x1, self.y2
        c2x, c2y = self.x2, self.y1
        self.cx, self.cy = (c1x, c1y) if math.hypot(c1x - mid_x, c1y - mid_y) <= math.hypot(c2x - mid_x, c2y - mid_y) else (c2x, c2y)
        if abs(dx) < 1.0 or abs(dy) < 1.0:
            nx, ny = -dy / ln, dx / ln
            s = 1.0 if ((self.x1 + self.x2)/2 + nx*10 - mid_x)**2 + ((self.y1 + self.y2)/2 + ny*10 - mid_y)**2 < ((self.x1 + self.x2)/2 - nx*10 - mid_x)**2 + ((self.y1 + self.y2)/2 - ny*10 - mid_y)**2 else -1.0
            self.cx = (self.x1 + self.x2)/2 + nx * s * (ln * 0.28)
            self.cy = (self.y1 + self.y2)/2 + ny * s * (ln * 0.28)

        self.piece = p
        self.tag = f"sc_{id(il)}"
        self.win.undo_stack.push_state("Convert Line to Curve", self.win.project)
        ils.pop(il_idx)
        self._rebuild()
        self.win.canvas.selected_il_idx = -1
        if hasattr(self.win, "il_box"):
            self.win.il_box.hide_and_restore()
        self.cv.render_project(self.win.project)
        self._spawn_handle()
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
            mt = 1.0 - t
            qx = round((mt*mt)*self.x1 + 2*mt*t*self.cx + (t*t)*self.x2, 2)
            qy = round((mt*mt)*self.y1 + 2*mt*t*self.cy + (t*t)*self.y2, 2)
            seg = InternalLine(px_prev, py_prev, qx, qy, "curve")
            seg._sc_tag = self.tag
            ils.append(seg)
            px_prev, py_prev = qx, qy

    def _spawn_handle(self):
        if self.handle_item is not None:
            try: self.cv.scene.removeItem(self.handle_item)
            except Exception: pass
            self.handle_item = None
        if not self.piece: return
        px, py = self.piece.position
        # Apex point at t = 0.5 on the curve
        ax = 0.25 * self.x1 + 0.5 * self.cx + 0.25 * self.x2 + px
        ay = 0.25 * self.y1 + 0.5 * self.cy + 0.25 * self.y2 + py
        self.handle_item = SingleCurveApexHandle(ax, ay, self)
        self.cv.scene.addItem(self.handle_item)

    def move_apex(self, scene_pos: QPointF):
        if not self.piece: return
        self._busy = True
        px, py = self.piece.position
        ax = scene_pos.x() - px
        ay = scene_pos.y() - py
        # Solve quadratic Bezier control point from apex (t=0.5): C = 2*Apex - 0.5*(P0 + P2)
        self.cx = round(2.0 * ax - 0.5 * (self.x1 + self.x2), 2)
        self.cy = round(2.0 * ay - 0.5 * (self.y1 + self.y2), 2)
        self._rebuild()
        self.cv.render_project(self.win.project)
        self._spawn_handle()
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
                    for val_u in vals:
                        if abs(val_u) > 0.001:
                            d_signed = (inward_sign if val_u >= 0 else -inward_sign) * to_mm(abs(val_u), self.win.current_unit)
                            create_modaris_parallel_with_edge_points(p_obj, (x1 - px, y1 - py), (x2 - px, y2 - py), d_signed, True)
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
