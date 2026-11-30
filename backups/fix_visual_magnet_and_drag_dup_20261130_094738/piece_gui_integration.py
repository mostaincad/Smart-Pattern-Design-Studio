import math
from PySide6.QtCore import QObject, QEvent, Qt, QPointF
from PySide6.QtWidgets import QApplication
from Gemini_Audit_Implementation.engines.piece_transform_engine import (
    restrict_move_delta,
    find_magnet_snap_target,
    duplicate_piece_exact,
)

class PieceToolGuiController(QObject):
    """
    Zero-Regression GUI Integration for Gemini Manual Sec 1.4 & 1.5:
    - F3: Zoom Out
    - F4: Zoom to Selected Piece
    - F5: Zoom to Whole Project
    - F7: Open Piece Properties Table / Focus Properties Dock
    - Arrow Keys (neutral Select mode): 10.0 mm nudge (CTRL + Arrow: 1.0 mm exact nudge)
    - CTRL + Drag Piece: Restrict movement strictly Horizontal or Vertical
    - ALT + Drag Piece: Magnetize piece points/origin to other pieces' graded points or 100 mm grid
    - Left-Drag + Right-Click while dragging: Instant piece duplication preserving grading & curves
    """
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.canvas = main_win.canvas
        self._dragging_piece = None
        self._drag_start_scene = None
        self._drag_orig_pos = None
        app = QApplication.instance()
        if app is not None:
            app.installEventFilter(self)

    def _is_neutral_piece_mode(self) -> bool:
        imode = getattr(self.canvas, "interaction_mode", "SELECT") or "SELECT"
        act_cmd = getattr(self.mw, "active_command", "") or ""
        return imode == "SELECT" and act_cmd in ("", "Select Pattern")

    def _zoom_factor(self, factor: float):
        if hasattr(self.canvas, "scale"):
            self.canvas.scale(factor, factor)

    def _zoom_to_selected(self):
        p = getattr(self.mw, "selected_piece", None)
        if not p or not getattr(p, "points", None):
            return
        px, py = float(p.position[0]), float(p.position[1])
        xs = [px + float(pt.x) for pt in p.points]
        ys = [py + float(pt.y) for pt in p.points]
        from PySide6.QtCore import QRectF
        rect = QRectF(min(xs) - 30.0, min(ys) - 30.0, (max(xs) - min(xs)) + 60.0, (max(ys) - min(ys)) + 60.0)
        self.canvas.fitInView(rect, Qt.AspectRatioMode.KeepAspectRatio)

    def _zoom_to_whole_project(self):
        pieces = list(getattr(self.mw.project, "pieces", list()))
        if not pieces:
            return
        xs, ys = list(), list()
        for p in pieces:
            px, py = float(p.position[0]), float(p.position[1])
            for pt in getattr(p, "points", list()):
                xs.append(px + float(pt.x))
                ys.append(py + float(pt.y))
        if xs and ys:
            from PySide6.QtCore import QRectF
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
        px, py = float(p.position[0]), float(p.position[1])
        p.position = (px + dx, py + dy)
        self.canvas.render_project(self.mw.project)
        self.mw.statusBar().showMessage(f"Moved piece by ({dx:+.1f} mm, {dy:+.1f} mm)", 2500)

    def eventFilter(self, obj, event):
        etype = event.type()

        # 1. Manual Sec 1.4 & 1.5.2 Shortcuts (F3, F4, F5, F7 & Arrow Nudge)
        if etype == QEvent.Type.KeyPress:
            key = event.key()
            mods = event.modifiers()
            if key == Qt.Key.Key_F3:
                self._zoom_factor(0.8)
                return True
            if key == Qt.Key.Key_F4:
                self._zoom_to_selected()
                return True
            if key == Qt.Key.Key_F5:
                self._zoom_to_whole_project()
                return True
            if key == Qt.Key.Key_F7:
                self._open_piece_properties_table()
                return True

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

        # 2. Manual Sec 1.4 (p.18) & 1.5.2-1.5.3: Left-Drag + Right-Click Duplicate / CTRL Axis Lock / ALT Magnet
        if obj in (self.canvas, self.canvas.viewport()) and self._is_neutral_piece_mode():
            if etype == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
                p = getattr(self.mw, "selected_piece", None)
                if p is not None:
                    self._dragging_piece = p
                    self._drag_start_scene = self.canvas.mapToScene(event.position().toPoint())
                    self._drag_orig_pos = (float(p.position[0]), float(p.position[1]))

            elif etype == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.RightButton:
                if self._dragging_piece is not None and (event.buttons() & Qt.MouseButton.LeftButton):
                    # Fast Duplicate while dragging (Manual Page 18)
                    src_p = self._dragging_piece
                    cur_pos = (float(src_p.position[0]), float(src_p.position[1]))
                    if self._drag_orig_pos is not None:
                        src_p.position = self._drag_orig_pos
                    self.mw.undo_stack.push_state("Fast Duplicate Piece", self.mw.project)
                    dup = duplicate_piece_exact(src_p, offset_x=0.0, offset_y=0.0)
                    dup.position = cur_pos
                    self.mw.project.pieces.append(dup)
                    self.mw.selected_piece = dup
                    self.canvas.selected_piece_id = dup.id
                    self._dragging_piece = None
                    self.canvas.render_project(self.mw.project)
                    self.mw.statusBar().showMessage(f"Duplicated piece '{dup.name}' (Left-Drag + Right-Click).", 4000)
                    return True

            elif etype == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
                if self._dragging_piece is not None and self._drag_orig_pos is not None:
                    p = self._dragging_piece
                    mods = event.modifiers()
                    ox, oy = self._drag_orig_pos
                    nx, ny = float(p.position[0]), float(p.position[1])
                    dx, dy = nx - ox, ny - oy

                    if abs(dx) > 1e-6 or abs(dy) > 1e-6:
                        # CTRL -> Horizontal/Vertical axis restriction
                        if mods & Qt.KeyboardModifier.ControlModifier:
                            cdx, cdy = restrict_move_delta(dx, dy, True)
                            p.position = (ox + cdx, oy + cdy)

                        # ALT -> Magnetize piece points/origin onto other pieces' points or 100mm grid
                        if mods & Qt.KeyboardModifier.AltModifier:
                            px_cur, py_cur = float(p.position[0]), float(p.position[1])
                            all_pieces = list(getattr(self.mw.project, "pieces", list()))
                            best_shift = None
                            for pt in getattr(p, "points", list()):
                                cand = (px_cur + float(pt.x), py_cur + float(pt.y))
                                snap_pt = find_magnet_snap_target(
                                    cand, all_pieces, exclude_piece_id=p.id, threshold_mm=12.0, snap_grid_100mm=True
                                )
                                if snap_pt is not None:
                                    best_shift = (snap_pt[0] - cand[0], snap_pt[1] - cand[1])
                                    break
                            if best_shift is not None:
                                p.position = (px_cur + best_shift[0], py_cur + best_shift[1])
                                self.mw.statusBar().showMessage("Magnetized point-over-point / grid intersection (ALT).", 3500)

                        self.canvas.render_project(self.mw.project)

                self._dragging_piece = None
                self._drag_start_scene = None
                self._drag_orig_pos = None

        return False

def attach_piece_gui_integration(main_win):
    if getattr(main_win, "_piece_gui_ctrl", None) is None:
        main_win._piece_gui_ctrl = PieceToolGuiController(main_win)
