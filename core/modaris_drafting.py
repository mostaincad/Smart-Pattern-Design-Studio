import math

from core.shape_ops import (
    distance_mm,
    insert_point_at_edge_distance,
    project_point_on_segment,
)
from models.project import DrillHole, InternalLine, PatternPiece


def create_modaris_parallel_with_edge_points(piece: PatternPiece, ref_p1: tuple, ref_p2: tuple, signed_dist_mm: float, create_end_points: bool = True) -> InternalLine | None:
    x1r, y1r = float(ref_p1[0]), float(ref_p1[1])
    x2r, y2r = float(ref_p2[0]), float(ref_p2[1])
    dx, dy = x2r - x1r, y2r - y1r
    ln = math.hypot(dx, dy)
    if ln < 1e-6 or abs(signed_dist_mm) < 0.1:
        return None
    ux, uy = dx / ln, dy / ln
    nx, ny = -uy, ux

    # Line point and direction
    px0 = x1r + nx * signed_dist_mm
    py0 = y1r + ny * signed_dist_mm

    n = len(piece.points)
    hits = list()
    for i in range(n):
        a, b = piece.points[i], piece.points[(i + 1) % n]
        ex, ey = b.x - a.x, b.y - a.y
        denom = ux * ey - uy * ex
        if abs(denom) > 1e-6:
            t = ((a.x - px0) * ey - (a.y - py0) * ex) / denom
            u_param = ((a.x - px0) * uy - (a.y - py0) * ux) / denom
            if -1e-4 <= u_param <= 1.0 + 1e-4:
                ix = round(px0 + t * ux, 2)
                iy = round(py0 + t * uy, 2)
                if not any(distance_mm((ix, iy), (hx, hy)) < 0.5 for _, _, hx, hy, _ in hits):
                    hits.append((t, i, ix, iy, distance_mm((a.x, a.y), (ix, iy))))

    if len(hits) >= 2:
        hits.sort(key=lambda item: item[0])
        _, _, sx, sy, _ = hits[0]
        _, _, ex, ey, _ = hits[-1]
        if create_end_points:
            for _, e_idx, ix, iy, d_from_a in sorted([hits[0], hits[-1]], key=lambda item: item[1], reverse=True):
                a, b = piece.points[e_idx], piece.points[(e_idx + 1) % len(piece.points)]
                if distance_mm((a.x, a.y), (ix, iy)) > 1.0 and distance_mm((b.x, b.y), (ix, iy)) > 1.0:
                    insert_point_at_edge_distance(piece.points, e_idx, d_from_a, True)
    else:
        sx, sy = round(x1r + nx * signed_dist_mm, 2), round(y1r + ny * signed_dist_mm, 2)
        ex, ey = round(x2r + nx * signed_dist_mm, 2), round(y2r + ny * signed_dist_mm, 2)

    il = InternalLine(sx, sy, ex, ey, "parallel")
    piece.internal_lines.append(il)
    return il

def find_nearest_internal_line(piece: PatternPiece, local_pt: tuple, max_dist_mm: float = 18.0) -> int:
    best_i, best_d = -1, float("inf")
    for idx, il in enumerate(getattr(piece, "internal_lines", list())):
        _, d = project_point_on_segment(local_pt, (il.x1, il.y1), (il.x2, il.y2))
        if d < best_d:
            best_d, best_i = d, idx
    return best_i if best_d <= max_dist_mm else -1

def add_point_along_internal_line(piece: PatternPiece, il_idx: int, dist_mm: float) -> tuple | None:
    if il_idx < 0 or il_idx >= len(piece.internal_lines):
        return None
    il = piece.internal_lines[il_idx]
    ln = distance_mm((il.x1, il.y1), (il.x2, il.y2))
    if ln < 1e-6:
        return None
    t = max(0.0, min(1.0, dist_mm / ln))
    px = round(il.x1 + t * (il.x2 - il.x1), 2)
    py = round(il.y1 + t * (il.y2 - il.y1), 2)
    piece.drill_holes.append(DrillHole(px, py, 3.5, "cross"))
    return (px, py)
