import math
from typing import List, Tuple
from models.project import PatternPiece, PatternPoint, Notch
from core.shape_ops import create_circle_points, create_arc_sector_points

def generate_shape_piece(category: str, shape_type: str, w_mm: float, h_mm: float, param_mm: float, count: int = 6, piece_name: str = "") -> Tuple[PatternPiece | None, str]:
    if w_mm <= 1.0 or h_mm <= 1.0:
        return None, "Width and Height must be greater than 0."
    pts: List[PatternPoint] = list()
    notches: List[Notch] = list()
    sa = 10.0

    if category == "Basic Shape Generator":
        if shape_type == "Trapezoid / A-Line Panel":
            top_w = max(10.0, min(w_mm, param_mm if param_mm > 5.0 else w_mm * 0.65))
            off = (w_mm - top_w) / 2.0
            pts = [PatternPoint(round(off, 2), 0), PatternPoint(0, h_mm), PatternPoint(w_mm, h_mm), PatternPoint(round(off + top_w, 2), 0)]
        elif shape_type == "Square Block":
            pts = [PatternPoint(0, 0), PatternPoint(0, w_mm), PatternPoint(w_mm, w_mm), PatternPoint(w_mm, 0)]
        else:
            pts = [PatternPoint(0, 0), PatternPoint(0, h_mm), PatternPoint(w_mm, h_mm), PatternPoint(w_mm, 0)]

    elif category == "Geometric Shape Generator":
        if shape_type == "Circle":
            pts = create_circle_points(w_mm / 2.0, segments=36); sa = 0.0
        elif shape_type == "Ellipse / Oval":
            rx, ry = w_mm / 2.0, h_mm / 2.0
            pts = [PatternPoint(round(rx + rx * math.cos(2 * math.pi * i / 36), 2), round(ry + ry * math.sin(2 * math.pi * i / 36), 2), "curve", i % 9 == 0) for i in range(36)]; sa = 0.0
        elif shape_type == "Regular Polygon":
            sides = max(3, min(24, count)); rx, ry = w_mm / 2.0, h_mm / 2.0
            pts = [PatternPoint(round(rx + rx * math.cos(2 * math.pi * i / sides), 2), round(ry + ry * math.sin(2 * math.pi * i / sides), 2), "corner", True) for i in range(sides)]; sa = 0.0
        else:
            pts = create_arc_sector_points(w_mm, angle_deg=min(350.0, max(15.0, param_mm)), steps=18); sa = 0.0

    elif category == "Garment Shape Generator":
        if shape_type == "Bodice Front Block (Half)":
            nk_w = min(w_mm * 0.35, max(40.0, param_mm)); nk_d = nk_w * 1.15; sh_drop = min(h_mm * 0.12, 35.0); arm_d = h_mm * 0.44
            pts = [PatternPoint(0, round(nk_d, 2)), PatternPoint(0, round(h_mm, 2)), PatternPoint(round(w_mm, 2), round(h_mm, 2)), PatternPoint(round(w_mm * 0.94, 2), round(arm_d, 2)), PatternPoint(round(nk_w, 2), round(sh_drop, 2)), PatternPoint(round(nk_w, 2), 0)]
            pts[5].ctrl_x, pts[5].ctrl_y = round(nk_w * 0.55, 2), round(nk_d, 2)
            pts[5].ctrl2_x, pts[5].ctrl2_y = round(nk_w, 2), round(nk_d * 0.55, 2)
            pts[3].ctrl_x, pts[3].ctrl_y = round(w_mm * 0.78, 2), round(arm_d * 0.85, 2)
            pts[3].ctrl2_x, pts[3].ctrl2_y = round(nk_w + (w_mm - nk_w) * 0.25, 2), round(arm_d * 0.45, 2)
            notches.append(Notch(round(w_mm * 0.82, 2), round(arm_d * 0.65, 2)))
        elif shape_type == "Sleeve Block":
            cap_h = min(h_mm * 0.45, max(60.0, param_mm)); cuff_w = w_mm * 0.62; off = (w_mm - cuff_w) / 2.0
            pts = [PatternPoint(0, round(cap_h, 2)), PatternPoint(round(off, 2), round(h_mm, 2)), PatternPoint(round(off + cuff_w, 2), round(h_mm, 2)), PatternPoint(round(w_mm, 2), round(cap_h, 2)), PatternPoint(round(w_mm / 2.0, 2), 0)]
            pts[3].ctrl_x, pts[3].ctrl_y = round(w_mm * 0.72, 2), 0.0
            pts[3].ctrl2_x, pts[3].ctrl2_y = round(w_mm * 0.85, 2), round(cap_h * 0.85, 2)
            pts[4].ctrl_x, pts[4].ctrl_y = round(w_mm * 0.15, 2), round(cap_h * 0.85, 2)
            pts[4].ctrl2_x, pts[4].ctrl2_y = round(w_mm * 0.28, 2), 0.0
            notches.append(Notch(round(w_mm / 2.0, 2), 0.0))
        elif shape_type == "Collar Band":
            rise = min(h_mm * 0.45, max(10.0, param_mm))
            pts = [PatternPoint(0, round(rise, 2)), PatternPoint(0, round(h_mm + rise, 2)), PatternPoint(round(w_mm, 2), round(h_mm, 2)), PatternPoint(round(w_mm, 2), 0)]
            pts[1].ctrl_x, pts[1].ctrl_y = round(w_mm * 0.35, 2), round(h_mm + rise, 2)
            pts[1].ctrl2_x, pts[1].ctrl2_y = round(w_mm * 0.65, 2), round(h_mm, 2)
        else:
            drop = min(h_mm * 0.25, max(15.0, param_mm))
            pts = [PatternPoint(0, 0), PatternPoint(0, round(h_mm - drop, 2)), PatternPoint(round(w_mm / 2.0, 2), round(h_mm, 2)), PatternPoint(round(w_mm, 2), round(h_mm - drop, 2)), PatternPoint(round(w_mm, 2), 0)]

    elif category == "Measurement-Based Shape Generator":
        waist_half = max(40.0, param_mm if param_mm > 20.0 else w_mm * 0.9)
        w_off = (w_mm - waist_half) / 2.0
        pts = [PatternPoint(0, 0), PatternPoint(round(w_off, 2), round(h_mm * 0.6, 2)), PatternPoint(0, round(h_mm, 2)), PatternPoint(round(w_mm, 2), round(h_mm, 2)), PatternPoint(round(w_mm - w_off, 2), round(h_mm * 0.6, 2)), PatternPoint(round(w_mm, 2), 0)]

    elif category == "Curve & Contour Generator":
        bulge = param_mm if abs(param_mm) > 1.0 else h_mm * 0.35
        pts = [PatternPoint(0, 0), PatternPoint(0, round(h_mm, 2)), PatternPoint(round(w_mm, 2), round(h_mm, 2)), PatternPoint(round(w_mm, 2), 0)]
        pts[3].ctrl_x, pts[3].ctrl_y = round(w_mm * 0.66, 2), round(bulge, 2)
        pts[3].ctrl2_x, pts[3].ctrl2_y = round(w_mm * 0.33, 2), round(bulge, 2)

    elif category == "Custom Shape Generator":
        mid_h = min(h_mm * 0.85, max(20.0, param_mm))
        pts = [PatternPoint(0, 0), PatternPoint(0, round(mid_h, 2)), PatternPoint(round(w_mm / 2.0, 2), round(h_mm, 2)), PatternPoint(round(w_mm, 2), round(mid_h, 2)), PatternPoint(round(w_mm, 2), 0)]

    else:
        pts = [PatternPoint(0, 0), PatternPoint(0, h_mm), PatternPoint(w_mm, h_mm), PatternPoint(w_mm, 0)]

    if len(pts) < 3:
        return None, "Generated contour has fewer than 3 vertices."
    xs, ys = [p.x for p in pts], [p.y for p in pts]
    cy = (min(ys) + max(ys)) / 2.0
    piece = PatternPiece(name=piece_name.strip() or shape_type, code="GEN-01", material="Self Fabric", quantity=1, seam_allowance_mm=sa, points=pts, notches=notches, grainline=((round(min(xs) + 15.0, 2), round(cy, 2)), (round(max(xs) - 15.0, 2), round(cy, 2))), position=(120.0, 120.0))
    _, ok, msg = piece.get_cut_coords()
    if not ok:
        return None, f"Contour validation failed: {msg}"
    return piece, "VALID"
