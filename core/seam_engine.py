import math

from shapely.geometry import Polygon
from shapely.validation import explain_validity

Point2D = tuple[float, float]

def calculate_mitre_ratio(poly: Polygon, vertex_idx: int) -> float:
    coords = list(poly.exterior.coords)[:-1]
    n = len(coords)
    if n < 3:
        return 1.0
    prev_pt = coords[(vertex_idx - 1) % n]
    curr_pt = coords[vertex_idx]
    next_pt = coords[(vertex_idx + 1) % n]

    v1 = (prev_pt[0] - curr_pt[0], prev_pt[1] - curr_pt[1])
    v2 = (next_pt[0] - curr_pt[0], next_pt[1] - curr_pt[1])
    len1, len2 = math.hypot(*v1), math.hypot(*v2)
    if len1 == 0 or len2 == 0:
        return 1.0

    v1 = (v1[0] / len1, v1[1] / len1)
    v2 = (v2[0] / len2, v2[1] / len2)
    dot = max(-1.0, min(1.0, v1[0] * v2[0] + v1[1] * v2[1]))
    theta = math.acos(dot)
    if theta < 1e-8:
        return 999.0
    return 1.0 / math.sin(theta / 2.0)

def will_be_bevelled(angle_deg: float, mitre_limit: float = 2.5) -> bool:
    theta = math.radians(angle_deg)
    if theta < 1e-8:
        return True
    return (1.0 / math.sin(theta / 2.0)) > mitre_limit

def generate_cut_contour(
    seam_points: list[Point2D],
    allowance_mm: float = 10.0,
    join_style: str = "mitre",
    mitre_limit: float = 2.5,
    quad_segs: int = 12
) -> tuple[list[Point2D], bool, str]:
    if len(seam_points) < 3:
        return seam_points, False, "Contour requires at least 3 points."

    poly = Polygon(seam_points)
    if not poly.is_valid:
        poly = poly.buffer(0)
        if not poly.is_valid or poly.is_empty:
            return seam_points, False, f"Invalid seam contour: {explain_validity(poly)}"

    if allowance_mm <= 0.0:
        coords = list(poly.exterior.coords)[:-1]
        return [(float(x), float(y)) for x, y in coords], True, "Zero seam allowance"

    offset_poly = poly.buffer(
        distance=allowance_mm,
        join_style=join_style,
        mitre_limit=mitre_limit,
        quad_segs=quad_segs
    )

    if offset_poly.is_empty or not offset_poly.is_valid:
        return seam_points, False, "Offset generation failed."

    if offset_poly.geom_type == "MultiPolygon":
        offset_poly = max(offset_poly.geoms, key=lambda g: g.area)

    cut_coords = list(offset_poly.exterior.coords)[:-1]
    return [(float(x), float(y)) for x, y in cut_coords], True, "Valid cut contour"



# ---------------------------------------------------------------------------------------------
# 2026-12 stage 2: per-edge seam allowance (edge_sa_overrides / hem allowance)
# ---------------------------------------------------------------------------------------------
def _line_intersection(p1, d1, p2, d2):
    """Intersection of p1 + s*d1 and p2 + t*d2; None when (nearly) parallel."""
    den = d1[0] * d2[1] - d1[1] * d2[0]
    if abs(den) < 1e-9:
        return None
    s_ = ((p2[0] - p1[0]) * d2[1] - (p2[1] - p1[1]) * d2[0]) / den
    return (p1[0] + s_ * d1[0], p1[1] + s_ * d1[1])


def generate_cut_contour_per_edge(
    seam_points: list[Point2D],
    segment_allowances: list[float],
    join_style: str = "mitre",
    mitre_limit: float = 2.5,
    quad_segs: int = 12,
) -> tuple[list[Point2D], bool, str]:
    """Offset a closed seam contour with an individual allowance per segment.

    segment_allowances[k] is the allowance of the segment seam_points[k] -> seam_points[k+1].
    Consecutive offset lines are intersected (mitre). A corner whose mitre would extend more
    than mitre_limit x the larger allowance is bevelled; join_style "round" fills convex corners
    with a circular arc where both allowances are equal (unequal allowances meet in a mitre,
    so the cut line never exceeds either allowance); "bevel" always bevels convex corners.
    The result is unioned with the seam polygon and cleaned with shapely, so the cut line never
    falls inside the seam line.
    """
    pts = [(float(x), float(y)) for x, y in seam_points]
    n = len(pts)
    if n < 3 or len(segment_allowances) != n:
        return seam_points, False, "Per-edge contour requires one allowance per seam segment."
    poly = Polygon(pts)
    if not poly.is_valid:
        poly = poly.buffer(0)
        if not poly.is_valid or poly.is_empty:
            return seam_points, False, f"Invalid seam contour: {explain_validity(poly)}"
    area2 = sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))
    sign = -1.0 if area2 > 0 else 1.0        # outward normal side for this orientation
    # drop zero-length segments, keep their allowance with the next segment
    segs = []
    for k in range(n):
        a, b = pts[k], pts[(k + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(dx, dy)
        if ln < 1e-9:
            continue
        ux, uy = dx / ln, dy / ln
        nx, ny = -uy * sign, ux * sign
        d = max(0.0, float(segment_allowances[k]))
        segs.append(((a[0] + nx * d, a[1] + ny * d), (b[0] + nx * d, b[1] + ny * d), (ux, uy), d, b))
    m = len(segs)
    if m < 3:
        return seam_points, False, "Degenerate seam contour."
    out: list[Point2D] = []
    for k in range(m):
        s0, e0, u0, d0, vtx = segs[k]
        s1, e1, u1, d1, _ = segs[(k + 1) % m]
        cross = u0[0] * u1[1] - u0[1] * u1[0]
        convex = (cross * -sign) > 1e-9      # outer (convex) corner of the seam contour
        ip = _line_intersection(s0, u0, s1, u1)
        if ip is None:
            out.append(e0)
            if math.hypot(e0[0] - s1[0], e0[1] - s1[1]) > 1e-6:
                out.append(s1)
            continue
        too_long = math.hypot(ip[0] - vtx[0], ip[1] - vtx[1]) > mitre_limit * max(d0, d1, 1e-9)
        if convex and join_style == "round" and abs(d0 - d1) < 1e-6:
            a0 = math.atan2(e0[1] - vtx[1], e0[0] - vtx[0])
            a1 = math.atan2(s1[1] - vtx[1], s1[0] - vtx[0])
            da = a1 - a0
            while da > math.pi:
                da -= 2 * math.pi
            while da < -math.pi:
                da += 2 * math.pi
            steps = max(2, int(abs(da) / (math.pi / 2) * quad_segs))
            for j in range(steps + 1):
                t = j / steps
                r = d0
                ang = a0 + da * t
                out.append((vtx[0] + r * math.cos(ang), vtx[1] + r * math.sin(ang)))
        elif convex and (join_style == "bevel" or too_long):
            out.append(e0)
            out.append(s1)
        else:
            out.append(ip)
    cut = Polygon(out)
    if not cut.is_valid:
        cut = cut.buffer(0)
    cut = cut.union(poly)
    if cut.is_empty:
        return seam_points, False, "Offset generation failed."
    if cut.geom_type == "MultiPolygon":
        cut = max(cut.geoms, key=lambda g: g.area)
    coords = list(cut.exterior.coords)[:-1]
    return [(float(x), float(y)) for x, y in coords], True, "Valid cut contour (per-edge allowance)"
