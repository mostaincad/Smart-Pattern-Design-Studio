import math
from shapely.geometry import Polygon, LineString
from shapely.ops import split
from models.project import PatternPiece, PatternPoint, InternalLine
from core.units import LengthUnit, to_mm, from_mm

def split_piece_by_internal_line(piece: PatternPiece, il_idx: int) -> list[PatternPiece]:
    ils = getattr(piece, "internal_lines", list())
    if il_idx < 0 or il_idx >= len(ils) or len(piece.points) < 3:
        return list()
    il = ils[il_idx]
    poly = Polygon([(p.x, p.y) for p in piece.points])
    if not poly.is_valid:
        poly = poly.buffer(0)
    dx, dy = il.x2 - il.x1, il.y2 - il.y1
    ln = math.hypot(dx, dy)
    if ln < 1e-6:
        return list()
    ux, uy = dx / ln, dy / ln
    # Extend cut line across piece bounds so split always cuts cleanly
    cutter = LineString([(il.x1 - ux * 2000.0, il.y1 - uy * 2000.0), (il.x2 + ux * 2000.0, il.y2 + uy * 2000.0)])
    try:
        res = split(poly, cutter)
    except Exception:
        return list()
    polys = [g for g in res.geoms if g.geom_type == "Polygon" and g.area > 50.0]
    if len(polys) < 2:
        return list()

    out_pieces = list()
    px, py = piece.position
    for idx, sub_poly in enumerate(polys):
        coords = list(sub_poly.exterior.coords)[:-1]
        if len(coords) < 3:
            continue
        min_x = min(c for c in coords)
        min_y = min(c for c in coords)
        max_x = max(c for c in coords)
        max_y = max(c for c in coords)
        pts = [PatternPoint(round(c - min_x, 2), round(c - min_y, 2), "corner", True) for c in coords]
        w_loc, h_loc = max_x - min_x, max_y - min_y
        new_p = PatternPiece(
            f"{piece.name}-Part{idx+1}", f"{piece.code}-P{idx+1}",
            points=pts,
            seam_allowance_mm=piece.seam_allowance_mm,
            grainline=((round(w_loc * 0.2, 2), round(h_loc * 0.5, 2)), (round(w_loc * 0.8, 2), round(h_loc * 0.5, 2))),
            position=(round(px + min_x + idx * 18.0, 2), round(py + min_y + idx * 18.0, 2))
        )
        out_pieces.append(new_p)
    return out_pieces
