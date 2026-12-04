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
                if a2 > 25.0: faces.append((a2*0.5, face))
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
                mw.undo_stack.push_state("Draft Block", mw.project); mw.project.pieces.append(blk); mw.selected_piece = blk; mw.canvas.selected_piece_id = blk.id; mw.canvas.render_project(mw.project)
            return
        tmap = {"Draft Line (dX/dY)": "DRAFT_LINE", "Drag Line to Curve": "CURVE_DRAG", "Trim Line": "TRIM_LINE", "Extend to Line": "EXTEND_LINE", "Build Piece (Extract)": "BUILD_PIECE"}
        if name in tmap:
            self.set_tool(tmap[name])
            mw.statusBar().showMessage(f"{name} [ACTIVE]: Left/Shift+Click parts to select/remove, then Right-Click to name & create pattern!", 6000)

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
        px, py = pc.position; target, shared = flist[0], []
        if len(flist) > 1:
            directed = {}
            for fp in flist:
                a2 = sum(fp[i][0]*fp[(i+1)%len(fp)][1] - fp[(i+1)%len(fp)][0]*fp[i][1] for i in range(len(fp)))
                seq = list(fp) if a2 > 0 else list(reversed(fp))
                for k in range(len(seq)):
                    u, v = (round(seq[k][0], 2), round(seq[k][1], 2)), (round(seq[(k+1)%len(seq)][0], 2), round(seq[(k+1)%len(seq)][1], 2))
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
        dname = "Back" if len(self.mw.project.pieces) == 1 else ("Front" if len(self.mw.project.pieces) == 2 else f"Piece_{len(self.mw.project.pieces)+1}")
        pname, ok = QInputDialog.getText(self.mw, "Build Piece 2026 — New Pattern Name", "Enter Pattern Piece Name:", text=dname)
        if not ok or not pname.strip(): self.set_tool(""); return
        xs, ys = [p[0] for p in target], [p[1] for p in target]
        min_x, min_y, max_x, max_y = min(xs), min(ys), max(xs), max(ys)
        filt = []
        for i, cur in enumerate(target):
            prv, nxt_p = target[(i-1)%len(target)], target[(i+1)%len(target)]
            if filt and math.hypot(cur[0]-filt[-1][0][0], cur[1]-filt[-1][0][1]) < 1.8: continue
            v1x, v1y, v2x, v2y = cur[0]-prv[0], cur[1]-prv[1], nxt_p[0]-cur[0], nxt_p[1]-cur[1]
            l1, l2 = math.hypot(v1x, v1y), math.hypot(v2x, v2y)
            ang = math.degrees(math.acos(max(-1.0, min(1.0, (v1x*v2x+v1y*v2y)/(l1*l2))))) if l1 > 1e-4 and l2 > 1e-4 else 0.0
            if ang >= 2.0 or i == 0: filt.append((cur, ang >= 28.0 or i == 0))
        if len(filt) < 3: filt = [(p, True) for p in target]
        new_pts = [PatternPoint(round(p[0]-min_x, 2), round(p[1]-min_y, 2), "corner" if st else "curve", bool(st)) for p, st in filt]
        def in_poly(xv, yv):
            ins = False
            for k in range(len(target)):
                x1, y1 = target[k]; x2, y2 = target[(k+1)%len(target)]; dx, dy = x2-x1, y2-y1; l2 = dx*dx+dy*dy
                t = 0.0 if l2 <= 1e-8 else max(0.0, min(1.0, ((xv-x1)*dx+(yv-y1)*dy)/l2))
                if math.hypot(xv-(x1+t*dx), yv-(y1+t*dy)) <= 3.0: return True
                if ((y1 > yv) != (y2 > yv)) and (xv < (x2-x1)*(yv-y1)/((y2-y1) or 1e-9)+x1): ins = not ins
            return ins
        ext_ils = []
        for il in getattr(pc, "internal_lines", []):
            mx, my = (il.x1+il.x2)*0.5, (il.y1+il.y2)*0.5
            if (in_poly(il.x1, il.y1) and in_poly(il.x2, il.y2)) or (in_poly(mx, my) and (in_poly(il.x1, il.y1) or in_poly(il.x2, il.y2))):
                ext_ils.append(InternalLine(round(il.x1-min_x, 2), round(il.y1-min_y, 2), round(il.x2-min_x, 2), round(il.y2-min_y, 2), getattr(il, "line_type", "internal"), round(il.ctrl_x-min_x, 2) if il.ctrl_x is not None else None, round(il.ctrl_y-min_y, 2) if il.ctrl_y is not None else None, round(il.ctrl2_x-min_x, 2) if il.ctrl2_x is not None else None, round(il.ctrl2_y-min_y, 2) if il.ctrl2_y is not None else None))
        for u, v in shared:
            if math.hypot(v[0]-u[0], v[1]-u[1]) > 5.0:
                ext_ils.append(InternalLine(round(u[0]-min_x, 2), round(u[1]-min_y, 2), round(v[0]-min_x, 2), round(v[1]-min_y, 2), "internal"))
        wb, hb = max_x - min_x, max_y - min_y
        npc = PatternPiece(id=f"pc_{uuid.uuid4().hex[:8]}", name=pname.strip(), code=f"PC-{len(self.mw.project.pieces)+1:02d}", points=new_pts, internal_lines=ext_ils, seam_allowance_mm=float(getattr(pc, "seam_allowance_mm", 10.0) or 10.0), position=(round(px+min_x, 2), round(py+max_y+45.0, 2)), grainline=((round(wb*0.2, 2), round(hb*0.5, 2)), (round(wb*0.8, 2), round(hb*0.5, 2))))
        self.mw.undo_stack.push_state(f"Build Piece {npc.name}", self.mw.project)
        self.mw.project.pieces.append(npc); self.mw.selected_piece = npc; self.cv.selected_piece_id = npc.id; self.cv.render_project(self.mw.project); self.set_tool("")
        self.mw.statusBar().showMessage(f"Build Piece 2026: Created '{npc.name}' with {len(ext_ils)} internal line(s)!", 5000)
        tmap = {"Draft Line (dX/dY)": "DRAFT_LINE", "Drag Line to Curve": "CURVE_DRAG", "Trim Line": "TRIM_LINE", "Extend to Line": "EXTEND_LINE", "Build Piece (Extract)": "BUILD_PIECE"}
        if name in tmap:
            ctrl.set_tool(tmap[name])
            mw.statusBar().showMessage(f"{name} [ACTIVE]: Left/Shift+Click parts to select/remove, then Right-Click to name & create pattern!", 6000)
            return
        if ctrl.active_tool: ctrl.set_tool("")
        return orig(name)

def attach_shapegen_2026_studio(mw):
    if getattr(mw, "_sg26", None):
        return mw._sg26
    ctrl = ShapeGen2026Controller(mw)
    mw._sg26 = ctrl
    orig = mw._run_cmd
    def _wrap(name):
        if name in ("Draft Block (Rect)", "Draft Line (dX/dY)", "Drag Line to Curve", "Trim Line", "Extend to Line", "Build Piece (Extract)"):
            ctrl._sg_direct_dispatch(name)
            return
        if ctrl.active_tool:
            ctrl.set_tool("")
        return orig(name)
    mw._run_cmd = _wrap
    return ctrl
