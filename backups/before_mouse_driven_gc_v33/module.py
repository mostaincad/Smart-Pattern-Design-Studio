import math
from PySide6.QtCore import QObject, QEvent, Qt
from PySide6.QtWidgets import QInputDialog, QMessageBox, QToolBar
from models.project import PatternPiece, PatternPoint, Notch, DrillHole, InternalLine
from core.shape_ops import find_nearest_edge_info, distance_mm
from core.units import to_mm, from_mm

def _edge_list(piece: PatternPiece) -> list:
    pts = list(piece.points)
    n = len(pts)
    out = list()
    for i in range(n):
        ordered = pts[i:] + pts[:i]
        it = iter(ordered)
        a = next(it); b = next(it)
        out.append((i, a, b, distance_mm((a.x, a.y), (b.x, b.y))))
    return out

def _add_notch_at_t(piece: PatternPiece, edge_idx: int, t: float, notch_type: str = "slit", depth_mm: float = 5.0, width_mm: float = 3.0):
    pts = list(piece.points)
    n = len(pts)
    if not (0 <= edge_idx < n): return
    ordered = pts[edge_idx:] + pts[:edge_idx]
    it = iter(ordered); a = next(it); b = next(it)
    t = max(0.0, min(1.0, t))
    nx = round(a.x + (b.x - a.x) * t, 2)
    ny = round(a.y + (b.y - a.y) * t, 2)
    nt = Notch(x=nx, y=ny, edge_idx=edge_idx, notch_type=notch_type, depth_mm=float(depth_mm), width_mm=float(width_mm))
    piece.notches.append(nt)

class All22GarmentConstructionController(QObject):
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.canvas = main_win.canvas
        self.click_mode = None  # "DIST_NOTCH", "PCT_NOTCH", "CORNER_NOTCH", "DRILL_HOLE", "INT_LINE_P1", "INT_LINE_P2"
        self.p1_local = None
        self.canvas.viewport().installEventFilter(self)

    def _ensure_piece(self) -> bool:
        if not getattr(self.mw, "selected_piece", None) and getattr(self.mw.project, "pieces", None):
            self.mw.selected_piece = next(iter(self.mw.project.pieces))
            self.canvas.selected_piece_id = self.mw.selected_piece.id
        return bool(getattr(self.mw, "selected_piece", None))

    def handle_command(self, name: str) -> bool:
        u = self.mw.current_unit.value
        self.click_mode = None
        self.p1_local = None
        self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)

        # 1. Create Distance Notch
        if name == "Create Distance Notch":
            if not self._ensure_piece(): return True
            p = self.mw.selected_piece
            edges = _edge_list(p)
            items = [f"Edge {i+1} ({from_mm(ln, self.mw.current_unit):.2f} {u})" for i, _, _, ln in edges]
            sel, ok = QInputDialog.getItem(self.mw, "Create Distance Notch", "Select Edge:", items, 0, False)
            if not ok: return True
            ei = items.index(sel)
            max_u = from_mm(edges[ei], self.mw.current_unit)
            d_u, ok2 = QInputDialog.getDouble(self.mw, "Create Distance Notch", f"Distance from start vertex ({u}, max {max_u:.2f}):", round(max_u / 2.0, 2), 0.0, max(0.1, max_u), 2)
            if ok2:
                self.mw.undo_stack.push_state("Create Distance Notch", self.mw.project)
                t = to_mm(d_u, self.mw.current_unit) / max(1e-4, edges[ei])
                _add_notch_at_t(p, ei, t, "slit", 6.0, 3.0)
                self.canvas.render_project(self.mw.project)
            return True

        # 2. Create Percent Notch
        if name == "Create Percent Notch":
            if not self._ensure_piece(): return True
            p = self.mw.selected_piece
            edges = _edge_list(p)
            items = [f"Edge {i+1} ({from_mm(ln, self.mw.current_unit):.2f} {u})" for i, _, _, ln in edges]
            sel, ok = QInputDialog.getItem(self.mw, "Create Percent Notch", "Select Edge:", items, 0, False)
            if not ok: return True
            ei = items.index(sel)
            pct, ok2 = QInputDialog.getDouble(self.mw, "Create Percent Notch", "Position along edge (%):", 50.0, 0.0, 100.0, 1)
            if ok2:
                self.mw.undo_stack.push_state("Create Percent Notch", self.mw.project)
                _add_notch_at_t(p, ei, pct / 100.0, "v", 6.0, 4.0)
                self.canvas.render_project(self.mw.project)
            return True

        # 3. Intersection Notch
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
                    ei, dist, proj, t = find_nearest_edge_info(p.points, (ix, iy))
                    if ei >= 0 and dist <= 5.0:
                        _add_notch_at_t(p, ei, t, "slit", 6.0, 3.0)
                        added += 1
            if added == 0:
                QMessageBox.information(self.mw, "Intersection Notch", "No internal line endpoints touch the piece boundary (within 5 mm).")
            else:
                self.canvas.render_project(self.mw.project)
            return True

        # 4. Corner Notch
        if name == "Corner Notch":
            if not self._ensure_piece(): return True
            p = self.mw.selected_piece
            items = [f"Corner #{i+1} ({from_mm(pt.x, self.mw.current_unit):.2f}, {from_mm(pt.y, self.mw.current_unit):.2f} {u})" for i, pt in enumerate(p.points)]
            sel, ok = QInputDialog.getItem(self.mw, "Corner Notch", "Select Corner Point:", items, 0, False)
            if ok:
                ci = items.index(sel)
                self.mw.undo_stack.push_state("Corner Notch", self.mw.project)
                _add_notch_at_t(p, ci, 0.0, "v", 6.0, 4.0)
                self.canvas.render_project(self.mw.project)
            return True

        # 5. Add Multiple Notches
        if name == "Add Multiple Notches":
            if not self._ensure_piece(): return True
            p = self.mw.selected_piece
            edges = _edge_list(p)
            items = [f"Edge {i+1} ({from_mm(ln, self.mw.current_unit):.2f} {u})" for i, _, _, ln in edges]
            sel, ok = QInputDialog.getItem(self.mw, "Add Multiple Notches", "Select Edge:", items, 0, False)
            if not ok: return True
            ei = items.index(sel)
            cnt, ok2 = QInputDialog.getInt(self.mw, "Add Multiple Notches", "Number of evenly spaced notches:", 3, 2, 20)
            if ok2:
                self.mw.undo_stack.push_state("Add Multiple Notches", self.mw.project)
                for k in range(1, cnt + 1):
                    _add_notch_at_t(p, ei, k / float(cnt + 1), "slit", 6.0, 3.0)
                self.canvas.render_project(self.mw.project)
            return True

        # 6. Delete Notch
        if name == "Delete Notch":
            if not self._ensure_piece(): return True
            p = self.mw.selected_piece
            nts = list(getattr(p, "notches", list()))
            if not nts:
                QMessageBox.information(self.mw, "Delete Notch", "No notches on this piece.")
                return True
            items = [f"Notch #{i+1} [{nt.notch_type}] at ({from_mm(nt.x, self.mw.current_unit):.2f}, {from_mm(nt.y, self.mw.current_unit):.2f} {u})" for i, nt in enumerate(nts)]
            items.append("Delete ALL Notches on Piece")
            sel, ok = QInputDialog.getItem(self.mw, "Delete Notch", "Select Notch to Delete:", items, 0, False)
            if ok:
                self.mw.undo_stack.push_state("Delete Notch", self.mw.project)
                if sel == "Delete ALL Notches on Piece":
                    p.notches.clear()
                else:
                    p.notches.pop(items.index(sel))
                self.canvas.render_project(self.mw.project)
            return True

        # 7. Add Internal Line
        if name == "Add Internal Line":
            if not self._ensure_piece(): return True
            self.click_mode = "INT_LINE_P1"
            self.canvas.viewport().setCursor(Qt.CursorShape.CrossCursor)
            self.mw.statusBar().showMessage("Add Internal Line: Click start point inside piece.", 8000)
            return True

        # 8. Add Drill Hole
        if name == "Add Drill Hole":
            if not self._ensure_piece(): return True
            self.click_mode = "DRILL_HOLE"
            self.canvas.viewport().setCursor(Qt.CursorShape.CrossCursor)
            self.mw.statusBar().showMessage("Add Drill Hole: Click inside pattern piece to place drill hole (pocket/dart apex).", 8000)
            return True

        # 9. Add Pleat (Knife/Box)
        if name == "Add Pleat (Knife/Box)":
            if not self._ensure_piece(): return True
            p = self.mw.selected_piece
            edges = _edge_list(p)
            items = [f"Edge {i+1} ({from_mm(ln, self.mw.current_unit):.2f} {u})" for i, _, _, ln in edges]
            sel, ok = QInputDialog.getItem(self.mw, "Add Pleat (Knife / Box)", "Select Edge for Pleat:", items, 0, False)
            if not ok: return True
            ei = items.index(sel)
            pw_u, ok2 = QInputDialog.getDouble(self.mw, "Add Pleat", f"Pleat Allowance Width ({u}):", round(from_mm(30.0, self.mw.current_unit), 2), 0.5, 500.0, 2)
            if ok2:
                self.mw.undo_stack.push_state("Add Pleat", self.mw.project)
                _, a, b, ln = edges[ei]
                dx, dy = b.x - a.x, b.y - a.y
                if ln > 1e-4:
                    ux, uy = dx / ln, dy / ln
                    nx, ny = -uy, ux
                    pw_m = to_mm(pw_u, self.mw.current_unit)
                    mx, my = (a.x + b.x) / 2.0, (a.y + b.y) / 2.0
                    # Add pleat fold notches and internal fold lines
                    _add_notch_at_t(p, ei, 0.45, "v", 6.0, 4.0)
                    _add_notch_at_t(p, ei, 0.55, "v", 6.0, 4.0)
                    il = InternalLine(round(mx, 2), round(my, 2), round(mx - nx * 60.0, 2), round(my - ny * 60.0, 2), "pleat")
                    il.label = f"PLEAT {pw_u:.1f}{u}"
                    p.internal_lines.append(il)
                    self.canvas.render_project(self.mw.project)
            return True

        # 10. Set Fold Line
        if name == "Set Fold Line":
            if not self._ensure_piece(): return True
            p = self.mw.selected_piece
            edges = _edge_list(p)
            items = [f"Edge {i+1} ({from_mm(ln, self.mw.current_unit):.2f} {u})" for i, _, _, ln in edges]
            sel, ok = QInputDialog.getItem(self.mw, "Set Fold Line", "Select Edge as Center Fold Line:", items, 0, False)
            if ok:
                ei = items.index(sel)
                _, a, b, _ = edges[ei]
                self.mw.undo_stack.push_state("Set Fold Line", self.mw.project)
                p.fold_edge_idx = ei
                p.is_symmetrical_fold = True
                fl = InternalLine(a.x, a.y, b.x, b.y, "fold")
                fl.label = "ON FOLD"
                p.internal_lines.append(fl)
                self.canvas.render_project(self.mw.project)
            return True

        # 11. Add Hem Allowance
        if name == "Add Hem Allowance":
            if not self._ensure_piece(): return True
            p = self.mw.selected_piece
            edges = _edge_list(p)
            items = [f"Edge {i+1} ({from_mm(ln, self.mw.current_unit):.2f} {u})" for i, _, _, ln in edges]
            sel, ok = QInputDialog.getItem(self.mw, "Add Hem Allowance", "Select Bottom / Cuff Hem Edge:", items, 0, False)
            if not ok: return True
            ei = items.index(sel)
            hm_u, ok2 = QInputDialog.getDouble(self.mw, "Add Hem Allowance", f"Hem Turn-back Allowance ({u}):", round(from_mm(25.0, self.mw.current_unit), 2), 0.2, 300.0, 2)
            if ok2:
                self.mw.undo_stack.push_state("Add Hem Allowance", self.mw.project)
                if not hasattr(p, "edge_sa_overrides"): p.edge_sa_overrides = dict()
                p.edge_sa_overrides[ei] = round(to_mm(hm_u, self.mw.current_unit), 2)
                self.canvas.render_project(self.mw.project)
            return True

        # 12. Edge Seam Allowance
        if name == "Edge Seam Allowance":
            if not self._ensure_piece(): return True
            p = self.mw.selected_piece
            edges = _edge_list(p)
            items = [f"Edge {i+1} ({from_mm(ln, self.mw.current_unit):.2f} {u})" for i, _, _, ln in edges]
            sel, ok = QInputDialog.getItem(self.mw, "Edge Seam Allowance", "Select Edge:", items, 0, False)
            if not ok: return True
            ei = items.index(sel)
            sa_u, ok2 = QInputDialog.getDouble(self.mw, "Edge Seam Allowance", f"Seam Allowance for Edge {ei+1} ({u}):", round(from_mm(p.seam_allowance_mm, self.mw.current_unit), 2), 0.0, 200.0, 2)
            if ok2:
                self.mw.undo_stack.push_state("Edge Seam Allowance", self.mw.project)
                if not hasattr(p, "edge_sa_overrides"): p.edge_sa_overrides = dict()
                p.edge_sa_overrides[ei] = round(to_mm(sa_u, self.mw.current_unit), 2)
                self.canvas.render_project(self.mw.project)
            return True

        # 13. Uniform Seam Allowance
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
        if not self.click_mode:
            return False
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self.click_mode = None; self.p1_local = None
            self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
            return True
        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            pt = self.canvas.mapToScene(event.position().toPoint())
            p = getattr(self.mw, "selected_piece", None)
            if not p: return False
            px, py = p.position
            lx, ly = round(pt.x() - px, 2), round(pt.y() - py, 2)
            if self.click_mode == "DRILL_HOLE":
                self.mw.undo_stack.push_state("Add Drill Hole", self.mw.project)
                p.drill_holes.append(DrillHole(lx, ly, 3.0))
                self.click_mode = None; self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
                self.canvas.render_project(self.mw.project)
                return True
            if self.click_mode == "INT_LINE_P1":
                self.p1_local = (lx, ly)
                self.click_mode = "INT_LINE_P2"
                self.mw.statusBar().showMessage("Add Internal Line: Click end point inside piece.", 8000)
                return True
            if self.click_mode == "INT_LINE_P2" and self.p1_local is not None:
                self.mw.undo_stack.push_state("Add Internal Line", self.mw.project)
                x1, y1 = self.p1_local
                p.internal_lines.append(InternalLine(x1, y1, lx, ly, "construction"))
                self.click_mode = None; self.p1_local = None
                self.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)
                self.canvas.render_project(self.mw.project)
                return True
        return False

def attach_all_22_gc_tools(main_win):
    ctrl = All22GarmentConstructionController(main_win)
    main_win._all_22_gc_ctrl = ctrl
    orig_sub = main_win._on_subtool_triggered
    orig_run = main_win._run_cmd

    def full_dispatch(name: str, fallback):
        if ctrl.handle_command(name):
            return
        return fallback(name)

    main_win._on_subtool_triggered = lambda n: full_dispatch(n, orig_sub)
    main_win._run_cmd = lambda n: full_dispatch(n, orig_run)
    for tb in main_win.findChildren(QToolBar):
        tb.actionTriggered.connect(lambda act: ctrl.handle_command(act.text()))
