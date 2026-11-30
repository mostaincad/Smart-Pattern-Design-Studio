import copy, math, uuid
from typing import List, Tuple, Optional
from models.project import PatternPiece

def snap_rotation_angle_deg(raw_deg: float, ctrl_held: bool) -> float:
    """Manual Sec 1.5.4: Hold CTRL while rotating to snap to exact 15 deg increments (45, 90, 180)."""
    if not ctrl_held:
        return float(raw_deg)
    return round(float(raw_deg) / 15.0) * 15.0

def restrict_move_delta(dx: float, dy: float, ctrl_held: bool) -> Tuple[float, float]:
    """Manual Sec 1.5.2: Hold CTRL to restrict piece movement strictly horizontally or vertically."""
    if not ctrl_held:
        return float(dx), float(dy)
    if abs(dx) >= abs(dy):
        return float(dx), 0.0
    return 0.0, float(dy)

def find_magnet_snap_target(
    source_scene_pt: Tuple[float, float],
    pieces: List[PatternPiece],
    exclude_piece_id: str,
    threshold_mm: float = 12.0,
    snap_grid_100mm: bool = False,
) -> Optional[Tuple[float, float]]:
    """
    Manual Sec 1.5.2 & 1.5.3:
    - Hold ALT while dragging point/rotation center -> magnetizes onto graded points of other pieces.
    - Hold ALT while dragging piece -> snaps piece origin onto 10 cm (100 mm) grid intersections.
    """
    sx, sy = float(source_scene_pt[0]), float(source_scene_pt[1])
    best_pt = None
    best_d = float(threshold_mm)

    for pc in pieces:
        if getattr(pc, "id", None) == exclude_piece_id:
            continue
        px, py = float(pc.position[0]), float(pc.position[1])
        for pt in getattr(pc, "points", list()):
            gx, gy = px + float(pt.x), py + float(pt.y)
            d = math.hypot(gx - sx, gy - sy)
            if d <= best_d:
                best_d = d
                best_pt = (gx, gy)

    if best_pt is not None:
        return best_pt

    if snap_grid_100mm:
        gx = round(sx / 100.0) * 100.0
        gy = round(sy / 100.0) * 100.0
        if math.hypot(gx - sx, gy - sy) <= threshold_mm * 1.5:
            return (gx, gy)

    return None

def duplicate_piece_exact(piece: PatternPiece, offset_x: float = 25.0, offset_y: float = 25.0) -> PatternPiece:
    """Manual Sec 1.4 (Page 18): Fast duplication (Left-Drag + Right-Click) preserving full IEEE-754 precision, grading & curves."""
    dup = copy.deepcopy(piece)
    dup.id = str(uuid.uuid4())[:8]
    dup.name = f"{piece.name} (Copy)"
    px, py = float(piece.position[0]), float(piece.position[1])
    dup.position = (px + float(offset_x), py + float(offset_y))
    return dup
