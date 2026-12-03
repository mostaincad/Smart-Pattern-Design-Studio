"""Tiny rectangle-level stand-in for Shapely, used only when Shapely is not installed."""
import math, sys, types

class Polygon:
    geom_type, is_valid, is_empty = "Polygon", True, False
    def __init__(self, pts):
        self.pts = [(float(x), float(y)) for x, y in pts]
        if len(self.pts) > 1 and self.pts[0] == self.pts[-1]: self.pts.pop()
    @property
    def bounds(self):
        xs, ys = zip(*self.pts); return (min(xs), min(ys), max(xs), max(ys))
    @property
    def area(self):
        p = self.pts; return abs(sum(p[i-1][0]*p[i][1] - p[i][0]*p[i-1][1] for i in range(len(p)))) / 2
    @property
    def centroid(self):
        b = self.bounds; return types.SimpleNamespace(x=(b[0]+b[2])/2, y=(b[1]+b[3])/2)
    @property
    def envelope(self): return self
    @property
    def exterior(self): return types.SimpleNamespace(coords=self.pts + self.pts[:1])
    @property
    def length(self): return sum(math.dist(self.pts[i-1], self.pts[i]) for i in range(len(self.pts)))
    def simplify(self, *a, **k): return self
    def buffer(self, r, **k):
        if r == 0: return self
        a, b, c, d = self.bounds; return Polygon([(a-r, b-r), (c+r, b-r), (c+r, d+r), (a-r, d+r)])
    def intersects(self, o):
        a, b = self.bounds, o.bounds; return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]
    def intersection(self, o):
        a, b = self.bounds, o.bounds
        area = max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))
        return types.SimpleNamespace(area=area)

class LineString(Polygon):
    @property
    def coords(self): return self.pts

def _apply(g, fn): return type(g)([fn(x, y) for x, y in g.pts]) if isinstance(g, LineString) else Polygon([fn(x, y) for x, y in g.pts])
def translate(g, xoff=0.0, yoff=0.0): return _apply(g, lambda x, y: (x+xoff, y+yoff))
def scale(g, xfact=1.0, yfact=1.0, origin=(0, 0)):
    return _apply(g, lambda x, y: (origin[0]+(x-origin[0])*xfact, origin[1]+(y-origin[1])*yfact))
def rotate(g, angle, origin=(0, 0)):
    c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle)); ox, oy = origin
    return _apply(g, lambda x, y: (round(ox+c*(x-ox)-s*(y-oy), 9), round(oy+s*(x-ox)+c*(y-oy), 9)))

def install():
    other = {n: type(n, (), {}) for n in ("MultiPolygon", "Point", "MultiPoint", "GeometryCollection")}
    mods = {"shapely": {}, "shapely.validation": dict(make_valid=None),
            "shapely.geometry": dict(Polygon=Polygon, LineString=LineString, **other),
            "shapely.affinity": dict(translate=translate, scale=scale, rotate=rotate),
            "shapely.prepared": dict(prep=lambda g: g), "shapely.ops": dict(unary_union=None)}
    for name, attrs in mods.items():
        m = types.ModuleType(name); m.__dict__.update(attrs); sys.modules[name] = m
