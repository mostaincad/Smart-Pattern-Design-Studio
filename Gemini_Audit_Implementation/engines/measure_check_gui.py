import math

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSlider,
    QVBoxLayout,
)

from Gemini_Audit_Implementation.engines.measure_check_engine import (
    assembly_pieces_exact,
    marry_pieces_exact,
    walk_piece_along_edge,
)


class WalkingPiecesDialog(QDialog):
    def __init__(self, main_win, mobile_piece, mobile_seg, fixed_piece, fixed_seg):
        super().__init__(main_win)
        self.mw = main_win
        self.mp = mobile_piece
        self.mseg = mobile_seg
        self.fp = fixed_piece
        self.fseg = fixed_seg
        self._orig_pos = (float(mobile_piece.position[0]), float(mobile_piece.position[1]))
        self.setWindowTitle("Walking Pieces — Sewing Simulation (Gemini X9)")
        self.setWindowFlags(Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint)
        self.setMinimumWidth(360)

        lay = QVBoxLayout(self)
        self.lbl_info = QLabel("Drag slider to walk mobile seam along fixed seam:")
        lay.addWidget(self.lbl_info)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, 100)
        self.slider.setValue(0)
        self.slider.valueChanged.connect(self._on_walk_step)
        lay.addWidget(self.slider)

        btns = QHBoxLayout()
        btn_keep = QPushButton("Keep Position")
        btn_reset = QPushButton("Reset Position & Close")
        btn_keep.clicked.connect(self.accept)
        btn_reset.clicked.connect(self._reset_and_close)
        btns.addWidget(btn_keep)
        btns.addWidget(btn_reset)
        lay.addLayout(btns)
        self._on_walk_step(0)

    def _on_walk_step(self, val: int):
        res = walk_piece_along_edge(self.mp, self.mseg, self.fp, self.fseg, val / 100.0)
        self.lbl_info.setText(
            f"Walk: {val}% | Fixed: {res['fixed_length_mm']:.2f} mm | "
            f"Mobile: {res['mobile_length_mm']:.2f} mm | Ease Diff: {res['diff_mm']:+.2f} mm"
        )
        self.mw.canvas.render_project(self.mw.project)

    def _reset_and_close(self):
        self.mp.position = self._orig_pos
        self.mw.canvas.render_project(self.mw.project)
        self.reject()

class MeasureCheckGuiController(QObject):
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.canvas = main_win.canvas
        self.mode = None
        self.picks = list()
        self.canvas.viewport().installEventFilter(self)

    def start_tool(self, tool_name: str):
        self.mode = tool_name
        self.picks.clear()
        self.canvas.set_mode("CLICK_ACTION")
        if tool_name == "Assembly Pieces":
            self.mw.statusBar().showMessage("Assembly (1/4): Click 1st point on MOBILE piece.", 6000)
        elif tool_name == "Marry Pieces":
            self.mw.statusBar().showMessage("Marry (1/2): Click point on MOBILE piece.", 6000)
        elif tool_name in ("Walking Pieces", "Seam Walk"):
            self.mw.statusBar().showMessage("Walking Pieces (1/2): Click sewing edge on MOBILE piece.", 6000)

    def _nearest_point_or_seg(self, scene_pt):
        from canvas.cad_canvas import PieceGraphicsItem
        from core.shape_ops import project_point_on_segment
        best_pt = (None, -1, 24.0)
        best_seg = (None, -1, 24.0)
        sx, sy = float(scene_pt.x()), float(scene_pt.y())
        for it in self.canvas.scene.items():
            if isinstance(it, PieceGraphicsItem):
                pc = it.piece
                px, py = float(pc.position[0]), float(pc.position[1])
                lx, ly = sx - px, sy - py
                pts = getattr(pc, "points", list())
                n = len(pts)
                for idx, v in enumerate(pts):
                    d = math.hypot(float(v.x) - lx, float(v.y) - ly)
                    if d < best_pt[2]:
                        best_pt = (pc, idx, d)
                    if n >= 2:
                        nxt = pts[(idx + 1) % n]
                        _, ds = project_point_on_segment((lx, ly), (float(v.x), float(v.y)), (float(nxt.x), float(nxt.y)))
                        if ds < best_seg[2]:
                            best_seg = (pc, idx, ds)
        return best_pt, best_seg

    def eventFilter(self, obj, event):
        if not self.mode:
            return False
        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.RightButton:
            self.mode = None
            self.picks.clear()
            self.canvas.set_mode("SELECT")
            self.mw.statusBar().showMessage("Measure & Check tool exited.", 2500)
            return True

        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            pt_sc = self.canvas.mapToScene(event.position().toPoint())
            (p_pt, idx_pt, _), (p_seg, idx_seg, _) = self._nearest_point_or_seg(pt_sc)

            if self.mode == "Marry Pieces" and p_pt is not None:
                self.picks.append((p_pt, idx_pt))
                if len(self.picks) == 1:
                    self.mw.statusBar().showMessage("Marry (2/2): Click target point on FIXED piece.", 6000)
                elif len(self.picks) == 2:
                    (mp, mi), (fp, fi) = self.picks[0], self.picks[1]
                    if mp is not fp:
                        self.mw.undo_stack.push_state("Marry Pieces", self.mw.project)
                        dx, dy = marry_pieces_exact(mp, mi, fp, fi)
                        self.canvas.render_project(self.mw.project)
                        self.mw.statusBar().showMessage(f"Married '{mp.name}' onto '{fp.name}' (dX={dx:.2f}, dY={dy:.2f} mm).", 4500)
                    self.mode = None; self.picks.clear(); self.canvas.set_mode("SELECT")
                return True

            if self.mode == "Assembly Pieces" and p_pt is not None:
                self.picks.append((p_pt, idx_pt))
                step = len(self.picks)
                msgs = {
                    1: "Assembly (2/4): Click 2nd alignment point on MOBILE piece.",
                    2: "Assembly (3/4): Click 1st target point on FIXED piece.",
                    3: "Assembly (4/4): Click 2nd alignment target point on FIXED piece.",
                }
                if step in msgs:
                    self.mw.statusBar().showMessage(msgs[step], 6000)
                elif step == 4:
                    (mp, m1), (_, m2), (fp, f1), (_, f2) = self.picks
                    if mp is not fp and m1 != m2 and f1 != f2:
                        self.mw.undo_stack.push_state("Assembly Pieces", self.mw.project)
                        deg = assembly_pieces_exact(mp, m1, m2, fp, f1, f2)
                        self.canvas.render_project(self.mw.project)
                        self.mw.statusBar().showMessage(f"Assembled '{mp.name}' onto '{fp.name}' (Rotated {deg:+.2f} deg).", 4500)
                    self.mode = None; self.picks.clear(); self.canvas.set_mode("SELECT")
                return True

            if self.mode in ("Walking Pieces", "Seam Walk") and p_seg is not None:
                self.picks.append((p_seg, idx_seg))
                if len(self.picks) == 1:
                    self.mw.statusBar().showMessage("Walking Pieces (2/2): Click sewing edge on FIXED piece.", 6000)
                elif len(self.picks) == 2:
                    (mp, mseg), (fp, fseg) = self.picks[0], self.picks[1]
                    if mp is not fp:
                        self.mw.undo_stack.push_state("Walking Pieces", self.mw.project)
                        dlg = WalkingPiecesDialog(self.mw, mp, mseg, fp, fseg)
                        dlg.show()
                    self.mode = None; self.picks.clear(); self.canvas.set_mode("SELECT")
                return True

        return False

def attach_measure_check_suite(main_win):
    if getattr(main_win, "_measure_check_ctrl", None) is None:
        main_win._measure_check_ctrl = MeasureCheckGuiController(main_win)
