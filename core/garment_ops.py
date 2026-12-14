import math

from core.shape_ops import distance_mm
from models.project import DrillHole, InternalLine, Notch, PatternPiece, PatternPoint


def add_typed_notch_on_edge(piece: PatternPiece, seg_idx: int, dist_from_start_mm: float, notch_type: str = "V", depth_mm: float = 5.0) -> bool:
    n = len(piece.points)
    if seg_idx < 0 or seg_idx >= n:
        return False
    a, b = piece.points[seg_idx], piece.points[(seg_idx + 1) % n]
    seg_len = distance_mm((a.x, a.y), (b.x, b.y))
    if seg_len < 1e-6:
        return False
    t = max(0.02, min(0.98, dist_from_start_mm / seg_len))
    nx = round(a.x + t * (b.x - a.x), 2)
    ny = round(a.y + t * (b.y - a.y), 2)
    ang = round(math.degrees(math.atan2(b.y - a.y, b.x - a.x)) + 90.0, 1)
    piece.notches.append(Notch(nx, ny, ang, depth_mm, notch_type=notch_type))
    return True

def add_dart_on_edge(piece: PatternPiece, seg_idx: int, dart_width_mm: float, dart_length_mm: float) -> bool:
    n = len(piece.points)
    if n < 3 or seg_idx < 0 or seg_idx >= n or dart_width_mm <= 1.0 or dart_length_mm <= 1.0:
        return False
    a, b = piece.points[seg_idx], piece.points[(seg_idx + 1) % n]
    dx, dy = b.x - a.x, b.y - a.y
    seg_len = math.hypot(dx, dy)
    if seg_len <= dart_width_mm + 4.0:
        return False
    ux, uy = dx / seg_len, dy / seg_len
    area2 = sum(piece.points[i].x * piece.points[(i + 1) % n].y - piece.points[(i + 1) % n].x * piece.points[i].y for i in range(n))
    in_nx, in_ny = (-uy, ux) if area2 > 0 else (uy, -ux)

    mid = seg_len / 2.0
    p1 = PatternPoint(round(a.x + ux * (mid - dart_width_mm / 2.0), 2), round(a.y + uy * (mid - dart_width_mm / 2.0), 2), "corner", True)
    apex = PatternPoint(round(a.x + ux * mid + in_nx * dart_length_mm, 2), round(a.y + uy * mid + in_ny * dart_length_mm, 2), "corner", True)
    p2 = PatternPoint(round(a.x + ux * (mid + dart_width_mm / 2.0), 2), round(a.y + uy * (mid + dart_width_mm / 2.0), 2), "corner", True)

    piece.points = piece.points[:seg_idx + 1] + [p1, apex, p2] + piece.points[seg_idx + 1:]
    piece.notches.append(Notch(p1.x, p1.y, 0.0, 4.0, notch_type="V"))
    piece.notches.append(Notch(p2.x, p2.y, 0.0, 4.0, notch_type="V"))
    piece.drill_holes.append(DrillHole(round(apex.x - in_nx * 8.0, 2), round(apex.y - in_ny * 8.0, 2), 3.0, "circle"))
    return True

def add_pleat_on_edge(piece: PatternPiece, seg_idx: int, pleat_depth_mm: float, pleat_type: str = "Knife") -> bool:
    n = len(piece.points)
    if n < 3 or seg_idx < 0 or seg_idx >= n or pleat_depth_mm <= 1.0:
        return False
    a, b = piece.points[seg_idx], piece.points[(seg_idx + 1) % n]
    dx, dy = b.x - a.x, b.y - a.y
    seg_len = math.hypot(dx, dy)
    if seg_len < 10.0:
        return False
    ux, uy = dx / seg_len, dy / seg_len
    allowance = pleat_depth_mm * (4.0 if pleat_type == "Box" else 2.0)
    mid = seg_len / 2.0
    for i in range(seg_idx + 1, n):
        piece.points[i].x = round(piece.points[i].x + ux * allowance, 2)
        piece.points[i].y = round(piece.points[i].y + uy * allowance, 2)
    n1 = PatternPoint(round(a.x + ux * mid, 2), round(a.y + uy * mid, 2), "corner", False)
    n2 = PatternPoint(round(a.x + ux * (mid + allowance / 2.0), 2), round(a.y + uy * (mid + allowance / 2.0), 2), "corner", False)
    n3 = PatternPoint(round(a.x + ux * (mid + allowance), 2), round(a.y + uy * (mid + allowance), 2), "corner", False)
    piece.points = piece.points[:seg_idx + 1] + [n1, n2, n3] + piece.points[seg_idx + 1:]
    piece.notches.append(Notch(n1.x, n1.y, 0.0, 5.0, notch_type="Slit"))
    piece.notches.append(Notch(n3.x, n3.y, 0.0, 5.0, notch_type="Slit"))
    return True

def add_hem_turnup_on_edge(piece: PatternPiece, seg_idx: int, hem_depth_mm: float) -> bool:
    n = len(piece.points)
    if n < 3 or seg_idx < 0 or seg_idx >= n or hem_depth_mm <= 1.0:
        return False
    a, b = piece.points[seg_idx], piece.points[(seg_idx + 1) % n]
    dx, dy = b.x - a.x, b.y - a.y
    seg_len = math.hypot(dx, dy)
    if seg_len < 1e-6:
        return False
    area2 = sum(piece.points[i].x * piece.points[(i + 1) % n].y - piece.points[(i + 1) % n].x * piece.points[i].y for i in range(n))
    out_nx, out_ny = (dy / seg_len, -dx / seg_len) if area2 > 0 else (-dy / seg_len, dx / seg_len)
    piece.internal_lines.append(InternalLine(a.x, a.y, b.x, b.y, "hem_fold"))
    a.x, a.y = round(a.x + out_nx * hem_depth_mm, 2), round(a.y + out_ny * hem_depth_mm, 2)
    b.x, b.y = round(b.x + out_nx * hem_depth_mm, 2), round(b.y + out_ny * hem_depth_mm, 2)
    return True
def create_distance_or_percent_notch(piece: PatternPiece, local_pt: tuple[float, float], mode: str = "distance", notch_type: str = "I Notch") -> Notch | None:
    from core.shape_ops import find_nearest_edge_info
    e_idx, dist, d_start, seg_len = find_nearest_edge_info(piece.points, local_pt)
    if e_idx < 0 or dist > 35.0 or seg_len < 1e-6:
        return None
    a, b = piece.points[e_idx], piece.points[(e_idx + 1) % len(piece.points)]
    t = max(0.01, min(0.99, d_start / seg_len))
    nx = round(a.x + t * (b.x - a.x), 2)
    ny = round(a.y + t * (b.y - a.y), 2)
    ang = round(math.degrees(math.atan2(b.y - a.y, b.x - a.x)) + 90.0, 1)
    nt = Notch(
        x=nx, y=ny, angle_deg=ang, depth_mm=8.0, width_mm=3.0,
        notch_type=notch_type, notch_mode=mode,
        distance_mm=round(d_start, 2), percent_val=round(t * 100.0, 2),
        mark_pt_idx=e_idx, edge_idx=e_idx
    )
    piece.notches.append(nt)
    return nt

def reposition_notch_from_props(piece: PatternPiece, nt: Notch) -> bool:
    n = len(piece.points)
    if n < 2: return False
    idx = nt.edge_idx % n
    a, b = piece.points[idx], piece.points[(idx + 1) % n]
    seg_len = distance_mm((a.x, a.y), (b.x, b.y))
    if seg_len < 1e-6: return False
    if nt.notch_mode == "percent":
        t = max(0.0, min(1.0, nt.percent_val / 100.0))
        nt.distance_mm = round(t * seg_len, 2)
    else:
        t = max(0.0, min(1.0, nt.distance_mm / seg_len))
        nt.percent_val = round(t * 100.0, 2)
    if nt.clockwise:
        nt.x = round(b.x + t * (a.x - b.x), 2)
        nt.y = round(b.y + t * (a.y - b.y), 2)
    else:
        nt.x = round(a.x + t * (b.x - a.x), 2)
        nt.y = round(a.y + t * (b.y - a.y), 2)
    return True

def create_intersection_notches(piece: PatternPiece, notch_type: str = "I Notch") -> int:
    from shapely.geometry import LineString
    n = len(piece.points)
    if n < 3 or not piece.internal_lines:
        return 0
    created = 0
    for il in piece.internal_lines:
        l_int = LineString([(il.x1, il.y1), (il.x2, il.y2)])
        for i in range(n):
            a, b = piece.points[i], piece.points[(i + 1) % n]
            l_edge = LineString([(a.x, a.y), (b.x, b.y)])
            inter = l_int.intersection(l_edge)
            if not inter.is_empty and inter.geom_type == "Point":
                nx, ny = round(float(inter.x), 2), round(float(inter.y), 2)
                d_start = distance_mm((a.x, a.y), (nx, ny))
                seg_len = max(1e-6, distance_mm((a.x, a.y), (b.x, b.y)))
                ang = round(math.degrees(math.atan2(b.y - a.y, b.x - a.x)) + 90.0, 1)
                piece.notches.append(Notch(nx, ny, ang, 8.0, 3.0, notch_type, "intersection", round(d_start, 2), round(d_start / seg_len * 100.0, 2), i, i))
                created += 1
    return created

def create_corner_notch_at_point(piece: PatternPiece, pt_idx: int, notch_type: str = "I Notch") -> Notch | None:
    n = len(piece.points)
    if pt_idx < 0 or pt_idx >= n:
        return None
    pt = piece.points[pt_idx]
    prv, nxt = piece.points[(pt_idx - 1) % n], piece.points[(pt_idx + 1) % n]
    v1x, v1y = prv.x - pt.x, prv.y - pt.y
    v2x, v2y = nxt.x - pt.x, nxt.y - pt.y
    l1, l2 = max(1e-6, math.hypot(v1x, v1y)), max(1e-6, math.hypot(v2x, v2y))
    bx, by = -(v1x / l1 + v2x / l2), -(v1y / l1 + v2y / l2)
    bl = max(1e-6, math.hypot(bx, by))
    sa = max(5.0, piece.seam_allowance_mm)
    nx = round(pt.x + (bx / bl) * sa, 2)
    ny = round(pt.y + (by / bl) * sa, 2)
    ang = round(math.degrees(math.atan2(by, bx)), 1)
    nt = Notch(nx, ny, ang, 8.0, 3.0, notch_type, "corner", 0.0, 0.0, pt_idx, pt_idx)
    piece.notches.append(nt)
    return nt
