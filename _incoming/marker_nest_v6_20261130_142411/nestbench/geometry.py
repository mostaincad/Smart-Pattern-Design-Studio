"""Pure-stdlib polygon geometry used by the validator."""
import math

def signed_area(p):
    return 0.5 * sum(p[i-1][0]*p[i][1] - p[i][0]*p[i-1][1] for i in range(len(p)))

def cross(o, a, b):
    return (a[0]-o[0])*(b[1]-o[1]) - (a[1]-o[1])*(b[0]-o[0])

def clean(points):
    """Drop repeated points, force counter-clockwise order."""
    out = []
    for x, y in points:
        q = (float(x), float(y))
        if not all(math.isfinite(v) for v in q):
            raise ValueError("non-finite coordinate")
        if not out or math.dist(q, out[-1]) > 1e-9:
            out.append(q)
    if len(out) > 1 and math.dist(out[0], out[-1]) <= 1e-9:
        out.pop()
    if len(out) < 3 or abs(signed_area(out)) < 1e-9:
        raise ValueError("polygon has no area")
    return out if signed_area(out) > 0 else out[::-1]

def seg_point(p, a, b):
    dx, dy = b[0]-a[0], b[1]-a[1]
    d = dx*dx + dy*dy
    t = 0.0 if d == 0 else max(0.0, min(1.0, ((p[0]-a[0])*dx + (p[1]-a[1])*dy)/d))
    return math.dist(p, (a[0]+t*dx, a[1]+t*dy))

def seg_distance(a, b, c, d):
    if cross(a, b, c)*cross(a, b, d) < 0 and cross(c, d, a)*cross(c, d, b) < 0:
        return 0.0
    return min(seg_point(a, c, d), seg_point(b, c, d), seg_point(c, a, b), seg_point(d, a, b))

def is_simple(p):
    n = len(p)
    for i in range(n):
        for j in range(i+2, n):
            if i == 0 and j == n-1:
                continue
            if seg_distance(p[i], p[(i+1) % n], p[j], p[(j+1) % n]) <= 1e-9:
                return False
    return True

def triangulate(poly):
    """Ear clipping of a simple counter-clockwise polygon."""
    p, tris = list(poly), []
    while len(p) > 3:
        n = len(p)
        for i in range(n):
            a, b, c = p[i-1], p[i], p[(i+1) % n]
            turn = cross(a, b, c)
            if abs(turn) <= 1e-9:          # collinear vertex: remove it
                del p[i]
                break
            if turn < 0:
                continue
            if any(q not in (a, b, c) and cross(a, b, q) >= -1e-9 and
                   cross(b, c, q) >= -1e-9 and cross(c, a, q) >= -1e-9 for q in p):
                continue
            tris.append((a, b, c))
            del p[i]
            break
        else:
            raise ValueError("cannot triangulate polygon")
    if abs(cross(*p)) > 1e-9:
        tris.append(tuple(p))
    total = sum(signed_area(t) for t in tris)
    if abs(total - signed_area(poly)) > 1e-6 * max(1.0, signed_area(poly)):
        raise ValueError("triangulation area mismatch")
    return tris

def clip(subject, tri):
    """Sutherland-Hodgman clip of a convex polygon by a CCW triangle."""
    out = list(subject)
    for i in range(3):
        a, b = tri[i-1], tri[i]
        src, out = out, []
        for j in range(len(src)):
            s, e = src[j-1], src[j]
            ds, de = cross(a, b, s), cross(a, b, e)
            if (ds >= 0) != (de >= 0):
                t = ds / (ds - de)
                out.append((s[0]+t*(e[0]-s[0]), s[1]+t*(e[1]-s[1])))
            if de >= 0:
                out.append(e)
        if not out:
            break
    return out

def bbox(p):
    xs, ys = [q[0] for q in p], [q[1] for q in p]
    return min(xs), min(ys), max(xs), max(ys)

def boxes_near(a, b, gap):
    return a[0] <= b[2]+gap and b[0] <= a[2]+gap and a[1] <= b[3]+gap and b[1] <= a[3]+gap

def overlap_area(ta, tb):
    """ta, tb: lists of (triangle, bbox)."""
    area = 0.0
    for t1, b1 in ta:
        for t2, b2 in tb:
            if boxes_near(b1, b2, 0):
                c = clip(t1, t2)
                if len(c) > 2:
                    area += abs(signed_area(c))
    return area

def poly_distance(a, b, limit):
    best = math.inf
    eb = [(b[j-1], b[j]) for j in range(len(b))]
    eb = [(c, d, bbox((c, d))) for c, d in eb]
    for i in range(len(a)):
        s, e = a[i-1], a[i]
        box = bbox((s, e))
        for c, d, cbox in eb:
            if boxes_near(box, cbox, limit):
                best = min(best, seg_distance(s, e, c, d))
    return best

def transform(poly, x, y, rotation, mirrored):
    """placed = Rotate(rotation, CCW) * Mirror(x -> -x if mirrored) * p + (x, y)"""
    r = math.radians(rotation)
    c, s = math.cos(r), math.sin(r)
    out = []
    for px, py in poly:
        if mirrored:
            px = -px
        out.append((c*px - s*py + x, s*px + c*py + y))
    return out[::-1] if mirrored else out
