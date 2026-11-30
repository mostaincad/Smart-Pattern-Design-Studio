import math
from PySide6.QtCore import QObject, QEvent, Qt
from PySide6.QtGui import QPen, QColor
from PySide6.QtWidgets import QInputDialog, QMessageBox, QToolBar
from models.project import PatternPiece, PatternPoint, Notch, DrillHole, InternalLine
from core.shape_ops import find_nearest_edge_info, distance_mm
from core.units import to_mm, from_mm

def _add_notch_at_t(piece: PatternPiece, edge_idx: int, t: float, notch_type: str = "slit", depth_mm: float = 6.0, width_mm: float = 3.0):
    pts = list(piece.points)
    n = len(pts)
    if not (0 <= edge_idx < n): return
    ordered = pts[edge_idx:] + pts[:edge_idx]
    it = iter(ordered); a = next(it); b = next(it)
    t = max(0.0, min(1.0, t))
    nx = round(a.x + (b.x - a.x) * t, 2)
    ny = round(a.y + (b.y - a.y) * t, 2)
    piece.notches.append(Notch(x=nx, y=ny, edge_idx=edge_idx, notch_type=notch_type, depth_mm=float(depth_mm), width_mm=float(width_mm)))

class All22GarmentConstructionController(QObject):
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.canvas = main_win.canvas
        self.active_mode = None
        self.pts_buf = list()
        self.preview_items = list()
        self.canvas.viewport().installEventFilter(self)

    def _clear_preview(self):
        for it in self.preview_items:
            try: self.canvas.scene.removeItem(it)
            except Exception: pass
        self.preview_items.clear()

    def _cancel_mode(self):
        self.active_mode = None
        self.pts_buf.clear()
        self._clear_preview()
        kp = getattr(self.mw, "_cursor_uniform_mgr", None)
        if kp: kp.clear_uniform()

    def _ensure_piece(self) -> bool:
        if not getattr(self.mw, "selected_piece", None) and getattr(self.mw.project, "pieces", None):
            self.mw.selected_piece = next(iter(self.mw.project.pieces))
            self.canvas.selected_piece_id = self.mw.selected_piece.id
        return bool(getattr(self.mw, "selected_piece", None))

    def _pick_piece_and_edge(self, scene_pt, max_dist: float = 18.0):
        from canvas.cad_canvas import PieceGraphicsItem
        for it in self.canvas.scene.items():
            if isinstance(it, PieceGraphicsItem):
                px, py = it.piece.position
                ei, dist, proj, t = find_nearest_edge_info(it.piece.points, (scene_pt.x() - px, scene_pt.y() - py))
                if ei >= 0 and dist <= max_dist:
                    self.mw.selected_piece = it.piece
                    self.canvas.selected_piece_id = it.piece.id
                    return it.piece, ei, proj, t
        return None, -1, (0.0, 0.0), 0.0

    def handle_command(self, name: str) -> bool:
        u = self.mw.current_unit.value
        self.pts_buf.clear()
        self._clear_preview()

        mouse_modes = {
            "Create Distance Notch": "DIST_NOTCH",
            "Create Percent Notch": "PCT_NOTCH",
            "Corner Notch": "CORNER_NOTCH",
            "Add Multiple Notches": "MULTI_NOTCH",
            "Delete Notch": "DEL_NOTCH",
            "Add Internal Line": "INT_LINE",
            "Add Drill Hole": "DRILL_HOLE",
            "Create Dart": "DART_3PT",
            "Add Dart": "DART_3PT",
            "Add Pleat (Knife/Box)": "PLEAT_EDGE",
            "Set Fold Line": "FOLD_EDGE",
            "Add Hem Allowance": "HEM_EDGE",
            "Edge Seam Allowance": "EDGE_SA",
        }
        if name in mouse_modes:
            self.active_mode = mouse_modes[name]
            kp = getattr(self.mw, "_cursor_uniform_mgr", None)
            if kp: kp.apply_uniform(name)
            hints = {
                "DIST_NOTCH": "Click directly on the pattern edge where you want to place a Distance Notch.",
                "PCT_NOTCH": "Click on any pattern edge to place a Percent Notch (default 50%).",
                "CORNER_NOTCH": "Click near any corner vertex of the pattern to place a Corner Notch.",
                "MULTI_NOTCH": "Click on any pattern edge to distribute multiple evenly spaced notches.",
                "DEL_NOTCH": "Click near an existing notch on the pattern to delete it.",
                "INT_LINE": "Click start point, then end point inside the pattern piece to draw an internal line.",
                "DRILL_HOLE": "Click inside the pattern piece to place a Drill Hole.",
                "DART_3PT": "Interactive Dart: Click 1st dart leg on boundary -> 2nd dart leg -> 3rd point for Dart Apex depth.",
                "PLEAT_EDGE": "Click on the pattern edge where you want to add a Knife/Box Pleat.",
                "FOLD_EDGE": "Click on the straight edge to set as Center Fold Line.",
                "HEM_EDGE": "Click on the hem edge to set custom Hem Turn-back Allowance.",
                "EDGE_SA": "Click on the specific edge to set custom Seam Allowance.",
            }
            self.mw.statusBar().showMessage(hints.get(self.active_mode, f"Active: {name}"), 10000)
            return True

        if name == "Intersection Notch":
            if not self._ensure_piece(): return True
            p = self.mw.selected_piece
            ils = list(getattr(p, "internal_lines", list()))
            if not ils:
                QMessageBox.information(self.mw, "Intersection Notch", "Draw or create an internal/parallel line touching the boundary first.")
                return True
            self.mw.undo_stack.push_state("Intersection Notch", self.mw.project)
            added = 0
            for il in ils:
                for (ix, iy) in [(il.x1, il.y1), (il.x2, il.y2)]:
                    ei, dist, _, t = find_nearest_edge_info(p.points, (ix, iy))
                    if ei >= 0 and dist <= 5.0:
                        _add_notch_at_t(p, ei, t, "slit", 6.0, 3.0)
                        added += 1
            if added > 0:
                self.canvas.render_project(self.mw.project)
            else:
                QMessageBox.information(self.mw, "Intersection Notch", "No internal line endpoints touch the boundary.")
            return True

        if name == "Uniform Seam Allowance":
            if not self._ensure_piece(): return True
            p = self.mw.selected_piece
            sa_u, ok = QInputDialog.getDouble(self.mw, "Uniform Seam Allowance", f"All-Around Seam Allowance ({u}):", round(from_mm(p.seam_allowance_mm, self.mw.current_unit), 2), 0.0, 200.0, 2)
            if ok:
                self.mw.undo_stack.push_state("Uniform Seam Allowance", self.mw.project)
                p.seam_allowance_mm = round(to_mm(sa_u, self.mw.current_unit), 2)
                if hasattr(p, "edge_sa_overrides"): p.edge_sa_overrides.clear()
                self.canvas.render_project(self.mw.project)
            return True

        return False

    def eventFilter(self, obj, event):
        if not self.active_mode:
            return False
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self._cancel_mode()
            return True

        # Live rubber-band preview for 2-pt / 3-pt mouse tools
        if event.type() == QEvent.Type.MouseMove and self.pts_buf:
            pt = self.canvas.mapToScene(event.position().toPoint())
            self._clear_preview()
            pen = QPen(QColor("#9333EA" if self.active_mode == "DART_3PT" else "#0F766E"), 1.6, Qt.PenStyle.DashLine)
            pen.setCosmetic(True)
            if len(self.pts_buf) == 1:
                p1 = self.pts_buf
                self.preview_items.append(self.canvas.scene.addLine(p1.x(), p1.y(), pt.x(), pt.y(), pen))
            elif len(self.pts_buf) == 2 and self.active_mode == "DART_3PT":
                it = iter(self.pts_buf); p1 = next(it); p2 = next(it)
                self.preview_items.append(self.canvas.scene.addLine(p1.x(), p1.y(), pt.x(), pt.y(), pen))
                self.preview_items.append(self.canvas.scene.addLine(p2.x(), p2.y(), pt.x(), pt.y(), pen))
            return False

        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            pt = self.canvas.mapToScene(event.position().toPoint())
            u = self.mw.current_unit.value

            # 1. Distance Notch on clicked edge
            if self.active_mode == "DIST_NOTCH":
                p, ei, _, t = self._pick_piece_and_edge(pt)
                if not p: return True
                pts = list(p.points); ordered = pts[ei:] + pts[:ei]; it = iter(ordered); a = next(it); b = next(it)
                seg_len = distance_mm((a.x, a.y), (b.x, b.y))
                cur_u = from_mm(seg_len * t, self.mw.current_unit)
                max_u = from_mm(seg_len, self.mw.current_unit)
                d_u, ok = QInputDialog.getDouble(self.mw, "Create Distance Notch", f"Distance from start corner ({u}, max {max_u:.2f}):", round(cur_u, 2), 0.0, max(0.1, max_u), 2)
                if ok:
                    self.mw.undo_stack.push_state("Create Distance Notch", self.mw.project)
                    _add_notch_at_t(p, ei, to_mm(d_u, self.mw.current_unit) / max(1e-4, seg_len), "slit", 6.0, 3.0)
                    self.canvas.render_project(self.mw.project)
                return True

            # 2. Percent Notch on clicked edge
            if self.active_mode == "PCT_NOTCH":
                p, ei, _, t = self._pick_piece_and_edge(pt)
                if not p: return True
                pct, ok = QInputDialog.getDouble(self.mw, "Create Percent Notch", "Percentage along clicked edge (%):", round(t * 100.0, 1), 0.0, 100.0, 1)
                if ok:
                    self.mw.undo_stack.push_state("Create Percent Notch", self.mw.project)
                    _add_notch_at_t(p, ei, pct / 100.0, "v", 6.0, 4.0)
                    self.canvas.render_project(self.mw.project)
                return True

            # 3. Corner Notch at nearest clicked corner
            if self.active_mode == "CORNER_NOTCH":
                from canvas.cad_canvas import PieceGraphicsItem
                for it in self.canvas.scene.items():
                    if isinstance(it, PieceGraphicsItem):
                        px, py = it.piece.position
                        best_i, best_d = -1, 20.0
                        for idx_v, v in enumerate(it.piece.points):
                            d = math.hypot((pt.x() - px) - v.x, (pt.y() - py) - v.y)
                            if d < best_d: best_d, best_i = d, idx_v
                        if best_i >= 0:
                            self.mw.selected_piece = it.piece; self.canvas.selected_piece_id = it.piece.id
                            self.mw.undo_stack.push_state("Corner Notch", self.mw.project)
                            _add_notch_at_t(it.piece, best_i, 0.0, "v", 6.0, 4.0)
                            self.canvas.render_project(self.mw.project)
                            return True
                return True

            # 4. Multiple Notches on clicked edge
            if self.active_mode == "MULTI_NOTCH":
                p, ei, _, _ = self._pick_piece_and_edge(pt)
                if not p: return True
                cnt, ok = QInputDialog.getInt(self.mw, "Add Multiple Notches", "Number of evenly spaced notches on this edge:", 3, 2, 20)
                if ok:
                    self.mw.undo_stack.push_state("Add Multiple Notches", self.mw.project)
                    for k in range(1, cnt + 1):
                        _add_notch_at_t(p, ei, k / float(cnt + 1), "slit", 6.0, 3.0)
                    self.canvas.render_project(self.mw.project)
                return True

            # 5. Delete Notch near mouse click
            if self.active_mode == "DEL_NOTCH":
                from canvas.cad_canvas import PieceGraphicsItem
                for it in self.canvas.scene.items():
                    if isinstance(it, PieceGraphicsItem):
                        px, py = it.piece.position
                        nts = getattr(it.piece, "notches", list())
                        for ni, nt in enumerate(nts):
                            if math.hypot((pt.x() - px) - nt.x, (pt.y() - py) - nt.y) <= 16.0:
                                self.mw.undo_stack.push_state("Delete Notch", self.mw.project)
                                nts.pop(ni)
                                self.canvas.render_project(self.mw.project)
                                return True
                return True

            # 6. Drill Hole at exact mouse click
            if self.active_mode == "DRILL_HOLE":
                from canvas.cad_canvas import PieceGraphicsItem
                for it in self.canvas.items(event.position().toPoint()):
                    if isinstance(it, PieceGraphicsItem):
                        self.mw.selected_piece = it.piece; self.canvas.selected_piece_id = it.piece.id; break
                p = getattr(self.mw, "selected_piece", None)
                if not p: return True
                px, py = p.position
                self.mw.undo_stack.push_state("Add Drill Hole", self.mw.project)
                p.drill_holes.append(DrillHole(round(pt.x() - px, 2), round(pt.y() - py, 2), 3.0))
                self.canvas.render_project(self.mw.project)
                return True

            # 7. Internal Line (2 clicks)
            if self.active_mode == "INT_LINE":
                if not self.pts_buf:
                    from canvas.cad_canvas import PieceGraphicsItem
                    for it in self.canvas.items(event.position().toPoint()):
                        if isinstance(it, PieceGraphicsItem):
                            self.mw.selected_piece = it.piece; self.canvas.selected_piece_id = it.piece.id; break
                    if getattr(self.mw, "selected_piece", None):
                        self.pts_buf.append(pt)
                        self.mw.statusBar().showMessage("Add Internal Line: Click end point.", 8000)
                else:
                    p = self.mw.selected_piece; px, py = p.position
                    p1 = self.pts_buf
                    self.mw.undo_stack.push_state("Add Internal Line", self.mw.project)
                    p.internal_lines.append(InternalLine(round(p1.x() - px, 2), round(p1.y() - py, 2), round(pt.x() - px, 2), round(pt.y() - py, 2), "construction"))
                    self.pts_buf.clear(); self._clear_preview()
                    self.canvas.render_project(self.mw.project)
                return True

            # 8. Interactive 3-Click Dart (Leg 1 -> Leg 2 -> Apex)
            if self.active_mode == "DART_3PT":
                if len(self.pts_buf) == 0:
                    p, ei, proj, _ = self._pick_piece_and_edge(pt)
                    if p:
                        self._dart_edge = ei
                        px, py = p.position
                        from PySide6.QtCore import QPointF
                        self.pts_buf.append(QPointF(proj + px, proj + py))
                        self.mw.statusBar().showMessage("Create Dart: Click SECOND dart leg on the same edge.", 8000)
                elif len(self.pts_buf) == 1:
                    p, ei, proj, _ = self._pick_piece_and_edge(pt)
                    if p and ei == getattr(self, "_dart_edge", -1):
                        px, py = p.position
                        from PySide6.QtCore import QPointF
                        self.pts_buf.append(QPointF(proj + px, proj + py))
                        self.mw.statusBar().showMessage("Create Dart: Now click THIRD point inside piece for Dart Apex.", 8000)
                elif len(self.pts_buf) == 2:
                    p = self.mw.selected_piece; px, py = p.position
                    it = iter(self.pts_buf); l1 = next(it); l2 = next(it)
                    ei = getattr(self, "_dart_edge", -1)
                    if 0 <= ei < len(p.points):
                        self.mw.undo_stack.push_state("Create Dart", self.mw.project)
                        dart_pts = [
                            PatternPoint(round(l1.x() - px, 2), round(l1.y() - py, 2), "corner", True),
                            PatternPoint(round(pt.x() - px, 2), round(pt.y() - py, 2), "corner", True),
                            PatternPoint(round(l2.x() - px, 2), round(l2.y() - py, 2), "corner", True),
                        ]
                        for off, dp in enumerate(dart_pts):
                            p.points.insert(ei + 1 + off, dp)
                        self.pts_buf.clear(); self._clear_preview()
                        self.canvas.render_project(self.mw.project)
                return True

            # 9. Pleat / Fold / Hem / Edge SA on clicked edge
            if self.active_mode in ("PLEAT_EDGE", "FOLD_EDGE", "HEM_EDGE", "EDGE_SA"):
                p, ei, _, _ = self._pick_piece_and_edge(pt)
                if not p: return True
                pts = list(p.points); ordered = pts[ei:] + pts[:ei]; it = iter(ordered); a = next(it); b = next(it)
                if self.active_mode == "FOLD_EDGE":
                    self.mw.undo_stack.push_state("Set Fold Line", self.mw.project)
                    p.fold_edge_idx = ei; p.is_symmetrical_fold = True
                    fl = InternalLine(a.x, a.y, b.x, b.y, "fold"); fl.label = "ON FOLD"
                    p.internal_lines.append(fl); self.canvas.render_project(self.mw.project)
                elif self.active_mode == "PLEAT_EDGE":
                    pw_u, ok = QInputDialog.getDouble(self.mw, "Add Pleat", f"Pleat Allowance Width ({u}):", round(from_mm(30.0, self.mw.current_unit), 2), 0.5, 500.0, 2)
                    if ok:
                        self.mw.undo_stack.push_state("Add Pleat", self.mw.project)
                        ln = distance_mm((a.x, a.y), (b.x, b.y))
                        nx, ny = -(b.y - a.y) / max(1e-4, ln), (b.x - a.x) / max(1e-4, ln)
                        mx, my = (a.x + b.x) / 2.0, (a.y + b.y) / 2.0
                        _add_notch_at_t(p, ei, 0.45, "v", 6.0, 4.0); _add_notch_at_t(p, ei, 0.55, "v", 6.0, 4.0)
                        il = InternalLine(round(mx, 2), round(my, 2), round(mx - nx * 60.0, 2), round(my - ny * 60.0, 2), "pleat")
                        il.label = f"PLEAT {pw_u:.1f}{u}"; p.internal_lines.append(il); self.canvas.render_project(self.mw.project)
                elif self.active_mode in ("HEM_EDGE", "EDGE_SA"):
                    title = "Add Hem Allowance" if self.active_mode == "HEM_EDGE" else "Edge Seam Allowance"
                    def_mm = 25.0 if self.active_mode == "HEM_EDGE" else p.seam_allowance_mm
                    val_u, ok = QInputDialog.getDouble(self.mw, title, f"Allowance ({u}):", round(from_mm(def_mm, self.mw.current_unit), 2), 0.0, 300.0, 2)
                    if ok:
                        self.mw.undo_stack.push_state(title, self.mw.project)
                        if not hasattr(p, "edge_sa_overrides"): p.edge_sa_overrides = dict()
                        p.edge_sa_overrides[ei] = round(to_mm(val_u, self.mw.current_unit), 2)
                        self.canvas.render_project(self.mw.project)
                return True

        return False

def attach_all_22_gc_tools(main_win):
    ctrl = All22GarmentConstructionController(main_win)
    main_win._all_22_gc_ctrl = ctrl
    orig_sub = main_win._on_subtool_triggered
    orig_run = main_win._run_cmd
    main_win._on_subtool_triggered = lambda n: None if ctrl.handle_command(n) else orig_sub(n)
    main_win._run_cmd = lambda n: None if ctrl.handle_command(n) else orig_run(n)
