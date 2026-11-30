import math
from models.project import PatternPiece, PatternPoint, InternalLine

def add_parallel_internal_line(piece: PatternPiece, edge_idx: int, distance_mm: float) -> bool:
    n = len(piece.points)
    if n < 3 or edge_idx < 0 or edge_idx >= n or abs(distance_mm) < 0.1:
        return False
    a, b = piece.points[edge_idx], piece.points[(edge_idx + 1) % n]
    dx, dy = b.x - a.x, b.y - a.y
    ln = math.hypot(dx, dy)
    if ln < 1e-6:
        return False
    area2 = sum(piece.points[i].x * piece.points[(i + 1) % n].y - piece.points[(i + 1) % n].x * piece.points[i].y for i in range(n))
    in_nx, in_ny = (-dy / ln, dx / ln) if area2 > 0 else (dy / ln, -dx / ln)
    x1, y1 = round(a.x + in_nx * distance_mm, 2), round(a.y + in_ny * distance_mm, 2)
    x2, y2 = round(b.x + in_nx * distance_mm, 2), round(b.y + in_ny * distance_mm, 2)
    piece.internal_lines.append(InternalLine(x1, y1, x2, y2, "parallel"))
    return True

def add_connecting_internal_line(piece: PatternPiece, x1: float, y1: float, x2: float, y2: float) -> None:
    piece.internal_lines.append(InternalLine(round(x1, 2), round(y1, 2), round(x2, 2), round(y2, 2), "construction"))
