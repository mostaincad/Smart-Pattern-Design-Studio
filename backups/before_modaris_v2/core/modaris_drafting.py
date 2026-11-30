import math
from shapely.geometry import LineString
from models.project import PatternPiece, InternalLine, DrillHole
from core.shape_ops import distance_mm, project_point_on_segment, insert_point_at_edge_distance

def create_modaris_parallel_with_edge_points(piece: PatternPiece, ref_p1: tuple, ref_p2: tuple, signed_dist_mm: float, create_end_points: bool = True) -> InternalLine | None:
    x1r, y1r = ref_p1[0], ref_p1[1]
    x2r, y2r = ref_p2[0], ref_p2[1]
    dx, dy = x2r - x1r, y2r - y1r
    ln = math.hypot(dx, dy)
    if ln < 1e-6 or abs(signed_dist_mm) < 0.2:
        return None
    nx, ny = -dy / ln, dx / ln
    xs, ys = [p.x for p in piece.points], [p.y for p in piece.points]
    span = max(3000.0, math.hypot(max(xs) - min(xs), max(ys) - min(ys)) * 2.5)
    ux, uy = dx / ln, dy / ln
    mx = (x1r + x2r) / 2.0 + nx * signed_dist_mm
    my = (y1r + y2r) / 2.0 + ny * signed_dist_mm
    lx1, ly1 = mx - ux * span, my - uy * span
    lx2, ly2 = mx + ux * span, my + uy * span
    inf_line = LineString([(lx1, ly1), (lx2, ly2)])

    n = len(piece.points)
    hits = list()
    for i in range(n):
        a, b = piece.points[i], piece.points[(i + 1) % n]
        inter = inf_line.intersection(LineString([(a.x, a.y), (b.x, b.y)]))
        if not inter.is_empty:
            pts_found = [inter] if inter.geom_type == "Point" else (list(inter.geoms) if hasattr(inter, "geoms") else list())
            for gp in pts_found:
                ix, iy = round(float(gp.x), 2), round(float(gp.y), 2)
                if not any(distance_mm((ix, iy), (h[1], h[2])) < 0.5 for h in hits):
                    hits.append((i, ix, iy, distance_mm((a.x, a.y), (ix, iy))))

    if len(hits) >= 2:
        hits.sort(key=lambda h: (h[1] - lx1) * ux + (h[2] - ly1) * uy)
        p_start, p_end = (hits[0][1], hits[0][2]), (hits[-1][1], hits[-1][2])
        if create_end_points:
            for e_idx, ix, iy, d_from_a in sorted([hits[0], hits[-1]], key=lambda item: item[0], reverse=True):
                a, b = piece.points[e_idx], piece.points[(e_idx + 1) % len(piece.points)]
                if distance_mm((a.x, a.y), (ix, iy)) > 1.0 and distance_mm((b.x, b.y), (ix, iy)) > 1.0:
                    insert_point_at_edge_distance(piece.points, e_idx, d_from_a, True)
    else:
        p_start = (round(x1r + nx * signed_dist_mm, 2), round(y1r + ny * signed_dist_mm, 2))
        p_end = (round(x2r + nx * signed_dist_mm, 2), round(y2r + ny * signed_dist_mm, 2))

    il = InternalLine(p_start[0], p_start[1], p_end[0], p_end[1], "parallel")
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
