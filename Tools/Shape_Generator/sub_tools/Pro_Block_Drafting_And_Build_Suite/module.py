import math
import uuid

from PySide6.QtCore import QEvent, QObject, QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QInputDialog,
    QMessageBox,
)

from core.units import from_mm, to_mm
from models.project import InternalLine, PatternPiece, PatternPoint

# ==============================================================================
# 1. REAL PLANAR CLOSED-REGION DETECTION ENGINE (FOR BUILD PIECE: BACK / FRONT)
# ==============================================================================

def _seg_intersection(a1, a2, b1, b2, eps: float = 1e-5):
    x1, y1 = a1; x2, y2 = a2
    x3, y3 = b1; x4, y4 = b2
    dx1, dy1 = x2 - x1, y2 - y1
    dx2, dy2 = x4 - x3, y4 - y3
    den = dx1 * dy2 - dy1 * dx2
    if abs(den) <= 1e-9:
        return None
    t = ((x3 - x1) * dy2 - (y3 - y1) * dx2) / den
    u = ((x3 - x1) * dy1 - (y3 - y1) * dx1) / den
    if -eps <= t <= 1.0 + eps and -eps <= u <= 1.0 + eps:
        t_c = max(0.0, min(1.0, t))
        return (round(x1 + t_c * dx1, 3), round(y1 + t_c * dy1, 3))
    return None

def _ray_intersection(p0, p1, b1, b2, eps: float = 1e-5):
    """Intersect infinite line through p0->p1 with finite segment b1->b2; returns (t_along_ray, (ix, iy))."""
    x1, y1 = p0; x2, y2 = p1
    x3, y3 = b1; x4, y4 = b2
    dx1, dy1 = x2 - x1, y2 - y1
    dx2, dy2 = x4 - x3, y4 - y3
    den = dx1 * dy2 - dy1 * dx2
    if abs(den) <= 1e-9:
        return None
    t = ((x3 - x1) * dy2 - (y3 - y1) * dx2) / den
    u = ((x3 - x1) * dy1 - (y3 - y1) * dx1) / den
    if -eps <= u <= 1.0 + eps:
        u_c = max(0.0, min(1.0, u))
        return (t, (round(x3 + u_c * dx2, 3), round(y3 + u_c * dy2, 3)))
    return None

def _point_in_poly(pt, poly) -> bool:
    x, y = pt
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if ((y1 > y) != (y2 > y)) and (x < (x2 - x1) * (y - y1) / ((y2 - y1) if abs(y2 - y1) > 1e-12 else 1e-12) + x1):
            inside = not inside
    return inside

def _poly_signed_area(poly) -> float:
    area = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        area += x1 * y2 - x2 * y1
    return 0.5 * area

def _collect_piece_segments_and_curves(piece: PatternPiece):
    """Collect piece boundary segments and internal lines (subdividing curved segments into fine chords for exact planar face detection)."""
    raw_segs = list()
    pts = list(getattr(piece, "points", list()))
    n = len(pts)
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        if a.ctrl_x is not None and a.ctrl_y is not None:
            c1x, c1y = a.ctrl_x, a.ctrl_y
            c2x = a.ctrl2_x if a.ctrl2_x is not None else c1x
            c2y = a.ctrl2_y if a.ctrl2_y is not None else c1y
            steps = 16
            prev = (round(a.x, 3), round(a.y, 3))
            for s in range(1, steps + 1):
                t = s / float(steps)
                mt = 1.0 - t
                qx = mt**3 * a.x + 3 * mt**2 * t * c1x + 3 * mt * t**2 * c2x + t**3 * b.x
                qy = mt**3 * a.y + 3 * mt**2 * t * c1y + 3 * mt * t**2 * c2y + t**3 * b.y
                cur = (round(qx, 3), round(qy, 3))
                if math.hypot(cur[0] - prev[0], cur[1] - prev[1]) > 1e-4:
                    raw_segs.append((prev, cur, True))
                prev = cur
        else:
            p1, p2 = (round(a.x, 3), round(a.y, 3)), (round(b.x, 3), round(b.y, 3))
            if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) > 1e-4:
                raw_segs.append((p1, p2, False))

    for il in getattr(piece, "internal_lines", list()):
        p1, p2 = (round(il.x1, 3), round(il.y1, 3)), (round(il.x2, 3), round(il.y2, 3))
        if math.hypot(p2[0] - p1[0], p2[1] - p1[1]) > 1e-4:
            raw_segs.append((p1, p2, False))
    return raw_segs

def detect_closed_region_at_point(piece: PatternPiece, local_pt: tuple):
    """Build planar arrangement from piece boundary + internal construction lines and extract the tightest closed region enclosing local_pt."""
    raw_segs = _collect_piece_segments_and_curves(piece)
    if len(raw_segs) < 3:
        return None

    # Snap/merge nearby vertices within 0.35 mm
    verts = list()
    def _snap_v(xy):
        for vx, vy in verts:
            if math.hypot(xy[0] - vx, xy[1] - vy) <= 0.35:
                return (vx, vy)
        verts.append(xy)
        return xy

    splits = [list((_snap_v(s[0]), _snap_v(s[1]))) for s in raw_segs]
    m = len(raw_segs)
    for i in range(m):
        for j in range(i + 1, m):
            ix = _seg_intersection(raw_segs[i][0], raw_segs[i][1], raw_segs[j][0], raw_segs[j][1], eps=1e-3)
            if ix is not None:
                sv = _snap_v(ix)
                splits[i].append(sv)
                splits[j].append(sv)

    # Build undirected planar graph edges
    adj = dict()
    edge_set = set()
    for i in range(m):
        ax, ay = raw_segs[i][0]
        bx, by = raw_segs[i][1]
        dx, dy = bx - ax, by - ay
        pts_on = sorted(set(splits[i]), key=lambda p: (p[0] - ax) * dx + (p[1] - ay) * dy)
        for k in range(len(pts_on) - 1):
            u, v = pts_on[k], pts_on[k + 1]
            if u == v or math.hypot(v[0] - u[0], v[1] - u[1]) <= 0.15:
                continue
            ek = (u, v) if u < v else (v, u)
            if ek in edge_set:
                continue
            edge_set.add(ek)
            adj.setdefault(u, list()).append(v)
            adj.setdefault(v, list()).append(u)

    # Sort outgoing edges counter-clockwise around every vertex
    sorted_adj = dict()
    for u, nbrs in adj.items():
        if len(nbrs) >= 2:
            sorted_adj[u] = sorted(nbrs, key=lambda v: math.atan2(v[1] - u[1], v[0] - u[0]))

    # Planar face traversal (next-clockwise half-edge rule)
    visited_he = set()
    faces = list()
    for u, nbrs in sorted_adj.items():
        for v in nbrs:
            if (u, v) in visited_he:
                continue
            face = list()
            curr_u, curr_v = u, v
            steps = 0
            valid = True
            while steps < 2000:
                visited_he.add((curr_u, curr_v))
                face.append(curr_u)
                out_list = sorted_adj.get(curr_v, list())
                if len(out_list) < 2 or curr_u not in out_list:
                    valid = False
                    break
                idx_back = out_list.index(curr_u)
                next_w = out_list[(idx_back - 1) % len(out_list)]
                curr_u, curr_v = curr_v, next_w
                steps += 1
                if (curr_u, curr_v) == (u, v):
                    break
            if valid and len(face) >= 3 and (curr_u, curr_v) == (u, v):
                area = _poly_signed_area(face)
                if area > 10.0:  # Positive CCW bounded interior face (excludes outer infinite face)
                    faces.append((area, face))

    # Pick the smallest positive bounded face containing local_pt
    enclosing = [(area, poly) for area, poly in faces if _point_in_poly(local_pt, poly)]
    if not enclosing:
        return None
    enclosing.sort(key=lambda item: item[0])
    return enclosing[0][1]

# ==============================================================================
# 2. EXTEND & TRIM INTERNAL LINE ENGINE (WITH GEOMETRY VALIDATION)
# ==============================================================================

def extend_internal_line_to_target(piece: PatternPiece, line_idx: int, target_line_idx: int = -1):
    """Extend internal line[line_idx] to intersect target_line_idx (or nearest boundary/internal line). Returns (ok, msg)."""
    ils = list(getattr(piece, "internal_lines", list()))
    if not (0 <= line_idx < len(ils)):
        return False, "Please select an internal line first."
    src = ils[line_idx]
    p0, p1 = (src.x1, src.y1), (src.x2, src.y2)
    seg_len = math.hypot(p1[0] - p0[0], p1[1] - p0[1])
    if seg_len <= 1e-5:
        return False, "Selected internal line has zero length."

    candidates = list()
    if 0 <= target_line_idx < len(ils) and target_line_idx != line_idx:
        t_il = ils[target_line_idx]
        candidates.append(((t_il.x1, t_il.y1), (t_il.x2, t_il.y2)))
    else:
        pts = list(getattr(piece, "points", list()))
        for i in range(len(pts)):
            a, b = pts[i], pts[(i + 1) % len(pts)]
            candidates.append(((a.x, a.y), (b.x, b.y)))
        for j, o_il in enumerate(ils):
            if j != line_idx:
                candidates.append(((o_il.x1, o_il.y1), (o_il.x2, o_il.y2)))

    best_forward = None
    best_backward = None
    for b1, b2 in candidates:
        hit = _ray_intersection(p0, p1, b1, b2)
        if hit is None:
            continue
        t, ixy = hit
        if t > 1.0 + 1e-4:
            dist = (t - 1.0) * seg_len
            if best_forward is None or dist < best_forward[0]:
                best_forward = (dist, ixy)
        elif t < -1e-4:
            dist = abs(t) * seg_len
            if best_backward is None or dist < best_backward[0]:
                best_backward = (dist, ixy)

    if best_forward is None and best_backward is None:
        return False, "No valid forward or backward intersection found (target may be parallel or non-intersecting)."

    if best_forward is not None and (best_backward is None or best_forward[0] <= best_backward[0]):
        src.x2, src.y2 = best_forward[1]
    else:
        src.x1, src.y1 = best_backward[1]
    return True, "Internal line extended cleanly to intersection."

def trim_internal_line_at_click(piece: PatternPiece, line_idx: int, click_local: tuple):
    """Trim the excess end of internal line[line_idx] past its nearest intersection with any boundary or other internal line."""
    ils = list(getattr(piece, "internal_lines", list()))
    if not (0 <= line_idx < len(ils)):
        return False, "Please click on an internal line segment to trim."
    src = ils[line_idx]
    p0, p1 = (src.x1, src.y1), (src.x2, src.y2)
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    len_sq = dx * dx + dy * dy
    if len_sq <= 1e-8:
        return False, "Zero-length internal line."

    cutters = list()
    pts = list(getattr(piece, "points", list()))
    for i in range(len(pts)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        cutters.append(((a.x, a.y), (b.x, b.y)))
    for j, o_il in enumerate(ils):
        if j != line_idx:
            cutters.append(((o_il.x1, o_il.y1), (o_il.x2, o_il.y2)))

    cuts = list()
    for b1, b2 in cutters:
        ix = _seg_intersection(p0, p1, b1, b2, eps=1e-4)
        if ix is not None:
            t = ((ix[0] - p0[0]) * dx + (ix[1] - p0[1]) * dy) / len_sq
            if 0.01 < t < 0.99:
                cuts.append((t, ix))

    if not cuts:
        return False, "No interior intersection found along this internal line to trim."

    t_click = ((click_local[0] - p0[0]) * dx + (click_local[1] - p0[1]) * dy) / len_sq
    cuts.sort(key=lambda c: c[0])
    if t_click >= 0.5:
        # Trim p1 end back to the last intersection before p1
        _, cut_xy = cuts[-1]
        src.x2, src.y2 = cut_xy
    else:
        # Trim p0 end forward to the first intersection after p0
        _, cut_xy = cuts[0]
        src.x1, src.y1 = cut_xy
    return True, "Excess segment trimmed cleanly at intersection."

# ==============================================================================
# 3. INTERACTIVE VIEWPORT CONTROLLER FOR SHAPE GENERATOR BLOCK WORKFLOW
# ==============================================================================

class ShapeGenBlockBuildController(QObject):
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.cv = main_win.canvas
        self.active_tool = ""
        self._draft_start = None
        self._curve_target = None
        self._extend_first_il = -1
        self._preview_items = list()
        self._multi_faces = list()
        self._multi_items = list()
        self._build_panel = None
        self._init_right_build_panel()

    def _init_right_build_panel(self):
        rp = getattr(self.mw, "right_panel", None)
        if rp is None or rp.layout() is None:
            return
        from PySide6.QtWidgets import (
            QGroupBox,
            QHBoxLayout,
            QLabel,
            QPushButton,
            QVBoxLayout,
        )
        box = QGroupBox("Build Piece ? Multi-Region Extractor")
        box.setStyleSheet("QGroupBox { font-weight: bold; color: #065F46; border: 1.5px solid #10B981; border-radius: 5px; margin-top: 6px; padding-top: 10px; background: #ECFDF5; }")
        lay = QVBoxLayout(box)
        lay.setContentsMargins(8, 6, 8, 8)
        lay.setSpacing(6)
        self._lbl_reg_count = QLabel("Selected Regions: 0 (Shift+Click regions to combine)")
        self._lbl_reg_count.setWordWrap(True)
        self._lbl_reg_count.setStyleSheet("color: #064E3B; font-size: 11px;")
        lay.addWidget(self._lbl_reg_count)

        row = QHBoxLayout()
        btn_ext = QPushButton("Build / Extract Piece")
        btn_ext.setStyleSheet("background: #059669; color: white; font-weight: bold; padding: 6px;")
        btn_ext.clicked.connect(self.extract_current_selection)
        btn_clr = QPushButton("Clear")
        btn_clr.setStyleSheet("padding: 6px;")
        btn_clr.clicked.connect(lambda: self.clear_previews(clear_multi=True))
        row.addWidget(btn_ext, 2)
        row.addWidget(btn_clr, 1)
        lay.addLayout(row)

        box.setVisible(False)
        rp.layout().insertWidget(0, box)
        self._build_panel = box

    def _update_build_panel_label(self):
        if getattr(self, "_lbl_reg_count", None) is not None:
            cnt = len(self._multi_faces)
            self._lbl_reg_count.setText(
                f"Selected Regions: {cnt} ? Click 'Build / Extract Piece' (or Right-Click) to create piece."
                if cnt > 0 else "Hover & Left-Click a region, or Shift+Click multiple regions to combine."
            )

    def clear_previews(self, clear_multi: bool = False):
        for it in self._preview_items:
            try: self.cv.scene.removeItem(it)
            except Exception: pass
        self._preview_items.clear()
        if clear_multi:
            for it in self._multi_items:
                try: self.cv.scene.removeItem(it)
                except Exception: pass
            self._multi_items.clear()
            self._multi_faces.clear()
        self._update_build_panel_label()

    def set_tool(self, tool_code: str):
        self.clear_previews(clear_multi=True)
        self._draft_start = None
        self._curve_target = None
        self._extend_first_il = -1
        self.active_tool = tool_code
        if self._build_panel is not None:
            self._build_panel.setVisible(tool_code == "BUILD_PIECE")
        if tool_code:
            vp = self.cv.viewport()
            vp.setMouseTracking(True)
            vp.removeEventFilter(self)
            vp.installEventFilter(self)
            self.cv.setCursor(Qt.CursorShape.CrossCursor)
            vp.setCursor(Qt.CursorShape.CrossCursor)

    def _get_active_piece(self):
        pc = getattr(self.mw, "selected_piece", None)
        if pc is None and getattr(self.mw.project, "pieces", list()):
            pc = self.mw.project.pieces.__getitem__(0)
            self.mw.selected_piece = pc
        return pc

    def _find_nearest_internal_line_idx(self, piece: PatternPiece, local_pt: tuple, tol: float = 12.0) -> int:
        best_i, best_d = -1, tol
        for idx, il in enumerate(getattr(piece, "internal_lines", list())):
            ax, ay, bx, by = il.x1, il.y1, il.x2, il.y2
            dx, dy = bx - ax, by - ay
            l2 = dx * dx + dy * dy
            t = 0.0 if l2 <= 1e-8 else max(0.0, min(1.0, ((local_pt.__getitem__(0) - ax) * dx + (local_pt.__getitem__(1) - ay) * dy) / l2))
            d = math.hypot(local_pt.__getitem__(0) - (ax + t * dx), local_pt.__getitem__(1) - (ay + t * dy))
            if d < best_d:
                best_d, best_i = d, idx
        return best_i

    def extract_current_selection(self):
        pc = self._get_active_piece()
        if pc is None:
            return
        if not self._multi_faces:
            QMessageBox.information(self.mw, "Build Piece (Extract)", "Click or Shift+Click one or more closed regions inside the block first.")
            return
        self._merge_and_extract_faces(pc, list(self._multi_faces))

    def _merge_and_extract_faces(self, pc: PatternPiece, faces_list: list):
        if not faces_list:
            return
        px, py = pc.position
        target_face = faces_list.__getitem__(0)
        if len(faces_list) > 1:
            directed = dict()
            for f_poly in faces_list:
                nf = len(f_poly)
                for k in range(nf):
                    u = (round(f_poly[k].__getitem__(0), 2), round(f_poly[k].__getitem__(1), 2))
                    v = (round(f_poly[(k + 1) % nf].__getitem__(0), 2), round(f_poly[(k + 1) % nf].__getitem__(1), 2))
                    if (v, u) in directed:
                        directed.pop((v, u))
                    else:
                        directed[(u, v)] = True
            nxt_map = dict()
            for (u, v) in directed:
                nxt_map.setdefault(u, list()).append(v)
            if nxt_map:
                start_v = min(nxt_map.keys())
                merged = list((start_v,))
                cur_v = nxt_map[start_v].pop(0)
                guard = 0
                while cur_v != start_v and guard < 3000:
                    merged.append(cur_v)
                    rem = nxt_map.get(cur_v, list())
                    if not rem: break
                    cur_v = rem.pop(0)
                    guard += 1
                if len(merged) >= 3:
                    target_face = merged

        self.clear_previews(clear_multi=True)
        default_name = "Back" if len(self.mw.project.pieces) == 1 else ("Front" if len(self.mw.project.pieces) == 2 else f"Piece_{len(self.mw.project.pieces)+1}")
        p_name, ok = QInputDialog.getText(self.mw, "Build Piece (Extract Closed Region)", "New Piece Name (e.g. Back, Front):", text=default_name)
        if not ok or not p_name.strip():
            return

        xs = [p.__getitem__(0) for p in target_face]; ys = [p.__getitem__(1) for p in target_face]
        min_x, min_y = min(xs), min(ys)
        max_x, max_y = max(xs), max(ys)
        new_pts = list()
        n_f = len(target_face)
        for i in range(n_f):
            p_prev, p_cur, p_next = target_face[(i - 1) % n_f], target_face[i], target_face[(i + 1) % n_f]
            v1x, v1y = p_cur.__getitem__(0) - p_prev.__getitem__(0), p_cur.__getitem__(1) - p_prev.__getitem__(1)
            v2x, v2y = p_next.__getitem__(0) - p_cur.__getitem__(0), p_next.__getitem__(1) - p_cur.__getitem__(1)
            l1, l2 = math.hypot(v1x, v1y), math.hypot(v2x, v2y)
            ang = 0.0
            if l1 > 1e-4 and l2 > 1e-4:
                ang = math.degrees(math.acos(max(-1.0, min(1.0, (v1x * v2x + v1y * v2y) / (l1 * l2)))))
            is_star = (i == 0) or (ang >= 28.0)
            new_pts.append(PatternPoint(round(p_cur.__getitem__(0) - min_x, 3), round(p_cur.__getitem__(1) - min_y, 3), "corner" if is_star else "curve", bool(is_star)))

        w_box, h_box = max_x - min_x, max_y - min_y
        new_pc = PatternPiece(
            id=f"pc_{uuid.uuid4().hex[:8]}",
            name=p_name.strip(),
            code=f"PC-{len(self.mw.project.pieces)+1:02d}",
            points=new_pts,
            position=(round(px + min_x, 2), round(py + max_y + 45.0, 2)),
            grainline=((round(w_box * 0.5, 2), round(h_box * 0.15, 2)), (round(w_box * 0.5, 2), round(h_box * 0.85, 2))),
        )
        self.mw.undo_stack.push_state(f"Build Piece {new_pc.name}", self.mw.project)
        self.mw.project.pieces.append(new_pc)
        self.mw.selected_piece = new_pc
        self.cv.selected_piece_id = new_pc.id
        self.cv.render_project(self.mw.project)
        self.set_tool("")
        self.cv.setCursor(Qt.CursorShape.ArrowCursor)
        self.cv.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        self.mw.statusBar().showMessage(f"Extracted independent pattern piece '{new_pc.name}' cleanly! Tool auto-completed.", 5000)

    def eventFilter(self, obj, event):
        if obj is not self.cv.viewport() or not self.active_tool:
            return False
        et = event.type()
        pc = self._get_active_piece()
        if pc is None:
            return False
        px, py = pc.position

        if et == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and self.active_tool == "BUILD_PIECE" and self._multi_faces:
            self.extract_current_selection()
            return True

        pos_pt = event.position().toPoint() if hasattr(event, "position") else (event.pos() if hasattr(event, "pos") else None)
        if pos_pt is None:
            return False
        sc_pt = self.cv.mapToScene(pos_pt)
        loc = (round(sc_pt.x() - px, 3), round(sc_pt.y() - py, 3))

        # --- TOOL A: BUILD PIECE (PERSISTENT SHIFT+CLICK MULTI-REGION + RIGHT PANEL EXTRACT) ---
        if self.active_tool == "BUILD_PIECE":
            if et == QEvent.Type.MouseMove:
                self.clear_previews(clear_multi=False)
                face = detect_closed_region_at_point(pc, loc)
                if face and len(face) >= 3:
                    poly = QPolygonF([QPointF(vx + px, vy + py) for vx, vy in face])
                    pen = QPen(QColor("#0F766E"), 2.0); pen.setCosmetic(True)
                    pit = self.cv.scene.addPolygon(poly, pen, QBrush(QColor(20, 184, 166, 75)))
                    pit.setZValue(99990)
                    self._preview_items.append(pit)
                return True

            elif et == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                face = detect_closed_region_at_point(pc, loc)
                if not face or len(face) < 3:
                    QMessageBox.warning(self.mw, "Build Piece", "No closed region detected under cursor.")
                    return True
                from PySide6.QtWidgets import QApplication
                is_multi = bool((event.modifiers() | QApplication.keyboardModifiers()) & (Qt.KeyboardModifier.ShiftModifier | Qt.KeyboardModifier.ControlModifier))
                if is_multi:
                    # Persistent green selection even after Shift key is released!
                    self._multi_faces.append(face)
                    poly = QPolygonF([QPointF(vx + px, vy + py) for vx, vy in face])
                    pen = QPen(QColor("#15803D"), 2.6); pen.setCosmetic(True)
                    mit = self.cv.scene.addPolygon(poly, pen, QBrush(QColor(34, 197, 94, 145)))
                    mit.setZValue(99991)
                    self._multi_items.append(mit)
                    self._update_build_panel_label()
                    self.mw.statusBar().showMessage(f"Region #{len(self._multi_faces)} locked! Shift+Click more regions, then click 'Build / Extract Piece' on right panel or Right-Click.", 6000)
                    return True
                all_faces = list(self._multi_faces) + list((face,))
                self._merge_and_extract_faces(pc, all_faces)
                return True

            elif et == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.RightButton:
                if self._multi_faces:
                    self.extract_current_selection()
                    return True

        # --- TOOL B: INTERACTIVE LIVE MOUSE LINE DRAFT ---
        elif self.active_tool == "DRAFT_LINE":
            sx, sy, snapped = self.cv._snap_to_nearest(sc_pt)
            loc_snapped = (round(sx - px, 3), round(sy - py, 3))
            if et == QEvent.Type.MouseMove:
                self.clear_previews(clear_multi=False)
                if snapped:
                    from PySide6.QtWidgets import QGraphicsRectItem
                    sv = self.cv.scene.addRect(-5.0, -5.0, 10.0, 10.0, QPen(QColor("#15803D"), 1.8), QBrush(QColor(34, 197, 94, 120)))
                    sv.setPos(sx, sy); sv.setZValue(99995)
                    sv.setFlag(QGraphicsRectItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
                    self._preview_items.append(sv)
                if self._draft_start is not None:
                    x1, y1 = self._draft_start
                    x2, y2 = loc_snapped
                    pen = QPen(QColor("#0F766E"), 1.8, Qt.PenStyle.DashLine); pen.setCosmetic(True)
                    ln_it = self.cv.scene.addLine(x1 + px, y1 + py, x2 + px, y2 + py, pen)
                    ln_it.setZValue(99994)
                    self._preview_items.append(ln_it)
                    u = self.mw.current_unit
                    dx_u = from_mm(x2 - x1, u); dy_u = from_mm(y2 - y1, u)
                    len_u = from_mm(math.hypot(x2 - x1, y2 - y1), u)
                    txt = self.cv.scene.addSimpleText(f"L: {len_u:.2f} {u.value} (dX:{dx_u:.2f}, dY:{dy_u:.2f})")
                    txt.setBrush(QBrush(QColor("#0F766E")))
                    txt.setPos(sx + 10.0, sy - 18.0); txt.setZValue(99996)
                    self._preview_items.append(txt)
                return True

            elif et == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                if self._draft_start is None:
                    self._draft_start = loc_snapped
                    self.mw.statusBar().showMessage("Draft Line: Move mouse to set second point & Left-Click to finish (or Right-Click for exact dX/dY).", 6000)
                else:
                    x1, y1 = self._draft_start
                    x2, y2 = loc_snapped
                    if math.hypot(x2 - x1, y2 - y1) > 1e-3:
                        self.mw.undo_stack.push_state("Draft Construction Line", self.mw.project)
                        pc.internal_lines.append(InternalLine(x1=x1, y1=y1, x2=x2, y2=y2))
                        self.cv.render_project(self.mw.project)
                    self._draft_start = None
                    self.clear_previews(clear_multi=False)
                return True

            elif et == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.RightButton and self._draft_start is not None:
                dlg = QDialog(self.mw)
                dlg.setWindowTitle("Numerical Line Draft (dX / dY / Length / Angle)")
                form = QFormLayout(dlg)
                u = self.mw.current_unit
                u_lbl = u.value
                sp_dx = QDoubleSpinBox(); sp_dx.setRange(-9999.0, 9999.0); sp_dx.setDecimals(2)
                sp_dy = QDoubleSpinBox(); sp_dy.setRange(-9999.0, 9999.0); sp_dy.setDecimals(2)
                sp_len = QDoubleSpinBox(); sp_len.setRange(0.0, 9999.0); sp_len.setDecimals(2)
                sp_ang = QDoubleSpinBox(); sp_ang.setRange(-360.0, 360.0); sp_ang.setDecimals(2)
                form.addRow(f"dX ({u_lbl}) [0 if using Length/Angle]:", sp_dx)
                form.addRow(f"dY ({u_lbl}) [0 if using Length/Angle]:", sp_dy)
                form.addRow(f"Length ({u_lbl}) [optional]:", sp_len)
                form.addRow("Angle (deg) [optional]:", sp_ang)
                btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
                btns.accepted.connect(dlg.accept); btns.rejected.connect(dlg.reject)
                form.addRow(btns)
                if dlg.exec() == QDialog.DialogCode.Accepted:
                    dx_mm = to_mm(sp_dx.value(), u)
                    dy_mm = to_mm(sp_dy.value(), u)
                    if abs(dx_mm) <= 1e-5 and abs(dy_mm) <= 1e-5 and sp_len.value() > 0.0:
                        l_mm = to_mm(sp_len.value(), u)
                        rad = math.radians(sp_ang.value())
                        dx_mm, dy_mm = l_mm * math.cos(rad), l_mm * math.sin(rad)
                    if abs(dx_mm) > 1e-4 or abs(dy_mm) > 1e-4:
                        x1, y1 = self._draft_start
                        x2, y2 = round(x1 + dx_mm, 3), round(y1 + dy_mm, 3)
                        self.mw.undo_stack.push_state("Draft Construction Line", self.mw.project)
                        pc.internal_lines.append(InternalLine(x1=x1, y1=y1, x2=x2, y2=y2))
                        self.cv.render_project(self.mw.project)
                self._draft_start = None
                self.clear_previews(clear_multi=False)
                return True

        # --- TOOL C: INTERACTIVE LINE TO CURVE ---
        elif self.active_tool == "CURVE_DRAG":
            if et == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                il_i = self._find_nearest_internal_line_idx(pc, loc, 14.0)
                if il_i >= 0:
                    self._curve_target = ("IL", pc, il_i)
                    return True
                from core.shape_ops import find_nearest_edge_info
                e_idx, dist, _, _ = find_nearest_edge_info(pc.points, loc)
                if e_idx >= 0 and dist <= 16.0:
                    self._curve_target = ("EDGE", pc, e_idx)
                    return True
            elif et == QEvent.Type.MouseMove and self._curve_target is not None:
                self.clear_previews(clear_multi=False)
                kind, t_pc, idx = self._curve_target
                if kind == "IL":
                    il = t_pc.internal_lines[idx]
                    ax, ay, bx, by = il.x1, il.y1, il.x2, il.y2
                else:
                    a, b = t_pc.points[idx], t_pc.points[(idx + 1) % len(t_pc.points)]
                    ax, ay, bx, by = a.x, a.y, b.x, b.y
                cx = round(2.0 * loc.__getitem__(0) - 0.5 * (ax + bx), 3)
                cy = round(2.0 * loc.__getitem__(1) - 0.5 * (ay + by), 3)
                path = QPainterPath(QPointF(ax + px, ay + py))
                path.quadTo(QPointF(cx + px, cy + py), QPointF(bx + px, by + py))
                pen = QPen(QColor("#2563EB"), 2.0, Qt.PenStyle.DashLine); pen.setCosmetic(True)
                pit = self.cv.scene.addPath(path, pen)
                pit.setZValue(99990)
                self._preview_items.append(pit)
                return True
            elif et == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton and self._curve_target is not None:
                self.clear_previews(clear_multi=False)
                kind, t_pc, idx = self._curve_target
                self._curve_target = None
                self.mw.undo_stack.push_state("Line to Curve", self.mw.project)
                if kind == "EDGE":
                    a, b = t_pc.points[idx], t_pc.points[(idx + 1) % len(t_pc.points)]
                    cx = round(2.0 * loc.__getitem__(0) - 0.5 * (a.x + b.x), 3)
                    cy = round(2.0 * loc.__getitem__(1) - 0.5 * (a.y + b.y), 3)
                    a.ctrl_x, a.ctrl_y = cx, cy
                    a.ctrl2_x, a.ctrl2_y = cx, cy
                else:
                    il = t_pc.internal_lines.pop(idx)
                    ax, ay, bx, by = il.x1, il.y1, il.x2, il.y2
                    cx = round(2.0 * loc.__getitem__(0) - 0.5 * (ax + bx), 3)
                    cy = round(2.0 * loc.__getitem__(1) - 0.5 * (ay + by), 3)
                    steps = 12
                    prev = (ax, ay)
                    for s in range(1, steps + 1):
                        t = s / float(steps)
                        mt = 1.0 - t
                        qx = round(mt * mt * ax + 2 * mt * t * cx + t * t * bx, 3)
                        qy = round(mt * mt * ay + 2 * mt * t * cy + t * t * by, 3)
                        t_pc.internal_lines.append(InternalLine(x1=prev.__getitem__(0), y1=prev.__getitem__(1), x2=qx, y2=qy))
                        prev = (qx, qy)
                self.cv.render_project(self.mw.project)
                return True

        # --- TOOL D: TRIM INTERNAL LINE ---
        elif self.active_tool == "TRIM_LINE":
            if et == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                il_i = self._find_nearest_internal_line_idx(pc, loc, 14.0)
                if il_i >= 0:
                    self.mw.undo_stack.push_state("Trim Internal Line", self.mw.project)
                    ok, msg = trim_internal_line_at_click(pc, il_i, loc)
                    if ok:
                        self.cv.render_project(self.mw.project)
                        self.mw.statusBar().showMessage(msg, 4000)
                    else:
                        QMessageBox.information(self.mw, "Trim Line", msg)
                return True

        # --- TOOL E: EXTEND INTERNAL LINE TO TARGET ---
        elif self.active_tool == "EXTEND_LINE":
            if et == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                il_i = self._find_nearest_internal_line_idx(pc, loc, 14.0)
                if il_i >= 0:
                    self.mw.undo_stack.push_state("Extend Internal Line", self.mw.project)
                    ok, msg = extend_internal_line_to_target(pc, il_i)
                    if ok:
                        self.cv.render_project(self.mw.project)
                        self.mw.statusBar().showMessage(msg, 4000)
                    else:
                        QMessageBox.information(self.mw, "Extend Line", msg)
                return True

        return False

def attach_pro_block_drafting_and_build_suite(main_win):
    ctrl = ShapeGenBlockBuildController(main_win)
    main_win._spd_shape_block_ctrl = ctrl
    main_win.canvas.viewport().installEventFilter(ctrl)

    # Hook ToolModeController transitions so switching modes/subtools cleanly resets active Shape Generator tool
    tc = getattr(main_win, "tool_controller", None)
    if tc is not None:
        orig_deact = tc.deactivate
        def _wrapped_deact():
            ctrl.set_tool("")
            return orig_deact()
        tc.deactivate = _wrapped_deact

    orig_run = main_win._run_cmd
    def _wrapped_run_cmd(name: str):
        if name not in ("Draft Block (Rect)", "Draft Line (dX/dY)", "Drag Line to Curve", "Trim Line", "Extend to Line", "Build Piece (Extract)"):
            ctrl.set_tool("")
            return orig_run(name)
        ctrl.set_tool("")
        if name == "Draft Block (Rect)":
            dlg = QDialog(main_win)
            dlg.setWindowTitle("Create Drafting Block")
            form = QFormLayout(dlg)
            u = main_win.current_unit
            sp_w = QDoubleSpinBox(); sp_w.setRange(1.0, 9999.0); sp_w.setDecimals(2); sp_w.setValue(round(from_mm(520.0, u), 2))
            sp_h = QDoubleSpinBox(); sp_h.setRange(1.0, 9999.0); sp_h.setDecimals(2); sp_h.setValue(round(from_mm(700.0, u), 2))
            form.addRow(f"Block Width ({u.value}):", sp_w)
            form.addRow(f"Block Height ({u.value}):", sp_h)
            btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
            btns.accepted.connect(dlg.accept); btns.rejected.connect(dlg.reject)
            form.addRow(btns)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                w_mm, h_mm = round(to_mm(sp_w.value(), u), 3), round(to_mm(sp_h.value(), u), 3)
                blk = PatternPiece(
                    id=f"blk_{uuid.uuid4().hex[:8]}",
                    name="Draft_Block",
                    code="BLK-01",
                    points=[
                        PatternPoint(0.0, 0.0, "corner", True),
                        PatternPoint(w_mm, 0.0, "corner", True),
                        PatternPoint(w_mm, h_mm, "corner", True),
                        PatternPoint(0.0, h_mm, "corner", True),
                    ],
                    position=(40.0, 40.0),
                    grainline=((round(w_mm * 0.5, 2), round(h_mm * 0.1, 2)), (round(w_mm * 0.5, 2), round(h_mm * 0.9, 2))),
                )
                main_win.undo_stack.push_state("Create Drafting Block", main_win.project)
                main_win.project.pieces.append(blk)
                main_win.selected_piece = blk
                main_win.canvas.selected_piece_id = blk.id
                main_win.canvas.render_project(main_win.project)
                main_win.canvas.zoom_to_piece(blk)
            return
        elif name == "Draft Line (dX/dY)":
            ctrl.set_tool("DRAFT_LINE")
            main_win.statusBar().showMessage("Draft Line: Click start point on block (snaps to '*' & intersections) to enter dX / dY / Length / Angle.", 6000)
            return
        elif name == "Drag Line to Curve":
            ctrl.set_tool("CURVE_DRAG")
            main_win.statusBar().showMessage("Drag Line to Curve: Click & drag any straight internal line or edge to shape smooth curve.", 6000)
            return
        elif name == "Trim Line":
            ctrl.set_tool("TRIM_LINE")
            main_win.statusBar().showMessage("Trim Line: Click on the excess segment of an internal line to trim at intersection.", 6000)
            return
        elif name == "Extend to Line":
            ctrl.set_tool("EXTEND_LINE")
            main_win.statusBar().showMessage("Extend to Line: Click an internal line to extend it to the nearest intersecting boundary/line.", 6000)
            return
        elif name == "Build Piece (Extract)":
            ctrl.set_tool("BUILD_PIECE")
            main_win.statusBar().showMessage("Build Piece: Move cursor inside closed region (Back / Front) to preview & click to extract!", 6000)
            return
        return orig_run(name)

    main_win._run_cmd = _wrapped_run_cmd

    orig_ut = main_win._update_toolbar
    def _auto_reset_on_category_switch(grp: str):
        ctrl.set_tool("")
        main_win.canvas.setCursor(Qt.CursorShape.ArrowCursor)
        main_win.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        return orig_ut(grp)
    main_win._update_toolbar = _auto_reset_on_category_switch

    orig_sub = main_win._on_subtool_triggered
    def _auto_reset_on_subtool_switch(name: str):
        if name not in ("Draft Block (Rect)", "Draft Line (dX/dY)", "Drag Line to Curve", "Trim Line", "Extend to Line", "Build Piece (Extract)"):
            ctrl.set_tool("")
            main_win.canvas.setCursor(Qt.CursorShape.ArrowCursor)
            main_win.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        return orig_sub(name)
    main_win._on_subtool_triggered = _auto_reset_on_subtool_switch

    return ctrl
