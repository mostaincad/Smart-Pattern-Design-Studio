import math
from models.project import PatternPiece, PatternPoint

DEFAULT_SIZE_SET = ["XXS", "XS", "S", "M", "L", "XL", "XXL", "XXXL"]
SIZE_COLORS = {
    "XXS": "#0284C7", "XS": "#059669", "S": "#16A34A", "M": "#111827",
    "L": "#D97706", "XL": "#DC2626", "XXL": "#7C3AED", "XXXL": "#DB2777"
}

def align_grainline_axis(piece: PatternPiece, mode: str = "H") -> None:
    xs = [p.x for p in piece.points]
    ys = [p.y for p in piece.points]
    if not xs or not ys:
        return
    cx, cy = (min(xs) + max(xs)) / 2.0, (min(ys) + max(ys)) / 2.0
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    if mode == "H":
        span = max(30.0, w * 0.65)
        piece.grainline = ((round(cx - span / 2.0, 2), round(cy, 2)), (round(cx + span / 2.0, 2), round(cy, 2)))
    else:
        span = max(30.0, h * 0.65)
        piece.grainline = ((round(cx, 2), round(cy - span / 2.0, 2)), (round(cx, 2), round(cy + span / 2.0, 2)))

def _spd_is_grade_anchor(point):
    """Return True only for points that own independent grading data."""
    explicit = getattr(point, "is_grade_point", None)
    if explicit is not None:
        return bool(explicit)

    point_type = str(getattr(point, "point_type", "")).lower()
    if point_type in {"curve", "curve_point", "control", "control_point"}:
        return False

    return True

def _spd_read_point_delta(point, point_index, size, base_size, rules):
    """Read explicit grading data, then preserve legacy anchor fallback."""
    dx = dy = 0.0
    try:
        point_rule = rules.get(point_index, {}) if isinstance(rules, dict) else {}
        if isinstance(point_rule, dict) and size in point_rule:
            value = point_rule[size]
            dx, dy = float(value[0]), float(value[1])
            return dx, dy, True
    except (TypeError, ValueError, IndexError, KeyError):
        pass

    grade_data = getattr(point, "x9_grade", None)
    if isinstance(grade_data, dict):
        value = grade_data.get(size)
        if value is None:
            value = grade_data.get(str(size))
        if isinstance(value, (tuple, list)) and len(value) >= 2:
            try:
                return float(value[0]), float(value[1]), True
            except (TypeError, ValueError):
                pass
        elif isinstance(value, dict):
            try:
                return float(value.get("dx", 0.0)), float(value.get("dy", 0.0)), True
            except (TypeError, ValueError):
                pass

    return 0.0, 0.0, False

def _spd_forward_distance(points, start_index, end_index):
    """Forward polyline distance, including a possible closed-contour wrap."""
    count = len(points)
    if count < 2 or start_index == end_index:
        return 0.0
    total = 0.0
    index = start_index
    while index != end_index:
        next_index = (index + 1) % count
        a, b = points[index], points[next_index]
        total += math.hypot(float(b.x) - float(a.x), float(b.y) - float(a.y))
        index = next_index
    return total

def _spd_collect_span_indices(count: int, start_index: int, end_index: int) -> list:
    if count < 2 or start_index == end_index:
        return [start_index]
    indices = [start_index]
    idx = start_index
    while idx != end_index:
        idx = (idx + 1) % count
        indices.append(idx)
    return indices

def compute_graded_polygons(piece: PatternPiece, sizes: list = None, base_size: str = "M") -> dict:
    """
    Generate size polygons with smooth Local-Frame Curve Preservation.
    Preserves all existing anchors, rules, and backward compatibility.
    """
    points = list(getattr(piece, "points", []) or [])
    if not points:
        return {size: [] for size in (sizes or getattr(piece, "size_set", DEFAULT_SIZE_SET) or [])}

    sizes = list(sizes or getattr(piece, "size_set", DEFAULT_SIZE_SET) or [])
    if not sizes:
        return {}

    if base_size not in sizes:
        base_size = sizes[len(sizes) // 2]

    base_idx = sizes.index(base_size)
    rules = getattr(piece, "grade_rules", {}) or {}
    if not isinstance(rules, dict):
        rules = {}

    xs = [float(p.x) for p in points]
    ys = [float(p.y) for p in points]
    min_x, max_x = min(xs), max(xs)
    min_y, max_y = min(ys), max(ys)
    cx = (min_x + max_x) / 2.0
    cy = (min_y + max_y) / 2.0
    half_w = max(1.0, (max_x - min_x) / 2.0)
    half_h = max(1.0, (max_y - min_y) / 2.0)

    anchors = [i for i, point in enumerate(points) if _spd_is_grade_anchor(point)]
    result = {}
    n_pts = len(points)

    for size_index, size in enumerate(sizes):
        step = size_index - base_idx
        deltas = [(0.0, 0.0) for _ in points]

        for point_index in anchors:
            point = points[point_index]
            dx, dy, found = _spd_read_point_delta(point, point_index, size, base_size, rules)

            if not found and size != base_size:
                rx = (float(point.x) - cx) / half_w
                ry = (float(point.y) - cy) / half_h
                dx = round(step * 10.0 * rx, 2)
                dy = round(step * 6.0 * ry, 2)

            deltas[point_index] = (dx, dy)

        if len(anchors) >= 2:
            for anchor_pos, start_idx in enumerate(anchors):
                end_idx = anchors[(anchor_pos + 1) % len(anchors)]
                span_indices = _spd_collect_span_indices(n_pts, start_idx, end_idx)
                if len(span_indices) <= 2:
                    continue

                p0_x, p0_y = float(points[start_idx].x), float(points[start_idx].y)
                p1_x, p1_y = float(points[end_idx].x), float(points[end_idx].y)

                vx, vy = p1_x - p0_x, p1_y - p0_y
                base_chord = math.hypot(vx, vy)

                sdx, sdy = deltas[start_idx]
                edx, edy = deltas[end_idx]

                np0_x, np0_y = p0_x + sdx, p0_y + sdy
                np1_x, np1_y = p1_x + edx, p1_y + edy
                nvx, nvy = np1_x - np0_x, np1_y - np0_y
                new_chord = math.hypot(nvx, nvy)

                if base_chord > 1e-6 and new_chord > 1e-6:
                    ux, uy = vx / base_chord, vy / base_chord
                    nx, ny = -uy, ux

                    nux, nuy = nvx / new_chord, nvy / new_chord
                    nnx, nny = -nuy, nux
                    scale_ratio = new_chord / base_chord

                    for k in range(1, len(span_indices) - 1):
                        mid_idx = span_indices[k]
                        if mid_idx in anchors:
                            continue
                        mx, my = float(points[mid_idx].x), float(points[mid_idx].y)
                        rel_x, rel_y = mx - p0_x, my - p0_y

                        t = (rel_x * ux + rel_y * uy) / base_chord
                        h = (rel_x * nx + rel_y * ny)

                        new_mx = np0_x + (t * new_chord) * nux + (h * scale_ratio) * nnx
                        new_my = np0_y + (t * new_chord) * nuy + (h * scale_ratio) * nny
                        deltas[mid_idx] = (new_mx - mx, new_my - my)
                else:
                    span = _spd_forward_distance(points, start_idx, end_idx)
                    acc = 0.0
                    for k in range(1, len(span_indices) - 1):
                        mid_idx = span_indices[k]
                        acc += math.hypot(
                            float(points[mid_idx].x) - float(points[span_indices[k - 1]].x),
                            float(points[mid_idx].y) - float(points[span_indices[k - 1]].y)
                        )
                        t = (acc / span) if span > 1e-6 else 0.0
                        deltas[mid_idx] = (sdx + (edx - sdx) * t, sdy + (edy - sdy) * t)

        graded_pts = []
        for idx, pt in enumerate(points):
            dx, dy = deltas[idx]
            gx, gy = float(pt.x) + dx, float(pt.y) + dy
            c1x = (float(pt.ctrl_x) + dx) if pt.ctrl_x is not None else None
            c1y = (float(pt.ctrl_y) + dy) if pt.ctrl_y is not None else None
            c2x = (float(pt.ctrl2_x) + dx) if pt.ctrl2_x is not None else None
            c2y = (float(pt.ctrl2_y) + dy) if pt.ctrl2_y is not None else None
            graded_pts.append((gx, gy, c1x, c1y, c2x, c2y))

        polygon = []
        for i in range(n_pts):
            ax, ay, c1x, c1y, c2x, c2y = graded_pts[i]
            bx, by, _, _, _, _ = graded_pts[(i + 1) % n_pts]
            if c1x is not None and c1y is not None:
                h2x = c2x if c2x is not None else c1x
                h2y = c2y if c2y is not None else c1y
                for s in range(16):
                    t = s / 16.0
                    mt = 1.0 - t
                    qx = (mt ** 3) * ax + 3 * (mt ** 2) * t * c1x + 3 * mt * (t ** 2) * h2x + (t ** 3) * bx
                    qy = (mt ** 3) * ay + 3 * (mt ** 2) * t * c1y + 3 * mt * (t ** 2) * h2y + (t ** 3) * by
                    polygon.append((round(qx, 2), round(qy, 2)))
            else:
                polygon.append((round(ax, 2), round(ay, 2)))

        result[size] = polygon

    return result
