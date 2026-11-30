import math

from models.project import PatternPiece


def _rotate_pt(x: float, y: float, cx: float, cy: float, cos_a: float, sin_a: float) -> tuple[float, float]:
    dx, dy = float(x) - float(cx), float(y) - float(cy)
    return (float(cx) + dx * cos_a - dy * sin_a, float(cy) + dx * sin_a + dy * cos_a)

def marry_pieces_exact(
    mobile_piece: PatternPiece,
    mobile_pt_idx: int,
    fixed_piece: PatternPiece,
    fixed_pt_idx: int,
) -> tuple[float, float]:
    mp = mobile_piece.points[mobile_pt_idx]
    fp = fixed_piece.points[fixed_pt_idx]
    mpx, mpy = float(mobile_piece.position[0]), float(mobile_piece.position[1])
    fpx, fpy = float(fixed_piece.position[0]), float(fixed_piece.position[1])

    sx, sy = mpx + float(mp.x), mpy + float(mp.y)
    tx, ty = fpx + float(fp.x), fpy + float(fp.y)
    dx, dy = tx - sx, ty - sy
    mobile_piece.position = (mpx + dx, mpy + dy)
    return (dx, dy)

def assembly_pieces_exact(
    mobile_piece: PatternPiece,
    m_idx1: int,
    m_idx2: int,
    fixed_piece: PatternPiece,
    f_idx1: int,
    f_idx2: int,
) -> float:
    mpx, mpy = float(mobile_piece.position[0]), float(mobile_piece.position[1])
    fpx, fpy = float(fixed_piece.position[0]), float(fixed_piece.position[1])

    m1 = mobile_piece.points[m_idx1]
    m2 = mobile_piece.points[m_idx2]
    f1 = fixed_piece.points[f_idx1]
    f2 = fixed_piece.points[f_idx2]

    sm1x, sm1y = mpx + float(m1.x), mpy + float(m1.y)
    sm2x, sm2y = mpx + float(m2.x), mpy + float(m2.y)
    sf1x, sf1y = fpx + float(f1.x), fpy + float(f1.y)
    sf2x, sf2y = fpx + float(f2.x), fpy + float(f2.y)

    ang_m = math.atan2(sm2y - sm1y, sm2x - sm1x)
    ang_f = math.atan2(sf2y - sf1y, sf2x - sf1x)
    theta = ang_f - ang_m
    cos_a, sin_a = math.cos(theta), math.sin(theta)

    ax, ay = float(m1.x), float(m1.y)
    for pt in getattr(mobile_piece, "points", list()):
        pt.x, pt.y = _rotate_pt(pt.x, pt.y, ax, ay, cos_a, sin_a)
        if getattr(pt, "ctrl_x", None) is not None and getattr(pt, "ctrl_y", None) is not None:
            pt.ctrl_x, pt.ctrl_y = _rotate_pt(pt.ctrl_x, pt.ctrl_y, ax, ay, cos_a, sin_a)
        if getattr(pt, "ctrl2_x", None) is not None and getattr(pt, "ctrl2_y", None) is not None:
            pt.ctrl2_x, pt.ctrl2_y = _rotate_pt(pt.ctrl2_x, pt.ctrl2_y, ax, ay, cos_a, sin_a)
        if isinstance(getattr(pt, "x9_grade", None), dict):
            for sz, vec in pt.x9_grade.items():
                gx, gy = float(vec[0]), float(vec[1])
                pt.x9_grade[sz] = [gx * cos_a - gy * sin_a, gx * sin_a + gy * cos_a]

    for il in getattr(mobile_piece, "internal_lines", list()):
        il.x1, il.y1 = _rotate_pt(il.x1, il.y1, ax, ay, cos_a, sin_a)
        il.x2, il.y2 = _rotate_pt(il.x2, il.y2, ax, ay, cos_a, sin_a)

    for nt in getattr(mobile_piece, "notches", list()):
        nt.x, nt.y = _rotate_pt(nt.x, nt.y, ax, ay, cos_a, sin_a)

    if getattr(mobile_piece, "grainline", None):
        (g1x, g1y), (g2x, g2y) = mobile_piece.grainline
        mobile_piece.grainline = (
            _rotate_pt(g1x, g1y, ax, ay, cos_a, sin_a),
            _rotate_pt(g2x, g2y, ax, ay, cos_a, sin_a),
        )

    new_m1_scene_x = mpx + float(mobile_piece.points[m_idx1].x)
    new_m1_scene_y = mpy + float(mobile_piece.points[m_idx1].y)
    mobile_piece.position = (mpx + (sf1x - new_m1_scene_x), mpy + (sf1y - new_m1_scene_y))
    return math.degrees(theta)

def sample_edge_polyline(piece: PatternPiece, seg_idx: int, steps: int = 24) -> list[tuple[float, float]]:
    n = len(piece.points)
    a = piece.points[seg_idx % n]
    b = piece.points[(seg_idx + 1) % n]
    px, py = float(piece.position[0]), float(piece.position[1])
    if getattr(a, "ctrl_x", None) is not None and getattr(a, "ctrl_y", None) is not None:
        c1x, c1y = float(a.ctrl_x), float(a.ctrl_y)
        c2x = float(a.ctrl2_x) if getattr(a, "ctrl2_x", None) is not None else c1x
        c2y = float(a.ctrl2_y) if getattr(a, "ctrl2_y", None) is not None else c1y
        pts = list()
        for s in range(steps + 1):
            t = s / float(steps)
            mt = 1.0 - t
            qx = (mt**3)*float(a.x) + 3*(mt**2)*t*c1x + 3*mt*(t**2)*c2x + (t**3)*float(b.x)
            qy = (mt**3)*float(a.y) + 3*(mt**2)*t*c1y + 3*mt*(t**2)*c2y + (t**3)*float(b.y)
            pts.append((px + qx, py + qy))
        return pts
    return [(px + float(a.x), py + float(a.y)), (px + float(b.x), py + float(b.y))]

def polyline_arc_length(pts: list[tuple[float, float]]) -> float:
    return sum(math.hypot(pts[i+1][0] - pts[i][0], pts[i+1][1] - pts[i][1]) for i in range(len(pts) - 1))

def walk_piece_along_edge(
    mobile_piece: PatternPiece,
    mobile_seg_idx: int,
    fixed_piece: PatternPiece,
    fixed_seg_idx: int,
    fraction: float = 0.0,
) -> dict[str, float]:
    f_poly = sample_edge_polyline(fixed_piece, fixed_seg_idx, steps=40)
    m_poly = sample_edge_polyline(mobile_piece, mobile_seg_idx, steps=40)
    f_len = polyline_arc_length(f_poly)
    m_len = polyline_arc_length(m_poly)
    frac = max(0.0, min(1.0, float(fraction)))

    def _point_and_tangent_at(poly: list[tuple[float, float]], target_s: float):
        acc = 0.0
        for i in range(len(poly) - 1):
            x1, y1 = poly[i]
            x2, y2 = poly[i + 1]
            seg_l = math.hypot(x2 - x1, y2 - y1)
            if seg_l > 1e-9 and (acc + seg_l >= target_s or i == len(poly) - 2):
                local_t = max(0.0, min(1.0, (target_s - acc) / seg_l))
                cx = x1 + (x2 - x1) * local_t
                cy = y1 + (y2 - y1) * local_t
                ang = math.atan2(y2 - y1, x2 - x1)
                return (cx, cy, ang)
            acc += seg_l
        x1, y1 = poly[0]
        x2, y2 = poly[-1]
        return (x2, y2, math.atan2(y2 - y1, x2 - x1))

    s_fixed = frac * min(f_len, m_len)
    fx, fy, f_ang = _point_and_tangent_at(f_poly, s_fixed)
    mx, my, m_ang = _point_and_tangent_at(m_poly, s_fixed)

    mpx, mpy = float(mobile_piece.position[0]), float(mobile_piece.position[1])
    ax, ay = mx - mpx, my - mpy
    theta = f_ang - m_ang
    cos_a, sin_a = math.cos(theta), math.sin(theta)

    for pt in getattr(mobile_piece, "points", list()):
        pt.x, pt.y = _rotate_pt(pt.x, pt.y, ax, ay, cos_a, sin_a)
        if getattr(pt, "ctrl_x", None) is not None and getattr(pt, "ctrl_y", None) is not None:
            pt.ctrl_x, pt.ctrl_y = _rotate_pt(pt.ctrl_x, pt.ctrl_y, ax, ay, cos_a, sin_a)
        if getattr(pt, "ctrl2_x", None) is not None and getattr(pt, "ctrl2_y", None) is not None:
            pt.ctrl2_x, pt.ctrl2_y = _rotate_pt(pt.ctrl2_x, pt.ctrl2_y, ax, ay, cos_a, sin_a)

    for il in getattr(mobile_piece, "internal_lines", list()):
        il.x1, il.y1 = _rotate_pt(il.x1, il.y1, ax, ay, cos_a, sin_a)
        il.x2, il.y2 = _rotate_pt(il.x2, il.y2, ax, ay, cos_a, sin_a)

    for nt in getattr(mobile_piece, "notches", list()):
        nt.x, nt.y = _rotate_pt(nt.x, nt.y, ax, ay, cos_a, sin_a)

    if getattr(mobile_piece, "grainline", None):
        (g1x, g1y), (g2x, g2y) = mobile_piece.grainline
        mobile_piece.grainline = (
            _rotate_pt(g1x, g1y, ax, ay, cos_a, sin_a),
            _rotate_pt(g2x, g2y, ax, ay, cos_a, sin_a),
        )

    mobile_piece.position = (fx - ax, fy - ay)
    return {
        "fixed_length_mm": f_len,
        "mobile_length_mm": m_len,
        "diff_mm": m_len - f_len,
        "walked_mm": s_fixed,
    }
