import math
from typing import List, Tuple
from shapely.geometry import Polygon
from shapely.validation import explain_validity

Point2D = Tuple[float, float]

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
    seam_points: List[Point2D],
    allowance_mm: float = 10.0,
    join_style: str = "mitre",
    mitre_limit: float = 2.5,
    quad_segs: int = 12
) -> Tuple[List[Point2D], bool, str]:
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
