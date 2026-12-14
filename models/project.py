import uuid
from dataclasses import asdict, dataclass, field
from typing import Any

from core.seam_engine import generate_cut_contour

Point2D = tuple[float, float]

@dataclass
class PatternPoint:
    x: float
    y: float
    point_type: str = "corner"
    is_grade_point: bool = True
    ctrl_x: float | None = None
    ctrl_y: float | None = None
    ctrl2_x: float | None = None
    ctrl2_y: float | None = None
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])

@dataclass
class Notch:
    x: float
    y: float
    angle_deg: float = 0.0
    depth_mm: float = 6.0
    width_mm: float = 3.0
    notch_type: str = "I Notch"
    notch_mode: str = "distance"
    distance_mm: float = 0.0
    percent_val: float = 50.0
    mark_pt_idx: int = 0
    edge_idx: int = 0
    clockwise: bool = False
    is_notch: bool = True
    cut_cnc: bool = True
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])
@dataclass
class DrillHole:
    x: float
    y: float
    diameter_mm: float = 3.0
    hole_type: str = "circle"
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])

@dataclass
class InternalLine:
    x1: float
    y1: float
    x2: float
    y2: float
    line_type: str = "internal"
    ctrl_x: float | None = None
    ctrl_y: float | None = None
    ctrl2_x: float | None = None
    ctrl2_y: float | None = None
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])

@dataclass
class PatternPiece:
    name: str
    code: str = "P-01"
    material: str = "Self Fabric"
    quantity: int = 1
    mirror_pair: bool = False
    is_symmetrical_fold: bool = False
    seam_allowance_mm: float = 10.0
    join_style: str = "mitre"
    mitre_limit: float = 2.5
    points: list[PatternPoint] = field(default_factory=list)
    notches: list[Notch] = field(default_factory=list)
    drill_holes: list[DrillHole] = field(default_factory=list)
    internal_lines: list[InternalLine] = field(default_factory=list)
    edge_sa_overrides: dict[str, float] = field(default_factory=dict)
    fold_edge_idx: int = -1
    grainline: tuple[Point2D, Point2D] = ((50.0, 125.0), (700.0, 125.0))
    position: Point2D = (0.0, 0.0)
    rotation_deg: float = 0.0
    grading_table: str = "Common grad"
    design_name: str = "Default"
    qty_s: int = 1
    qty_fx: int = 0
    qty_fy: int = 1
    qty_fxy: int = 0
    show_seam_line: bool = True
    show_cut_line: bool = True
    is_auxiliary: bool = False
    rotation_type: str = "Independent"
    rotation_rule: str = "None"
    flip_type: str = "Independent"
    flip_rule: str = "None"
    shade_type: str = "Independent"
    shade_rule: str = "None"
    tilt_deg: float = 0.0
    init_ang_deg: float = 0.0
    init_flip: str = "None"
    block_v_cm: float = 0.0
    block_h_cm: float = 0.0
    gap_cm: float = 0.0
    h_shrink_pct: float = 0.0
    v_shrink_pct: float = 0.0
    h_align_group: str = "Independent"
    v_align_group: str = "Independent"
    id: str = field(default_factory=lambda: str(uuid.uuid4())[:8])

    def get_seam_coords(self) -> list[Point2D]:
        n = len(self.points)
        if n < 3:
            return [(p.x, p.y) for p in self.points]
        out: list[Point2D] = list()
        for i in range(n):
            a, b = self.points[i], self.points[(i + 1) % n]
            if a.ctrl_x is not None and a.ctrl_y is not None:
                c1x, c1y = a.ctrl_x, a.ctrl_y
                c2x = a.ctrl2_x if a.ctrl2_x is not None else c1x
                c2y = a.ctrl2_y if a.ctrl2_y is not None else c1y
                for s in range(16):
                    t = s / 16.0; mt = 1.0 - t
                    qx = (mt**3)*a.x + 3*(mt**2)*t*c1x + 3*mt*(t**2)*c2x + (t**3)*b.x
                    qy = (mt**3)*a.y + 3*(mt**2)*t*c1y + 3*mt*(t**2)*c2y + (t**3)*b.y
                    out.append((round(qx, 2), round(qy, 2)))
            else:
                out.append((a.x, a.y))
        return out

    def get_seam_edge_index(self) -> list[int]:
        """Source contour edge of every vertex produced by get_seam_coords() (same sampling)."""
        n = len(self.points)
        if n < 3:
            return list(range(n))
        out: list[int] = []
        for i in range(n):
            a = self.points[i]
            out.extend([i] * (16 if (a.ctrl_x is not None and a.ctrl_y is not None) else 1))
        return out

    def get_edge_allowances(self) -> list[float]:
        """Allowance per contour edge: edge_sa_overrides[str(edge)] or the piece allowance."""
        ov = getattr(self, "edge_sa_overrides", None) or {}
        res = []
        for i in range(len(self.points)):
            val = ov.get(str(i), ov.get(i, self.seam_allowance_mm)) if isinstance(ov, dict) else self.seam_allowance_mm
            try:
                res.append(float(val))
            except (TypeError, ValueError):
                res.append(float(self.seam_allowance_mm))
        return res

    def get_cut_coords(self) -> tuple[list[Point2D], bool, str]:
        seam = self.get_seam_coords()
        allow = self.get_edge_allowances()
        if allow and any(abs(a - float(self.seam_allowance_mm)) > 1e-9 for a in allow):
            # 2026-12 stage 2: per-edge seam / hem allowance is part of the cut line. Pieces
            # without overrides keep the original (uniform buffer) result exactly.
            from core.seam_engine import generate_cut_contour_per_edge
            edges = self.get_seam_edge_index()
            if len(edges) == len(seam):
                return generate_cut_contour_per_edge(seam, [allow[e] for e in edges], self.join_style, self.mitre_limit)
        return generate_cut_contour(seam, self.seam_allowance_mm, self.join_style, self.mitre_limit)

@dataclass
class SPDProject:
    project_name: str = "Untitled Garment Model"
    style_code: str = "AVL-2026-001"
    buyer: str = "Apparels Village Ltd"
    base_size: str = "M"
    size_set: list[str] = field(default_factory=lambda: ["XS", "S", "M", "L", "XL", "XXL"])
    unit: str = "cm"
    pieces: list[PatternPiece] = field(default_factory=list)
    schema_version: str = "1.0.0"
    x9_size_set: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["x9_size_set"] = getattr(self, "x9_size_set", {}) or {}
        for piece_obj, piece_data in zip(self.pieces, data.get("pieces", [])):
            for point_obj, point_data in zip(piece_obj.points, piece_data.get("points", [])):
                point_data["x9_grade"] = getattr(point_obj, "x9_grade", {}) or {}
                assigned = getattr(point_obj, "_x9_assigned_sizes", set()) or set()
                point_data["_x9_assigned_sizes"] = sorted(str(v) for v in assigned)
        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "SPDProject":
        pieces = list()
        for p in data.get("pieces", list()):
            pts = []
            for pt_data in p.get("points", list()):
                pt_data = dict(pt_data)
                x9_grade = pt_data.pop("x9_grade", {}) or {}
                assigned_sizes = pt_data.pop("_x9_assigned_sizes", []) or []
                point_obj = PatternPoint(**pt_data)
                point_obj.x9_grade = x9_grade
                point_obj._x9_assigned_sizes = set(assigned_sizes)
                pts.append(point_obj)
            nts = [Notch(**n) for n in p.get("notches", list())]
            dhs = [DrillHole(**d) for d in p.get("drill_holes", list())]
            ils = [InternalLine(**l) for l in p.get("internal_lines", list())]
            gl = tuple(tuple(c) for c in p.get("grainline", list()))
            pos = tuple(p.get("position", list()))
            pc = dict(p)
            pc["points"], pc["notches"], pc["drill_holes"], pc["internal_lines"], pc["grainline"], pc["position"] = pts, nts, dhs, ils, gl, pos
            pieces.append(PatternPiece(**pc))
        return cls(data.get("project_name", "Untitled"), data.get("style_code", ""), data.get("buyer", ""), data.get("base_size", "M"), data.get("size_set", ["S", "M", "L"]), data.get("unit", "cm"), pieces, data.get("schema_version", "1.0.0"), data.get("x9_size_set", {}))

def create_default_sample_project() -> SPDProject:
    block = PatternPiece("75x25 cm Block", "BLK-01", "Self Fabric", 1, seam_allowance_mm=10.0, points=[PatternPoint(0.0, 0.0), PatternPoint(0.0, 250.0), PatternPoint(750.0, 250.0), PatternPoint(750.0, 0.0)], grainline=((50.0, 125.0), (700.0, 125.0)), position=(80.0, 100.0))
    return SPDProject("Garment Block (75 x 25 cm)", unit="cm", pieces=[block])


