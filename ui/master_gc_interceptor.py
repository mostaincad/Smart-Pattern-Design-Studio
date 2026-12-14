import math

from PySide6.QtCore import QEvent, QObject, QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QInputDialog,
    QLabel,
    QMessageBox,
    QPushButton,
    QToolButton,
)

from core.shape_ops import distance_mm, find_nearest_edge_info
from core.units import from_mm, to_mm
from models.project import DrillHole, InternalLine, Notch, PatternPiece, PatternPoint

BADGE_STYLES = {
    # "Parallel" handled natively by cad_event_fix PARALLEL_DRAG
    # "Edit Parallel" handled natively by cad_event_fix INTERLINE_SELECT
    "Draw Line / Polygon": ("#1D4ED8", "DRAW LINE"),
    "Draw Smooth Curve": ("#7C3AED", "CURVE"),
    "Draw Rectangle": ("#0369A1", "RECTANGLE"),
    "Create Grain Axis": ("#15803D", "GRAIN AXIS"),
    "Align Grain H": ("#15803D", "ALIGN H"),
    "Align Grain V": ("#15803D", "ALIGN V"),
    "Text Line": ("#1E40AF", "TEXT LINE"),
    "Define Symmetry Axis": ("#2563EB", "SYMMETRY"),
    "Unfold Symmetric Piece": ("#2563EB", "UNFOLD"), "Symmetric Piece (Fold)": ("#2563EB", "FOLD / UNFOLD"),
    "Create Distance Notch": ("#B45309", "DIST NOTCH"),
    "Create Percent Notch": ("#B45309", "% NOTCH"),
    "Intersection Notch": ("#B45309", "INT NOTCH"),
    "Corner Notch": ("#B45309", "CORNER NOTCH"),
    "Add Multiple Notches": ("#B45309", "MULTI NOTCH"),
    "Delete Notch": ("#DC2626", "DEL NOTCH"),
    "Add Drill Hole": ("#BE123C", "DRILL HOLE"),
    "Add Internal Line": ("#0F766E", "INT LINE"),
    "Create Dart": ("#9333EA", "CREATE DART"),
    "Add Dart": ("#9333EA", "ADD DART"),
    "Add Pleat (Knife/Box)": ("#C2410C", "PLEAT"),
    "Set Fold Line": ("#1D4ED8", "FOLD LINE"),
    "Add Hem Allowance": ("#0F766E", "HEM ALLOW"),
    "Edge Seam Allowance": ("#0F766E", "EDGE SEAM"),
    "Uniform Seam Allowance": ("#0F766E", "UNIFORM SEAM"),
    "Slash & Spread": ("#7C3AED", "SLASH & SPREAD"),
    "Add Point on Edge": ("#047857", "ADD POINT"),
    "Line -> Curve": ("#0F766E", "TO CURVE"),
    "Curve -> Line": ("#1D4ED8", "TO LINE"),
    "Cut / Split Piece": ("#DC2626", "CUT / SPLIT"),
}

def _make_cross_cursor(hex_col: str) -> QCursor:
    pm = QPixmap(32, 32)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setPen(QPen(QColor("#FFFFFF"), 3.6))
    p.drawLine(3, 16, 29, 16); p.drawLine(16, 3, 16, 29)
    p.setPen(QPen(QColor(hex_col), 2.2))
    p.drawLine(3, 16, 29, 16); p.drawLine(16, 3, 16, 29)
    p.end()
    return QCursor(pm, 16, 16)

def _nd(mw=None) -> float:
    """Notch depth for new notches: Editor Settings > Defaults > Default notch depth
    (2026-12 stage 2; was a fixed 6.0 mm)."""
    from core.app_settings import default_notch_depth_mm
    return default_notch_depth_mm(mw)

def _safe_add_notch(piece: PatternPiece, edge_idx: int, t: float, n_type: str = "SLIT", depth: float = 6.0, width: float = 3.0):
    pts = list(piece.points)
    if not (0 <= edge_idx < len(pts)): return
    ordered = pts[edge_idx:] + pts[:edge_idx]
    it = iter(ordered); a = next(it); b = next(it)
    t = max(0.0, min(1.0, t))
    nx = round(a.x + (b.x - a.x) * t, 2)
    ny = round(a.y + (b.y - a.y) * t, 2)
    nt = Notch(x=nx, y=ny, edge_idx=edge_idx)
    nt.notch_type = str(n_type)
    nt.depth_mm = float(depth)
    nt.width_mm = float(width)
    piece.notches.append(nt)

class SelfContainedGCAndCursorEngine(QObject):
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.canvas = main_win.canvas
        self.active_tool = None
        self.mode = None
        self.pts = list()
        self.rb_items = list()
        self._cursors = dict()

        self.badge = QLabel(self.canvas.viewport())
        self.badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.badge.setVisible(False)
        QApplication.instance().installEventFilter(self)

    def _clear_rb(self):
        for it in self.rb_items:
            try: self.canvas.scene.removeItem(it)
            except Exception: pass
        self.rb_items.clear()

    def _set_badge(self, name: str):
        if name in BADGE_STYLES:
            self.active_tool = name
            col, label = BADGE_STYLES[name]
            if name not in self._cursors:
                self._cursors[name] = _make_cross_cursor(col)
            cur = self._cursors[name]
            self.canvas.setCursor(cur)
            self.canvas.viewport().setCursor(cur)
            self.badge.setText(f" {label} ")
            self.badge.setStyleSheet(f"background:{col}; color:#FFFFFF; font-weight:bold; font-size:10px; border:1.5px solid #FFFFFF; border-radius:4px; padding:2px 6px;")
            self.badge.adjustSize()
            self.badge.setVisible(True)
            self.badge.raise_()
        else:
            self.reset_all()

    def reset_all(self):
        self.active_tool = None
        self.mode = None
        self.pts.clear()
        self._clear_rb()
        self.badge.setVisible(False)
        self.canvas.unsetCursor()
        self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)

    def _ensure_piece(self):
        if not getattr(self.mw, "selected_piece", None) and getattr(self.mw.project, "pieces", None):
            self.mw.selected_piece = next(iter(self.mw.project.pieces))
            self.canvas.selected_piece_id = self.mw.selected_piece.id
        return getattr(self.mw, "selected_piece", None)

    def _pick_edge(self, scene_pt, tol: float = 20.0):
        from canvas.cad_canvas import PieceGraphicsItem
        for it in self.canvas.scene.items():
            if isinstance(it, PieceGraphicsItem):
                px, py = it.piece.position
                ei, dist, d_start, seg_len = find_nearest_edge_info(it.piece.points, (scene_pt.x() - px, scene_pt.y() - py))
                if ei >= 0 and dist <= tol:
                    self.mw.selected_piece = it.piece
                    self.canvas.selected_piece_id = it.piece.id
                    # find_nearest_edge_info returns (edge, distance, distance-from-start,
                    # segment-length). Callers need the projected point and the 0..1 ratio.
                    n_pts = len(it.piece.points)
                    a, b = it.piece.points[ei], it.piece.points[(ei + 1) % n_pts]
                    t = (d_start / seg_len) if seg_len > 1e-9 else 0.0
                    proj = (a.x + (b.x - a.x) * t, a.y + (b.y - a.y) * t)
                    return it.piece, ei, proj, t
        return None, -1, (0.0, 0.0), 0.0

    def activate_tool(self, name: str):
        self.pts.clear()
        self._clear_rb()
        self._set_badge(name)
        u = self.mw.current_unit.value

        mode_map = {
            # "Create Grain Axis": handled by GeminiGrainSymController
            "Text Line": "TEXT_2PT",
            "Create Distance Notch": "DIST_NOTCH",
            "Create Percent Notch": "PCT_NOTCH",
            "Corner Notch": "CORNER_NOTCH",
            "Add Multiple Notches": "MULTI_NOTCH",
            "Delete Notch": "DEL_NOTCH",
            "Add Internal Line": "INT_LINE_2PT",
            "Add Drill Hole": "DRILL_1PT",
            "Create Dart": "DART_3PT",
            "Add Dart": "DART_3PT",
            "Add Pleat (Knife/Box)": "PLEAT_EDGE",
            "Set Fold Line": "FOLD_EDGE",
            "Add Hem Allowance": "HEM_EDGE",
            "Edge Seam Allowance": "EDGE_SA",
            "Define Symmetry Axis": "SYM_2PT",
        }
        if name in ("Align Grain H", "Align Grain V"):
            self.reset_all()
            ctrl = getattr(self.mw, "_grain_sym_ctrl", None)
            if ctrl and hasattr(ctrl, "right_box"):
                ctrl.right_box.align_piece_by_grain("H" if name == "Align Grain H" else "V")
            return

        if name in mode_map:
            self.mode = mode_map[name]
            if name == "Create Grain Axis":
                p = self._ensure_piece()
                ctrl = getattr(self.mw, "_grain_sym_ctrl", None)
                if p and ctrl and hasattr(ctrl, "right_box"):
                    ctrl.right_box.show_grain(p)
            self.mw.statusBar().showMessage(f"[{name}] Active — Click on pattern canvas (Press ESC to exit)", 10000)
            return

        if name == "Intersection Notch":
            p = self._ensure_piece()
            if not p: return
            ils = list(getattr(p, "internal_lines", list()))
            if not ils:
                QMessageBox.information(self.mw, "Intersection Notch", "Draw a parallel or internal line touching the boundary first.")
                return
            self.mw.undo_stack.push_state("Intersection Notch", self.mw.project)
            cnt = 0
            for il in ils:
                for (ix, iy) in [(il.x1, il.y1), (il.x2, il.y2)]:
                    ei, dist, d_start, seg_len = find_nearest_edge_info(p.points, (ix, iy))
                    if ei >= 0 and dist <= 6.0:
                        t = (d_start / seg_len) if seg_len > 1e-9 else 0.0
                        _safe_add_notch(p, ei, t, "SLIT", _nd(self.mw), 3.0); cnt += 1
            if cnt > 0: self.canvas.render_project(self.mw.project)
            else: QMessageBox.information(self.mw, "Intersection Notch", "No internal line endpoints touch the piece boundary.")
            return

        if name == "Uniform Seam Allowance":
            p = self._ensure_piece()
            if not p: return
            sa_u, ok = QInputDialog.getDouble(self.mw, "Uniform Seam Allowance", f"All-Around Seam Allowance ({u}):", round(from_mm(p.seam_allowance_mm, self.mw.current_unit), 2), 0.0, 200.0, 2)
            if ok:
                self.mw.undo_stack.push_state("Uniform Seam Allowance", self.mw.project)
                p.seam_allowance_mm = round(to_mm(sa_u, self.mw.current_unit), 2)
                if hasattr(p, "edge_sa_overrides"): p.edge_sa_overrides.clear()
                self.canvas.render_project(self.mw.project)

                try:
                    from ui.interline_sidebar_addon import InterlineRightBox
                    for box in self.mw.right_panel.findChildren(InterlineRightBox):
                        ils = list(getattr(p, "internal_lines", []))
                        for ii, il in enumerate(ils):
                            if any(k in str(getattr(il, "line_type", "")).lower() for k in ("sym", "fold")):
                                box.show_line(ii)
                                break
                except Exception:
                    pass
            return

        if name == "Slash & Spread":
            p = self._ensure_piece()
            if not p: return
            su, ok = QInputDialog.getDouble(self.mw, "Slash & Spread", f"Hem Spread Width ({u}):", round(from_mm(40.0, self.mw.current_unit), 2), -500.0, 1000.0, 2)
            if ok:
                from Tools.Garment_Construction.sub_tools.Gemini_Batch2_Suite.module import (
                    apply_slash_and_spread,
                )
                self.mw.undo_stack.push_state("Slash & Spread", self.mw.project)
                apply_slash_and_spread(p, to_mm(su, self.mw.current_unit))
                self.canvas.render_project(self.mw.project)
            return

        if name in ("Set Fold Line",):
            p = self._ensure_piece()
            if not p: return
            from Tools.Garment_Construction.symmetry_fold_engine import define_symmetry_axis
            self.mw.undo_stack.push_state("Set Fold Line", self.mw.project)
            if define_symmetry_axis(p):
                p.symmetry_edge_idx = int(getattr(p, "fold_edge_idx", 0))
                self.canvas.render_project(self.mw.project)
                if hasattr(self.mw, "statusBar"):
                    self.mw.statusBar().showMessage("Fold / Symmetry Axis Created", 3000)
            return

        if name in ("Unfold Symmetric Piece", "Symmetric Piece (Fold)", "Symmetric Piece Fold", "Fold / Unfold"):
            p = self._ensure_piece()
            if not p:
                return
            from Tools.Garment_Construction.symmetry_fold_engine import (
                get_symmetry_axis_points as _g_axis,
                unfold_symmetric_piece as _u_sym,
                fold_symmetric_piece as _f_sym,
            )
            def fold_or_unfold_symmetry(pc):
                _, (ax, ay), (bx, by) = _g_axis(pc)
                dx, dy = bx - ax, by - ay
                sides = [dx * (pt.y - ay) - dy * (pt.x - ax) for pt in getattr(pc, "points", [])]
                is_unfolded = any(s > 3.0 for s in sides) and any(s < -3.0 for s in sides)
                return _f_sym(pc) if is_unfolded else _u_sym(pc)
            self.mw.undo_stack.push_state("Fold / Unfold Symmetry", self.mw.project)
            if fold_or_unfold_symmetry(p):
                self.mw.right_panel.set_piece(p)
                self.canvas.render_project(self.mw.project)
                if hasattr(self.mw, "statusBar"):
                    self.mw.statusBar().showMessage("Symmetry Fold / Unfold Applied (Curves Preserved)!", 4000)
            return

    def eventFilter(self, obj, event):
        # 1. Intercept toolbar button clicks safely via QTimer
        if event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton and getattr(self, "_spd_lifecycle_owner", None) is None:
            # When the central ToolLifecycleManager is attached it activates this engine
            # itself (single dispatch); this button hook would otherwise run the tool twice.
            if isinstance(obj, (QToolButton, QPushButton)):
                txt = obj.text().strip()
                if not txt and hasattr(obj, "defaultAction") and obj.defaultAction():
                    txt = obj.defaultAction().text().strip()
                if txt in BADGE_STYLES:
                    QTimer.singleShot(15, lambda t=txt: self.activate_tool(t))
                    return False

# Clean up any leftover canvas rubber-band items on Right-Click or ESC
        if (event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.RightButton) or (event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape):
            self._clear_rb()
            if getattr(self.canvas, "_rb_line", None) is not None:
                try: self.canvas.scene.removeItem(self.canvas._rb_line)
                except Exception: pass
                self.canvas._rb_line = None
            if event.type() == QEvent.Type.KeyPress:
                self.reset_all()

        # 3. Keep custom cursor & floating badge moving on canvas
        vp = self.canvas.viewport()
        if self.active_tool and event.type() == QEvent.Type.MouseMove and (obj is vp or obj is self.canvas):
            cur = self._cursors.get(self.active_tool)
            if cur: vp.setCursor(cur)
            pos = event.position().toPoint() if hasattr(event, "position") else vp.mapFromGlobal(QCursor.pos())
            self.badge.move(pos.x() + 18, pos.y() + 18)
            self.badge.setVisible(True)
            self.badge.raise_()

            if self.pts:
                sc_pt = self.canvas.mapToScene(pos)
                self._clear_rb()
                pen = QPen(QColor("#DC2626"), 1.6, Qt.PenStyle.DashLine); pen.setCosmetic(True)
                p1 = next(iter(self.pts))
                self.rb_items.append(self.canvas.scene.addLine(p1.x(), p1.y(), sc_pt.x(), sc_pt.y(), pen))
                if len(self.pts) == 2:
                    it = iter(self.pts); next(it); p2 = next(it)
                    self.rb_items.append(self.canvas.scene.addLine(p2.x(), p2.y(), sc_pt.x(), sc_pt.y(), pen))
            return False

        # 4. Execute active mouse click action on canvas
        if self.mode and event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton and (obj is vp or obj is self.canvas):
            sc_pt = self.canvas.mapToScene(event.position().toPoint())
            u = self.mw.current_unit.value

            if self.mode in ("GRAIN_2PT", "TEXT_2PT", "INT_LINE_2PT"):
                if not self.pts:
                    from canvas.cad_canvas import PieceGraphicsItem
                    for it in self.canvas.items(event.position().toPoint()):
                        if isinstance(it, PieceGraphicsItem):
                            self.mw.selected_piece = it.piece; self.canvas.selected_piece_id = it.piece.id; break
                    if getattr(self.mw, "selected_piece", None):
                        self.pts.append(sc_pt)
                else:
                    p = self.mw.selected_piece; px, py = p.position; p1 = self.pts[0]
                    x1, y1 = round(p1.x() - px, 2), round(p1.y() - py, 2)
                    x2, y2 = round(sc_pt.x() - px, 2), round(sc_pt.y() - py, 2)
                    self.pts.clear(); self._clear_rb()
                    if math.hypot(x2 - x1, y2 - y1) > 2.0:
                        self.mw.undo_stack.push_state(self.active_tool, self.mw.project)
                        if self.mode == "GRAIN_2PT":
                            for o_pc in getattr(self.mw.project, "pieces", list()):
                                o_pc.grain_selected = False
                            p.grainline = ((x1, y1), (x2, y2))
                            p.grain_selected = True
                            ctrl = getattr(self.mw, "_grain_sym_ctrl", None)
                            if ctrl and hasattr(ctrl, "right_box"):
                                ctrl.right_box.show_grain(p)
                            self.reset_all()
                        elif self.mode == "TEXT_2PT":
                            il = InternalLine(x1, y1, x2, y2, "text")
                            il.label = f"{p.name} 1X1"
                            p.internal_lines.append(il)
                        else:
                            p.internal_lines.append(InternalLine(x1, y1, x2, y2, "construction"))
                        self.canvas.render_project(self.mw.project)
                return True

            if self.mode == "DRILL_1PT":
                from canvas.cad_canvas import PieceGraphicsItem
                for it in self.canvas.items(event.position().toPoint()):
                    if isinstance(it, PieceGraphicsItem):
                        self.mw.selected_piece = it.piece; self.canvas.selected_piece_id = it.piece.id; break
                p = getattr(self.mw, "selected_piece", None)
                if p:
                    px, py = p.position
                    self.mw.undo_stack.push_state("Add Drill Hole", self.mw.project)
                    p.drill_holes.append(DrillHole(round(sc_pt.x() - px, 2), round(sc_pt.y() - py, 2), 3.0))
                    self.canvas.render_project(self.mw.project)
                return True

            if self.mode == "DIST_NOTCH":
                p, ei, _, t = self._pick_edge(sc_pt)
                if p:
                    pts = list(p.points); ordered = pts[ei:] + pts[:ei]; it = iter(ordered); a = next(it); b = next(it)
                    slen = distance_mm((a.x, a.y), (b.x, b.y))
                    max_u = from_mm(slen, self.mw.current_unit)
                    du, ok = QInputDialog.getDouble(self.mw, "Distance Notch", f"Distance from corner ({u}, max {max_u:.2f}):", round(max_u * t, 2), 0.0, max(0.1, max_u), 2)
                    if ok:
                        self.mw.undo_stack.push_state("Distance Notch", self.mw.project)
                        _safe_add_notch(p, ei, to_mm(du, self.mw.current_unit) / max(1e-4, slen), "SLIT", _nd(self.mw), 3.0)
                        self.canvas.render_project(self.mw.project)
                return True

            if self.mode == "PCT_NOTCH":
                p, ei, _, t = self._pick_edge(sc_pt)
                if p:
                    pct, ok = QInputDialog.getDouble(self.mw, "Percent Notch", "Percentage along edge (%):", round(t * 100.0, 1), 0.0, 100.0, 1)
                    if ok:
                        self.mw.undo_stack.push_state("Percent Notch", self.mw.project)
                        _safe_add_notch(p, ei, pct / 100.0, "V", _nd(self.mw), 4.0)
                        self.canvas.render_project(self.mw.project)
                return True

            if self.mode == "CORNER_NOTCH":
                from canvas.cad_canvas import PieceGraphicsItem
                for it in self.canvas.scene.items():
                    if isinstance(it, PieceGraphicsItem):
                        px, py = it.piece.position
                        for vi, v in enumerate(it.piece.points):
                            if math.hypot((sc_pt.x() - px) - v.x, (sc_pt.y() - py) - v.y) <= 22.0:
                                self.mw.undo_stack.push_state("Corner Notch", self.mw.project)
                                _safe_add_notch(it.piece, vi, 0.0, "V", _nd(self.mw), 4.0)
                                self.canvas.render_project(self.mw.project)
                                return True
                return True

            if self.mode == "MULTI_NOTCH":
                p, ei, _, _ = self._pick_edge(sc_pt)
                if p:
                    cnt, ok = QInputDialog.getInt(self.mw, "Multiple Notches", "Number of evenly spaced notches:", 3, 2, 20)
                    if ok:
                        self.mw.undo_stack.push_state("Multiple Notches", self.mw.project)
                        for k in range(1, cnt + 1):
                            _safe_add_notch(p, ei, k / float(cnt + 1), "SLIT", _nd(self.mw), 3.0)
                        self.canvas.render_project(self.mw.project)
                return True

            if self.mode == "DEL_NOTCH":
                from canvas.cad_canvas import PieceGraphicsItem
                for it in self.canvas.scene.items():
                    if isinstance(it, PieceGraphicsItem):
                        px, py = it.piece.position
                        nts = getattr(it.piece, "notches", list())
                        for ni, nt in enumerate(nts):
                            if math.hypot((sc_pt.x() - px) - nt.x, (sc_pt.y() - py) - nt.y) <= 18.0:
                                self.mw.undo_stack.push_state("Delete Notch", self.mw.project)
                                nts.pop(ni); self.canvas.render_project(self.mw.project)
                                return True
                return True

            if self.mode == "DART_3PT":
                if len(self.pts) == 0:
                    p, ei, proj, _ = self._pick_edge(sc_pt)
                    if p:
                        self._dart_ei = ei; px, py = p.position
                        self.pts.append(QPointF(proj[0] + px, proj[1] + py))
                elif len(self.pts) == 1:
                    p, ei, proj, _ = self._pick_edge(sc_pt)
                    if p and ei == getattr(self, "_dart_ei", -1):
                        px, py = p.position
                        self.pts.append(QPointF(proj[0] + px, proj[1] + py))
                elif len(self.pts) == 2:
                    p = self.mw.selected_piece; px, py = p.position
                    it = iter(self.pts); l1 = next(it); l2 = next(it)
                    ei = getattr(self, "_dart_ei", -1)
                    if 0 <= ei < len(p.points):
                        self.mw.undo_stack.push_state("Create Dart", self.mw.project)
                        for off, dp in enumerate([
                            PatternPoint(round(l1.x() - px, 2), round(l1.y() - py, 2), "corner", True),
                            PatternPoint(round(sc_pt.x() - px, 2), round(sc_pt.y() - py, 2), "corner", True),
                            PatternPoint(round(l2.x() - px, 2), round(l2.y() - py, 2), "corner", True)
                        ]):
                            p.points.insert(ei + 1 + off, dp)
                        self.pts.clear(); self._clear_rb(); self.canvas.render_project(self.mw.project)
                return True

            if self.mode == "SYM_2PT":
                from canvas.cad_canvas import PieceGraphicsItem
                for it in self.canvas.scene.items():
                    if isinstance(it, PieceGraphicsItem):
                        px, py = it.piece.position
                        # Snap to nearest vertex if within 18px, otherwise use exact clicked point on/inside piece
                        snap_pt = sc_pt
                        snap_vi = -1
                        best_d = 18.0
                        for vi, v in enumerate(it.piece.points):
                            d = math.hypot((sc_pt.x() - px) - v.x, (sc_pt.y() - py) - v.y)
                            if d < best_d:
                                best_d = d
                                snap_vi = vi
                                snap_pt = QPointF(v.x + px, v.y + py)
                        if snap_vi >= 0 or it.contains(it.mapFromScene(sc_pt)):
                            self.mw.selected_piece = it.piece
                            self.canvas.selected_piece_id = it.piece.id
                            if not self.pts:
                                self._sym_v1 = snap_vi
                                self._sym_p1_local = (round(snap_pt.x() - px, 2), round(snap_pt.y() - py, 2))
                                self.pts.append(snap_pt)
                                self.mw.statusBar().showMessage("Define Symmetry Axis: Select the 2nd point for the symmetry axis.", 8000)
                            else:
                                self.mw.undo_stack.push_state("Create Symmetry Axis", self.mw.project)
                                p1x, p1y = getattr(self, "_sym_p1_local", (0.0, 0.0))
                                p2x, p2y = round(snap_pt.x() - px, 2), round(snap_pt.y() - py, 2)
                                v1 = getattr(self, "_sym_v1", -1)
                                n_pts = len(it.piece.points)
                                edge_idx = -1
                                n_pts = len(it.piece.points)
                                edge_idx = -1
                                if v1 >= 0 and snap_vi >= 0 and v1 != snap_vi:
                                    if (v1 + 1) % n_pts == snap_vi: edge_idx = v1
                                    elif (snap_vi + 1) % n_pts == v1: edge_idx = snap_vi
                                    else:
                                        best_e, best_d = -1, 999.0
                                        for ei in range(n_pts):
                                            ep1, ep2 = it.piece.points[ei], it.piece.points[(ei + 1) % n_pts]
                                            d = min(math.hypot(ep1.x - p1x, ep1.y - p1y) + math.hypot(ep2.x - p2x, ep2.y - p2y), math.hypot(ep1.x - p2x, ep1.y - p2y) + math.hypot(ep2.x - p1x, ep2.y - p1y))
                                            if d < best_d: best_d, best_e = d, ei
                                        if best_d < 25.0: edge_idx = best_e
                                try:
                                    from Tools.Garment_Construction.symmetry_fold_engine import define_symmetry_axis
                                    define_symmetry_axis(it.piece, edge_idx, p1=(p1x, p1y), p2=(p2x, p2y))
                                except Exception: pass
                                it.piece.internal_lines = [il for il in getattr(it.piece, "internal_lines", list()) if getattr(il, "line_type", "") != "symmetry_fold"]
                                fl = InternalLine(p1x, p1y, p2x, p2y, "symmetry_fold")
                                fl.label = "SYMMETRY AXIS"
                                it.piece.internal_lines.append(fl)
                                it.piece.is_symmetrical_fold = True
                                self.pts.clear()
                                self._clear_rb()
                                self.canvas.render_project(self.mw.project)
                                self.mw.statusBar().showMessage("Symmetry Axis Created!", 5000)
                            return True
                return True

            if self.mode in ("PLEAT_EDGE", "FOLD_EDGE", "HEM_EDGE", "EDGE_SA"):
                p, ei, _, _ = self._pick_edge(sc_pt)
                if p:
                    pts = list(p.points); ordered = pts[ei:] + pts[:ei]; it = iter(ordered); a = next(it); b = next(it)
                    if self.mode == "FOLD_EDGE":
                        self.mw.undo_stack.push_state("Set Fold Line", self.mw.project)
                        p.fold_edge_idx = ei; p.is_symmetrical_fold = True
                        fl = InternalLine(a.x, a.y, b.x, b.y, "fold"); fl.label = "ON FOLD"
                        p.internal_lines.append(fl); self.canvas.render_project(self.mw.project)
                    elif self.mode == "PLEAT_EDGE":
                        pw, ok = QInputDialog.getDouble(self.mw, "Add Pleat", f"Pleat Width ({u}):", round(from_mm(30.0, self.mw.current_unit), 2), 0.5, 500.0, 2)
                        if ok:
                            self.mw.undo_stack.push_state("Add Pleat", self.mw.project)
                            ln = distance_mm((a.x, a.y), (b.x, b.y))
                            nx, ny = -(b.y - a.y) / max(1e-4, ln), (b.x - a.x) / max(1e-4, ln)
                            mx, my = (a.x + b.x) / 2.0, (a.y + b.y) / 2.0
                            _safe_add_notch(p, ei, 0.45, "V", _nd(self.mw), 4.0); _safe_add_notch(p, ei, 0.55, "V", _nd(self.mw), 4.0)
                            il = InternalLine(round(mx, 2), round(my, 2), round(mx - nx * 60.0, 2), round(my - ny * 60.0, 2), "pleat")
                            il.label = f"PLEAT {pw:.1f}{u}"; p.internal_lines.append(il); self.canvas.render_project(self.mw.project)
                    else:
                        title = "Add Hem Allowance" if self.mode == "HEM_EDGE" else "Edge Seam Allowance"
                        def_m = 25.0 if self.mode == "HEM_EDGE" else p.seam_allowance_mm
                        vu, ok = QInputDialog.getDouble(self.mw, title, f"Allowance ({u}):", round(from_mm(def_m, self.mw.current_unit), 2), 0.0, 300.0, 2)
                        if ok:
                            self.mw.undo_stack.push_state(title, self.mw.project)
                            if not hasattr(p, "edge_sa_overrides"): p.edge_sa_overrides = dict()
                            # str key: PatternPiece.edge_sa_overrides is dict[str, float] and the
                            # other writers (properties box, _run_cmd) use str(edge); int keys
                            # created duplicate entries for the same edge after save/reopen.
                            p.edge_sa_overrides[str(ei)] = round(to_mm(vu, self.mw.current_unit), 2)
                            self.canvas.render_project(self.mw.project)
                return True

        return False

def attach_master_interceptor(main_win):
    eng = SelfContainedGCAndCursorEngine(main_win)
    main_win._master_gc_interceptor = eng
    cls = type(main_win)
    if not getattr(cls, "_sym_fold_blocked", False):
        cls._sym_fold_blocked = True
        orig_sub = cls._on_subtool_triggered
        orig_run = cls._run_cmd
        # The class-level hook must use the engine of the window it is called on; capturing
        # `eng` (the first window's engine) broke every later MainWindow instance.
        def safe_sub(self, name: str):
            if name in ("Symmetric Piece (Fold)", "Unfold Symmetric Piece"):
                getattr(self, "_master_gc_interceptor", eng).activate_tool("Unfold Symmetric Piece")
                return
            return orig_sub(self, name)
        def safe_run(self, name: str):
            if name in ("Symmetric Piece (Fold)", "Unfold Symmetric Piece"):
                getattr(self, "_master_gc_interceptor", eng).activate_tool("Unfold Symmetric Piece")
                return
            return orig_run(self, name)
        cls._on_subtool_triggered = safe_sub
        cls._run_cmd = safe_run


# === NON-BLOCKING GRAINLINE TO ALL PATTERNS ===
from PySide6.QtWidgets import QDialog, QVBoxLayout, QHBoxLayout, QRadioButton, QCheckBox, QButtonGroup

class GrainlineDirectionDialog(QDialog):
    def __init__(self, parent=None, default_all=True):
        super().__init__(parent)
        self.setWindowTitle("Grainline")
        self.setModal(False)
        lay = QVBoxLayout(self)
        lay.addWidget(QLabel("<b>Please select direction</b>"))
        self.grp = QButtonGroup(self)
        for i, txt in enumerate(["0? (Horizontal)", "90? (Vertical)", "45? (Bias)", "135? (Cross Bias)"]):
            rb = QRadioButton(txt)
            if i == 0: rb.setChecked(True)
            self.grp.addButton(rb, i)
            lay.addWidget(rb)
        self.chk_all = QCheckBox("Check to all pieces")
        self.chk_all.setChecked(bool(default_all))
        lay.addWidget(self.chk_all)
        row = QHBoxLayout()
        btn = QPushButton("Finish")
        btn.clicked.connect(self.accept)
        row.addStretch(1); row.addWidget(btn)
        lay.addLayout(row)

def apply_grainline_to_all_patterns(host, angle_deg=0.0, to_all=True):
    proj = getattr(host, "project", None)
    pieces = list(getattr(proj, "pieces", None) or [])
    if not pieces: return False
    sel = getattr(host, "selected_piece", None)
    targets = pieces if to_all else ([sel] if sel else [pieces[0]])
    if hasattr(host, "undo_stack") and hasattr(host.undo_stack, "push_state"):
        host.undo_stack.push_state("Create Grain Axis to All", proj)
    ux, uy = math.cos(math.radians(angle_deg)), math.sin(math.radians(angle_deg))
    sz = str(getattr(proj, "base_size", None) or getattr(proj, "active_size", None) or "XL")
    for p in targets:
        pts = list(getattr(p, "points", None) or [])
        if not pts: continue
        xs, ys = [pt.x for pt in pts], [pt.y for pt in pts]
        cx, cy = 0.5 * (min(xs) + max(xs)), 0.5 * (min(ys) + max(ys))
        sp = max(24.0, 0.30 * max(max(xs) - min(xs), max(ys) - min(ys)))
        x1, y1 = round(cx - 0.5 * sp * ux, 2), round(cy - 0.5 * sp * uy, 2)
        x2, y2 = round(cx + 0.5 * sp * ux, 2), round(cy + 0.5 * sp * uy, 2)
        p.grainline = ((x1, y1), (x2, y2))
        p.size_label = sz
        ils = [il for il in getattr(p, "internal_lines", []) if getattr(il, "line_type", "") != "grainline"]
        gl = InternalLine(x1, y1, x2, y2, "grainline")
        gl.label = sz
        ils.append(gl)
        p.internal_lines = ils
    if hasattr(host, "canvas") and hasattr(host.canvas, "render_project"):
        host.canvas.render_project(proj)
    return True

def open_grainline_to_all_dialog(host, default_all=True):
    dlg = GrainlineDirectionDialog(host, default_all=default_all)
    angles = {0: 0.0, 1: 90.0, 2: 45.0, 3: 135.0}
    dlg.accepted.connect(lambda: apply_grainline_to_all_patterns(host, angles.get(dlg.grp.checkedId(), 0.0), dlg.chk_all.isChecked()))
    dlg.show()
    host._grainline_dir_dlg = dlg
    return dlg
