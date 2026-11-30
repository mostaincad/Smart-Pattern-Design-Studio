import math
from PySide6.QtCore import QObject, QEvent, Qt, QRectF, QTimer
from PySide6.QtGui import QPen, QColor, QBrush
from PySide6.QtWidgets import QApplication, QCheckBox, QGroupBox
from Gemini_Audit_Implementation.engines.piece_transform_engine import (
    restrict_move_delta,
    find_magnet_snap_target,
    duplicate_piece_exact,
)

class PieceToolGuiController(QObject):
    """
    Zero-Regression GUI Integration for Gemini Manual Sec 1.4 & 1.5:
    - Adds 'Seam Allowance' Show/Hide toggle to Right-Side Layer Visibility panel (Manual Sec 1.4, p.20)
    - F3 / F4 / F5 / F7 & 10mm / 1mm Arrow Nudge
    - CTRL + Drag Piece: Strict Horizontal or Vertical axis lock
    - ALT + Drag Piece: Visual green magnet rings on all target points & exact point-over-point / 100mm grid snap
    - Left-Drag + Right-Click while dragging: Permanent instant piece duplication preserving grading & curves
    """
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.canvas = main_win.canvas
        self._dragging_piece = None
        self._drag_start_scene = None
        self._drag_orig_pos = None
        self._dup_committed_in_drag = False
        self._magnet_items = list()
        self._install_topmost()
        QTimer.singleShot(500, self._install_topmost)
        QTimer.singleShot(600, self._ensure_seam_allowance_layer_checkbox)
        self._hook_piece_moved_magnet()

    def _hook_piece_moved_magnet(self):
        if getattr(self.canvas, "_magnet_move_hooked", False):
            return
        def _on_piece_moved_snap(piece, new_pos):
            mods = QApplication.keyboardModifiers()
            if mods & Qt.KeyboardModifier.AltModifier:
                px_cur, py_cur = float(piece.position), float(piece.position)
                all_pieces = list(getattr(self.mw.project, "pieces", list()))
                best_shift = None
                best_d = 35.0
                for pt in getattr(piece, "points", list()):
                    cand = (px_cur + float(pt.x), py_cur + float(pt.y))
                    snap_pt = find_magnet_snap_target(
                        cand, all_pieces, exclude_piece_id=piece.id, threshold_mm=35.0, snap_grid_100mm=True
                    )
                    if snap_pt is not None:
                        import math
                        d_s = math.hypot(snap_pt - cand, snap_pt - cand)
                        if d_s < best_d:
                            best_d = d_s
                            best_shift = (snap_pt - cand, snap_pt - cand)
                if best_shift is not None:
                    piece.position = (px_cur + best_shift, py_cur + best_shift)
                    QTimer.singleShot(0, lambda: self.canvas.render_project(self.mw.project))
                    self.mw.statusBar().showMessage("Magnetized point-over-point / grid intersection (ALT)!", 4500)
        if hasattr(self.canvas, "piece_moved"):
            self.canvas.piece_moved.connect(_on_piece_moved_snap)
            self.canvas._magnet_move_hooked = True

    def _install_topmost(self):
        app = QApplication.instance()
        if app is not None:
            app.removeEventFilter(self)
            app.installEventFilter(self)

    def _ensure_seam_allowance_layer_checkbox(self):
        """Guarantees a 'Seam Allowance' Show/Hide checkbox exists in the right-side Layer Visibility dock."""
        rp = getattr(self.mw, "right_panel", None)
        if rp is None or getattr(rp, "_sa_layer_cb_added", False):
            return
        for grp in rp.findChildren(QGroupBox):
            if "layer" in (grp.title() or "").lower():
                existing = [cb.text().lower() for cb in grp.findChildren(QCheckBox)]
                if not any("seam allowance" in t for t in existing):
                    cb_sa = QCheckBox("Seam Allowance")
                    cb_sa.setChecked(self.canvas.layer_visibility.get("seam_allowance", True))
                    def _on_toggle_sa(state):
                        vis = bool(state)
                        self.canvas.layer_visibility["seam_allowance"] = vis
                        self.canvas.render_project(self.mw.project)
                        self.mw.statusBar().showMessage(f"Seam Allowance {'Shown' if vis else 'Hidden'}", 3000)
                    cb_sa.toggled.connect(_on_toggle_sa)
                    if grp.layout() is not None:
                        grp.layout().insertWidget(0, cb_sa)
                rp._sa_layer_cb_added = True
                break

    def _is_neutral_piece_mode(self) -> bool:
        imode = getattr(self.canvas, "interaction_mode", "SELECT") or "SELECT"
        return imode == "SELECT"

    def _clear_magnet_markers(self):
        for it in self._magnet_items:
            try:
                self.canvas.scene.removeItem(it)
            except Exception:
                pass
        self._magnet_items.clear()

    def _show_magnet_markers(self, exclude_id: str = ""):
        self._clear_magnet_markers()
        pen = QPen(QColor("#16A34A"), 1.8)
        pen.setCosmetic(True)
        brush = QBrush(QColor(34, 197, 94, 110))
        for pc in getattr(self.mw.project, "pieces", list()):
            if getattr(pc, "id", None) == exclude_id:
                continue
            px, py = float(pc.position), float(pc.position)
            for pt in getattr(pc, "points", list()):
                gx, gy = px + float(pt.x), py + float(pt.y)
                ring = self.canvas.scene.addEllipse(gx - 7.0, gy - 7.0, 14.0, 14.0, pen, brush)
                ring.setZValue(50.0)
                self._magnet_items.append(ring)

    def _zoom_factor(self, factor: float):
        if hasattr(self.canvas, "scale"):
            self.canvas.scale(factor, factor)

    def _zoom_to_selected(self):
        p = getattr(self.mw, "selected_piece", None)
        if not p or not getattr(p, "points", None):
            return
        px, py = float(p.position), float(p.position)
        xs = [px + float(pt.x) for pt in p.points]
        ys = [py + float(pt.y) for pt in p.points]
        rect = QRectF(min(xs) - 30.0, min(ys) - 30.0, (max(xs) - min(xs)) + 60.0, (max(ys) - min(ys)) + 60.0)
        self.canvas.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)

    def _zoom_to_whole_project(self):
        pieces = list(getattr(self.mw.project, "pieces", list()))
        if not pieces:
            return
        xs, ys = list(), list()
        for p in pieces:
            px, py = float(p.position), float(p.position)
            for pt in getattr(p, "points", list()):
                xs.append(px + float(pt.x))
                ys.append(py + float(pt.y))
        if xs and ys:
            rect = QRectF(min(xs) - 40.0, min(ys) - 40.0, (max(xs) - min(xs)) + 80.0, (max(ys) - min(ys)) + 80.0)
            self.canvas.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)

    def _open_piece_properties_table(self):
        rp = getattr(self.mw, "right_panel", None)
        if rp is not None:
            rp.setVisible(True)
            rp.show()
            rp.raise_()
        if hasattr(self.mw, "_run_cmd"):
            for cmd_candidate in ("Piece Properties Table", "Piece Information Table", "Edit Piece Properties"):
                try:
                    self.mw._run_cmd(cmd_candidate)
                    break
                except Exception:
                    pass

    def _nudge_selected_piece(self, dx: float, dy: float):
        p = getattr(self.mw, "selected_piece", None)
        if not p:
            return
        self.mw.undo_stack.push_state("Nudge Piece", self.mw.project)
        px, py = float(p.position), float(p.position)
        p.position = (px + dx, py + dy)
        self.canvas.render_project(self.mw.project)
        self.mw.statusBar().showMessage(f"Moved piece by ({dx:+.1f} mm, {dy:+.1f} mm)", 2500)

    def eventFilter(self, obj, event):
        etype = event.type()

        # Visual Magnet Markers when ALT key is pressed/released (ShortcutOverride prevents Windows menu-bar focus steal)
        if etype in (QEvent.Type.ShortcutOverride, QEvent.Type.KeyPress) and event.key() == Qt.Key.Key_Alt:
            if getattr(self.canvas, "interaction_mode", "SELECT") == "SELECT":
                if etype == QEvent.Type.ShortcutOverride:
                    event.accept()
                if not self._magnet_items:
                    ex_id = getattr(self._dragging_piece, "id", "") or getattr(getattr(self.mw, "selected_piece", None), "id", "")
                    self._show_magnet_markers(ex_id)
                return True
        elif etype == QEvent.Type.KeyRelease and event.key() == Qt.Key.Key_Alt:
            self._clear_magnet_markers()

        # Shortcuts F3, F4, F5, F7 & Arrow Nudge
        if etype == QEvent.Type.KeyPress:
            key = event.key()
            mods = event.modifiers()
            if key == Qt.Key.Key_F3:
                self._zoom_factor(0.8); return True
            if key == Qt.Key.Key_F4:
                self._zoom_to_selected(); return True
            if key == Qt.Key.Key_F5:
                self._zoom_to_whole_project(); return True
            if key == Qt.Key.Key_F7:
                self._open_piece_properties_table(); return True

            if self._is_neutral_piece_mode() and key in (
                Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down
            ):
                fw = QApplication.focusWidget()
                if fw is None or fw in (self.mw, self.canvas, self.canvas.viewport()):
                    step = 1.0 if (mods & Qt.KeyboardModifier.ControlModifier) else 10.0
                    dx = -step if key == Qt.Key.Key_Left else (step if key == Qt.Key.Key_Right else 0.0)
                    dy = -step if key == Qt.Key.Key_Up else (step if key == Qt.Key.Key_Down else 0.0)
                    self._nudge_selected_piece(dx, dy)
                    return True

        # Mouse interactions on canvas
        if obj in (self.canvas, self.canvas.viewport()) and self._is_neutral_piece_mode():
            if etype == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                pt_sc = self.canvas.mapToScene(event.position().toPoint())
                from canvas.cad_canvas import PieceGraphicsItem
                hit_p = None
                for it in self.canvas.scene.items(pt_sc):
                    if isinstance(it, PieceGraphicsItem):
                        hit_p = it.piece
                        break
                if hit_p is None:
                    hit_p = getattr(self.mw, "selected_piece", None)
                if hit_p is not None:
                    self._dragging_piece = hit_p
                    self._drag_start_scene = pt_sc
                    self._drag_orig_pos = (float(hit_p.position), float(hit_p.position))
                    self._dup_committed_in_drag = False
                    if event.modifiers() & Qt.KeyboardModifier.AltModifier:
                        self._show_magnet_markers(hit_p.id)

            elif etype == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.RightButton:
                if self._dragging_piece is not None and (event.buttons() & Qt.MouseButton.LeftButton):
                    src_p = self._dragging_piece
                    pt_sc = self.canvas.mapToScene(event.position().toPoint())
                    ox, oy = self._drag_orig_pos if self._drag_orig_pos else (float(src_p.position), float(src_p.position))
                    if self._drag_start_scene is not None:
                        dx = float(pt_sc.x()) - float(self._drag_start_scene.x())
                        dy = float(pt_sc.y()) - float(self._drag_start_scene.y())
                    else:
                        dx, dy = 30.0, 30.0
                    # Restore original piece permanently to (ox, oy) and place duplicate at (ox+dx, oy+dy)
                    src_p.position = (ox, oy)
                    self.mw.undo_stack.push_state("Fast Duplicate Piece", self.mw.project)
                    dup = duplicate_piece_exact(src_p, offset_x=dx, offset_y=dy)
                    self.mw.project.pieces.append(dup)
                    self.mw.selected_piece = dup
                    self.canvas.selected_piece_id = dup.id
                    self._dup_committed_in_drag = True
                    self._dragging_piece = None
                    self._clear_magnet_markers()
                    QTimer.singleShot(10, lambda: self.canvas.render_project(self.mw.project))
                    self.mw.statusBar().showMessage(f"Duplicated '{dup.name}' permanently (Left-Drag + Right-Click)!", 4500)
                    return True

            elif etype == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
                self._clear_magnet_markers()
                if self._dup_committed_in_drag:
                    # Prevent QGraphicsItem's deferred mouseRelease from overwriting original piece position
                    self._dup_committed_in_drag = False
                    self._dragging_piece = None
                    QTimer.singleShot(15, lambda: self.canvas.render_project(self.mw.project))
                    return False

                if self._dragging_piece is not None and self._drag_orig_pos is not None:
                    p = self._dragging_piece
                    mods = event.modifiers()
                    ox, oy = self._drag_orig_pos
                    pt_sc = self.canvas.mapToScene(event.position().toPoint())

                    def _apply_release_snap():
                        nx, ny = float(p.position), float(p.position)
                        dx, dy = nx - ox, ny - oy
                        if abs(dx) < 1e-6 and abs(dy) < 1e-6 and self._drag_start_scene is not None:
                            dx = float(pt_sc.x()) - float(self._drag_start_scene.x())
                            dy = float(pt_sc.y()) - float(self._drag_start_scene.y())
                        if abs(dx) > 0.5 or abs(dy) > 0.5:
                            if mods & Qt.KeyboardModifier.ControlModifier:
                                cdx, cdy = restrict_move_delta(dx, dy, True)
                                p.position = (ox + cdx, oy + cdy)
                            if mods & Qt.KeyboardModifier.AltModifier:
                                px_cur, py_cur = float(p.position), float(p.position)
                                all_pieces = list(getattr(self.mw.project, "pieces", list()))
                                best_snap_shift = None
                                best_snap_d = 25.0
                                for pt in getattr(p, "points", list()):
                                    cand = (px_cur + float(pt.x), py_cur + float(pt.y))
                                    snap_pt = find_magnet_snap_target(
                                        cand, all_pieces, exclude_piece_id=p.id, threshold_mm=22.0, snap_grid_100mm=True
                                    )
                                    if snap_pt is not None:
                                        d_s = math.hypot(snap_pt - cand, snap_pt - cand)
                                        if d_s < best_snap_d:
                                            best_snap_d = d_s
                                            best_snap_shift = (snap_pt - cand, snap_pt - cand)
                                if best_snap_shift is not None:
                                    p.position = (px_cur + best_snap_shift, py_cur + best_snap_shift)
                                    self.mw.statusBar().showMessage("Magnetized point-over-point / grid intersection (ALT)!", 4000)
                            self.canvas.render_project(self.mw.project)

                    QTimer.singleShot(15, _apply_release_snap)

                self._dragging_piece = None

        return False

def attach_piece_gui_integration(main_win):
    if getattr(main_win, "_piece_gui_ctrl", None) is None:
        main_win._piece_gui_ctrl = PieceToolGuiController(main_win)
