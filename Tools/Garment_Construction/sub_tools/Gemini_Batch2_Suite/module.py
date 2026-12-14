import math

from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QInputDialog,
    QLabel,
    QMessageBox,
    QVBoxLayout,
)

from core.shape_ops import distance_mm
from core.units import LengthUnit, from_mm, to_mm
from models.project import PatternPiece, PatternPoint


def create_dart_on_edge(piece: PatternPiece, edge_idx: int, width_mm: float, depth_mm: float) -> bool:
    pts = list(piece.points)
    n = len(pts)
    if edge_idx < 0 or edge_idx >= n or n < 3:
        return False
    ordered = pts[edge_idx:] + pts[:edge_idx]
    it = iter(ordered)
    a = next(it)
    b = next(it)
    dx, dy = b.x - a.x, b.y - a.y
    seg_len = math.hypot(dx, dy)
    if seg_len <= width_mm + 2.0 or depth_mm <= 0.5:
        return False

    ux, uy = dx / seg_len, dy / seg_len
    area = 0.0
    for i in range(n):
        p1, p2 = pts[i], pts[(i + 1) % n]
        area += p1.x * p2.y - p2.x * p1.y
    sign = 1.0 if area > 0 else -1.0
    nx, ny = -uy * sign, ux * sign

    mid_x, mid_y = (a.x + b.x) / 2.0, (a.y + b.y) / 2.0
    half_w = width_mm / 2.0
    dart_pts = [
        PatternPoint(round(mid_x - ux * half_w, 2), round(mid_y - uy * half_w, 2), "corner", True),
        PatternPoint(round(mid_x + nx * depth_mm, 2), round(mid_y + ny * depth_mm, 2), "corner", True),
        PatternPoint(round(mid_x + ux * half_w, 2), round(mid_y + uy * half_w, 2), "corner", True)
    ]
    for off, dp in enumerate(dart_pts):
        piece.points.insert(edge_idx + 1 + off, dp)
    return True

def apply_slash_and_spread(piece: PatternPiece, spread_mm: float) -> bool:
    pts = list(piece.points)
    if len(pts) < 3 or abs(spread_mm) < 0.1:
        return False
    xs = [p.x for p in pts]
    ys = [p.y for p in pts]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    w = max(1.0, max_x - min_x)
    h = max(1.0, max_y - min_y)
    for p in piece.points:
        y_ratio = max(0.0, min(1.0, (p.y - min_y) / h))
        x_ratio = ((p.x - min_x) / w) - 0.5
        p.x = round(p.x + x_ratio * y_ratio * spread_mm, 2)
    return True

def apply_fabric_shrinkage(piece: PatternPiece, x_pct: float, y_pct: float) -> bool:
    pts = list(piece.points)
    if len(pts) < 3:
        return False
    sx = 1.0 + (x_pct / 100.0)
    sy = 1.0 + (y_pct / 100.0)
    if sx <= 0.1 or sy <= 0.1:
        return False
    min_x = min(p.x for p in pts)
    min_y = min(p.y for p in pts)
    for p in piece.points:
        p.x = round(min_x + (p.x - min_x) * sx, 2)
        p.y = round(min_y + (p.y - min_y) * sy, 2)
    g1, g2 = piece.grainline
    piece.grainline = (
        (round(min_x + (g1 - min_x) * sx, 2), round(min_y + (g1 - min_y) * sy, 2)),
        (round(min_x + (g2 - min_x) * sx, 2), round(min_y + (g2 - min_y) * sy, 2))
    )
    piece.h_shrink_pct = round(x_pct, 2)
    piece.v_shrink_pct = round(y_pct, 2)
    return True

def edge_lengths_list(piece: PatternPiece) -> list:
    pts = list(piece.points)
    n = len(pts)
    res = list()
    for i in range(n):
        ordered = pts[i:] + pts[:i]
        it = iter(ordered)
        a = next(it)
        b = next(it)
        res.append(distance_mm((a.x, a.y), (b.x, b.y)))
    return res

class SeamWalkDialog(QDialog):
    def __init__(self, parent, project, unit: LengthUnit):
        super().__init__(parent)
        self.setWindowTitle("Seam Walk Comparison & Ease Check")
        self.resize(440, 250)
        self.project, self.unit = project, unit
        lay = QVBoxLayout(self)
        form = QFormLayout()
        self.p1_cb = QComboBox(); self.e1_cb = QComboBox()
        self.p2_cb = QComboBox(); self.e2_cb = QComboBox()
        for i, p in enumerate(project.pieces):
            self.p1_cb.addItem(f"{p.name} ({p.code})", i)
            self.p2_cb.addItem(f"{p.name} ({p.code})", i)
        if len(project.pieces) > 1:
            self.p2_cb.setCurrentIndex(1)
        self.p1_cb.currentIndexChanged.connect(self._fill_edges1)
        self.p2_cb.currentIndexChanged.connect(self._fill_edges2)
        self.e1_cb.currentIndexChanged.connect(self._calc)
        self.e2_cb.currentIndexChanged.connect(self._calc)
        form.addRow("Piece 1 (Body Seam):", self.p1_cb); form.addRow("Seam Edge 1:", self.e1_cb)
        form.addRow("Piece 2 (Sleeve / Join Seam):", self.p2_cb); form.addRow("Seam Edge 2:", self.e2_cb)
        lay.addLayout(form)
        self.lbl_res = QLabel("Select edges to compare")
        self.lbl_res.setStyleSheet("font-weight: bold; font-size: 13px; color: #0F766E; padding: 8px; background: #F0FDFA; border: 1px solid #99F6E4;")
        lay.addWidget(self.lbl_res)
        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Close); btns.rejected.connect(self.accept); lay.addWidget(btns)
        self._fill_edges1(); self._fill_edges2()

    def _fill_edges1(self):
        self.e1_cb.clear()
        idx = self.p1_cb.currentData()
        if idx is None or idx >= len(self.project.pieces): return
        for ei, ln in enumerate(edge_lengths_list(self.project.pieces[idx])):
            self.e1_cb.addItem(f"Edge #{ei+1} — {from_mm(ln, self.unit):.2f} {self.unit.value}", ln)
        self._calc()

    def _fill_edges2(self):
        self.e2_cb.clear()
        idx = self.p2_cb.currentData()
        if idx is None or idx >= len(self.project.pieces): return
        for ei, ln in enumerate(edge_lengths_list(self.project.pieces[idx])):
            self.e2_cb.addItem(f"Edge #{ei+1} — {from_mm(ln, self.unit):.2f} {self.unit.value}", ln)
        self._calc()

    def _calc(self):
        l1 = self.e1_cb.currentData() or 0.0
        l2 = self.e2_cb.currentData() or 0.0
        u = self.unit.value
        self.lbl_res.setText(f"Seam 1: {from_mm(l1, self.unit):.2f} {u}  |  Seam 2: {from_mm(l2, self.unit):.2f} {u}\nDifference / Ease (Seam 2 - Seam 1): {from_mm(l2 - l1, self.unit):+.2f} {u}")

def _ensure_selected_piece(main_win) -> bool:
    if not getattr(main_win, "selected_piece", None) and getattr(main_win.project, "pieces", None):
        main_win.selected_piece = next(iter(main_win.project.pieces))
        main_win.canvas.selected_piece_id = main_win.selected_piece.id
    return bool(getattr(main_win, "selected_piece", None))

def attach_gemini_batch2(main_win):
    orig_run = main_win._run_cmd

    def unified_dispatch(name: str, fallback_fn):
        u = main_win.current_unit.value
        g_ctrl = getattr(main_win, "_gemini_exact_ctrl", None)
        s_ctrl = getattr(main_win, "_geom_seg_ctrl", None)

        if name == "Create Grain Axis" and g_ctrl:
            g_ctrl.activate("GRAIN_CONT"); return
        if name == "Text Line" and g_ctrl:
            g_ctrl.activate("TEXT_CONT"); return
        if name == "Define Symmetry Axis":
            if s_ctrl: s_ctrl.start_symmetrize_2pt()
            elif g_ctrl: g_ctrl.activate("SYM_EDGE")
            return
        if name == "Unfold Symmetric Piece":
            if not _ensure_selected_piece(main_win): return
            from Tools.Garment_Construction.sub_tools.Gemini_Grain_Text_Suite.module import (
                fold_or_unfold_symmetry,
            )
            main_win.undo_stack.push_state("Fold / Unfold Symmetry", main_win.project)
            if fold_or_unfold_symmetry(main_win.selected_piece):
                main_win.canvas.render_project(main_win.project)
            else:
                from Tools.Garment_Construction.symmetry_fold_engine import unfold_symmetric_piece as _u, fold_symmetric_piece as _f; (_f(main_win.selected_piece) or _u(main_win.selected_piece)) and main_win.canvas.render_project(main_win.project)
            return
        if name == "Align Grain H":
            if not _ensure_selected_piece(main_win): return
            from Tools.Garment_Construction.sub_tools.Gemini_Grain_Text_Suite.module import (
                rotate_piece_so_grain_aligns,
            )
            main_win.undo_stack.push_state("Align Piece & Grain H", main_win.project)
            rotate_piece_so_grain_aligns(main_win.selected_piece, "H")
            main_win.canvas.render_project(main_win.project); return
        if name == "Align Grain V":
            if not _ensure_selected_piece(main_win): return
            from Tools.Garment_Construction.sub_tools.Gemini_Grain_Text_Suite.module import (
                rotate_piece_so_grain_aligns,
            )
            main_win.undo_stack.push_state("Align Piece & Grain V", main_win.project)
            rotate_piece_so_grain_aligns(main_win.selected_piece, "V")
            main_win.canvas.render_project(main_win.project); return
        if name in ("Create Dart", "Add Dart"):
            if not _ensure_selected_piece(main_win): return
            p = main_win.selected_piece
            lens = edge_lengths_list(p)
            items = [f"Edge {i+1}: {from_mm(l, main_win.current_unit):.2f} {u}" for i, l in enumerate(lens)]
            sel, ok = QInputDialog.getItem(main_win, "Create Dart", "Select Boundary Edge for Dart:", items, 0, False)
            if not ok: return
            e_idx = items.index(sel)
            w_u, ok1 = QInputDialog.getDouble(main_win, "Create Dart", f"Dart Intake Width ({u}):", round(from_mm(20.0, main_win.current_unit), 2), 0.2, 500.0, 2)
            if not ok1: return
            d_u, ok2 = QInputDialog.getDouble(main_win, "Create Dart", f"Dart Depth / Length ({u}):", round(from_mm(80.0, main_win.current_unit), 2), 0.5, 1000.0, 2)
            if ok2:
                main_win.undo_stack.push_state("Create Dart", main_win.project)
                if create_dart_on_edge(p, e_idx, to_mm(w_u, main_win.current_unit), to_mm(d_u, main_win.current_unit)):
                    main_win.canvas.render_project(main_win.project)
                else:
                    QMessageBox.warning(main_win, "Create Dart", "Selected edge is too short for this dart width.")
            return
        if name == "Slash & Spread":
            if not _ensure_selected_piece(main_win): return
            sp_u, ok = QInputDialog.getDouble(main_win, "Slash & Spread (Fullness)", f"Hem Flare / Spread Amount ({u}):", round(from_mm(40.0, main_win.current_unit), 2), -500.0, 1000.0, 2)
            if ok:
                main_win.undo_stack.push_state("Slash & Spread", main_win.project)
                apply_slash_and_spread(main_win.selected_piece, to_mm(sp_u, main_win.current_unit))
                main_win.canvas.render_project(main_win.project)
            return
        if name == "Fabric Shrinkage":
            if not _ensure_selected_piece(main_win): return
            xp, ok1 = QInputDialog.getDouble(main_win, "Fabric Shrinkage", "Width / Warp Allowance (%):", 2.0, -50.0, 100.0, 2)
            if not ok1: return
            yp, ok2 = QInputDialog.getDouble(main_win, "Fabric Shrinkage", "Length / Weft Allowance (%):", 3.0, -50.0, 100.0, 2)
            if ok2:
                main_win.undo_stack.push_state("Fabric Shrinkage", main_win.project)
                apply_fabric_shrinkage(main_win.selected_piece, xp, yp)
                main_win.canvas.render_project(main_win.project)
            return
        if name == "Seam Walk":
            if not main_win.project.pieces: return
            SeamWalkDialog(main_win, main_win.project, main_win.current_unit).exec(); return

        return fallback_fn(name)

    main_win._batch2_unified_dispatch = unified_dispatch
    _batch2_names = ("Create Grain Axis", "Text Line", "Define Symmetry Axis", "Unfold Symmetric Piece", "Align Grain H", "Align Grain V", "Create Dart", "Slash & Spread", "Fabric Shrinkage", "Seam Walk")

    def _on_toolbar_action(act):
        # With the central ToolLifecycleManager attached, every toolbar activation is
        # dispatched exactly once by the manager (which calls unified_dispatch for the tools
        # this suite owns). Without the manager the original behaviour is kept.
        if getattr(main_win, "tool_lifecycle", None) is not None:
            return None
        if act.text() in _batch2_names:
            return unified_dispatch(act.text(), lambda _: None)
        return None

    from PySide6.QtWidgets import QToolBar
    for tb in main_win.findChildren(QToolBar):
        tb.actionTriggered.connect(_on_toolbar_action)








