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


def compute_graded_polygons(piece: PatternPiece, sizes: list = None, base_size: str = "M") -> dict:
    """
    Generate size polygons.

    Grade Points own grading deltas.
    Curve Points receive interpolated displacement between surrounding
    Grade Points and do not independently own grading data.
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

    for size_index, size in enumerate(sizes):
        step = size_index - base_idx
        deltas = [(0.0, 0.0) for _ in points]

        # Only Grade Points receive independent deltas.
        for point_index in anchors:
            point = points[point_index]
            dx, dy, found = _spd_read_point_delta(
                point, point_index, size, base_size, rules
            )

            # Preserve the legacy proportional fallback for Grade Points.
            if not found and size != base_size:
                rx = (float(point.x) - cx) / half_w
                ry = (float(point.y) - cy) / half_h
                dx = round(step * 10.0 * rx, 2)
                dy = round(step * 6.0 * ry, 2)

            deltas[point_index] = (dx, dy)

        # Curve Points interpolate between adjacent Grade Points.
        if len(anchors) >= 2:
            for anchor_position, start_index in enumerate(anchors):
                end_index = anchors[(anchor_position + 1) % len(anchors)]
                span = _spd_forward_distance(points, start_index, end_index)
                if span <= 1e-9:
                    continue

                distance = 0.0
                index = start_index
                while True:
                    next_index = (index + 1) % len(points)
                    a, b = points[index], points[next_index]
                    distance += math.hypot(
                        float(b.x) - float(a.x),
                        float(b.y) - float(a.y)
                    )

                    if next_index == end_index:
                        break

                    if next_index not in anchors:
                        t = max(0.0, min(1.0, distance / span))
                        start_dx, start_dy = deltas[start_index]
                        end_dx, end_dy = deltas[end_index]
                        deltas[next_index] = (
                            start_dx + (end_dx - start_dx) * t,
                            start_dy + (end_dy - start_dy) * t
                        )

                    index = next_index

        polygon = []
        for point_index, point in enumerate(points):
            dx, dy = deltas[point_index]
            polygon.append((
                round(float(point.x) + dx, 2),
                round(float(point.y) + dy, 2)
            ))

        result[size] = polygon

    return result

