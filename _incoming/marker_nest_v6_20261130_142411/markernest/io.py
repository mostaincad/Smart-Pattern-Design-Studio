import math, ezdxf
from ezdxf.enums import TextEntityAlignment
from shapely.geometry import Polygon, LineString, Point, MultiPoint, GeometryCollection

RESERVED = {"GRAIN", "NOTCH", "DART", "FABRIC", "MARKER", "TEXT", "LABEL"}

# ---------------------------------------------------------------- reading
def _pts(e):
    t = e.dxftype()
    if t == "LINE":
        return [(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)]
    if t == "LWPOLYLINE":
        return [(p[0], p[1]) for p in e.get_points()]
    if t == "POLYLINE":
        return [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
    if t == "SPLINE":
        return [(p[0], p[1]) for p in e.flattening(0.2)]
    return []

def _closed(e, pts):
    if e.dxftype() == "LWPOLYLINE":
        return bool(e.closed)
    if e.dxftype() == "POLYLINE":
        return bool(e.is_closed)
    return len(pts) > 2 and pts[0] == pts[-1]

def _outline(pts):
    if len(pts) < 3:
        return None
    p = Polygon(pts)
    if not p.is_valid:
        p = p.buffer(0)
    return p if p.area > 1e-6 and p.geom_type == "Polygon" else None

def _snap(poly, pt, tol=5.0):
    ext = poly.exterior
    if ext.distance(pt) <= tol:
        return ext.interpolate(ext.project(pt))
    return pt

def read_dxf(path, layer=None, simplify=0.1):
    """Closed polylines on normal layers = pieces. Layers GRAIN / NOTCH / DART hold the
    grain lines, notches (POINT, CIRCLE or short LINE) and dart/drill marks; they are attached
    to the piece that contains them. Returns list of (name, polygon, aux)."""
    doc = ezdxf.readfile(path)
    outs, grains, notches, darts = [], [], [], []
    for e in doc.modelspace():
        lay = e.dxf.layer
        up = lay.upper()
        t = e.dxftype()
        if up == "GRAIN":
            pts = _pts(e)
            if len(pts) >= 2:
                grains.append(LineString([pts[0], pts[-1]]))
        elif up == "NOTCH":
            if t == "POINT":
                notches.append(Point(e.dxf.location.x, e.dxf.location.y))
            elif t == "CIRCLE":
                notches.append(Point(e.dxf.center.x, e.dxf.center.y))
            else:
                pts = _pts(e)
                if pts:
                    notches.append(Point(pts[0]))
        elif up == "DART":
            if t == "CIRCLE":
                darts.append(Point(e.dxf.center.x, e.dxf.center.y).buffer(e.dxf.radius, 8))
            else:
                pts = _pts(e)
                if len(pts) >= 2:
                    darts.append(LineString(pts))
        elif up not in RESERVED and (layer is None or lay == layer):
            pts = _pts(e)
            if t in ("LWPOLYLINE", "POLYLINE", "SPLINE") or (pts and _closed(e, pts)):
                p = _outline(pts)
                if p is not None:
                    outs.append((lay, p))
    pieces, used = [], {}
    for lay, p in outs:
        base = f"P{len(pieces)+1}" if lay in ("0", "Defpoints") else lay
        used[base] = used.get(base, 0) + 1
        nm = base if used[base] == 1 else f"{base}_{used[base]}"
        p = p.simplify(simplify) if simplify else p
        pieces.append({"name": nm, "poly": p, "grain": [], "notch": [], "dart": []})
    if not pieces:
        return []

    def owner(rep):
        inside = [q for q in pieces if q["poly"].buffer(1.0).contains(rep)]
        if inside:
            return min(inside, key=lambda q: q["poly"].area)
        return min(pieces, key=lambda q: q["poly"].distance(rep))

    for g in grains:
        owner(g.interpolate(0.5, normalized=True))["grain"].append(g)
    for n in notches:
        q = owner(n)
        q["notch"].append(_snap(q["poly"], n))
    for d in darts:
        owner(d.centroid)["dart"].append(d)
    out = []
    for q in pieces:
        aux = {"grain": max(q["grain"], key=lambda g: g.length) if q["grain"] else None,
               "notch": MultiPoint(q["notch"]) if q["notch"] else None,
               "dart": GeometryCollection(q["dart"]) if q["dart"] else None}
        out.append((q["name"], q["poly"], aux))
    return out

# ---------------------------------------------------------------- helpers
def notch_segment(poly, pt, length):
    ext = poly.exterior
    d = ext.project(pt)
    base = ext.interpolate(d)
    eps = min(0.5, ext.length / 100)
    p1 = ext.interpolate((d - eps) % ext.length)
    p2 = ext.interpolate((d + eps) % ext.length)
    tx, ty = p2.x - p1.x, p2.y - p1.y
    n = math.hypot(tx, ty) or 1.0
    nx, ny = -ty / n, tx / n
    if not poly.contains(Point(base.x + nx * 0.5, base.y + ny * 0.5)):
        nx, ny = -nx, -ny
    return (base.x, base.y), (base.x + nx * length, base.y + ny * length)

def _parts(g):
    if g is None or g.is_empty:
        return []
    return list(g.geoms) if hasattr(g, "geoms") else [g]

def grain_arrows(line, both, size):
    c = list(line.coords)
    (x0, y0), (x1, y1) = c[0], c[-1]
    a = math.atan2(y1 - y0, x1 - x0)
    segs = []
    def head(x, y, ang):
        for s in (+0.45, -0.45):
            segs.append(((x, y), (x - size * math.cos(ang + s), y - size * math.sin(ang + s))))
    head(x1, y1, a)
    if both:
        head(x0, y0, a + math.pi)
    return segs

def label_geometry(pl, height):
    g = pl.aux.get("grain")
    ang = pl.rotation % 360
    if 90 < ang <= 270:
        ang -= 180
    a = math.radians(ang)
    if g is not None and not g.is_empty:
        m = g.interpolate(0.5, normalized=True)
        return (m.x - math.sin(a) * height, m.y + math.cos(a) * height), ang
    c = pl.poly.centroid
    return (c.x, c.y), ang

# ---------------------------------------------------------------- writing
def write_dxf(result, path, notch_len=6.0, text_height=10.0):
    doc = ezdxf.new("R2010", setup=True)
    doc.header["$INSUNITS"] = 4
    for name, col in (("MARKER", 7), ("FABRIC", 3), ("GRAIN", 1), ("NOTCH", 5), ("DART", 6), ("TEXT", 2),
                      ("INTERNAL", 4), ("DRILL", 30), ("SEAM", 8)):
        doc.layers.add(name, color=col)
    msp = doc.modelspace()
    L, W = result.length, result.width
    msp.add_lwpolyline([(0, 0), (L, 0), (L, W), (0, W)], close=True, dxfattribs={"layer": "FABRIC"})
    for p in result.placements:
        msp.add_lwpolyline(list(p.poly.exterior.coords)[:-1], close=True, dxfattribs={"layer": "MARKER"})
        g = p.aux.get("grain")
        if g is not None and not g.is_empty:
            c = list(g.coords)
            msp.add_line(c[0], c[-1], dxfattribs={"layer": "GRAIN"})
            for a, b in grain_arrows(g, p.grain_mode != "oneway", min(20.0, g.length * 0.08)):
                msp.add_line(a, b, dxfattribs={"layer": "GRAIN"})
        for n in _parts(p.aux.get("notch")):
            a, b = notch_segment(p.poly, n, notch_len)
            msp.add_line(a, b, dxfattribs={"layer": "NOTCH"})
        for key, lay in (("dart", "DART"), ("internal", "INTERNAL"), ("drill", "DRILL"), ("seam", "SEAM")):
            for d in _parts(p.aux.get(key)):
                if d.geom_type == "Polygon":
                    msp.add_lwpolyline(list(d.exterior.coords)[:-1], close=True, dxfattribs={"layer": lay})
                elif d.geom_type == "LineString":
                    msp.add_lwpolyline(list(d.coords), dxfattribs={"layer": lay})
        pos, ang = label_geometry(p, text_height)
        t = msp.add_text(p.label or p.name, dxfattribs={"layer": "TEXT", "height": text_height, "rotation": ang})
        t.set_placement(pos, align=TextEntityAlignment.MIDDLE_CENTER)
    doc.saveas(path)

def write_svg(result, path, notch_len=6.0, text_height=10.0):
    L, W = result.length, result.width
    y = lambda v: W - v
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {L:.1f} {W:.1f}" width="1600">',
         f'<rect width="{L:.1f}" height="{W:.1f}" fill="#fff" stroke="#000"/>']
    for p in result.placements:
        pts = " ".join(f"{px:.2f},{y(py):.2f}" for px, py in p.poly.exterior.coords)
        s.append(f'<polygon points="{pts}" fill="#e6f3ff" stroke="#036" stroke-width="0.8"/>')
        g = p.aux.get("grain")
        if g is not None and not g.is_empty:
            c = list(g.coords)
            segs = [(c[0], c[-1])] + grain_arrows(g, p.grain_mode != "oneway", min(20.0, g.length * 0.08))
            for a, b in segs:
                s.append(f'<line x1="{a[0]:.2f}" y1="{y(a[1]):.2f}" x2="{b[0]:.2f}" y2="{y(b[1]):.2f}" stroke="#c00" stroke-width="0.9"/>')
        for n in _parts(p.aux.get("notch")):
            a, b = notch_segment(p.poly, n, notch_len)
            s.append(f'<line x1="{a[0]:.2f}" y1="{y(a[1]):.2f}" x2="{b[0]:.2f}" y2="{y(b[1]):.2f}" stroke="#000" stroke-width="1.4"/>')
        for key, col in (("dart", "#808"), ("internal", "#0a7"), ("drill", "#a50"), ("seam", "#999")):
            for d in _parts(p.aux.get(key)):
                co = list(d.exterior.coords) if d.geom_type == "Polygon" else list(d.coords)
                pp = " ".join(f"{px:.2f},{y(py):.2f}" for px, py in co)
                s.append(f'<polyline points="{pp}" fill="none" stroke="{col}" stroke-width="0.8" stroke-dasharray="4 3"/>')
        pos, ang = label_geometry(p, text_height)
        s.append(f'<text x="{pos[0]:.2f}" y="{y(pos[1]):.2f}" font-size="{text_height}" text-anchor="middle" '
                 f'dominant-baseline="middle" font-family="Arial" transform="rotate({-ang:.2f} {pos[0]:.2f} {y(pos[1]):.2f})">{p.label or p.name}</text>')
    s.append("</svg>")
    open(path, "w", encoding="utf-8").write("\n".join(s))

# ---------------------------------------------------------------- demo
def demo_pieces():
    P = Polygon; Ls = LineString
    def aux(grain, notches, darts):
        return {"grain": Ls(grain), "notch": MultiPoint(notches) if notches else None,
                "dart": GeometryCollection([Ls(d) for d in darts]) if darts else None}
    front = P([(0,0),(520,0),(540,300),(480,640),(300,700),(60,640),(0,300)])
    back = P([(0,0),(500,0),(520,620),(250,680),(20,620)])
    sleeve = P([(0,0),(350,0),(300,500),(175,560),(50,500)])
    collar = P([(0,0),(420,0),(400,90),(20,90)])
    return [
        ("FRONT", front, aux([(270,60),(270,560)], [(260,0),(530,150),(0,150),(510,470)],
                              [[(528,340),(420,358),(522,376)], [(150,40),(160,200)]])),
        ("BACK", back, aux([(250,50),(250,550)], [(250,0),(510,310),(10,310)], [[(150,600),(165,430)]])),
        ("SLEEVE", sleeve, aux([(175,40),(175,520)], [(175,0),(325,250),(25,250)], [])),
        ("COLLAR", collar, aux([(40,45),(380,45)], [(210,0),(210,90)], [])),
    ]
