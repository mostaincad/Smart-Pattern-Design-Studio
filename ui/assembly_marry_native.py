"""Native Assembly Pieces / Marry Pieces (Measurement & Verification).

2026-12 stage 2. Before this module these two toolbar buttons only worked when the optional
Gemini_Audit_Implementation "Measure & Check" add-on was installed; in the shipped project
they reported "add-on not installed" and did nothing. When the add-on is present it keeps
priority (main.py attaches it and MainWindow routes to it first).

Behaviour (ENGINEERING INTERPRETATION - standard 2D pattern-CAD seam checking, not taken
from Gemini documentation):

* Assembly Pieces - click a seam edge of the fixed piece, then a seam edge of the piece to
  move. The second piece is rotated (rotation_deg) and moved (position) so the two seams lie
  on each other as sewn: the end of edge B meets the start of edge A, the start of B runs
  toward the end of A. Contour geometry is never changed.
* Marry Pieces - same two clicks, but the edges are matched start-to-start in the same
  direction (the two seams are stacked to compare length and notch positions).

Both report the two seam lengths, the difference and the notch positions along each seam,
push one undo entry ("Assembly Pieces" / "Marry Pieces") and leave the tool ready for the
next pair. ESC or another tool cancels.
"""
from __future__ import annotations

import math

from PySide6.QtCore import QEvent, QObject, QPointF, Qt
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import QApplication

from core.units import from_mm

TOOLS = ("Assembly Pieces", "Marry Pieces")


def piece_to_scene(piece, x, y):
    """Local -> scene, exactly as PieceGraphicsItem places it (setPos + setRotation)."""
    a = math.radians(float(getattr(piece, "rotation_deg", 0.0) or 0.0))
    ca, sa = math.cos(a), math.sin(a)
    px, py = piece.position
    return (px + x * ca - y * sa, py + x * sa + y * ca)


def scene_to_piece(piece, sx, sy):
    a = math.radians(float(getattr(piece, "rotation_deg", 0.0) or 0.0))
    ca, sa = math.cos(a), math.sin(a)
    px, py = piece.position
    dx, dy = sx - px, sy - py
    return (dx * ca + dy * sa, -dx * sa + dy * ca)


def edge_polyline(piece, ei):
    """Local polyline of contour edge ei (16 samples for a Bezier edge)."""
    pts = piece.points
    n = len(pts)
    a, b = pts[ei], pts[(ei + 1) % n]
    if getattr(a, "ctrl_x", None) is None:
        return [(a.x, a.y), (b.x, b.y)]
    c1x, c1y = a.ctrl_x, a.ctrl_y
    c2x = a.ctrl2_x if a.ctrl2_x is not None else c1x
    c2y = a.ctrl2_y if a.ctrl2_y is not None else c1y
    out = []
    for s in range(17):
        t = s / 16.0
        mt = 1 - t
        out.append((mt ** 3 * a.x + 3 * mt * mt * t * c1x + 3 * mt * t * t * c2x + t ** 3 * b.x,
                    mt ** 3 * a.y + 3 * mt * mt * t * c1y + 3 * mt * t * t * c2y + t ** 3 * b.y))
    return out


def poly_length(poly):
    return sum(math.hypot(poly[k + 1][0] - poly[k][0], poly[k + 1][1] - poly[k][1]) for k in range(len(poly) - 1))


def _dist_poly(pt, poly):
    best = 1e18
    for k in range(len(poly) - 1):
        (x1, y1), (x2, y2) = poly[k], poly[k + 1]
        dx, dy = x2 - x1, y2 - y1
        l2 = dx * dx + dy * dy
        t = 0.0 if l2 < 1e-12 else max(0.0, min(1.0, ((pt[0] - x1) * dx + (pt[1] - y1) * dy) / l2))
        best = min(best, math.hypot(pt[0] - (x1 + t * dx), pt[1] - (y1 + t * dy)))
    return best


def _pos_along(poly, pt):
    """Distance along the polyline of the projection of pt."""
    run, best_d, best_s = 0.0, 1e18, 0.0
    for k in range(len(poly) - 1):
        (x1, y1), (x2, y2) = poly[k], poly[k + 1]
        dx, dy = x2 - x1, y2 - y1
        l2 = dx * dx + dy * dy
        seg = math.sqrt(l2)
        t = 0.0 if l2 < 1e-12 else max(0.0, min(1.0, ((pt[0] - x1) * dx + (pt[1] - y1) * dy) / l2))
        d = math.hypot(pt[0] - (x1 + t * dx), pt[1] - (y1 + t * dy))
        if d < best_d:
            best_d, best_s = d, run + t * seg
        run += seg
    return best_s, best_d


def notch_positions(piece, ei):
    """Distances (mm) of the notches lying on edge ei, measured from the edge start."""
    poly = edge_polyline(piece, ei)
    out = []
    for nt in getattr(piece, "notches", []) or []:
        s, d = _pos_along(poly, (nt.x, nt.y))
        if d < 0.6:
            out.append(round(s, 2))
    return sorted(out)


def nearest_edge(piece, sx, sy, tol_mm):
    lx, ly = scene_to_piece(piece, sx, sy)
    best, bd = -1, tol_mm
    for ei in range(len(piece.points)):
        d = _dist_poly((lx, ly), edge_polyline(piece, ei))
        if d < bd:
            best, bd = ei, d
    return best


def align_pieces(piece_a, edge_a, piece_b, edge_b, mode="Assembly Pieces"):
    """Set piece_b.rotation_deg / position so its edge lies on edge_a. Returns a report dict."""
    pa = piece_a.points
    pb = piece_b.points
    a0 = piece_to_scene(piece_a, pa[edge_a].x, pa[edge_a].y)
    a1 = piece_to_scene(piece_a, pa[(edge_a + 1) % len(pa)].x, pa[(edge_a + 1) % len(pa)].y)
    b0 = (pb[edge_b].x, pb[edge_b].y)
    b1 = (pb[(edge_b + 1) % len(pb)].x, pb[(edge_b + 1) % len(pb)].y)
    if mode == "Assembly Pieces":
        # sewn: B runs opposite to A, B end on A start
        tgt_from, tgt_to = a1, a0
    else:
        tgt_from, tgt_to = a0, a1
    ang_t = math.atan2(tgt_to[1] - tgt_from[1], tgt_to[0] - tgt_from[0])
    ang_b = math.atan2(b1[1] - b0[1], b1[0] - b0[0])
    rot = math.degrees(ang_t - ang_b)
    rot = (rot + 180.0) % 360.0 - 180.0
    piece_b.rotation_deg = round(rot, 6)
    # place B's edge start on the target start point
    ca, sa = math.cos(math.radians(rot)), math.sin(math.radians(rot))
    rbx, rby = b0[0] * ca - b0[1] * sa, b0[0] * sa + b0[1] * ca
    piece_b.position = (round(tgt_from[0] - rbx, 4), round(tgt_from[1] - rby, 4))
    la = poly_length(edge_polyline(piece_a, edge_a))
    lb = poly_length(edge_polyline(piece_b, edge_b))
    return {
        "mode": mode,
        "len_a": la, "len_b": lb, "diff": lb - la,
        "notches_a": notch_positions(piece_a, edge_a),
        "notches_b": notch_positions(piece_b, edge_b),
    }


class AssemblyMarryController(QObject):
    def __init__(self, mw):
        super().__init__(mw)
        self.mw = mw
        self.cv = mw.canvas
        self.mode = ""
        self.first = None          # (piece, edge_idx)
        self.last_report = None
        self._items = []
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    # lifecycle ------------------------------------------------------------------
    @property
    def active_tool(self):
        return self.mode

    def start(self, name):
        self.cancel()
        self.mode = name
        self.mw.active_command = name
        self.cv.viewport().setCursor(Qt.CursorShape.CrossCursor)
        self.mw.statusBar().showMessage(
            f"{name}: click the seam edge of the FIXED piece, then the seam edge of the piece to move. ESC = cancel.", 8000)

    def cancel(self):
        self.mode = ""
        self.first = None
        self._clear_items()
        try:
            self.cv.viewport().unsetCursor()
        except RuntimeError:
            pass

    def _clear_items(self):
        for it in self._items:
            try:
                if it.scene() is not None:
                    it.scene().removeItem(it)
            except RuntimeError:
                pass
        self._items = []

    def _mark_edge(self, piece, ei, color):
        pen = QPen(QColor(color), 3.0)
        pen.setCosmetic(True)
        poly = [piece_to_scene(piece, x, y) for x, y in edge_polyline(piece, ei)]
        for k in range(len(poly) - 1):
            it = self.cv.scene.addLine(poly[k][0], poly[k][1], poly[k + 1][0], poly[k + 1][1], pen)
            it.setZValue(9500)
            self._items.append(it)

    # events ---------------------------------------------------------------------
    def eventFilter(self, obj, ev):
        if not self.mode:
            return False
        try:
            if obj is not self.cv.viewport():
                return False
        except RuntimeError:
            return False
        t = ev.type()
        if t == QEvent.Type.KeyPress and ev.key() == Qt.Key.Key_Escape:
            lm = getattr(self.mw, "tool_lifecycle", None)
            if lm is not None:
                lm.cancel_active_tool("ESC")
            else:
                self.cancel()
            return True
        if t == QEvent.Type.MouseButtonPress and ev.button() == Qt.MouseButton.LeftButton:
            sp = self.cv.mapToScene(ev.position().toPoint())
            self._click(sp.x(), sp.y())
            return True
        if t in (QEvent.Type.MouseButtonRelease, QEvent.Type.MouseButtonDblClick) and ev.button() == Qt.MouseButton.LeftButton:
            return True
        if t == QEvent.Type.MouseMove and ev.buttons() & Qt.MouseButton.LeftButton:
            return True          # the tool never drags pieces
        return False

    def _click(self, sx, sy):
        from core.app_settings import pick_tolerance_factor   # Editor Settings > Units
        tol = 12.0 * pick_tolerance_factor(self.mw) / max(1e-6, float(getattr(self.cv, "zoom_factor", 1.0) or 1.0))
        hit = None
        for pc in getattr(self.mw.project, "pieces", []):
            ei = nearest_edge(pc, sx, sy, tol)
            if ei >= 0:
                hit = (pc, ei)
                break
        if hit is None:
            self.mw.statusBar().showMessage(f"{self.mode}: click exactly on a seam edge.", 4000)
            return
        if self.first is None:
            self.first = hit
            self._clear_items()
            self._mark_edge(hit[0], hit[1], "#2563EB")
            self.mw.statusBar().showMessage(
                f"{self.mode}: fixed seam = {hit[0].name} edge {hit[1] + 1}. Now click the seam of the piece to move.", 8000)
            return
        pa, ea = self.first
        pb, eb = hit
        if pb is pa:
            self.mw.statusBar().showMessage(f"{self.mode}: choose an edge of a DIFFERENT piece.", 5000)
            return
        self.mw.undo_stack.push_state(self.mode, self.mw.project)
        # the undo snapshot is a deep copy; keep working on the live objects
        rep = align_pieces(pa, ea, pb, eb, self.mode)
        self.last_report = rep
        self.first = None
        self.cv.render_project(self.mw.project)
        self._clear_items()
        self._mark_edge(pa, ea, "#2563EB")
        self._mark_edge(pb, eb, "#E11D48")
        u = self.mw.current_unit
        f = lambda v: f"{from_mm(v, u):.2f}"
        na = ", ".join(f(v) for v in rep["notches_a"]) or "-"
        nb = ", ".join(f(v) for v in rep["notches_b"]) or "-"
        self.mw.statusBar().showMessage(
            f"{self.mode}: {pa.name} seam {f(rep['len_a'])} {u.value} | {pb.name} seam {f(rep['len_b'])} {u.value} | "
            f"difference {f(rep['diff'])} {u.value} | notches A [{na}] B [{nb}]", 15000)


def attach_assembly_marry_native(mw):
    """Attach only when the optional Measure & Check add-on is absent."""
    if hasattr(mw, "_measure_check_ctrl"):
        return None
    ctrl = AssemblyMarryController(mw)
    mw._assembly_native = ctrl
    return ctrl
