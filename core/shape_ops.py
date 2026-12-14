import math

from shapely.geometry import Polygon

from models.project import PatternPoint

Point2D = tuple[float, float]

def distance_mm(p1: Point2D, p2: Point2D) -> float:
    x1, y1 = p1; x2, y2 = p2
    return math.hypot(x2 - x1, y2 - y1)

def angle_three_points_deg(p1: Point2D, vertex: Point2D, p2: Point2D) -> float:
    x1, y1 = p1; vx, vy = vertex; x2, y2 = p2
    v1x, v1y = x1 - vx, y1 - vy
    v2x, v2y = x2 - vx, y2 - vy
    l1, l2 = math.hypot(v1x, v1y), math.hypot(v2x, v2y)
    if l1 < 1e-8 or l2 < 1e-8: return 0.0
    dot = max(-1.0, min(1.0, (v1x * v2x + v1y * v2y) / (l1 * l2)))
    return math.degrees(math.acos(dot))

def project_point_on_segment(pt: Point2D, a: Point2D, b: Point2D) -> tuple[Point2D, float]:
    px, py = pt; ax, ay = a; bx, by = b
    abx, aby = bx - ax, by - ay
    ab2 = abx * abx + aby * aby
    if ab2 < 1e-9: return a, distance_mm(pt, a)
    t = max(0.0, min(1.0, ((px - ax) * abx + (py - ay) * aby) / ab2))
    proj = (ax + t * abx, ay + t * aby)
    return proj, distance_mm(pt, proj)

def find_nearest_edge_info(points: list[PatternPoint], local_pt: Point2D) -> tuple[int, float, float, float]:
    n = len(points)
    if n < 2: return -1, float("inf"), 0.0, 0.0
    best_edge, best_dist, dist_from_start, seg_len = -1, float("inf"), 0.0, 0.0
    for i in range(n):
        a, b = (points[i].x, points[i].y), (points[(i + 1) % n].x, points[(i + 1) % n].y)
        proj, dist = project_point_on_segment(local_pt, a, b)
        if dist < best_dist:
            best_dist, best_edge, dist_from_start, seg_len = dist, i, distance_mm(a, proj), distance_mm(a, b)
    return best_edge, best_dist, dist_from_start, seg_len

def insert_point_at_edge_distance(points: list[PatternPoint], edge_idx: int, dist_mm: float, derived_grading: bool = True) -> bool:
    n = len(points)
    if edge_idx < 0 or edge_idx >= n: return False
    a, b = points[edge_idx], points[(edge_idx + 1) % n]
    seg_len = distance_mm((a.x, a.y), (b.x, b.y))
    if seg_len < 1e-8: return False
    t = max(0.01, min(0.99, dist_mm / seg_len))
    points.insert(edge_idx + 1, PatternPoint(round(a.x + t * (b.x - a.x), 2), round(a.y + t * (b.y - a.y), 2), "corner", derived_grading))
    return True

def insert_signed_points_from_vertex(points: list[PatternPoint], anchor_idx: int, signed_dists_mm: list[float], derived_grading: bool = True) -> bool:
    """
    Exact Gemini CAD Multi-Distance Point & Grade Point (*) Insertion:
    - Positive distances (+d) walk forward along the contour from anchor_idx.
    - Negative distances (-d) walk backward along the contour from anchor_idx.
    - Computes all positions against the unmodified contour snapshot so multiple points
      (e.g., 8.5 22 -2.5 -5 -8.5 cm) NEVER shift indices or distort segment lengths.
    - Marks every newly created point as a Grade Point (*) with interpolated grading rules.
    """
    n = len(points)
    if n < 3 or not (0 <= anchor_idx < n) or not signed_dists_mm:
        return False

    orig = list(points)
    # Build edge table on unmodified contour
    fwd_edges = list()
    for i in range(n):
        idx_a = (anchor_idx + i) % n
        idx_b = (anchor_idx + i + 1) % n
        a, b = orig[idx_a], orig[idx_b]
        d = distance_mm((a.x, a.y), (b.x, b.y))
        fwd_edges.append((idx_a, idx_b, a, b, d))

    bwd_edges = list()
    for i in range(n):
        idx_a = (anchor_idx - i) % n
        idx_b = (anchor_idx - i - 1) % n
        a, b = orig[idx_a], orig[idx_b]
        d = distance_mm((a.x, a.y), (b.x, b.y))
        bwd_edges.append((idx_a, idx_b, a, b, d))

    # Map original edge_index -> list of (t_fraction, PatternPoint)
    insertions_by_edge: dict[int, list[tuple[float, PatternPoint]]] = {i: list() for i in range(n)}

    def _interp_grade(pt_new: PatternPoint, pa: PatternPoint, pb: PatternPoint, t_frac: float):
        pt_new.point_type = "corner"
        pt_new.is_grade_point = True
        if derived_grading:
            ga = getattr(pa, "grade_deltas", None) or dict()
            gb = getattr(pb, "grade_deltas", None) or dict()
            if ga or gb:
                all_sz = set(ga.keys()) | set(gb.keys())
                new_gd = dict()
                for sz in all_sz:
                    dxa, dya = ga.get(sz, (0.0, 0.0))
                    dxb, dyb = gb.get(sz, (0.0, 0.0))
                    new_gd[sz] = (round(dxa + t_frac * (dxb - dxa), 3), round(dya + t_frac * (dyb - dya), 3))
                pt_new.grade_deltas = new_gd

    # Screen-space orientation check (Y increases downward on screen):
    # If signed_area < 0, vertex list runs counter-clockwise on screen -> invert sign so +d ALWAYS walks Clockwise!
    s_area = sum(float(orig[i].x) * float(orig[(i + 1) % n].y) - float(orig[(i + 1) % n].x) * float(orig[i].y) for i in range(n))
    dir_sign = -1.0 if s_area < 0.0 else 1.0

    for raw_d in signed_dists_mm:
        d_val = float(raw_d) * dir_sign
        if abs(d_val) <= 0.05:
            continue
        if d_val > 0.0:
            rem = d_val
            for idx_a, idx_b, a, b, seg_len in fwd_edges:
                if seg_len < 1e-6:
                    continue
                if rem < seg_len - 0.05:
                    t = rem / seg_len
                    np = PatternPoint(round(a.x + t * (b.x - a.x), 2), round(a.y + t * (b.y - a.y), 2), "corner", True)
                    _interp_grade(np, a, b, t)
                    insertions_by_edge[idx_a].append((t, np))
                    break
                rem -= seg_len
        else:
            rem = abs(d_val)
            for idx_a, idx_b, a, b, seg_len in bwd_edges:
                if seg_len < 1e-6:
                    continue
                if rem < seg_len - 0.05:
                    t = rem / seg_len
                    # Edge in forward direction is idx_b -> idx_a with parameter (1.0 - t)
                    t_fwd = 1.0 - t
                    np = PatternPoint(round(a.x + t * (b.x - a.x), 2), round(a.y + t * (b.y - a.y), 2), "corner", True)
                    _interp_grade(np, b, a, t_fwd)
                    insertions_by_edge[idx_b].append((t_fwd, np))
                    break
                rem -= seg_len

    rebuilt = list()
    for i in range(n):
        rebuilt.append(orig[i])
        edge_ins = insertions_by_edge.get(i, list())
        if edge_ins:
            edge_ins.sort(key=lambda item: item[0])
            for _, np in edge_ins:
                if not rebuilt or distance_mm((rebuilt[-1].x, rebuilt[-1].y), (np.x, np.y)) > 0.05:
                    rebuilt.append(np)

    points[:] = rebuilt
    return True

def divide_segment_equal(points: list[PatternPoint], edge_idx: int, parts: int = 2) -> list[PatternPoint]:
    n = len(points)
    if n < 2 or parts < 2 or edge_idx < 0 or edge_idx >= n: return points
    a, b = points[edge_idx], points[(edge_idx + 1) % n]
    new_pts = [PatternPoint(round(a.x + (k/parts)*(b.x-a.x), 2), round(a.y + (k/parts)*(b.y-a.y), 2), "corner", False) for k in range(1, parts)]
    return points[:edge_idx + 1] + new_pts + points[edge_idx + 1:]

def set_segment_length(points: list[PatternPoint], edge_idx: int, target_len_mm: float) -> bool:
    n = len(points)
    if n < 2 or edge_idx < 0 or edge_idx >= n or target_len_mm <= 0: return False
    a, b = points[edge_idx], points[(edge_idx + 1) % n]
    dx, dy = b.x - a.x, b.y - a.y
    cur_len = math.hypot(dx, dy)
    if cur_len < 1e-8: return False
    b.x, b.y = round(a.x + dx * (target_len_mm / cur_len), 2), round(a.y + dy * (target_len_mm / cur_len), 2)
    return True

def round_single_corner(points: list[PatternPoint], corner_idx: int, radius_mm: float = 8.0, arc_steps: int = 5) -> list[PatternPoint]:
    n = len(points)
    if n < 3 or corner_idx < 0 or corner_idx >= n or radius_mm <= 0: return points
    p_prev, p_curr, p_next = points[(corner_idx - 1) % n], points[corner_idx], points[(corner_idx + 1) % n]
    v1x, v1y = p_prev.x - p_curr.x, p_prev.y - p_curr.y
    v2x, v2y = p_next.x - p_curr.x, p_next.y - p_curr.y
    l1, l2 = math.hypot(v1x, v1y), math.hypot(v2x, v2y)
    if l1 < 1e-6 or l2 < 1e-6: return points
    d = min(radius_mm, l1 * 0.45, l2 * 0.45)
    sx, sy = p_curr.x + (v1x / l1) * d, p_curr.y + (v1y / l1) * d
    ex, ey = p_curr.x + (v2x / l2) * d, p_curr.y + (v2y / l2) * d
    arc_pts = [PatternPoint(round((1-s/arc_steps)**2*sx + 2*(1-s/arc_steps)*(s/arc_steps)*p_curr.x + (s/arc_steps)**2*ex, 2), round((1-s/arc_steps)**2*sy + 2*(1-s/arc_steps)*(s/arc_steps)*p_curr.y + (s/arc_steps)**2*ey, 2), "curve", s == arc_steps // 2) for s in range(arc_steps + 1)]
    return points[:corner_idx] + arc_pts + points[corner_idx + 1:]

def round_all_corners(points: list[PatternPoint], radius_mm: float = 8.0, arc_steps: int = 5) -> list[PatternPoint]:
    n = len(points)
    if n < 3 or radius_mm <= 0: return points
    new_pts: list[PatternPoint] = list()
    for i in range(n):
        p_prev, p_curr, p_next = points[(i - 1) % n], points[i], points[(i + 1) % n]
        v1x, v1y = p_prev.x - p_curr.x, p_prev.y - p_curr.y
        v2x, v2y = p_next.x - p_curr.x, p_next.y - p_curr.y
        l1, l2 = math.hypot(v1x, v1y), math.hypot(v2x, v2y)
        if l1 < 1e-6 or l2 < 1e-6: new_pts.append(p_curr); continue
        d = min(radius_mm, l1 * 0.35, l2 * 0.35)
        sx, sy = p_curr.x + (v1x / l1) * d, p_curr.y + (v1y / l1) * d
        ex, ey = p_curr.x + (v2x / l2) * d, p_curr.y + (v2y / l2) * d
        for s in range(arc_steps + 1):
            t = s / arc_steps
            new_pts.append(PatternPoint(round((1-t)**2*sx + 2*(1-t)*t*p_curr.x + t**2*ex, 2), round((1-t)**2*sy + 2*(1-t)*t*p_curr.y + t**2*ey, 2), "curve", s == arc_steps // 2))
    return new_pts

def set_piece_origin_to_point(points: list[PatternPoint], origin_idx: int) -> tuple[float, float]:
    if origin_idx < 0 or origin_idx >= len(points): return 0.0, 0.0
    ox, oy = points[origin_idx].x, points[origin_idx].y
    for pt in points:
        pt.x, pt.y = round(pt.x - ox, 2), round(pt.y - oy, 2)
        if pt.ctrl_x is not None: pt.ctrl_x = round(pt.ctrl_x - ox, 2)
        if pt.ctrl_y is not None: pt.ctrl_y = round(pt.ctrl_y - oy, 2)
        if pt.ctrl2_x is not None: pt.ctrl2_x = round(pt.ctrl2_x - ox, 2)
        if pt.ctrl2_y is not None: pt.ctrl2_y = round(pt.ctrl2_y - oy, 2)
    return ox, oy

def create_circle_points(radius_mm: float, segments: int = 36) -> list[PatternPoint]:
    return [PatternPoint(round(radius_mm + radius_mm * math.cos(2.0 * math.pi * i / segments), 2), round(radius_mm + radius_mm * math.sin(2.0 * math.pi * i / segments), 2), "curve", i % 9 == 0) for i in range(segments)]

def create_arc_sector_points(radius_mm: float, angle_deg: float = 90.0, steps: int = 16) -> list[PatternPoint]:
    return [PatternPoint(0.0, 0.0, "corner", True)] + [PatternPoint(round(radius_mm * math.cos(math.radians(angle_deg * i / steps)), 2), round(radius_mm * math.sin(math.radians(angle_deg * i / steps)), 2), "curve", i in (0, steps)) for i in range(steps + 1)]

def smooth_bezier_points(control_pts: list[Point2D], samples: int = 24) -> list[PatternPoint]:
    n = len(control_pts) - 1
    if n < 2: return [PatternPoint(x, y, "corner", True) for x, y in control_pts]
    result: list[PatternPoint] = list()
    for s in range(samples + 1):
        t = s / samples; bx, by = 0.0, 0.0
        for i, (px, py) in enumerate(control_pts):
            c = math.comb(n, i) * ((1 - t) ** (n - i)) * (t ** i); bx += c * px; by += c * py
        result.append(PatternPoint(round(bx, 2), round(by, 2), "curve", s in (0, samples)))
    return result

def trace_intersection_contour(coords_a: list[Point2D], coords_b: list[Point2D]) -> list[Point2D]:
    pa, pb = Polygon(coords_a), Polygon(coords_b)
    if not pa.is_valid: pa = pa.buffer(0)
    if not pb.is_valid: pb = pb.buffer(0)
    inter = pa.intersection(pb)
    if inter.is_empty: return list()
    if inter.geom_type == "MultiPolygon": inter = max(inter.geoms, key=lambda g: g.area)
    if not hasattr(inter, "exterior"): return list()
    return [(round(float(x), 2), round(float(y), 2)) for x, y in list(inter.exterior.coords)[:-1]]

def insert_point_on_nearest_edge(points: list, local_pt: tuple) -> bool:
    e, d, ds, _ = find_nearest_edge_info(points, local_pt)
    return insert_point_at_edge_distance(points, e, ds, True) if (e >= 0 and d <= 35.0) else False


def compute_segment_arc_length_mm(a: PatternPoint, b: PatternPoint, steps: int = 24) -> float:
    if a.ctrl_x is None or a.ctrl_y is None:
        return math.hypot(b.x - a.x, b.y - a.y)
    c1x, c1y = a.ctrl_x, a.ctrl_y
    c2x = a.ctrl2_x if a.ctrl2_x is not None else c1x
    c2y = a.ctrl2_y if a.ctrl2_y is not None else c1y
    total = 0.0
    px, py = a.x, a.y
    for s in range(1, steps + 1):
        t = s / steps; mt = 1.0 - t
        qx = (mt**3)*a.x + 3*(mt**2)*t*c1x + 3*mt*(t**2)*c2x + (t**3)*b.x
        qy = (mt**3)*a.y + 3*(mt**2)*t*c1y + 3*mt*(t**2)*c2y + (t**3)*b.y
        total += math.hypot(qx - px, qy - py)
        px, py = qx, qy
    return total

def mirror_piece_across_segment(points, seg_idx: int):
    import copy, math
    from models.project import PatternPoint
    n = len(points)
    if n < 3:
        return points
    i1 = seg_idx % n
    i2 = (seg_idx + 1) % n
    ax1, ay1 = float(points[i1].x), float(points[i1].y)
    ax2, ay2 = float(points[i2].x), float(points[i2].y)
    dx, dy = ax2 - ax1, ay2 - ay1
    d2 = dx * dx + dy * dy
    if d2 < 1e-9:
        return points

    def refl(x, y):
        t = ((x - ax1) * dx + (y - ay1) * dy) / d2
        px, py = ax1 + t * dx, ay1 + t * dy
        return round(2.0 * px - x, 2), round(2.0 * py - y, 2)

    chain = [copy.deepcopy(points[(i2 + k) % n]) for k in range(n)]
    mirrored = []
    for k in range(len(chain) - 2, 0, -1):
        src = chain[k]
        nx, ny = refl(src.x, src.y)
        mp = PatternPoint(nx, ny, "corner", src.is_grade_point)
        handle_target = mirrored[-1] if mirrored else chain[0]
        if getattr(src, "ctrl_x", None) is not None and getattr(src, "ctrl_y", None) is not None:
            if getattr(src, "ctrl2_x", None) is not None and getattr(src, "ctrl2_y", None) is not None:
                handle_target.ctrl_x, handle_target.ctrl_y = refl(src.ctrl2_x, src.ctrl2_y)
                handle_target.ctrl2_x, handle_target.ctrl2_y = refl(src.ctrl_x, src.ctrl_y)
            else:
                handle_target.ctrl_x, handle_target.ctrl_y = refl(src.ctrl_x, src.ctrl_y)
        mirrored.append(mp)

    if mirrored and getattr(chain[0], "ctrl_x", None) is not None and getattr(chain[0], "ctrl_y", None) is not None:
        if getattr(chain[0], "ctrl2_x", None) is not None and getattr(chain[0], "ctrl2_y", None) is not None:
            mirrored[-1].ctrl_x, mirrored[-1].ctrl_y = refl(chain[0].ctrl2_x, chain[0].ctrl2_y)
            mirrored[-1].ctrl2_x, mirrored[-1].ctrl2_y = refl(chain[0].ctrl_x, chain[0].ctrl_y)
        else:
            mirrored[-1].ctrl_x, mirrored[-1].ctrl_y = refl(chain[0].ctrl_x, chain[0].ctrl_y)

    out = []
    for pt in chain + mirrored:
        if not out or math.hypot(pt.x - out[-1].x, pt.y - out[-1].y) > 0.25:
            out.append(pt)
    if len(out) > 2 and math.hypot(out[0].x - out[-1].x, out[0].y - out[-1].y) <= 0.25:
        out.pop()
    return out

def apply_shrinkage_to_points(points: list[PatternPoint], shrink_x_pct: float, shrink_y_pct: float) -> None:
    sx = 1.0 + (shrink_x_pct / 100.0)
    sy = 1.0 + (shrink_y_pct / 100.0)
    for pt in points:
        pt.x = round(pt.x * sx, 2)
        pt.y = round(pt.y * sy, 2)
        if pt.ctrl_x is not None: pt.ctrl_x = round(pt.ctrl_x * sx, 2)
        if pt.ctrl_y is not None: pt.ctrl_y = round(pt.ctrl_y * sy, 2)
        if pt.ctrl2_x is not None: pt.ctrl2_x = round(pt.ctrl2_x * sx, 2)
        if pt.ctrl2_y is not None: pt.ctrl2_y = round(pt.ctrl2_y * sy, 2)
def modify_bezier_curve_length(points: list, seg_idx: int, target_len_mm: float, mode: str = "shrinkage") -> bool:
    n = len(points)
    if seg_idx < 0 or seg_idx >= n or target_len_mm <= 1.0:
        return False
    a, b = points[seg_idx], points[(seg_idx + 1) % n]
    if a.ctrl_x is None or a.ctrl_y is None:
        dx, dy = b.x - a.x, b.y - a.y
        ln = max(1.0, math.hypot(dx, dy))
        nx, ny = -dy / ln * 15.0, dx / ln * 15.0
        a.ctrl_x, a.ctrl_y = round(a.x + dx * 0.33 + nx, 2), round(a.y + dy * 0.33 + ny, 2)
        a.ctrl2_x, a.ctrl2_y = round(a.x + dx * 0.67 + nx, 2), round(a.y + dy * 0.67 + ny, 2)

    if mode in ("first_h", "last_h", "first_v", "last_v"):
        ax0, ay0, bx0, by0 = a.x, a.y, b.x, b.y
        c1x0, c1y0 = a.ctrl_x, a.ctrl_y
        c2x0 = a.ctrl2_x if a.ctrl2_x is not None else c1x0
        c2y0 = a.ctrl2_y if a.ctrl2_y is not None else c1y0
        cur0 = compute_segment_arc_length_mm(a, b)
        diff = target_len_mm - cur0
        sign = 1.0 if diff >= 0 else -1.0
        lo, hi = 0.0, abs(diff) * 2.5 + 50.0
        for _ in range(30):
            mid = (lo + hi) / 2.0 * sign
            if mode == "last_h":
                sx = 1.0 if bx0 >= ax0 else -1.0
                b.x = round(bx0 + mid * sx, 2)
                a.ctrl2_x = round(c2x0 + mid * sx * 0.7, 2)
                a.ctrl_x = round(c1x0 + mid * sx * 0.3, 2)
            elif mode == "first_h":
                sx = -1.0 if bx0 >= ax0 else 1.0
                a.x = round(ax0 + mid * sx, 2)
                a.ctrl_x = round(c1x0 + mid * sx * 0.7, 2)
                a.ctrl2_x = round(c2x0 + mid * sx * 0.3, 2)
            elif mode == "last_v":
                sy = 1.0 if by0 >= ay0 else -1.0
                b.y = round(by0 + mid * sy, 2)
                a.ctrl2_y = round(c2y0 + mid * sy * 0.7, 2)
                a.ctrl_y = round(c1y0 + mid * sy * 0.3, 2)
            elif mode == "first_v":
                sy = -1.0 if by0 >= ay0 else 1.0
                a.y = round(ay0 + mid * sy, 2)
                a.ctrl_y = round(c1y0 + mid * sy * 0.7, 2)
                a.ctrl2_y = round(c2y0 + mid * sy * 0.3, 2)
            if abs(compute_segment_arc_length_mm(a, b) - target_len_mm) < 0.02:
                break
            if (compute_segment_arc_length_mm(a, b) < target_len_mm) == (diff >= 0):
                lo = abs(mid)
            else:
                hi = abs(mid)
        return True

    if mode in ("first_diag", "last_diag", "both_diag"):
        cur = compute_segment_arc_length_mm(a, b)
        if cur < 1e-6: return False
        s = target_len_mm / cur
        if mode == "last_diag":
            ox, oy = a.x, a.y
        elif mode == "first_diag":
            ox, oy = b.x, b.y
        else:
            ox, oy = (a.x + b.x) / 2.0, (a.y + b.y) / 2.0
        a.x, a.y = round(ox + (a.x - ox) * s, 2), round(oy + (a.y - oy) * s, 2)
        b.x, b.y = round(ox + (b.x - ox) * s, 2), round(oy + (b.y - oy) * s, 2)
        a.ctrl_x, a.ctrl_y = round(ox + (a.ctrl_x - ox) * s, 2), round(oy + (a.ctrl_y - oy) * s, 2)
        if a.ctrl2_x is not None:
            a.ctrl2_x, a.ctrl2_y = round(ox + (a.ctrl2_x - ox) * s, 2), round(oy + (a.ctrl2_y - oy) * s, 2)
        return True

    # Default: Shrinkage (Both endpoints fixed, adjust curve bulge depth)
    dx, dy = b.x - a.x, b.y - a.y
    chord = math.hypot(dx, dy)
    if chord < 1e-6 or target_len_mm < chord: return False
    nx, ny = -dy / chord, dx / chord
    mid1x, mid1y = a.x + dx * 0.33, a.y + dy * 0.33
    mid2x, mid2y = a.x + dx * 0.67, a.y + dy * 0.67
    sign = 1.0 if ((a.ctrl_x - mid1x) * nx + (a.ctrl_y - mid1y) * ny) >= 0 else -1.0
    lo, hi = 0.0, target_len_mm * 1.5
    for _ in range(28):
        mid = (lo + hi) / 2.0
        a.ctrl_x, a.ctrl_y = round(mid1x + nx * mid * sign, 2), round(mid1y + ny * mid * sign, 2)
        a.ctrl2_x, a.ctrl2_y = round(mid2x + nx * mid * sign, 2), round(mid2y + ny * mid * sign, 2)
        if compute_segment_arc_length_mm(a, b) < target_len_mm: lo = mid
        else: hi = mid
    return True

def offset_curve_segment(points: list, seg_idx: int, offset_mm: float) -> bool:
    n = len(points)
    if seg_idx < 0 or seg_idx >= n:
        return False
    a, b = points[seg_idx], points[(seg_idx + 1) % n]
    dx, dy = b.x - a.x, b.y - a.y
    ln = math.hypot(dx, dy)
    if ln < 1e-6:
        return False
    nx, ny = (-dy / ln) * offset_mm, (dx / ln) * offset_mm
    a.x, a.y = round(a.x + nx, 2), round(a.y + ny, 2)
    b.x, b.y = round(b.x + nx, 2), round(b.y + ny, 2)
    if a.ctrl_x is not None and a.ctrl_y is not None:
        a.ctrl_x, a.ctrl_y = round(a.ctrl_x + nx, 2), round(a.ctrl_y + ny, 2)
    if a.ctrl2_x is not None and a.ctrl2_y is not None:
        a.ctrl2_x, a.ctrl2_y = round(a.ctrl2_x + nx, 2), round(a.ctrl2_y + ny, 2)
    return True
def set_curve_inward_with_tangent_angle(points: list, seg_idx: int, angle_deg: float = 90.0) -> bool:
    n = len(points)
    if n < 3 or seg_idx < 0 or seg_idx >= n:
        return False
    p_prev = points[(seg_idx - 1) % n]
    a = points[seg_idx]
    b = points[(seg_idx + 1) % n]
    p_next = points[(seg_idx + 2) % n]

    dx, dy = b.x - a.x, b.y - a.y
    chord = math.hypot(dx, dy)
    if chord < 1e-6:
        return False

    # Compute polygon signed area to guarantee INWARD normal direction
    area2 = sum(points[i].x * points[(i + 1) % n].y - points[(i + 1) % n].x * points[i].y for i in range(n))
    in_nx, in_ny = (-dy / chord, dx / chord) if area2 > 0 else (dy / chord, -dx / chord)

    # Incoming edge unit vector (p_prev -> a) and Outgoing edge unit vector (p_next -> b)
    e1x, e1y = a.x - p_prev.x, a.y - p_prev.y
    l1 = max(1e-6, math.hypot(e1x, e1y))
    u1x, u1y = e1x / l1, e1y / l1

    e2x, e2y = b.x - p_next.x, b.y - p_next.y
    l2 = max(1e-6, math.hypot(e2x, e2y))
    u2x, u2y = e2x / l2, e2y / l2

    # Rotate edge vectors by angle_deg (default 90 deg) toward the inward normal
    rad = math.radians(angle_deg)
    c, s = math.cos(rad), math.sin(rad)

    t1a = (u1x * c - u1y * s, u1x * s + u1y * c)
    t1b = (u1x * c + u1y * s, -u1x * s + u1y * c)
    t1 = t1a if (t1a[0] * in_nx + t1a[1] * in_ny) >= (t1b[0] * in_nx + t1b[1] * in_ny) else t1b

    t2a = (u2x * c - u2y * s, u2x * s + u2y * c)
    t2b = (u2x * c + u2y * s, -u2x * s + u2y * c)
    t2 = t2a if (t2a[0] * in_nx + t2a[1] * in_ny) >= (t2b[0] * in_nx + t2b[1] * in_ny) else t2b

    handle_len = chord * 0.35
    a.ctrl_x = round(a.x + t1[0] * handle_len, 2)
    a.ctrl_y = round(a.y + t1[1] * handle_len, 2)
    a.ctrl2_x = round(b.x + t2[0] * handle_len, 2)
    a.ctrl2_y = round(b.y + t2[1] * handle_len, 2)
    return True



def move_points_with_handles(points: list, target_indices: set, dx: float, dy: float) -> None:
    n = len(points)
    if n == 0 or (abs(dx) < 1e-6 and abs(dy) < 1e-6):
        return
    for idx in target_indices:
        if 0 <= idx < n:
            pt = points[idx]
            pt.x = round(pt.x + dx, 2)
            pt.y = round(pt.y + dy, 2)
            if pt.ctrl_x is not None and pt.ctrl_y is not None:
                pt.ctrl_x = round(pt.ctrl_x + dx, 2)
                pt.ctrl_y = round(pt.ctrl_y + dy, 2)
            prev_pt = points[(idx - 1) % n]
            if prev_pt.ctrl2_x is not None and prev_pt.ctrl2_y is not None:
                prev_pt.ctrl2_x = round(prev_pt.ctrl2_x + dx, 2)
                prev_pt.ctrl2_y = round(prev_pt.ctrl2_y + dy, 2)

def align_selected_points(points: list, target_indices: set, axis: str = 'H') -> bool:
    idxs = [i for i in sorted(target_indices) if 0 <= i < len(points)]
    if len(idxs) < 2:
        return False
    ref = points[idxs[0]]   # first selected point is the alignment reference (was points[idxs] -> TypeError)
    for i in idxs:
        dx = 0.0 if axis == 'H' else round(ref.x - points[i].x, 2)
        dy = round(ref.y - points[i].y, 2) if axis == 'H' else 0.0
        move_points_with_handles(points, {i}, dx, dy)
    return True
