# -*- coding: utf-8 -*-
"""
MarkerNest CNC Toolpath Optimization Module
Implements:
- Alg 30: CNC Knife Tangent Compensation & Corner Overcut Loops
- Alg 31: Traveling Salesperson Problem (TSP) Cut-Path Optimizer
"""

import math
from typing import List, Tuple
from shapely.geometry import Polygon

def generate_knife_compensated_path(poly: Polygon, blade_thickness: float = 1.2, max_angle: float = 65.0, loop_r: float = 2.0) -> List[Tuple[float, float]]:
    coords = list(poly.exterior.coords)
    if not coords:
        return []
    path = []
    n = len(coords) - 1
    for i in range(n):
        p0, p1, p2 = coords[(i-1+n)%n], coords[i], coords[(i+1)%n]
        v1 = (p1[0] - p0[0], p1[1] - p0[1])
        v2 = (p2[0] - p1[0], p2[1] - p1[1])
        l1, l2 = math.hypot(*v1), math.hypot(*v2)
        path.append(p1)
        if l1 > 1e-4 and l2 > 1e-4:
            cos_a = max(-1.0, min(1.0, (v1[0]*v2[0] + v1[1]*v2[1]) / (l1 * l2)))
            if math.degrees(math.acos(cos_a)) > max_angle:
                path.append((p1[0] + (v1[0]/l1)*loop_r, p1[1] + (v1[1]/l1)*loop_r))
                path.append((p1[0] - (v2[0]/l2)*(loop_r*0.5), p1[1] - (v2[0]/l2)*(loop_r*0.5)))
    path.append(path[0])
    return path

def optimize_cut_sequence_tsp(polys: List[Polygon]) -> List[int]:
    if not polys:
        return []
    pts = [p.centroid.coords[0] for p in polys]
    unvisited = set(range(1, len(pts)))
    tour = [0]
    curr = 0
    while unvisited:
        nxt = min(unvisited, key=lambda p: math.hypot(pts[curr][0]-pts[p][0], pts[curr][1]-pts[p][1]))
        tour.append(nxt)
        unvisited.remove(nxt)
        curr = nxt
    return tour
