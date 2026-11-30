import json
from dataclasses import dataclass, field, asdict
from typing import List, Tuple
from shapely.geometry import Polygon, Point, LineString
import numpy as np

@dataclass
class PatternNode:
    x: float
    y: float
    is_curve: bool = False
    is_grade_point: bool = True
    dx_step: float = 0.0
    dy_step: float = 0.0

@dataclass
class PatternPiece:
    name: str
    code: str = "PRT-001"
    fabric: str = "SHELL"
    quantity: int = 1
    is_mirrored: bool = False
    seam_allowance: float = 10.0
    show_seam: bool = True
    nodes: List[PatternNode] = field(default_factory=list)
    notches: List[Tuple[float, float, str]] = field(default_factory=list)
    grainline: Tuple[Tuple[float, float], Tuple[float, float]] = ((60.0, 100.0), (60.0, 420.0))

    def evaluate_contour(self, size_offset: int = 0) -> List[Tuple[float, float]]:
        if len(self.nodes) < 3:
            return [(n.x + n.dx_step * size_offset, n.y + n.dy_step * size_offset) for n in self.nodes]
        pts = [(n.x + (n.dx_step * size_offset if n.is_grade_point else 0.0),
                n.y + (n.dy_step * size_offset if n.is_grade_point else 0.0),
                n.is_curve) for n in self.nodes]
        out = list()
        cnt = len(pts)
        for i in range(cnt):
            p0 = pts[(i - 1) % cnt]
            p1 = pts[i]
            p2 = pts[(i + 1) % cnt]
            if p1[2]:
                m1 = ((p0[0] + p1[0]) / 2.0, (p0[1] + p1[1]) / 2.0)
                m2 = ((p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0)
                for t in np.linspace(0, 1, 12):
                    bx = (1 - t)**2 * m1[0] + 2 * (1 - t) * t * p1[0] + t**2 * m2[0]
                    by = (1 - t)**2 * m1[1] + 2 * (1 - t) * t * p1[1] + t**2 * m2[1]
                    out.append((float(bx), float(by)))
            else:
                out.append((float(p1[0]), float(p1[1])))
        return out

    def get_seam_contour(self) -> List[Tuple[float, float]]:
        pts = self.evaluate_contour(0)
        if len(pts) < 3 or not self.show_seam or self.seam_allowance <= 0:
            return list()
        poly = Polygon(pts)
        if not poly.is_valid:
            poly = poly.buffer(0)
        off = poly.buffer(self.seam_allowance, join_style=2, mitre_limit=2.2)
        if off.is_empty:
            return list()
        return list(off.exterior.coords)

    def get_perimeter(self) -> float:
        pts = self.evaluate_contour(0)
        return Polygon(pts).length if len(pts) >= 3 else 0.0

    def get_area(self) -> float:
        pts = self.evaluate_contour(0)
        return Polygon(pts).area if len(pts) >= 3 else 0.0

    def permanent_mirror_x(self):
        if not self.nodes:
            return
        xs = [n.x for n in self.nodes]
        mid = (max(xs) + min(xs)) / 2.0
        for n in self.nodes:
            n.x = round(2 * mid - n.x, 2)
            n.dx_step = -n.dx_step

    def insert_point_on_edge(self, x: float, y: float):
        if len(self.nodes) < 2:
            self.nodes.append(PatternNode(x, y))
            return
        pt = Point(x, y)
        best_idx = 0
        min_d = float('inf')
        for i in range(len(self.nodes)):
            n1 = self.nodes[i]
            n2 = self.nodes[(i + 1) % len(self.nodes)]
            d = LineString([(n1.x, n1.y), (n2.x, n2.y)]).distance(pt)
            if d < min_d:
                min_d = d
                best_idx = i + 1
        self.nodes.insert(best_idx, PatternNode(round(x, 2), round(y, 2)))

@dataclass
class SPDProject:
    style_name: str = "STYLE-AVL-2026"
    developer: str = "Md. Mostain Billah - Apparels Village Limited, Dhaka"
    base_size: str = "M"
    sizes: List[str] = field(default_factory=lambda: ["XS", "S", "M", "L", "XL", "XXL", "3XL"])
    pieces: List[PatternPiece] = field(default_factory=list)

    def save_spd(self, filepath: str):
        payload = {
            "format": "SMART_PATTERN_DESIGN_STUDIO_SPD_V1",
            "style_name": self.style_name,
            "developer": self.developer,
            "base_size": self.base_size,
            "sizes": self.sizes,
            "pieces": [asdict(p) for p in self.pieces]
        }
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=4)

    @staticmethod
    def load_spd(filepath: str) -> "SPDProject":
        with open(filepath, "r", encoding="utf-8") as f:
            data = json.load(f)
        proj = SPDProject(
            style_name=data.get("style_name", "STYLE-AVL"),
            base_size=data.get("base_size", "M"),
            sizes=data.get("sizes", ["S", "M", "L", "XL"])
        )
        for p_data in data.get("pieces", list()):
            nodes = [PatternNode(**n) for n in p_data.get("nodes", list())]
            piece = PatternPiece(
                name=p_data["name"],
                code=p_data.get("code", "PRT"),
                fabric=p_data.get("fabric", "SHELL"),
                quantity=p_data.get("quantity", 1),
                is_mirrored=p_data.get("is_mirrored", False),
                seam_allowance=p_data.get("seam_allowance", 10.0),
                show_seam=p_data.get("show_seam", True),
                nodes=nodes,
                notches=[tuple(nt) for nt in p_data.get("notches", list())],
                grainline=tuple(tuple(g) for g in p_data.get("grainline", ((50, 50), (50, 200))))
            )
            proj.pieces.append(piece)
        return proj
