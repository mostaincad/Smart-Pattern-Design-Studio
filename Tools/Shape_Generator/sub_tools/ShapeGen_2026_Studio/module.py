import math, uuid
from PySide6.QtCore import QEvent, QObject, QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QPen, QPolygonF
from PySide6.QtWidgets import QApplication, QDialog, QDialogButtonBox, QDoubleSpinBox, QFormLayout, QInputDialog
from core.units import from_mm, to_mm
from core.shape_ops import find_nearest_edge_info
from models.project import InternalLine, PatternPiece, PatternPoint

def _seg_ix(p1, p2, p3, p4, eps=1e-5):
    x1, y1 = p1; x2, y2 = p2; x3, y3 = p3; x4, y4 = p4
    d = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
    if abs(d) < 1e-9: return None
    t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / d
    u = -((x1 - x2) * (y1 - y3) - (y1 - y2) * (x1 - x3)) / d
    if -eps <= t <= 1.0 + eps and -eps <= u <= 1.0 + eps:
        return (round(x1 + t * (x2 - x1), 3), round(y1 + t * (y2 - y1), 3))
    return None

def _collect_segs(pc):
    segs = []
    pts = list(getattr(pc, "points", []))
    for i, a in enumerate(pts):
        b = pts[(i + 1) % len(pts)]
        if getattr(a, "ctrl_x", None) is not None and getattr(a, "ctrl_y", None) is not None:
            c1x, c1y = float(a.ctrl_x), float(a.ctrl_y)
            c2x = float(a.ctrl2_x) if getattr(a, "ctrl2_x", None) is not None else c1x
            c2y = float(a.ctrl2_y) if getattr(a, "ctrl2_y", None) is not None else c1y
            prev = (round(float(a.x), 3), round(float(a.y), 3))
            for s in range(1, 21):
                t = s / 20.0; mt = 1.0 - t
                cur = (round(mt**3*a.x + 3*mt**2*t*c1x + 3*mt*t**2*c2x + t**3*b.x, 3), round(mt**3*a.y + 3*mt**2*t*c1y + 3*mt*t**2*c2y + t**3*b.y, 3))
                if math.hypot(cur[0]-prev[0], cur[1]-prev[1]) > 1e-4: segs.append((prev, cur))
                prev = cur
        else:
            p1, p2 = (round(float(a.x), 3), round(float(a.y), 3)), (round(float(b.x), 3), round(float(b.y), 3))
            if math.hypot(p2[0]-p1[0], p2[1]-p1[1]) > 1e-4: segs.append((p1, p2))
    for il in getattr(pc, "internal_lines", []):
        if getattr(il, "ctrl_x", None) is not None and getattr(il, "ctrl_y", None) is not None:
            ax, ay, bx, by = float(il.x1), float(il.y1), float(il.x2), float(il.y2)
            c1x, c1y = float(il.ctrl_x), float(il.ctrl_y)
            c2x = float(il.ctrl2_x) if getattr(il, "ctrl2_x", None) is not None else c1x
            c2y = float(il.ctrl2_y) if getattr(il, "ctrl2_y", None) is not None else c1y
            prev = (round(ax, 3), round(ay, 3))
            for s in range(1, 25):
                t = s / 24.0; mt = 1.0 - t
                cur = (round(mt**3*ax + 3*mt**2*t*c1x + 3*mt*t**2*c2x + t**3*bx, 3), round(mt**3*ay + 3*mt**2*t*c1y + 3*mt*t**2*c2y + t**3*by, 3))
                if math.hypot(cur[0]-prev[0], cur[1]-prev[1]) > 1e-4: segs.append((prev, cur))
                prev = cur
        else:
            p1, p2 = (round(float(il.x1), 3), round(float(il.y1), 3)), (round(float(il.x2), 3), round(float(il.y2), 3))
            if math.hypot(p2[0]-p1[0], p2[1]-p1[1]) > 1e-4: segs.append((p1, p2))
    return segs

def detect_region(pc, loc):
    segs = _collect_segs(pc)
    if len(segs) < 3: return None
    verts = []
    def snap(xy):
        for vx, vy in verts:
            if math.hypot(xy[0]-vx, xy[1]-vy) <= 0.45: return (vx, vy)
        verts.append(xy); return xy
    splits = [[snap(a), snap(b)] for a, b in segs]
    for i in range(len(segs)):
        for j in range(i + 1, len(segs)):
            ix = _seg_ix(segs[i][0], segs[i][1], segs[j][0], segs[j][1], 1e-4)
            if ix:
                sv = snap(ix); splits[i].append(sv); splits[j].append(sv)
    adj = {v: set() for v in verts}
    for i, (a, _) in enumerate(segs):
        pts_s = sorted(dict.fromkeys(splits[i]), key=lambda p: math.hypot(p[0]-a[0], p[1]-a[1]))
        for k in range(len(pts_s)-1):
            u, v = pts_s[k], pts_s[k+1]
            if u != v: adj[u].add(v); adj[v].add(u)
    adj_s = {u: sorted(n, key=lambda v: math.atan2(v[1]-u[1], v[0]-u[0])) for u, n in adj.items() if len(n) >= 2}
    vis, faces = set(), []
    for u, nbrs in adj_s.items():
        for v in nbrs:
            if (u, v) in vis: continue
            face, cu, cv, g = [], u, v, 0
            while (cu, cv) not in vis and g < 2000:
                vis.add((cu, cv)); face.append(cu); vn = adj_s.get(cv, [])
                if len(vn) < 2: face = []; break
                ba = math.atan2(cu[1]-cv[1], cu[0]-cv[0]); bn, bd = None, 999.0
                for c in vn:
                    if c == cu and len(vn) > 1: continue
                    dl = (ba - math.atan2(c[1]-cv[1], c[0]-cv[0])) % (2*math.pi)
                    if dl <= 1e-6: dl += 2*math.pi
                    if dl < bd: bd, bn = dl, c
                if bn is None: face = []; break
                cu, cv = cv, bn; g += 1
            if len(face) >= 3 and cu == u and cv == v:
                a2 = sum(face[k][0]*face[(k+1)%len(face)][1] - face[(k+1)%len(face)][0]*face[k][1] for k in range(len(face)))
                if abs(a2) > 25.0: faces.append((abs(a2)*0.5, face))
    px, py = loc; enc = []
    for area, fp in faces:
        ins = False
        for k in range(len(fp)):
            x1, y1 = fp[k]; x2, y2 = fp[(k+1)%len(fp)]
            if ((y1 > py) != (y2 > py)) and (px < (x2-x1)*(py-y1)/((y2-y1) or 1e-9) + x1): ins = not ins
        if ins: enc.append((area, fp))
    return sorted(enc, key=lambda x: x[0])[0][1] if enc else None

class ShapeGen2026Controller(QObject):
    def __init__(self, mw):
        super().__init__(mw)
        self.mw, self.cv = mw, mw.canvas
        self.active_tool, self._draft_start, self._curve_target, self._extend_il = "", None, None, -1
        self._prev, self._faces, self._fitems, self._last_id = [], [], [], None
        self.cv.viewport().installEventFilter(self)
        if QApplication.instance(): QApplication.instance().installEventFilter(self)

    def clear_prev(self, multi=True):
        for it in self._prev:
            if it in self.cv.scene.items(): self.cv.scene.removeItem(it)
        self._prev.clear()
        if multi:
            for it in self._fitems:
                if it in self.cv.scene.items(): self.cv.scene.removeItem(it)
            self._fitems.clear(); self._faces.clear()

    def _sg_direct_dispatch(self, name):
        mw = self.mw
        if hasattr(mw, "_highlight_ribbon_tool"):
            mw._highlight_ribbon_tool(name)
        if name == "Draft Block (Rect)":
            self.set_tool(""); dlg = QDialog(mw); dlg.setWindowTitle("Draft Block"); fm = QFormLayout(dlg); u = mw.current_unit
            sw, sh = QDoubleSpinBox(), QDoubleSpinBox(); sw.setRange(1, 5000); sw.setValue(round(from_mm(500, u), 2)); sh.setRange(1, 5000); sh.setValue(round(from_mm(250, u), 2))
            fm.addRow(f"Width ({u.value}):", sw); fm.addRow(f"Height ({u.value}):", sh)
            bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel); bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); fm.addRow(bb)
            if dlg.exec() == QDialog.DialogCode.Accepted:
                wm, hm = round(to_mm(sw.value(), u), 2), round(to_mm(sh.value(), u), 2)
                blk = PatternPiece(id=f"blk_{uuid.uuid4().hex[:6]}", name=f"{sw.value():.0f}x{sh.value():.0f} {u.value} Block", code="BLK-01", points=[PatternPoint(0,0,"corner",True), PatternPoint(wm,0,"corner",True), PatternPoint(wm,hm,"corner",True), PatternPoint(0,hm,"corner",True)], position=(120.0, 120.0), grainline=((wm*0.2, hm*0.5), (wm*0.8, hm*0.5)))
                from core.app_settings import apply_new_piece_defaults
                apply_new_piece_defaults(mw, blk)   # Editor Settings > Defaults (stage 2)
                mw.undo_stack.push_state("Draft Block", mw.project); mw.project.pieces.append(blk); mw.selected_piece = blk; mw.canvas.selected_piece_id = blk.id; mw.canvas.render_project(mw.project)
            return
        tmap = {"Draft Line (dX/dY)": "DRAFT_LINE", "Drag Line to Curve": "CURVE_DRAG", "Trim Line": "TRIM_LINE", "Extend to Line": "EXTEND_LINE", "Build Piece (Extract)": "BUILD_PIECE"}
        if name in tmap:
            self.set_tool(tmap[name])
            hints = {
                "DRAFT_LINE": "click the start point, then the end point; exact dX / dY can be typed in the dialog.",
                "CURVE_DRAG": "press on a straight internal line or contour edge and drag; release where the curve should pass.",
                "TRIM_LINE": "click the part of an internal line to cut away between its intersections.",
                "EXTEND_LINE": "click near the end of the line to extend, then click the line or edge to extend to.",
                "BUILD_PIECE": "Left/Shift+Click parts to select/remove, then Right-Click to name & create pattern!",
            }
            mw.statusBar().showMessage(f"{name} [ACTIVE]: {hints.get(tmap[name], '')}", 8000)

    def set_tool(self, code):
        self.clear_prev(True); self._draft_start = self._curve_target = None; self._extend_il = -1; self.active_tool = code
        self.cv.viewport().setCursor(Qt.CursorShape.CrossCursor if code else Qt.CursorShape.ArrowCursor)

    def _pc(self):
        pc = getattr(self.mw, "selected_piece", None)
        if pc is None and getattr(self.mw.project, "pieces", []):
            pc = self.mw.project.pieces[0]; self.mw.selected_piece = pc
        return pc

    def _near_il(self, pc, loc, tol=15.0):
        bi, bd = -1, tol
        for i, il in enumerate(getattr(pc, "internal_lines", [])):
            dx, dy = il.x2 - il.x1, il.y2 - il.y1; l2 = dx*dx + dy*dy
            t = 0.0 if l2 <= 1e-8 else max(0.0, min(1.0, ((loc[0]-il.x1)*dx + (loc[1]-il.y1)*dy)/l2))
            d = math.hypot(loc[0]-(il.x1+t*dx), loc[1]-(il.y1+t*dy))
            if d < bd: bd, bi = d, i
        return bi

    def _build_piece(self, pc, flist):
        if not flist: return
    def _build_piece(self, pc, flist):
        if not flist: return
        try:
            px, py = getattr(pc, "position", (0.0, 0.0))
            target, shared = flist[0], []
            if len(flist) > 1:
                directed = {}
                for fp in flist:
                    a2 = sum(fp[i][0]*fp[(i+1)%len(fp)][1] - fp[(i+1)%len(fp)][0]*fp[i][1] for i in range(len(fp)))
                    seq = list(fp) if a2 > 0 else list(reversed(fp))
                    for k in range(len(seq)):
                        u = (round(seq[k][0], 2), round(seq[k][1], 2))
                        v = (round(seq[(k+1)%len(seq)][0], 2), round(seq[(k+1)%len(seq)][1], 2))
                        if (v, u) in directed: directed.pop((v, u)); shared.append((u, v))
                        else: directed[(u, v)] = True
                nxt = {}
                for u, v in directed: nxt.setdefault(u, []).append(v)
                if nxt:
                    sv = min(nxt.keys()); m = [sv]; cv = nxt[sv].pop(0); g = 0
                    while cv != sv and g < 4000:
                        m.append(cv); r = nxt.get(cv, [])
                        if not r: break
                        cv = r.pop(0); g += 1
                    if len(m) >= 3: target = m
            self.clear_prev(True)
            pcs_list = getattr(self.mw.project, "pieces", [])
            n_pcs = len(pcs_list)
            dname = "Back" if n_pcs == 1 else ("Front" if n_pcs == 2 else f"Piece_{n_pcs + 1}")
            pname, ok = QInputDialog.getText(self.mw, "Build Piece 2026 — New Pattern Name", "Enter Pattern Piece Name:", text=dname)
            if not ok or not pname.strip(): self.set_tool(""); return
            pname = pname.strip()
            xs, ys = [p[0] for p in target], [p[1] for p in target]
            min_x, min_y, max_x, max_y = min(xs), min(ys), max(xs), max(ys)
            # Collect source Bezier curves from pc
            curves = []
            for il in getattr(pc, "internal_lines", []):
                if getattr(il, "ctrl_x", None) is not None and getattr(il, "ctrl_y", None) is not None:
                    c1x, c1y = float(il.ctrl_x), float(il.ctrl_y)
                    c2x = float(il.ctrl2_x) if getattr(il, "ctrl2_x", None) is not None else c1x
                    c2y = float(il.ctrl2_y) if getattr(il, "ctrl2_y", None) is not None else c1y
                    curves.append(((round(float(il.x1), 2), round(float(il.y1), 2)), (round(float(il.x2), 2), round(float(il.y2), 2)), (c1x, c1y), (c2x, c2y)))
            pts_src = list(getattr(pc, "points", []))
            for i, a in enumerate(pts_src):
                b = pts_src[(i + 1) % len(pts_src)]
                if getattr(a, "ctrl_x", None) is not None and getattr(a, "ctrl_y", None) is not None:
                    c1x, c1y = float(a.ctrl_x), float(a.ctrl_y)
                    c2x = float(a.ctrl2_x) if getattr(a, "ctrl2_x", None) is not None else c1x
                    c2y = float(a.ctrl2_y) if getattr(a, "ctrl2_y", None) is not None else c1y
                    curves.append(((round(float(a.x), 2), round(float(a.y), 2)), (round(float(b.x), 2), round(float(b.y), 2)), (c1x, c1y), (c2x, c2y)))
            # Map curves to target contour to eliminate chord points
            m_cnt = len(target)
            spans = []
            for p1, p2, c1, c2 in curves:
                idx1, idx2 = -1, -1
                for k, tp in enumerate(target):
                    if idx1 == -1 and math.hypot(tp[0] - p1[0], tp[1] - p1[1]) < 2.0: idx1 = k
                    if idx2 == -1 and math.hypot(tp[0] - p2[0], tp[1] - p2[1]) < 2.0: idx2 = k
                if idx1 != -1 and idx2 != -1 and idx1 != idx2:
                    fwd = (idx2 - idx1) % m_cnt
                    rev = (idx1 - idx2) % m_cnt
                    if 2 <= fwd <= 35: spans.append((idx1, idx2, c1, c2))
                    elif 2 <= rev <= 35: spans.append((idx2, idx1, c2, c1))
            to_remove = set()
            handles = {}
            for s_idx, e_idx, c1, c2 in spans:
                curr = (s_idx + 1) % m_cnt
                while curr != e_idx:
                    to_remove.add(curr)
                    curr = (curr + 1) % m_cnt
                handles[s_idx] = (c1, c2)
            # Build Gemini CAD clean points (Only corner points, zero blue dots on curve!)
            new_pts = []
            for k in range(m_cnt):
                if k in to_remove: continue
                tp = target[k]
                prv = target[(k - 1) % m_cnt]
                nxt = target[(k + 1) % m_cnt]
                v1x, v1y = tp[0] - prv[0], tp[1] - prv[1]
                v2x, v2y = nxt[0] - tp[0], nxt[1] - tp[1]
                l1, l2 = math.hypot(v1x, v1y), math.hypot(v2x, v2y)
                ang = math.degrees(math.acos(max(-1.0, min(1.0, (v1x * v2x + v1y * v2y) / (l1 * l2))))) if l1 > 1e-4 and l2 > 1e-4 else 0.0
                is_crv = k in handles
                is_corner = is_crv or ang >= 28.0 or l1 > 12.0
                pt_obj = PatternPoint(round(tp[0] - min_x, 2), round(tp[1] - min_y, 2), "corner", True)
                if is_crv:
                    c1, c2 = handles[k]
                    pt_obj.ctrl_x = round(c1[0] - min_x, 2)
                    pt_obj.ctrl_y = round(c1[1] - min_y, 2)
                    pt_obj.ctrl2_x = round(c2[0] - min_x, 2)
                    pt_obj.ctrl2_y = round(c2[1] - min_y, 2)
                new_pts.append(pt_obj)
            if len(new_pts) < 3:
                new_pts = [PatternPoint(round(p[0] - min_x, 2), round(p[1] - min_y, 2), "corner", True) for p in target]
            def in_poly(xv, yv):
                ins = False
                for k in range(len(target)):
                    x1, y1 = target[k]; x2, y2 = target[(k+1)%len(target)]
                    dx, dy = x2-x1, y2-y1; l2 = dx*dx+dy*dy
                    t = 0.0 if l2 <= 1e-8 else max(0.0, min(1.0, ((xv-x1)*dx+(yv-y1)*dy)/l2))
                    if math.hypot(xv-(x1+t*dx), yv-(y1+t*dy)) <= 1.0: return True
                    if ((y1 > yv) != (y2 > yv)) and (xv < (x2-x1)*(yv-y1)/((y2-y1) or 1e-9)+x1): ins = not ins
                return ins
            ext_ils = []
            for il in getattr(pc, "internal_lines", []):
                if not (in_poly(il.x1, il.y1) and in_poly(il.x2, il.y2)): continue
                mx, my = (il.x1+il.x2)*0.5, (il.y1+il.y2)*0.5
                if not in_poly(mx, my): continue
                # Filter boundary duplicate lines
                is_bnd = False
                for k in range(len(target)):
                    bx1, by1 = target[k]; bx2, by2 = target[(k+1)%len(target)]
                    bdx, bdy = bx2-bx1, by2-by1; bl2 = bdx*bdx + bdy*bdy
                    if bl2 > 1e-8:
                        t = max(0.0, min(1.0, ((mx-bx1)*bdx + (my-by1)*bdy)/bl2))
                        if math.hypot(mx-(bx1+t*bdx), my-(by1+t*bdy)) < 1.0: is_bnd = True; break
                if is_bnd: continue
                c1x, c1y = getattr(il, "ctrl_x", None), getattr(il, "ctrl_y", None)
                c2x, c2y = getattr(il, "ctrl2_x", None), getattr(il, "ctrl2_y", None)
                try:
                    ext_ils.append(InternalLine(round(il.x1-min_x, 2), round(il.y1-min_y, 2), round(il.x2-min_x, 2), round(il.y2-min_y, 2), getattr(il, "line_type", "internal"), round(c1x-min_x, 2) if c1x is not None else None, round(c1y-min_y, 2) if c1y is not None else None, round(c2x-min_x, 2) if c2x is not None else None, round(c2y-min_y, 2) if c2y is not None else None))
                except Exception:
                    ext_ils.append(InternalLine(round(il.x1-min_x, 2), round(il.y1-min_y, 2), round(il.x2-min_x, 2), round(il.y2-min_y, 2), "internal"))
            wb, hb = max_x - min_x, max_y - min_y
            sa = float(getattr(pc, "seam_allowance_mm", 10.0) or 10.0)
            p_pos = (round(px + min_x, 2), round(py + max_y + 45.0, 2))
            p_code = f"PC-{n_pcs + 1:02d}"
            gline = ((round(wb*0.2, 2), round(hb*0.5, 2)), (round(wb*0.8, 2), round(hb*0.5, 2)))
            try:
                npc = PatternPiece(id=f"pc_{uuid.uuid4().hex[:8]}", name=pname, code=p_code, points=new_pts, internal_lines=ext_ils, seam_allowance_mm=sa, position=p_pos, grainline=gline)
            except Exception:
                npc = PatternPiece(id=f"pc_{uuid.uuid4().hex[:8]}", name=pname, code=p_code, points=new_pts, position=p_pos)
                if hasattr(npc, "internal_lines"): npc.internal_lines = ext_ils
                if hasattr(npc, "seam_allowance_mm"): npc.seam_allowance_mm = sa
            if hasattr(self.mw, "undo_stack") and hasattr(self.mw.undo_stack, "push_state"):
                self.mw.undo_stack.push_state(f"Build Piece {npc.name}", self.mw.project)
            self.mw.project.pieces.append(npc)
            self.mw.selected_piece = npc
            self.cv.selected_piece_id = npc.id
            if hasattr(self.cv, "render_project"): self.cv.render_project(self.mw.project)
            for fn in ["update_ui", "refresh_all", "_update_piece_list", "update_piece_ui"]:
                if hasattr(self.mw, fn): getattr(self.mw, fn)()
            if hasattr(self.cv, "update"): self.cv.update()
            self.set_tool("")
            self.mw.statusBar().showMessage(f"Build Piece 2026: Created {npc.name} successfully below block!", 6000)
        except Exception as e:
            import traceback; traceback.print_exc()
            self.mw.statusBar().showMessage(f"Build Piece Error: {e}", 7000)

    def eventFilter(self, w, ev):
        if not self.active_tool: return False
        try:
            if w != self.cv.viewport(): return False
        except RuntimeError:          # canvas already destroyed (application shutdown)
            return False
        t = ev.type()
        if self.active_tool in ("DRAFT_LINE", "CURVE_DRAG", "TRIM_LINE", "EXTEND_LINE"):
            return self._draft_tools_event(t, ev)
        if self.active_tool == "BUILD_PIECE":
            pc = self._pc()
            if not pc: return False
            px, py = getattr(pc, "position", (0.0, 0.0))
            is_mouse = hasattr(ev, "pos") and callable(ev.pos)
            loc = (0.0, 0.0)
            if is_mouse:
                sc = self.cv.mapToScene(ev.position().toPoint() if hasattr(ev, "position") else ev.pos())
                loc = (sc.x() - px, sc.y() - py)
            if t == QEvent.Type.MouseMove and is_mouse:
                face = detect_region(pc, loc)
                self.clear_prev(multi=False)
                if face and face not in self._faces:
                    poly = QPolygonF([QPointF(x + px, y + py) for x, y in face])
                    it = self.cv.scene.addPolygon(poly, QPen(QColor(14, 116, 144, 220), 1.5, Qt.PenStyle.DashLine), QBrush(QColor(56, 189, 248, 105)))
                    it.setZValue(999); self._prev.append(it)
                return False
            if t == QEvent.Type.MouseButtonPress and is_mouse:
                if ev.button() == Qt.MouseButton.LeftButton:
                    face = detect_region(pc, loc)
                    if face:
                        if face in self._faces:
                            idx = self._faces.index(face); self._faces.pop(idx)
                            it = self._fitems.pop(idx)
                            if it in self.cv.scene.items(): self.cv.scene.removeItem(it)
                        else:
                            self._faces.append(face)
                            poly = QPolygonF([QPointF(x + px, y + py) for x, y in face])
                            pen_white = QPen(QColor(14, 116, 144, 255), 2.5, Qt.PenStyle.SolidLine)
                            brush_white = QBrush(QColor(255, 255, 255, 220))
                            it = self.cv.scene.addPolygon(poly, pen_white, brush_white)
                            it.setZValue(990); self._fitems.append(it)
                        self.clear_prev(multi=False); return True
            is_create = False
            if t in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease) and hasattr(ev, "button"):
                if ev.button() == Qt.MouseButton.RightButton: is_create = True
            elif t == QEvent.Type.MouseButtonDblClick:
                is_create = True
            elif t == QEvent.Type.ContextMenu:
                is_create = True
            elif t == QEvent.Type.KeyPress and hasattr(ev, "key"):
                if ev.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter): is_create = True
                elif ev.key() == Qt.Key.Key_Escape: self.set_tool(""); return True
            if is_create:
                flist = list(self._faces) if self._faces else ([detect_region(pc, loc)] if (is_mouse and detect_region(pc, loc)) else [])
                if flist: self._build_piece(pc, flist); return True
        return False

def attach_shapegen_2026_studio(mw):
    if getattr(mw, "_sg26", None): return mw._sg26
    ctrl = ShapeGen2026Controller(mw)
    mw._sg26 = ctrl
    orig = mw._run_cmd
    def _wrap(name):
        if name in ("Draft Block (Rect)", "Draft Line (dX/dY)", "Drag Line to Curve", "Trim Line", "Extend to Line", "Build Piece (Extract)"):
            ctrl._sg_direct_dispatch(name); return
        if ctrl.active_tool: ctrl.set_tool("")
        return orig(name)
    mw._run_cmd = _wrap
    return ctrl

def run_shapegen_2026_command(mw=None, name="", *args, **kwargs):
    ctrl = attach_shapegen_2026_studio(mw)
    if name: ctrl._sg_direct_dispatch(name)
    return ctrl


# === LECTRA MODARIS SYM2 LIVE LINE SYMMETRY ===
import copy as _s2_copy, math as _s2_math

def _s2_ref(px, py, ax1, ay1, ax2, ay2):
    dx, dy = ax2 - ax1, ay2 - ay1
    d2 = dx * dx + dy * dy
    if d2 < 1e-12: return px, py
    t = ((px - ax1) * dx + (py - ay1) * dy) / d2
    return round(2.0 * (ax1 + t * dx) - px, 4), round(2.0 * (ay1 + t * dy) - py, 4)

def sync_live_line_symmetries(piece):
    lines = getattr(piece, "internal_lines", None) or []
    by_id = {getattr(il, "id", i): il for i, il in enumerate(lines)}
    for il in lines:
        src, ax = by_id.get(getattr(il, "sym_source_id", None)), by_id.get(getattr(il, "sym_axis_id", None))
        if src and ax:
            il.x1, il.y1 = _s2_ref(src.x1, src.y1, ax.x1, ax.y1, ax.x2, ax.y2)
            il.x2, il.y2 = _s2_ref(src.x2, src.y2, ax.x1, ax.y1, ax.x2, ax.y2)
            if getattr(src, "ctrl_x", None) is not None:
                il.ctrl_x, il.ctrl_y = _s2_ref(src.ctrl_x, src.ctrl_y, ax.x1, ax.y1, ax.x2, ax.y2)
            if getattr(src, "ctrl2_x", None) is not None:
                il.ctrl2_x, il.ctrl2_y = _s2_ref(src.ctrl2_x, src.ctrl2_y, ax.x1, ax.y1, ax.x2, ax.y2)

def handle_line_symmetry_click(piece, cx, cy, state, tol=8.0):
    lines = getattr(piece, "internal_lines", None) or []
    best_i, best_d = -1, tol
    for i, il in enumerate(lines):
        dx, dy = il.x2 - il.x1, il.y2 - il.y1
        d2 = dx * dx + dy * dy
        t = 0.0 if d2 < 1e-12 else max(0.0, min(1.0, ((cx - il.x1) * dx + (cy - il.y1) * dy) / d2))
        d = _s2_math.hypot(cx - (il.x1 + t * dx), cy - (il.y1 + t * dy))
        if d <= best_d: best_d, best_i = d, i
    if best_i < 0: return "Click on an internal line."
    if state.get("sym2_src") is None:
        state["sym2_src"] = best_i
        return "Click 2: Select symmetry axis line."
    si = state.pop("sym2_src")
    if si == best_i or si >= len(lines): return "Pick a different axis line."
    src, ax = lines[si], lines[best_i]
    if not getattr(src, "id", None): src.id = f"il_{id(src)}"
    if not getattr(ax, "id", None): ax.id = f"il_{id(ax)}"
    m = _s2_copy.deepcopy(src)
    m.id = f"il_sym_{id(m)}"
    m.sym_source_id, m.sym_axis_id = src.id, ax.id
    lines.append(m)
    sync_live_line_symmetries(piece)
    return "Sym2 line created."



# =============================================================================================
# 2026-12 stage 2: Draft Line (dX/dY), Drag Line to Curve, Trim Line, Extend to Line
# The modes existed (set_tool) but had no event handling. ENGINEERING INTERPRETATION of the
# tool names (standard 2D CAD behaviour); not verified against Gemini documentation.
# =============================================================================================
def _sg_tol(cv, px):
    from core.app_settings import pick_tolerance_factor   # Editor Settings > Units
    mw = cv.window() if hasattr(cv, "window") else None
    return float(px) * pick_tolerance_factor(mw) / max(1e-6, float(getattr(cv, "zoom_factor", 1.0) or 1.0))


def _sg_piece_at(mw, sx, sy):
    """Piece containing the scene point, else the nearest piece (by contour distance)."""
    best, best_d = None, None
    for pc in getattr(mw.project, "pieces", []):
        px, py = pc.position
        lx, ly = sx - px, sy - py
        pts = pc.get_seam_coords()
        inside = False
        n = len(pts)
        for k in range(n):
            x1, y1 = pts[k]; x2, y2 = pts[(k + 1) % n]
            if (y1 > ly) != (y2 > ly) and lx < (x2 - x1) * (ly - y1) / ((y2 - y1) or 1e-12) + x1:
                inside = not inside
        if inside:
            return pc
        ei, d, _, _ = find_nearest_edge_info(pc.points, (lx, ly)) if pc.points else (-1, 1e18, 0, 0)
        if best_d is None or d < best_d:
            best, best_d = pc, d
    return best


def _sg_line_points(il, samples=24):
    if getattr(il, "ctrl_x", None) is None:
        return [(il.x1, il.y1), (il.x2, il.y2)]
    c1x, c1y = il.ctrl_x, il.ctrl_y
    c2x = il.ctrl2_x if il.ctrl2_x is not None else c1x
    c2y = il.ctrl2_y if il.ctrl2_y is not None else c1y
    out = []
    for s in range(samples + 1):
        t = s / samples; mt = 1 - t
        out.append((mt**3*il.x1 + 3*mt*mt*t*c1x + 3*mt*t*t*c2x + t**3*il.x2,
                    mt**3*il.y1 + 3*mt*mt*t*c1y + 3*mt*t*t*c2y + t**3*il.y2))
    return out


def _sg_dist_poly(pt, poly):
    best = 1e18
    for k in range(len(poly) - 1):
        (x1, y1), (x2, y2) = poly[k], poly[k + 1]
        dx, dy = x2 - x1, y2 - y1; l2 = dx*dx + dy*dy
        t = 0.0 if l2 < 1e-12 else max(0.0, min(1.0, ((pt[0]-x1)*dx + (pt[1]-y1)*dy) / l2))
        best = min(best, math.hypot(pt[0] - (x1 + t*dx), pt[1] - (y1 + t*dy)))
    return best


def _sg_nearest_line(pc, loc, tol):
    bi, bd = -1, tol
    for i, il in enumerate(getattr(pc, "internal_lines", [])):
        d = _sg_dist_poly(loc, _sg_line_points(il))
        if d < bd:
            bd, bi = d, i
    return bi


def _sg_snap(pc, loc, tol):
    """Snap to contour points and internal-line end points."""
    cands = [(p.x, p.y) for p in pc.points]
    for il in pc.internal_lines:
        cands += [(il.x1, il.y1), (il.x2, il.y2)]
    best, bd = loc, tol
    for c in cands:
        d = math.hypot(c[0] - loc[0], c[1] - loc[1])
        if d < bd:
            best, bd = c, d
    return (float(best[0]), float(best[1]))


def _sg_inf_intersection(a1, a2, b1, b2):
    """Parameters (s, u) of the intersection of line a1->a2 with line b1->b2."""
    d = (a2[0]-a1[0]) * (b2[1]-b1[1]) - (a2[1]-a1[1]) * (b2[0]-b1[0])
    if abs(d) < 1e-12:
        return None
    s_ = ((b1[0]-a1[0]) * (b2[1]-b1[1]) - (b1[1]-a1[1]) * (b2[0]-b1[0])) / d
    u_ = ((b1[0]-a1[0]) * (a2[1]-a1[1]) - (b1[1]-a1[1]) * (a2[0]-a1[0])) / d
    return s_, u_


def trim_internal_line(pc, il_idx, click_loc):
    """Remove the part of a straight internal line between the intersections around the click.
    Returns a message; the piece is modified only when a trim happens."""
    il = pc.internal_lines[il_idx]
    if getattr(il, "ctrl_x", None) is not None:
        return "Trim Line works on straight lines; convert the curve to a line first."
    a1, a2 = (il.x1, il.y1), (il.x2, il.y2)
    L2 = (a2[0]-a1[0])**2 + (a2[1]-a1[1])**2
    if L2 < 1e-12:
        return "Line has zero length."
    tc = ((click_loc[0]-a1[0])*(a2[0]-a1[0]) + (click_loc[1]-a1[1])*(a2[1]-a1[1])) / L2
    cutters = []
    for j, other in enumerate(pc.internal_lines):
        if j != il_idx:
            pts = _sg_line_points(other)
            cutters += [(pts[k], pts[k + 1]) for k in range(len(pts) - 1)]
    seam = pc.get_seam_coords()
    cutters += [(seam[k], seam[(k + 1) % len(seam)]) for k in range(len(seam))]
    ts = []
    for b1, b2 in cutters:
        r = _sg_inf_intersection(a1, a2, b1, b2)
        if r is None:
            continue
        s_, u_ = r
        if 1e-6 < s_ < 1 - 1e-6 and -1e-9 <= u_ <= 1 + 1e-9:
            ts.append(s_)
    lo = max([t for t in ts if t < tc], default=None)
    hi = min([t for t in ts if t > tc], default=None)
    if lo is None and hi is None:
        return "No intersection on this line - nothing to trim."
    pieces = []
    if lo is not None:
        pieces.append((0.0, lo))
    if hi is not None:
        pieces.append((hi, 1.0))
    new_lines = []
    for t0, t1 in pieces:
        new_lines.append(InternalLine(round(a1[0] + (a2[0]-a1[0])*t0, 3), round(a1[1] + (a2[1]-a1[1])*t0, 3),
                                      round(a1[0] + (a2[0]-a1[0])*t1, 3), round(a1[1] + (a2[1]-a1[1])*t1, 3),
                                      getattr(il, "line_type", "internal")))
    pc.internal_lines[il_idx:il_idx + 1] = new_lines
    return f"Trimmed line into {len(new_lines)} part(s)."


def extend_internal_line(pc, il_idx, which_end, target):
    """Extend end 1 or 2 of a straight internal line to the target (pair of points)."""
    il = pc.internal_lines[il_idx]
    if getattr(il, "ctrl_x", None) is not None:
        return False, "Extend works on straight lines."
    a1, a2 = (il.x1, il.y1), (il.x2, il.y2)
    r = _sg_inf_intersection(a1, a2, target[0], target[1])
    if r is None:
        return False, "Lines are parallel - no intersection."
    s_, u_ = r
    if which_end == 2 and s_ <= 1 + 1e-9:
        return False, "The target is not beyond this end of the line."
    if which_end == 1 and s_ >= -1e-9:
        return False, "The target is not beyond this end of the line."
    ix = a1[0] + (a2[0]-a1[0]) * s_
    iy = a1[1] + (a2[1]-a1[1]) * s_
    if which_end == 2:
        il.x2, il.y2 = round(ix, 3), round(iy, 3)
    else:
        il.x1, il.y1 = round(ix, 3), round(iy, 3)
    note = "" if -1e-6 <= u_ <= 1 + 1e-6 else " (to the extension of the target line)"
    return True, f"Line extended{note}."


def curve_through_point(x1, y1, x2, y2, qx, qy):
    """Cubic control points (c1 == c2) so the curve passes through q at t = 0.5."""
    cx = (qx - 0.125 * (x1 + x2)) / 0.75
    cy = (qy - 0.125 * (y1 + y2)) / 0.75
    return round(cx, 3), round(cy, 3)


def _sg_draft_dialog(mw, dx_mm, dy_mm):
    u = mw.current_unit
    dlg = QDialog(mw); dlg.setWindowTitle("Draft Line (dX/dY)")
    fm = QFormLayout(dlg)
    sx, sy = QDoubleSpinBox(), QDoubleSpinBox()
    for sp in (sx, sy):
        sp.setRange(-100000.0, 100000.0); sp.setDecimals(2); sp.setSuffix(f" {u.value}")
    sx.setValue(round(from_mm(dx_mm, u), 2))
    sy.setValue(round(from_mm(-dy_mm, u), 2))       # dY positive = up (same as point panel)
    fm.addRow("dX:", sx); fm.addRow("dY:", sy)
    bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
    bb.accepted.connect(dlg.accept); bb.rejected.connect(dlg.reject); fm.addRow(bb)
    mw._sg_last_draft_dialog = dlg
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return None
    return to_mm(sx.value(), u), -to_mm(sy.value(), u)


def _draft_tools_event(self, t, ev):
    mw, cv = self.mw, self.cv
    if t == QEvent.Type.KeyPress and hasattr(ev, "key") and ev.key() == Qt.Key.Key_Escape:
        self.set_tool(""); return False
    is_mouse = t in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseMove, QEvent.Type.MouseButtonRelease)
    if not is_mouse:
        return False
    sp = cv.scene_pos_f(ev.position()) if hasattr(cv, "scene_pos_f") else cv.mapToScene(ev.position().toPoint())
    sx, sy = sp.x(), sp.y()
    left = getattr(ev, "button", lambda: None)() == Qt.MouseButton.LeftButton
    tol = _sg_tol(cv, 14.0)
    code = self.active_tool

    if code == "DRAFT_LINE":
        if t == QEvent.Type.MouseMove and self._draft_start is not None:
            pc, (lx, ly) = self._draft_start
            px, py = pc.position
            self.clear_prev(multi=False)
            it = cv.scene.addLine(lx + px, ly + py, sx, sy, QPen(QColor("#D97706"), 0, Qt.PenStyle.DashLine))
            it.setZValue(999); self._prev.append(it)
            return False
        if t == QEvent.Type.MouseButtonPress and left:
            if self._draft_start is None:
                pc = _sg_piece_at(mw, sx, sy)
                if pc is None:
                    return True
                px, py = pc.position
                self._draft_start = (pc, _sg_snap(pc, (sx - px, sy - py), tol))
                mw.statusBar().showMessage("Draft Line: click the end point (or type exact dX / dY next).", 6000)
                return True
            pc, (lx, ly) = self._draft_start
            px, py = pc.position
            ex, ey = _sg_snap(pc, (sx - px, sy - py), tol)
            self.clear_prev(multi=False)
            self._draft_start = None
            res = _sg_draft_dialog(mw, ex - lx, ey - ly)
            if res is None:
                mw.statusBar().showMessage("Draft Line cancelled.", 3000)
                return True
            dx, dy = res
            if math.hypot(dx, dy) < 1e-6:
                mw.statusBar().showMessage("Draft Line: zero length - nothing created.", 4000)
                return True
            mw.undo_stack.push_state("Draft Line", mw.project)
            pc.internal_lines.append(InternalLine(round(lx, 3), round(ly, 3), round(lx + dx, 3), round(ly + dy, 3), "construction"))
            cv.render_project(mw.project)
            mw.statusBar().showMessage(f"Draft Line created: dX={from_mm(dx, mw.current_unit):.2f} dY={from_mm(-dy, mw.current_unit):.2f} {mw.current_unit.value}", 5000)
            return True
        return False

    if code == "CURVE_DRAG":
        if t == QEvent.Type.MouseButtonPress and left:
            pc = _sg_piece_at(mw, sx, sy)
            if pc is None:
                return True
            px, py = pc.position
            loc = (sx - px, sy - py)
            ii = _sg_nearest_line(pc, loc, tol)
            if ii >= 0 and getattr(pc.internal_lines[ii], "ctrl_x", None) is None:
                self._curve_target = (pc, "IL", ii)
                return True
            ei, d, _, _ = find_nearest_edge_info(pc.points, loc)
            if ei >= 0 and d <= tol and pc.points[ei].ctrl_x is None:
                self._curve_target = (pc, "EDGE", ei)
                return True
            mw.statusBar().showMessage("Drag Line to Curve: press on a straight line or edge.", 4000)
            return True
        if self._curve_target is not None and t == QEvent.Type.MouseMove:
            pc, kind, i = self._curve_target
            px, py = pc.position
            if kind == "IL":
                il = pc.internal_lines[i]; a, b = (il.x1, il.y1), (il.x2, il.y2)
            else:
                pa, pb = pc.points[i], pc.points[(i + 1) % len(pc.points)]; a, b = (pa.x, pa.y), (pb.x, pb.y)
            cx, cy = curve_through_point(a[0], a[1], b[0], b[1], sx - px, sy - py)
            from PySide6.QtGui import QPainterPath
            path = QPainterPath(QPointF(a[0] + px, a[1] + py))
            path.cubicTo(QPointF(cx + px, cy + py), QPointF(cx + px, cy + py), QPointF(b[0] + px, b[1] + py))
            self.clear_prev(multi=False)
            it = cv.scene.addPath(path, QPen(QColor("#C026D3"), 0, Qt.PenStyle.DashLine))
            it.setZValue(999); self._prev.append(it)
            return True
        if self._curve_target is not None and t == QEvent.Type.MouseButtonRelease:
            pc, kind, i = self._curve_target
            self._curve_target = None
            self.clear_prev(multi=False)
            px, py = pc.position
            qx, qy = sx - px, sy - py
            if kind == "IL":
                il = pc.internal_lines[i]
                if _sg_dist_poly((qx, qy), [(il.x1, il.y1), (il.x2, il.y2)]) < 0.5:
                    return True
                mw.undo_stack.push_state("Drag Line to Curve", mw.project)
                cx, cy = curve_through_point(il.x1, il.y1, il.x2, il.y2, qx, qy)
                il.ctrl_x, il.ctrl_y, il.ctrl2_x, il.ctrl2_y = cx, cy, cx, cy
            else:
                pa, pb = pc.points[i], pc.points[(i + 1) % len(pc.points)]
                if _sg_dist_poly((qx, qy), [(pa.x, pa.y), (pb.x, pb.y)]) < 0.5:
                    return True
                mw.undo_stack.push_state("Drag Line to Curve", mw.project)
                cx, cy = curve_through_point(pa.x, pa.y, pb.x, pb.y, qx, qy)
                pa.ctrl_x, pa.ctrl_y, pa.ctrl2_x, pa.ctrl2_y = cx, cy, cx, cy
            cv.render_project(mw.project)
            mw.statusBar().showMessage("Line converted to curve.", 3000)
            return True
        return False

    if code == "TRIM_LINE" and t == QEvent.Type.MouseButtonPress and left:
        pc = _sg_piece_at(mw, sx, sy)
        if pc is None:
            return True
        px, py = pc.position
        loc = (sx - px, sy - py)
        ii = _sg_nearest_line(pc, loc, tol)
        if ii < 0:
            mw.statusBar().showMessage("Trim Line: click on an internal line.", 4000)
            return True
        before = __import__("copy").deepcopy(mw.project)
        n0 = [(l.x1, l.y1, l.x2, l.y2) for l in pc.internal_lines]
        msg = trim_internal_line(pc, ii, loc)
        if [(l.x1, l.y1, l.x2, l.y2) for l in pc.internal_lines] != n0:
            mw.undo_stack.push_state("Trim Line", before)
            cv.render_project(mw.project)
        mw.statusBar().showMessage(f"Trim Line: {msg}", 5000)
        return True

    if code == "EXTEND_LINE" and t == QEvent.Type.MouseButtonPress and left:
        pc = _sg_piece_at(mw, sx, sy) if self._extend_il < 0 else self._extend_pc
        if pc is None:
            return True
        px, py = pc.position
        loc = (sx - px, sy - py)
        if self._extend_il < 0:
            ii = _sg_nearest_line(pc, loc, tol)
            if ii < 0:
                mw.statusBar().showMessage("Extend to Line: click near the end of the line to extend.", 4000)
                return True
            il = pc.internal_lines[ii]
            d1 = math.hypot(loc[0] - il.x1, loc[1] - il.y1); d2 = math.hypot(loc[0] - il.x2, loc[1] - il.y2)
            self._extend_il, self._extend_pc, self._extend_end = ii, pc, (1 if d1 < d2 else 2)
            mw.statusBar().showMessage("Extend to Line: now click the line or contour edge to extend to.", 6000)
            return True
        target = None
        jj = _sg_nearest_line(pc, loc, tol)
        if jj >= 0 and jj != self._extend_il:
            tl = pc.internal_lines[jj]
            pts = _sg_line_points(tl)
            k = min(range(len(pts) - 1), key=lambda k: _sg_dist_poly(loc, [pts[k], pts[k + 1]]))
            target = (pts[k], pts[k + 1])
        else:
            ei, d, _, _ = find_nearest_edge_info(pc.points, loc)
            if ei >= 0 and d <= tol:
                pa, pb = pc.points[ei], pc.points[(ei + 1) % len(pc.points)]
                target = ((pa.x, pa.y), (pb.x, pb.y))
        if target is None:
            mw.statusBar().showMessage("Extend to Line: click the target line or edge.", 4000)
            return True
        before = __import__("copy").deepcopy(mw.project)
        ok, msg = extend_internal_line(pc, self._extend_il, self._extend_end, target)
        self._extend_il = -1
        if ok:
            mw.undo_stack.push_state("Extend to Line", before)
            cv.render_project(mw.project)
        mw.statusBar().showMessage(f"Extend to Line: {msg}", 5000)
        return True
    return False


ShapeGen2026Controller._draft_tools_event = _draft_tools_event
