# -*- coding: utf-8 -*-
"""
MarkerNest Advanced Industrial Algorithms Module
Implements:
- Alg 23: Common Line Cutting (CLC) / Shared Cut-Edge
- Alg 24: Stripe & Check Repeat Grid Matching
- Alg 25: Fabric Defect Map Avoidance
- Alg 26: Color Shading & Sectional Bundle Nesting
- Alg 27: Step Laying / Stepped Ratio Lay-Plan
- Alg 28: Cut Order Planning (COP) Optimizer
- Alg 29: Force-Field / Liquid Gravity Compaction
- Alg 32: Anisotropic Fabric Shrinkage Scaling Matrix
"""

import math
from typing import List, Tuple, Dict, Any, Optional
from shapely.geometry import Polygon, LineString, Point, box
from shapely.affinity import scale, translate

def apply_anisotropic_shrinkage(polygon: Polygon, shrinkage_length_pct: float, shrinkage_width_pct: float) -> Polygon:
    sx = 1.0 / (1.0 - (shrinkage_length_pct / 100.0)) if shrinkage_length_pct < 100.0 else 1.0
    sy = 1.0 / (1.0 - (shrinkage_width_pct / 100.0)) if shrinkage_width_pct < 100.0 else 1.0
    return scale(polygon, xfact=sx, yfact=sy, origin=(0.0, 0.0))

class StripePlaidMatcher:
    def __init__(self, repeat_x: float, repeat_y: float):
        self.rx = max(1.0, float(repeat_x))
        self.ry = max(1.0, float(repeat_y))

    def align_piece_to_grid(self, poly: Polygon, pt: Tuple[float, float], phase: Tuple[float, float] = (0.0, 0.0)) -> Polygon:
        target_x = round((pt[0] - phase[0]) / self.rx) * self.rx + phase[0]
        target_y = round((pt[1] - phase[1]) / self.ry) * self.ry + phase[1]
        return translate(poly, xoff=target_x - pt[0], yoff=target_y - pt[1])

class FabricDefectManager:
    def __init__(self, fabric_width: float):
        self.fabric_width = fabric_width
        self.defects: List[Polygon] = []

    def add_defect(self, x: float, y: float, w: float, h: float):
        self.defects.append(box(x, y, x + w, y + h))

    def is_placement_safe(self, poly: Polygon) -> bool:
        for d in self.defects:
            if poly.intersects(d):
                inter = poly.intersection(d)
                if not inter.is_empty and inter.area > 1e-4:
                    return False
        return True

class SectionalBundleManager:
    def __init__(self, total_bundles: int, estimated_marker_len: float):
        self.sec_len = estimated_marker_len / max(1, total_bundles)

    def is_in_bundle_zone(self, poly: Polygon, bundle_index: int, tol_pct: float = 0.2) -> bool:
        minx, _, maxx, _ = poly.bounds
        z_min = bundle_index * self.sec_len - (self.sec_len * tol_pct)
        z_max = (bundle_index + 1) * self.sec_len + (self.sec_len * tol_pct)
        return minx >= z_min and maxx <= z_max

def calculate_step_lay_plan(size_quantities: Dict[str, int], max_ply_capacity: int = 100) -> List[Dict[str, Any]]:
    steps = []
    rem = dict(size_quantities)
    while any(q > 0 for q in rem.values()):
        active = [s for s, q in rem.items() if q > 0]
        plies = min(min(rem[s] for s in active), max_ply_capacity)
        ratios = {s: rem[s] // plies for s in active if rem[s] // plies > 0}
        for s, r in ratios.items():
            rem[s] -= r * plies
        steps.append({"plies": plies, "sizes": ratios})
    return steps

def solve_cut_order_planning(order_quantities: Dict[str, int], max_plies: int = 80) -> List[Dict[str, Any]]:
    solution = []
    rem = dict(order_quantities)
    for size, qty in sorted(rem.items(), key=lambda x: x[1], reverse=True):
        if rem[size] <= 0:
            continue
        plies = min(max_plies, rem[size])
        ratio = max(1, rem[size] // plies)
        solution.append({"marker": f"M_{size}", "size": size, "ratio": ratio, "plies": plies})
        rem[size] -= (plies * ratio)
    return solution

def force_field_liquid_compact(polys: List[Polygon], fabric_width: float, steps: int = 10) -> List[Polygon]:
    compacted = list(polys)
    for _ in range(steps):
        for i in range(len(compacted)):
            for dx, dy in [(-2.0, 0.0), (0.0, -2.0), (-1.4, -1.4)]:
                c = translate(compacted[i], xoff=dx, yoff=dy)
                if c.bounds[0] < 0.0 or c.bounds[1] < 0.0 or c.bounds[3] > fabric_width:
                    continue
                if not any(i != j and c.intersects(compacted[j]) and c.intersection(compacted[j]).area > 1e-4 for j in range(len(compacted))):
                    compacted[i] = c
                    break
    return compacted

def detect_and_merge_common_lines(p_a: Polygon, p_b: Polygon, tolerance: float = 0.5) -> Optional[LineString]:
    if p_a.distance(p_b) <= tolerance:
        inter = p_a.exterior.intersection(p_b.buffer(tolerance))
        if isinstance(inter, LineString) and inter.length > 5.0:
            return inter
        elif hasattr(inter, "geoms"):
            lines = [g for g in inter.geoms if isinstance(g, LineString)]
            if lines:
                return max(lines, key=lambda l: l.length)
    return None
