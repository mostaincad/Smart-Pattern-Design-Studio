import math

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor, QPen
from PySide6.QtWidgets import (
    QMessageBox,
)

from core.shape_ops import find_nearest_edge_info
from models.project import InternalLine, PatternPiece, PatternPoint


def rotate_piece_so_grain_aligns(piece: PatternPiece, target_mode: str = "H") -> None:
    g1, g2 = piece.grainline
    gx1, gy1 = g1
    gx2, gy2 = g2
    dx, dy = gx2 - gx1, gy2 - gy1
    if math.hypot(dx, dy) < 1e-6:
        return
    cur_ang = math.atan2(dy, dx)
    desired_ang = 0.0 if target_mode == "H" else (math.pi / 2.0)
    delta = desired_ang - cur_ang
    cos_a, sin_a = math.cos(delta), math.sin(delta)
    cx = sum(p.x for p in piece.points) / max(1, len(piece.points))
    cy = sum(p.y for p in piece.points) / max(1, len(piece.points))

    def rot_xy(x, y):
        rx, ry = x - cx, y - cy
        return round(cx + rx * cos_a - ry * sin_a, 2), round(cy + rx * sin_a + ry * cos_a, 2)

    for p in piece.points:
        p.x, p.y = rot_xy(p.x, p.y)
        if getattr(p, "in_handle", None):
            p.in_handle = rot_xy(*p.in_handle)
        if getattr(p, "out_handle", None):
            p.out_handle = rot_xy(*p.out_handle)
    piece.grainline = (rot_xy(gx1, gy1), rot_xy(gx2, gy2))
    for il in getattr(piece, "internal_lines", list()):
        il.x1, il.y1 = rot_xy(il.x1, il.y1)
        il.x2, il.y2 = rot_xy(il.x2, il.y2)
    for dh in getattr(piece, "drill_holes", list()):
        dh.x, dh.y = rot_xy(dh.x, dh.y)

def fold_or_unfold_symmetry(piece: PatternPiece) -> bool:
    if piece is None or len(getattr(piece, "points", None) or list()) < 3:
        return False
    ils = getattr(piece, "internal_lines", None)
    if ils is None:
        piece.internal_lines = list()
        ils = piece.internal_lines

    # Case A: Piece is already unfolded and has an internal 'symmetry_fold' axis -> FOLD back to half-piece!
    fold_idx = -1
    for i, il in enumerate(ils):
        if getattr(il, "line_type", "") in ("symmetry_fold", "fold"):
            fold_idx = i
            break

    if fold_idx >= 0:
        fl = ils.pop(fold_idx)
        dx, dy = float(fl.x2) - float(fl.x1), float(fl.y2) - float(fl.y1)
        ln = math.hypot(dx, dy)
        if ln > 1e-6:
            ux, uy = dx / ln, dy / ln
            kept = list()
            for p in piece.points:
                side = (float(p.x) - float(fl.x1)) * uy - (float(p.y) - float(fl.y1)) * ux
                if side <= 0.25:
                    np = PatternPoint(round(float(p.x), 3), round(float(p.y), 3), getattr(p, "point_type", "corner"), bool(getattr(p, "is_grade_point", True)))
                    if getattr(p, "in_handle", None):
                        np.in_handle = tuple(p.in_handle)
                    if getattr(p, "out_handle", None):
                        np.out_handle = tuple(p.out_handle)
                    kept.append(np)
            if len(kept) >= 3:
                piece.points = kept
                # Find the edge lying on the fold line and mark it as symmetry_edge_idx / fold_edge_idx
                best_e = 0
                for ei in range(len(kept)):
                    a, b = kept[ei], kept[(ei + 1) % len(kept)]
                    da = abs((a.x - fl.x1) * uy - (a.y - fl.y1) * ux)
                    db = abs((b.x - fl.x1) * uy - (b.y - fl.y1) * ux)
                    if da <= 0.5 and db <= 0.5:
                        best_e = ei
                        break
                piece.symmetry_edge_idx = best_e
                piece.fold_edge_idx = best_e
                piece.is_symmetrical_fold = True
                return True

    # Case B: Half-piece with symmetry_edge_idx / fold_edge_idx -> UNFOLD into full symmetric piece!
    pts = list(piece.points)
    n = len(pts)
    sym_idx = int(getattr(piece, "symmetry_edge_idx", -1))
    if not (0 <= sym_idx < n):
        sym_idx = int(getattr(piece, "fold_edge_idx", -1))
    if not (0 <= sym_idx < n):
        # Fallback: pick longest straight edge as symmetry axis
        best_i, best_d = 0, -1.0
        for i in range(n):
            d = math.hypot(pts[(i + 1) % n].x - pts[i].x, pts[(i + 1) % n].y - pts[i].y)
            if d > best_d:
                best_d, best_i = d, i
        sym_idx = best_i

    p_a = pts[sym_idx]
    p_b = pts[(sym_idx + 1) % n]
    ax, ay, bx, by = float(p_a.x), float(p_a.y), float(p_b.x), float(p_b.y)
    dx, dy = bx - ax, by - ay
    len_sq = dx * dx + dy * dy
    if len_sq < 1e-9:
        return False

    def _refl(px: float, py: float):
        t = ((px - ax) * dx + (py - ay) * dy) / len_sq
        qx, qy = ax + t * dx, ay + t * dy
        return (round(2.0 * qx - px, 3), round(2.0 * qy - py, 3))

    ordered = [pts[(sym_idx + 1 + k) % n] for k in range(n)]
    interior = ordered[1:-1]
    mirrored = list()
    for pt in reversed(interior):
        rx, ry = _refl(float(pt.x), float(pt.y))
        mp = PatternPoint(rx, ry, getattr(pt, "point_type", "corner"), bool(getattr(pt, "is_grade_point", True)))
        hin = getattr(pt, "in_handle", None)
        hout = getattr(pt, "out_handle", None)
        if hin:
            mp.out_handle = _refl(float(hin[0]), float(hin[1]))
        if hout:
            mp.in_handle = _refl(float(hout[0]), float(hout[1]))
        mirrored.append(mp)

    combined = ordered + mirrored
    cleaned = list()
    for pt in combined:
        if not cleaned or math.hypot(pt.x - cleaned[-1].x, pt.y - cleaned[-1].y) > 0.05:
            cleaned.append(pt)
    if len(cleaned) >= 2 and math.hypot(cleaned[0].x - cleaned[-1].x, cleaned[0].y - cleaned[-1].y) <= 0.05:
        cleaned.pop()

    # Mirror notches, drill holes, and non-fold internal lines across axis
    for n_it in list(getattr(piece, "notches", None) or list()):
        rx, ry = _refl(float(n_it.x), float(n_it.y))
        if math.hypot(rx - float(n_it.x), ry - float(n_it.y)) > 0.5:
            import copy as _cp
            nc = _cp.deepcopy(n_it)
            nc.x, nc.y = rx, ry
            piece.notches.append(nc)

    for d_it in list(getattr(piece, "drill_holes", None) or list()):
        rx, ry = _refl(float(d_it.x), float(d_it.y))
        if math.hypot(rx - float(d_it.x), ry - float(d_it.y)) > 0.5:
            import copy as _cp
            dc = _cp.deepcopy(d_it)
            dc.x, dc.y = rx, ry
            piece.drill_holes.append(dc)

    for il in list(ils):
        if getattr(il, "line_type", "") in ("symmetry_fold", "fold"):
            continue
        rx1, ry1 = _refl(float(il.x1), float(il.y1))
        rx2, ry2 = _refl(float(il.x2), float(il.y2))
        import copy as _cp
        ic = _cp.deepcopy(il)
        ic.x1, ic.y1, ic.x2, ic.y2 = rx1, ry1, rx2, ry2
        ils.append(ic)

    ils.append(InternalLine(ax, ay, bx, by, "symmetry_fold"))
    piece.points = cleaned
    piece.symmetry_edge_idx = -1
    piece.fold_edge_idx = -1
    piece.is_symmetrical_fold = False
    return True

class GeminiExact2026Controller(QObject):
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.canvas = main_win.canvas
        self.tool_mode = None
        self.p1 = None
        self.rb_line = None
        self.canvas.viewport().installEventFilter(self)

    def activate(self, mode_name: str):
        self.tool_mode = mode_name
        self.p1 = None
        self._clear_rb()
        self.canvas.set_mode("SELECT")
        self.canvas.viewport().setCursor(Qt.CursorShape.CrossCursor)
        if mode_name == "GRAIN_CONT":
            self.mw.statusBar().showMessage("Create grain axis: Click FIRST point inside piece, then SECOND point.", 8000)
        elif mode_name == "TEXT_CONT":
            self.mw.statusBar().showMessage("Create text line: Click FIRST point inside piece, then SECOND point.", 8000)
        elif mode_name == "SYM_EDGE":
            self.mw.statusBar().showMessage("Define symmetry axis: Click on the boundary edge you want to mirror/fold.", 8000)

    def _clear_rb(self):
        if self.rb_line is not None:
            try: self.canvas.scene.removeItem(self.rb_line)
            except Exception: pass
            self.rb_line = None

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape and self.tool_mode:
            self.tool_mode = None; self.p1 = None; self._clear_rb()
            self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
            return True

        if self.tool_mode in ("GRAIN_CONT", "TEXT_CONT"):
            if event.type() == QEvent.Type.MouseMove and self.p1 is not None:
                pt = self.canvas.mapToScene(event.position().toPoint())
                self._clear_rb()
                pen = QPen(QColor("#DC2626"), 1.6, Qt.PenStyle.DashLine); pen.setCosmetic(True)
                self.rb_line = self.canvas.scene.addLine(self.p1.x(), self.p1.y(), pt.x(), pt.y(), pen)
                return True
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                pt = self.canvas.mapToScene(event.position().toPoint())
                from canvas.cad_canvas import PieceGraphicsItem
                for it in self.canvas.items(event.position().toPoint()):
                    if isinstance(it, PieceGraphicsItem):
                        self.mw.selected_piece = it.piece; self.canvas.selected_piece_id = it.piece.id; break
                p = getattr(self.mw, "selected_piece", None)
                if not p: return True
                if self.p1 is None:
                    self.p1 = pt; return True
                px, py = p.position
                x1, y1 = round(self.p1.x() - px, 2), round(self.p1.y() - py, 2)
                x2, y2 = round(pt.x() - px, 2), round(pt.y() - py, 2)
                self._clear_rb(); self.p1 = None
                if math.hypot(x2 - x1, y2 - y1) > 2.0:
                    self.mw.undo_stack.push_state("Create Grain/Text", self.mw.project)
                    if self.tool_mode == "GRAIN_CONT":
                        for o in self.mw.project.pieces: o.grain_selected = False
                        p.grainline = ((x1, y1), (x2, y2)); p.grain_selected = True
                    else:
                        il = InternalLine(x1, y1, x2, y2, "text")
                        il.label = f"{p.name} 1X1"
                        p.internal_lines.append(il)
                    self.canvas.render_project(self.mw.project)
                return True

        if self.tool_mode == "SYM_EDGE":
            if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                pt = self.canvas.mapToScene(event.position().toPoint())
                from canvas.cad_canvas import PieceGraphicsItem
                for it in self.canvas.scene.items():
                    if isinstance(it, PieceGraphicsItem):
                        px, py = it.piece.position
                        e_idx, dist, _, _ = find_nearest_edge_info(it.piece.points, (pt.x() - px, pt.y() - py))
                        if e_idx >= 0 and dist <= 22.0:
                            self.mw.selected_piece = it.piece; self.canvas.selected_piece_id = it.piece.id
                            self.mw.undo_stack.push_state("Define Symmetry Axis", self.mw.project)
                            it.piece.symmetry_edge_idx = e_idx
                            self.tool_mode = None; self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
                            self.canvas.render_project(self.mw.project)
                            self.mw.statusBar().showMessage("Blue Symmetry Axis set! Now click 'Unfold Symmetric Piece'.", 6000)
                            return True
                return True
        return False

def attach_gemini_exact_2026(main_win):
    ctrl = GeminiExact2026Controller(main_win)
    main_win._gemini_exact_ctrl = ctrl
    orig_sub = main_win._on_subtool_triggered
    def hooked_subtool(name: str):
        ctrl.tool_mode = None; ctrl._clear_rb(); ctrl.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
        if name == "Create Grain Axis":
            ctrl.activate("GRAIN_CONT"); return
        if name == "Text Line":
            ctrl.activate("TEXT_CONT"); return
        if name == "Define Symmetry Axis":
            ctrl.activate("SYM_EDGE"); return
        if name == "Align Grain H":
            if not main_win.selected_piece and main_win.project.pieces:
                main_win.selected_piece = next(iter(main_win.project.pieces))
            if main_win.selected_piece:
                main_win.undo_stack.push_state("Align Piece & Grain H", main_win.project)
                rotate_piece_so_grain_aligns(main_win.selected_piece, "H")
                main_win.canvas.render_project(main_win.project)
            return
        if name == "Align Grain V":
            if not main_win.selected_piece and main_win.project.pieces:
                main_win.selected_piece = next(iter(main_win.project.pieces))
            if main_win.selected_piece:
                main_win.undo_stack.push_state("Align Piece & Grain V", main_win.project)
                rotate_piece_so_grain_aligns(main_win.selected_piece, "V")
                main_win.canvas.render_project(main_win.project)
            return
        if name == "Unfold Symmetric Piece":
            if not main_win.selected_piece and main_win.project.pieces:
                main_win.selected_piece = next(iter(main_win.project.pieces))
            if main_win.selected_piece:
                main_win.undo_stack.push_state("Unfold Symmetric Piece", main_win.project)
                if fold_or_unfold_symmetry(main_win.selected_piece):
                    main_win.canvas.render_project(main_win.project)
                else:
                    QMessageBox.information(main_win, "Symmetry", "Click 'Define Symmetry Axis' and click a blue boundary edge first.")
            return
        return orig_sub(name)
    main_win._on_subtool_triggered = hooked_subtool

def attach_pro_cad_symmetry(*args, **kwargs):
    pass
