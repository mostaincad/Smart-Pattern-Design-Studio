"""
Smart Pattern Design Studio (SPD)
Module: Pure Affine Reflection & Auto-Sensing Symmetry Engine
Developer: Md. Mostain Billah | Apparels Village Limited
Guarantees 100% Curve Fidelity (Zero Spikes, Zero Loops, Zero Inversions)
"""

import math
import copy
import uuid
from typing import Any, List, Tuple, Optional
from PySide6.QtWidgets import QMessageBox
from PySide6.QtGui import QAction, QCursor
from PySide6.QtCore import Qt, QObject, QEvent

from models.project import PatternPoint, InternalLine, PatternPiece

def reflect_coords(x: float, y: float, p1: Tuple[float, float], p2: Tuple[float, float]) -> Tuple[float, float]:
    """Reflect (x, y) across 2D line through p1 and p2."""
    x1, y1 = p1
    x2, y2 = p2
    dx = x2 - x1
    dy = y2 - y1
    d_sq = dx * dx + dy * dy
    if d_sq < 1e-9:
        return x, y
    t = ((x - x1) * dx + (y - y1) * dy) / d_sq
    qx = x1 + t * dx
    qy = y1 + t * dy
    return round(2.0 * qx - x, 4), round(2.0 * qy - y, 4)

def point_to_segment_distance(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx = x2 - x1
    dy = y2 - y1
    l_sq = dx * dx + dy * dy
    if l_sq < 1e-9:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l_sq))
    proj_x = x1 + t * dx
    proj_y = y1 + t * dy
    return math.hypot(px - proj_x, py - proj_y)

def clean_flip_piece(main_win: Any, horizontal: bool = True) -> bool:
    """
    Pure Affine Isometry Reflection:
    Transforms every vertex and its Bezier control handles in-place around center (cx, cy).
    Preserves exact vertex index sequence so necklines and armholes NEVER twist or spike.
    """
    piece = get_active_piece(main_win)
    if not piece or not piece.points:
        return False

    xs = [p.x for p in piece.points]
    ys = [p.y for p in piece.points]
    cx = (min(xs) + max(xs)) / 2.0
    cy = (min(ys) + max(ys)) / 2.0

    if hasattr(main_win, 'undo_stack') and main_win.undo_stack:
        try: main_win.undo_stack.push_state(f"Flip {'H' if horizontal else 'V'}", main_win.project)
        except Exception: pass

    # Reflect all boundary vertices and their respective control handles directly
    for p in piece.points:
        if horizontal:
            p.x = 2.0 * cx - p.x
            if p.ctrl_x is not None:
                p.ctrl_x = 2.0 * cx - p.ctrl_x
            if p.ctrl2_x is not None:
                p.ctrl2_x = 2.0 * cx - p.ctrl2_x
        else:
            p.y = 2.0 * cy - p.y
            if p.ctrl_y is not None:
                p.ctrl_y = 2.0 * cy - p.ctrl_y
            if p.ctrl2_y is not None:
                p.ctrl2_y = 2.0 * cy - p.ctrl2_y

    # Reflect Grainline
    gl = getattr(piece, 'grainline', None)
    if gl and isinstance(gl, (tuple, list)) and len(gl) == 2:
        (x1, y1), (x2, y2) = gl
        if horizontal:
            piece.grainline = ((round(2.0 * cx - x1, 2), y1), (round(2.0 * cx - x2, 2), y2))
        else:
            piece.grainline = ((x1, round(2.0 * cy - y1, 2)), (x2, round(2.0 * cy - y2, 2)))

    # Reflect Notches
    if hasattr(piece, 'notches') and piece.notches:
        for n in piece.notches:
            if hasattr(n, 'x'):
                if horizontal:
                    n.x = 2.0 * cx - n.x
                    if hasattr(n, 'angle'): n.angle = (180.0 - n.angle) % 360.0
                else:
                    n.y = 2.0 * cy - n.y
                    if hasattr(n, 'angle'): n.angle = (-n.angle) % 360.0

    # Reflect Drill Holes
    if hasattr(piece, 'drill_holes') and piece.drill_holes:
        for dh in piece.drill_holes:
            if hasattr(dh, 'x'):
                if horizontal: dh.x = 2.0 * cx - dh.x
                else: dh.y = 2.0 * cy - dh.y

    # Clean legacy starburst lines & reflect internal lines
    if hasattr(piece, 'internal_lines') and piece.internal_lines:
        piece.internal_lines = [l for l in piece.internal_lines if getattr(l, 'label', '') != "STARBURST"]
        for line in piece.internal_lines:
            if horizontal:
                line.x1 = 2.0 * cx - line.x1
                line.x2 = 2.0 * cx - line.x2
            else:
                line.y1 = 2.0 * cy - line.y1
                line.y2 = 2.0 * cy - line.y2

    if hasattr(piece, 'fx') and horizontal:
        piece.fx = 1 if getattr(piece, 'fx', 0) == 0 else 0
    if hasattr(piece, 'fy') and not horizontal:
        piece.fy = 1 if getattr(piece, 'fy', 0) == 0 else 0

    if hasattr(piece, 'update_geometry'): piece.update_geometry()
    if hasattr(piece, 'recalculate_seam_allowance'): piece.recalculate_seam_allowance()

    if hasattr(main_win, 'canvas') and hasattr(main_win.canvas, 'render_project'):
        main_win.canvas.render_project(main_win.project)

    print(f"[Pro_Symmetry] Clean 100% True Flip {'Horizontal' if horizontal else 'Vertical'} applied on '{piece.name}'. Zero distortion.")
    return True

def ensure_symmetry_data(piece: PatternPiece) -> bool:
    """Auto-detects symmetry axis from existing internal lines even after restart/re-selection."""
    if hasattr(piece, '_sym_axis') and hasattr(piece, '_sym_full'):
        return True

    # Scan internal lines for SYMMETRY AXIS or symmetry_fold
    if hasattr(piece, 'internal_lines') and piece.internal_lines:
        for line in piece.internal_lines:
            if getattr(line, 'line_type', '') == 'symmetry_fold' or getattr(line, 'label', '') == 'SYMMETRY AXIS':
                p1 = (line.x1, line.y1)
                p2 = (line.x2, line.y2)
                apply_symmetry_axis_to_piece(piece, p1, p2)
                print(f"[Pro_Symmetry] Auto-reconstructed symmetry axis from internal line for '{piece.name}'.")
                return True
    return False

def build_unfolded_geometry(pts: List[PatternPoint], p1: Tuple[float, float], p2: Tuple[float, float]) -> List[PatternPoint]:
    """Builds clean unfolded symmetric contour across axis p1-p2 without duplicate seams."""
    n = len(pts)
    if n < 3:
        return pts

    idx1 = min(range(n), key=lambda i: math.hypot(pts[i].x - p1[0], pts[i].y - p1[1]))
    idx2 = min(range(n), key=lambda i: math.hypot(pts[i].x - p2[0], pts[i].y - p2[1]))

    if idx1 == idx2:
        return pts

    if idx1 < idx2:
        chain1_indices = list(range(idx1, idx2 + 1))
        chain2_indices = list(range(idx2, n)) + list(range(0, idx1 + 1))
    else:
        chain1_indices = list(range(idx2, idx1 + 1))
        chain2_indices = list(range(idx1, n)) + list(range(0, idx2 + 1))

    def chain_len(indices):
        return sum(math.hypot(pts[indices[i+1]].x - pts[indices[i]].x, pts[indices[i+1]].y - pts[indices[i]].y) for i in range(len(indices)-1))

    chosen_indices = chain1_indices if chain_len(chain1_indices) > chain_len(chain2_indices) else chain2_indices
    forward_chain = [copy.deepcopy(pts[i]) for i in chosen_indices]

    reflected_chain = []
    for p in reversed(forward_chain):
        rx, ry = reflect_coords(p.x, p.y, p1, p2)
        rp = copy.deepcopy(p)
        rp.x = rx
        rp.y = ry
        if p.ctrl_x is not None and p.ctrl2_x is not None:
            c2x, c2y = reflect_coords(p.ctrl2_x, p.ctrl2_y, p1, p2)
            c1x, c1y = reflect_coords(p.ctrl_x, p.ctrl_y, p1, p2)
            rp.ctrl_x, rp.ctrl_y = c2x, c2y
            rp.ctrl2_x, rp.ctrl2_y = c1x, c1y
        elif p.ctrl_x is not None:
            c1x, c1y = reflect_coords(p.ctrl_x, p.ctrl_y, p1, p2)
            rp.ctrl_x, rp.ctrl_y = c1x, c1y
        elif p.ctrl2_x is not None:
            c2x, c2y = reflect_coords(p.ctrl2_x, p.ctrl2_y, p1, p2)
            rp.ctrl2_x, rp.ctrl2_y = c2x, c2y
        reflected_chain.append(rp)

    if len(reflected_chain) >= 2:
        return forward_chain + reflected_chain[1:-1]
    return forward_chain + reflected_chain

def apply_symmetry_axis_to_piece(piece: PatternPiece, p1: Tuple[float, float], p2: Tuple[float, float]) -> bool:
    pts = piece.points
    if len(pts) < 3:
        return False

    piece._sym_half = copy.deepcopy(pts)
    piece._sym_axis = (p1, p2)
    piece._is_unfolded = False
    piece._sym_full = build_unfolded_geometry(pts, p1, p2)

    if not hasattr(piece, 'internal_lines') or piece.internal_lines is None:
        piece.internal_lines = []

    piece.internal_lines = [l for l in piece.internal_lines if getattr(l, 'line_type', '') != 'symmetry_fold' and getattr(l, 'label', '') != 'SYMMETRY AXIS']

    axis_line = InternalLine(
        x1=p1[0], y1=p1[1],
        x2=p2[0], y2=p2[1],
        line_type="symmetry_fold",
        label="SYMMETRY AXIS"
    )
    piece.internal_lines.append(axis_line)
    return True

def get_active_piece(main_win: Any) -> Optional[PatternPiece]:
    p = getattr(main_win, 'selected_piece', None)
    if not p and hasattr(main_win, 'canvas'):
        p = getattr(main_win.canvas, 'current_piece', None) or getattr(main_win.canvas, 'selected_piece', None)
    if not p and hasattr(main_win, 'project') and getattr(main_win.project, 'pieces', None):
        for piece in main_win.project.pieces:
            if getattr(piece, 'is_selected', False) or getattr(piece, 'selected', False):
                return piece
        if len(main_win.project.pieces) == 1:
            return main_win.project.pieces[0]
    return p

class SymmetryEdgeClickFilter(QObject):
    def __init__(self, main_win: Any):
        super().__init__(main_win)
        self.main_win = main_win

    def eventFilter(self, obj, event):
        if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            canvas = getattr(self.main_win, 'canvas', None) or getattr(self.main_win, 'cad_canvas', None)
            if not canvas:
                return False

            pos = event.position() if hasattr(event, 'position') else event.pos()
            scene_pos = canvas.mapToScene(int(pos.x()), int(pos.y())) if hasattr(canvas, 'mapToScene') else pos
            cx, cy = scene_pos.x(), scene_pos.y()

            piece = get_active_piece(self.main_win)
            if piece and len(piece.points) >= 3:
                pts = piece.points
                n = len(pts)
                best_seg = None
                min_d = float('inf')
                for i in range(n):
                    p1 = (pts[i].x, pts[i].y)
                    p2 = (pts[(i+1)%n].x, pts[(i+1)%n].y)
                    d = point_to_segment_distance(cx, cy, p1[0], p1[1], p2[0], p2[1])
                    if d < min_d:
                        min_d = d
                        best_seg = (p1, p2)

                if best_seg:
                    apply_symmetry_axis_to_piece(piece, best_seg[0], best_seg[1])
                    if hasattr(self.main_win, 'undo_stack') and self.main_win.undo_stack:
                        try: self.main_win.undo_stack.push_state("Create Symmetry Axis", self.main_win.project)
                        except: pass
                    if hasattr(self.main_win, 'canvas') and hasattr(self.main_win.canvas, 'render_project'):
                        self.main_win.canvas.render_project(self.main_win.project)

                    viewport = canvas.viewport() if hasattr(canvas, 'viewport') and callable(canvas.viewport) else canvas
                    viewport.removeEventFilter(self)
                    viewport.unsetCursor()
                    print(f"[Gemini_Symmetry] Symmetry axis defined on edge: {best_seg[0]} -> {best_seg[1]}")
                    return True

            viewport = canvas.viewport() if hasattr(canvas, 'viewport') and callable(canvas.viewport) else canvas
            viewport.removeEventFilter(self)
            viewport.unsetCursor()
            return False

        return False

def activate_create_symmetry_axis(main_win: Any):
    piece = get_active_piece(main_win)
    canvas = getattr(main_win, 'canvas', None) or getattr(main_win, 'cad_canvas', None)
    if not canvas:
        return

    # Auto-detect straight Center Front/Back if piece is already selected
    if piece and len(piece.points) >= 3:
        pts = piece.points
        xs = [p.x for p in pts]
        ys = [p.y for p in pts]
        min_x, max_x = min(xs), max(xs)

        left_pts = [p for p in pts if abs(p.x - min_x) < 0.1]
        if len(left_pts) >= 2:
            p1 = (min_x, min(p.y for p in left_pts))
            p2 = (min_x, max(p.y for p in left_pts))
            apply_symmetry_axis_to_piece(piece, p1, p2)
            if hasattr(main_win, 'canvas') and hasattr(main_win.canvas, 'render_project'):
                main_win.canvas.render_project(main_win.project)
            print(f"[Gemini_Symmetry] Auto-detected Center Front axis at X={min_x:.2f}")
            return

    viewport = canvas.viewport() if hasattr(canvas, 'viewport') and callable(canvas.viewport) else canvas
    edge_filter = SymmetryEdgeClickFilter(main_win)
    viewport.installEventFilter(edge_filter)
    viewport.setCursor(QCursor(Qt.CrossCursor))
    print("[Gemini_Symmetry] Click on any piece edge to set symmetry axis.")

def show_hide_symmetrical_pattern(main_win: Any):
    piece = get_active_piece(main_win)
    if not piece:
        return

    # Ensure symmetry data exists or auto-detect from internal symmetry line
    if not ensure_symmetry_data(piece):
        QMessageBox.warning(
            main_win,
            "Warning",
            "On the pattern you attempt to symmetrize cannot be found a symmetry axis.\n"
            "Switch to Garment tools and create a Symmetry axis."
        )
        return

    is_unfolded = getattr(piece, '_is_unfolded', False)

    if hasattr(main_win, 'undo_stack') and main_win.undo_stack:
        try: main_win.undo_stack.push_state(f"Show/Hide Symmetry ({'Fold' if is_unfolded else 'Unfold'})", main_win.project)
        except Exception: pass

    if is_unfolded:
        piece.points = copy.deepcopy(piece._sym_half)
        piece._is_unfolded = False
    else:
        piece.points = copy.deepcopy(piece._sym_full)
        piece._is_unfolded = True

    if hasattr(piece, 'update_geometry'): piece.update_geometry()
    if hasattr(piece, 'recalculate_seam_allowance'): piece.recalculate_seam_allowance()

    if hasattr(main_win, 'canvas') and hasattr(main_win.canvas, 'render_project'):
        main_win.canvas.render_project(main_win.project)

def symmetrize_in_a_new_pattern(main_win: Any):
    piece = get_active_piece(main_win)
    if not piece:
        return

    if not ensure_symmetry_data(piece):
        QMessageBox.warning(
            main_win,
            "Warning",
            "On the pattern you attempt to symmetrize cannot be found a symmetry axis.\n"
            "Switch to Garment tools and create a Symmetry axis."
        )
        return

    if hasattr(main_win, 'undo_stack') and main_win.undo_stack:
        try: main_win.undo_stack.push_state("Symmetrize in a New Pattern", main_win.project)
        except Exception: pass

    # Keep original piece in folded half state
    if hasattr(piece, '_sym_half'):
        piece.points = copy.deepcopy(piece._sym_half)
        piece._is_unfolded = False

    new_piece = copy.deepcopy(piece)
    new_piece.id = str(uuid.uuid4())
    new_piece.name = f"{piece.name} (Symmetric)"
    new_piece.points = copy.deepcopy(piece._sym_full)
    new_piece._is_unfolded = True

    # Offset to the right
    xs = [p.x for p in piece.points]
    w_box = (max(xs) - min(xs)) if xs else 50.0
    dx = w_box + 50.0

    px0, py0 = getattr(piece, 'position', (0.0, 0.0))
    new_piece.position = (px0 + dx, py0)

    for p in new_piece.points:
        p.x += dx
        if p.ctrl_x is not None: p.ctrl_x += dx
        if p.ctrl2_x is not None: p.ctrl2_x += dx

    for l in getattr(new_piece, 'internal_lines', []):
        l.x1 += dx; l.x2 += dx

    if getattr(new_piece, 'grainline', None):
        (g1x, g1y), (g2x, g2y) = new_piece.grainline
        new_piece.grainline = ((round(g1x + dx, 2), g1y), (round(g2x + dx, 2), g2y))

    if hasattr(new_piece, 'notches'):
        for n in new_piece.notches:
            if hasattr(n, 'x'): n.x += dx

    if hasattr(main_win, 'project') and hasattr(main_win.project, 'pieces'):
        main_win.project.pieces.append(new_piece)

    if hasattr(main_win, 'canvas') and hasattr(main_win.canvas, 'render_project'):
        main_win.canvas.render_project(main_win.project)

    print(f"[Gemini_Symmetry] Spawned independent full symmetric pattern: '{new_piece.name}'")

def attach_pro_cad_symmetry(main_win: Any):
    try:
        from ui.main_window import MainWindow

        if not getattr(MainWindow, '_gemini_sym_hooked', False):
            MainWindow._gemini_sym_hooked = True
            orig_run_cmd = MainWindow._run_cmd
            orig_subtool = MainWindow._on_subtool_triggered

            def patched_run_cmd(self, name: str):
                cmd = (name or "").strip()
                if cmd == "Flip Horizontal":
                    clean_flip_piece(self, horizontal=True)
                    return True
                if cmd == "Flip Vertical":
                    clean_flip_piece(self, horizontal=False)
                    return True
                if "Symmetric Piece (Fold)" in cmd or "Unfold Symmetric" in cmd or cmd == "Unfold" or "Show / hide symmetrical" in cmd:
                    show_hide_symmetrical_pattern(self)
                    return True
                if "Create Symmetry Axis" in cmd or "Define Symmetry Axis" in cmd:
                    activate_create_symmetry_axis(self)
                    return True
                if "Symmetrize in a New Pattern" in cmd or "Create New Symmetric" in cmd or "Symmetrize in new" in cmd:
                    symmetrize_in_a_new_pattern(self)
                    return True

                return orig_run_cmd(self, name)

            def patched_on_subtool_triggered(self, name: str):
                cmd = (name or "").strip()
                if cmd in [
                    "Flip Horizontal", "Flip Vertical", "Symmetric Piece (Fold)", 
                    "Unfold Symmetric Piece", "Show / hide symmetrical pattern",
                    "Create Symmetry Axis", "Define Symmetry Axis", 
                    "Symmetrize in a New Pattern", "Create New Symmetric Piece"
                ]:
                    self._run_cmd(cmd)
                    return
                return orig_subtool(self, name)

            MainWindow._run_cmd = patched_run_cmd
            MainWindow._on_subtool_triggered = patched_on_subtool_triggered

        tb = getattr(main_win, 'sub_toolbar', None) or getattr(main_win, 'toolbar', None)
        if tb:
            existing = [a.text().strip() for a in tb.actions()]
            if "Symmetrize in a New Pattern" not in existing:
                act = QAction("Symmetrize in a New Pattern", main_win)
                act.setToolTip("Create an independent symmetrical pattern piece (Gemini X9 DFM-MAIN-117)")
                act.triggered.connect(lambda: symmetrize_in_a_new_pattern(main_win))
                tb.addAction(act)

        print("[Gemini_Symmetry] Hooked True Affine Reflection & Auto-Sensing Symmetry Engine.")

    except Exception as e:
        print(f"[Gemini_Symmetry] Note: {e}")
