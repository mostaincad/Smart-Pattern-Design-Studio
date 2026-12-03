"""Importer for SPD native project files (JSON, format "SPD_NATIVE_PROJECT").

Preserves:
  - Exact seam & cut outlines (including quadratic/cubic Bezier curves and interior holes)
  - Consistent unit conversion (mm, cm, in, m) across points, grading deltas, drill holes & SA
  - Variable per-edge seam allowances without discarding interior cutouts
  - Symmetrical fold unfolding, FX/FY/FXY copies, grainlines, notches, drill holes, internal lines
"""
import gzip
import io
import json
import math
import struct
import zipfile
import zlib
import warnings
import numpy as np
import shapely
from shapely.geometry import Polygon, MultiPolygon, LineString, Point, MultiPoint, GeometryCollection
from shapely.affinity import scale as sscale
from shapely.ops import unary_union
from shapely.validation import make_valid
from .nesting import Piece

UNIT_TO_MM = {"mm": 1.0, "cm": 10.0, "in": 25.4, "inch": 25.4, "m": 1000.0}
_ALIASES = {"XXXXL": "4XL", "XXXL": "3XL", "XXL": "2XL", "XXXS": "3XS", "XXS": "2XS"}
JOIN = {"mitre": 2, "miter": 2, "round": 1, "bevel": 3}

def canon(s):
    s = str(s).strip().upper().replace(" ", "")
    return _ALIASES.get(s, s)

def is_spd(path):
    return str(path).lower().endswith(".spd")

_MAX_BYTES = 200 * 1024 * 1024

def _json_project(data):
    """Return a dict with a 'project' key if these bytes are an SPD JSON project, else None."""
    if not data:
        return None
    encodings = ("utf-16",) if data[:2] in (b"\xff\xfe", b"\xfe\xff") else ("utf-8-sig", "utf-8")
    for enc in encodings:
        try:
            d = json.loads(data.decode(enc))
        except (UnicodeError, ValueError, json.JSONDecodeError):
            continue
        if not isinstance(d, dict):
            continue
        if "project" in d and isinstance(d["project"], dict):
            return d
        # Bare native project (common in SPDBIN): wrap it
        fmt = str(d.get("format") or "").upper()
        if fmt in ("SPD_NATIVE_PROJECT", "SPD_NATIVE", "NATIVE_PROJECT") or "pieces" in d:
            return {"project": d, "format": d.get("format", "SPD_NATIVE_PROJECT")}
    return None

def load_project(path):
    """Read an .spd file in binary mode.

    Supports:
      - plain JSON (UTF-8 / UTF-16) with a top-level "project" section
      - JSON inside ZIP, gzip or zlib
      - proprietary SPDBIN native binary: header ``SPDBIN\\r\\n`` (or ``SPDBIN\\n``)
        followed by a zlib-compressed JSON payload that usually starts at offset 0x40 (64).
        The decompressed bytes contain ``"format": "SPD_NATIVE_PROJECT"``.
    """
    with open(path, "rb") as f:
        raw = f.read()
    found = _json_project(raw)
    if found is not None:
        return found
    detail = ""

    # --- SPDBIN proprietary header (industrial MarkerNest / SPD_NATIVE_PROJECT) ---
    # Header: b"SPDBIN\r\n" or b"SPDBIN\n". Payload is usually zlib at offset 0x40.
    # We also handle length-prefixed payloads, raw deflate, and a wider scan.
    if raw[:6] == b"SPDBIN":
        candidates = []
        if len(raw) > 0x40:
            candidates.append(0x40)
        for off in (7, 8, 10, 12, 16, 24, 32, 40, 48, 56, 64, 72, 80, 96, 112, 128, 160, 192, 256):
            if off < len(raw) and off not in candidates:
                candidates.append(off)
        # Scan for zlib CMF/FLG magic after the text header
        for i in range(6, min(512, len(raw) - 2)):
            if raw[i] == 0x78 and raw[i + 1] in (0x01, 0x5E, 0x9C, 0xDA):
                if i not in candidates:
                    candidates.append(i)
        # Possible u32/u64 little-endian length prefix right after header
        for hdr_end in (7, 8, 10):
            if len(raw) > hdr_end + 8:
                for size_len, fmt in ((4, "<I"), (8, "<Q")):
                    try:
                        plen = struct.unpack_from(fmt, raw, hdr_end)[0]
                        if 64 < plen < len(raw) and hdr_end + size_len + plen <= len(raw) + 64:
                            candidates.insert(0, hdr_end + size_len)
                    except Exception:
                        pass
        last_err = None
        tried = []
        for off in candidates:
            if off >= len(raw):
                continue
            payload = raw[off:]
            for wbits in (15, -15, 31):  # zlib, raw deflate, gzip-style
                try:
                    data = zlib.decompress(payload, wbits)
                except zlib.error as e:
                    last_err = e
                    # Try incremental decompress (some files append extra data)
                    try:
                        deco = zlib.decompressobj(wbits)
                        data = deco.decompress(payload) + deco.flush()
                        if not data:
                            continue
                    except Exception:
                        continue
                tried.append(off)
                found = _json_project(data)
                if found is not None:
                    return found
        # Last resort: treat bytes after header as possible plain JSON
        for off in (7, 8, 10, 16, 64):
            if off < len(raw):
                found = _json_project(raw[off:])
                if found is not None:
                    return found
        detail = (
            f" SPDBIN header detected but no valid project JSON after zlib at offsets "
            f"{tried[:10] or candidates[:8]}"
            + (f" (last zlib error: {last_err})" if last_err else "")
        )

    if zipfile.is_zipfile(io.BytesIO(raw)):
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            members = [i for i in z.infolist() if not i.is_dir()]
            members.sort(key=lambda i: not i.filename.lower().endswith(".json"))
            for info in members:
                if info.flag_bits & 1 or info.file_size > _MAX_BYTES:
                    continue
                found = _json_project(z.read(info))
                if found is not None:
                    return found
            detail = " ZIP archive without a readable project; members: " + \
                     ", ".join(i.filename for i in members[:15])
    else:
        for unpack in (gzip.decompress, zlib.decompress):
            try:
                found = _json_project(unpack(raw))
            except (OSError, EOFError, zlib.error):
                continue
            if found is not None:
                return found
            # also try raw deflate on the whole file
            try:
                found = _json_project(zlib.decompress(raw, -15))
                if found is not None:
                    return found
            except zlib.error:
                pass
    raise ValueError(
        "Not a supported SPD project (expected JSON with a 'project' section, plain, "
        f"SPDBIN, or compressed).{detail} Size {len(raw)} bytes, first bytes: {raw[:16].hex(' ')}. "
        "Run spd_inspect.py on this file.")

def load_spd(path):
    """(pieces, fabric_width_mm, order_rows, size_colours) for the CAD import dialog."""
    sizes = read_info(path)["sizes"]
    pieces, rows = [], []
    for size in sizes:
        for p in load_pieces(path, size):
            pieces.append(p)
            rows.append({"size": p.size, "piece": p.base_name, "qty": p.qty, "fabric": p.material})
    from .settings_store import get_fabric_width_mm
    return pieces, get_fabric_width_mm(), rows, {}

def _resolve_coord_scale(proj, unit_arg):
    """Determine conversion factor to internal MM without double-scaling native MM coordinates."""
    u_req = str(unit_arg or "").strip().lower()
    if u_req in UNIT_TO_MM and u_req != "mm":
        return UNIT_TO_MM[u_req]
    if str(proj.get("schema_version") or "").strip():
        return 1.0
    u_proj = str(proj.get("unit") or "mm").strip().lower()
    return UNIT_TO_MM.get(u_proj, 1.0)

# ------------------------------------------------------------------ info
def project_sizes(proj):
    sizes = [str(s) for s in proj.get("size_set", list())]
    have = {canon(s) for s in sizes}
    for s in (proj.get("x9_size_set") or dict()).get("sizes", list()):
        if canon(s) not in have:
            sizes.append(str(s))
            have.add(canon(s))
    return sizes or list(("M",))

def read_info(path):
    d = load_project(path)
    proj = d["project"]
    disp_unit = str(proj.get("unit") or "mm").strip().lower()
    k_to_mm = _resolve_coord_scale(proj, "mm")
    mm_to_disp = 1.0 / UNIT_TO_MM.get(disp_unit, 1.0)
    info = {"name": proj.get("project_name", ""), "unit": disp_unit,
            "sizes": project_sizes(proj), "materials": list(), "pieces": list()}
    for pc in proj.get("pieces", list()):
        m = pc.get("material") or ""
        if m not in info["materials"]:
            info["materials"].append(m)
        pts = [dict(p) for p in pc.get("points", list())]
        for p in pts:
            for ax_k, ay_k in (("x", "y"), ("ctrl_x", "ctrl_y"), ("ctrl2_x", "ctrl2_y")):
                if p.get(ax_k) is not None and p.get(ay_k) is not None:
                    p[ax_k] = float(p[ax_k]) * k_to_mm
                    p[ay_k] = float(p[ay_k]) * k_to_mm
        ring, eidx, _ = _flatten(pts, smooth=True)
        ring, _ = _clean_ring(ring, eidx)
        if len(ring) >= 3:
            seam_poly = _poly(ring, warn_label=pc.get("name") or "")
            minx, miny, maxx, maxy = seam_poly.bounds
            w_disp = (maxx - minx) * mm_to_disp
            h_disp = (maxy - miny) * mm_to_disp
        else:
            w_disp = h_disp = 0.0
        info["pieces"].append({
            "name": pc.get("name"), "material": m, "aux": bool(pc.get("is_auxiliary")),
            "w": round(w_disp, 3), "h": round(h_disp, 3),
            "sa": pc.get("seam_allowance_mm"), "copies": _copies(pc),
            "notches": len(pc.get("notches", list())), "drills": len(pc.get("drill_holes", list())),
            "internal": len(pc.get("internal_lines", list())), "fold": bool(pc.get("is_symmetrical_fold"))})
    return info

# ------------------------------------------------------------------ geometry helpers
def _bez2(p0, c, p1, n=32):
    x0, y0 = p0
    cx, cy = c
    x1, y1 = p1
    out = list()
    for i in range(1, n):
        t = i / float(n)
        u = 1.0 - t
        out.append((u*u*x0 + 2.0*u*t*cx + t*t*x1, u*u*y0 + 2.0*u*t*cy + t*t*y1))
    return out

def _bez3(p0, c1, c2, p1, n=32):
    x0, y0 = p0
    cx1, cy1 = c1
    cx2, cy2 = c2
    x1, y1 = p1
    out = list()
    for i in range(1, n):
        t = i / float(n)
        u = 1.0 - t
        out.append((u**3*x0 + 3*u*u*t*cx1 + 3*u*t*t*cx2 + t**3*x1,
                    u**3*y0 + 3*u*u*t*cy1 + 3*u*t*t*cy2 + t**3*y1))
    return out

def _cr(P0, P1, P2, P3, n=16):
    """Centripetal Catmull-Rom segment P1->P2 (end points excluded)."""
    def tj(t, A, B):
        return t + max(math.dist(A, B), 1e-9) ** 0.5
    t0 = 0.0
    t1 = tj(t0, P0, P1)
    t2 = tj(t1, P1, P2)
    t3 = tj(t2, P2, P3)
    def mix(A, B, ta, tb, t):
        ax, ay = A
        bx, by = B
        w = (t - ta) / (tb - ta)
        return ((1.0 - w)*ax + w*bx, (1.0 - w)*ay + w*by)
    out = list()
    for i in range(1, n):
        t = t1 + (t2 - t1) * i / float(n)
        A1 = mix(P0, P1, t0, t1, t)
        A2 = mix(P1, P2, t1, t2, t)
        A3 = mix(P2, P3, t2, t3, t)
        B1 = mix(A1, A2, t0, t2, t)
        B2 = mix(A2, A3, t1, t3, t)
        out.append(mix(B1, B2, t1, t2, t))
    return out

def _flatten(pts, smooth):
    """pts: list of dicts (x,y,point_type,ctrl*). Returns (ring, edge_idx_per_vertex, edge_polylines)."""
    n = len(pts)
    P = lambda p: (float(p["x"]), float(p["y"]))
    ring, eidx, edges = list(), list(), list()
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        pa, pb = P(a), P(b)
        pax, pay = pa
        pbx, pby = pb
        mid = list()
        if a.get("ctrl_x") is not None and a.get("ctrl2_x") is not None:
            mid = _bez3(pa, (float(a["ctrl_x"]), float(a["ctrl_y"])), (float(a["ctrl2_x"]), float(a["ctrl2_y"])), pb)
        elif a.get("ctrl_x") is not None:
            mid = _bez2(pa, (float(a["ctrl_x"]), float(a["ctrl_y"])), pb)
        elif smooth and (a.get("point_type") == "curve" or b.get("point_type") == "curve"):
            p0 = P(pts[(i - 1) % n]) if a.get("point_type") == "curve" else (2.0*pax - pbx, 2.0*pay - pby)
            p3 = P(pts[(i + 2) % n]) if b.get("point_type") == "curve" else (2.0*pbx - pax, 2.0*pby - pay)
            mid = _cr(p0, pa, pb, p3)
        seg = [pa] + mid
        edges.append(seg + [pb])
        ring += seg
        eidx += [i] * len(seg)
    return ring, eidx, edges

def _clean_ring(ring, eidx):
    r2, e2 = list(), list()
    for p, e in zip(ring, eidx):
        if r2 and math.dist(p, r2[-1]) < 1e-6:
            continue
        r2.append(p)
        e2.append(e)
    if len(r2) > 1 and math.dist(r2[-1], next(iter(r2))) < 1e-6:
        r2.pop()
        e2.pop()
    return r2, e2

def _extract_polygonal(geom, warn_label=""):
    """Safely extract valid Polygon or MultiPolygon without dropping interior holes or valid components."""
    if geom is None or geom.is_empty:
        raise ValueError(f"Empty geometry for piece '{warn_label}'")
    if geom.geom_type == "Polygon":
        if geom.area <= 1e-9:
            raise ValueError(f"Zero-area polygon for piece '{warn_label}'")
        return geom
    polys = [g for g in getattr(geom, "geoms", list()) if g.geom_type == "Polygon" and g.area > 1e-9]
    if not polys:
        raise ValueError(f"No valid polygonal area in '{warn_label}' ({geom.geom_type})")
    if len(polys) == 1:
        return next(iter(polys))
    return MultiPolygon(polys)

def _poly(ring, holes=None, warn_label=""):
    p = Polygon(ring, holes=holes or list())
    if not p.is_valid:
        warnings.warn(f"SPD Importer: Self-intersecting/invalid polygon repaired for '{warn_label}'", RuntimeWarning)
        p = make_valid(p)
        if not p.is_valid:
            p = p.buffer(0)
    return _extract_polygonal(p, warn_label=warn_label)

def _parse_overrides(ov, k_scale=1.0):
    out = dict()
    for k, v in (ov or dict()).items():
        try:
            if isinstance(v, dict):
                if "mm" in v or "sa_mm" in v:
                    val = v.get("mm") if "mm" in v else v.get("sa_mm")
                    out[int(k)] = float(val)
                else:
                    val = next((v[q] for q in ("value", "sa", "seam_allowance_mm") if q in v), None)
                    if val is not None:
                        out[int(k)] = float(val) * (1.0 if "seam_allowance_mm" in v else k_scale)
            elif v is not None:
                out[int(k)] = float(v)
        except (TypeError, ValueError):
            pass
    return out

def _variable_offset(seam, ring, eidx, sa, over, mitre_limit):
    """Outward offset with per-edge distances while strictly preserving interior holes."""
    n = len(ring)
    area2 = 0.0
    for i in range(n):
        ax, ay = ring[i]
        bx, by = ring[(i + 1) % n]
        area2 += ax * by - bx * ay
    sign = 1.0 if area2 > 0 else -1.0
    parts = [seam]
    segs = list()
    for i in range(n):
        a, b = ring[i], ring[(i + 1) % n]
        ax, ay = a
        bx, by = b
        d = over.get(eidx[i], sa)
        L = math.dist(a, b) or 1.0
        nx, ny = (by - ay) / L * sign, -(bx - ax) / L * sign
        tx, ty = (bx - ax) / L, (by - ay) / L
        segs.append((a, b, d, (nx, ny), (tx, ty)))
        if d > 1e-9:
            parts.append(Polygon([a, b, (bx + nx*d, by + ny*d), (ax + nx*d, ay + ny*d)]))
    for i in range(n):
        _, v, d0, n0, t0 = segs[i - 1]
        _, _, d1, n1, t1 = segs[i]
        if d0 <= 1e-9 and d1 <= 1e-9:
            continue
        vx, vy = v
        n0x, n0y = n0
        n1x, n1y = n1
        t0x, t0y = t0
        t1x, t1y = t1
        p0x, p0y = vx + n0x * d0, vy + n0y * d0
        p1x, p1y = vx + n1x * d1, vy + n1y * d1
        den = t0x * t1y - t0y * t1x
        tip = None
        if abs(den) > 1e-9:
            s = ((p1x - p0x) * t1y - (p1y - p0y) * t1x) / den
            m = (p0x + t0x * s, p0y + t0y * s)
            if math.dist(m, v) <= mitre_limit * max(d0, d1, 1e-9):
                tip = m
        poly = [v, (p0x, p0y)] + ([tip] if tip else list()) + [(p1x, p1y)]
        if len(poly) >= 3:
            q = Polygon(poly)
            if not q.is_valid:
                q = make_valid(q)
            if q.geom_type == "Polygon" and q.area > 0:
                parts.append(q)
    merged = unary_union(parts)
    orig_holes = list()
    seam_polys = [seam] if seam.geom_type == "Polygon" else list(getattr(seam, "geoms", list()))
    for sp in seam_polys:
        for h_ring in sp.interiors:
            hp = Polygon(h_ring)
            if sa > 0:
                hp_eroded = hp.buffer(-sa, join_style=2)
                if not hp_eroded.is_empty:
                    orig_holes.append(hp_eroded)
            elif not hp.is_empty:
                orig_holes.append(hp)
    if orig_holes:
        merged = merged.difference(unary_union(orig_holes))
    return _extract_polygonal(merged, warn_label="variable_offset")

def cut_outline(seam, ring, eidx, sa, overrides, join, mitre_limit):
    if sa <= 0 and not any(v > 0 for v in overrides.values()):
        return seam
    if not overrides or all(abs(v - sa) < 1e-9 for v in overrides.values()):
        buf = seam.buffer(sa, join_style=JOIN.get(str(join).lower(), 2), mitre_limit=mitre_limit)
        return _extract_polygonal(buf, warn_label="uniform_offset")
    return _variable_offset(seam, ring, eidx, sa, overrides, mitre_limit)

def _xy(o):
    if not isinstance(o, dict):
        return None
    for kx, ky in (("x", "y"), ("px", "py"), ("cx", "cy"), ("x1", "y1")):
        if o.get(kx) is not None and o.get(ky) is not None:
            return float(o[kx]), float(o[ky])
    for k in ("pos", "position", "point", "pt", "xy"):
        v = o.get(k)
        if isinstance(v, (list, tuple)) and len(v) >= 2:
            vx, vy = v[0], v[1]
            return float(vx), float(vy)
    return None

def _on_edge(o, edges):
    ei = next((o[k] for k in ("edge_idx", "edge", "edge_index", "seg", "segment") if o.get(k) is not None), None)
    t = next((o[k] for k in ("t", "param", "pos_t", "position_t", "u", "ratio") if o.get(k) is not None), None)
    if ei is None or t is None or not edges:
        return None
    try:
        ei = int(ei) % len(edges)
        return LineString(edges[ei]).interpolate(float(t), normalized=True)
    except Exception:
        return None

def _chains(lines, tol=0.25):
    out, cur = list(), list()
    for l in lines:
        a, b = (l["x1"], l["y1"]), (l["x2"], l["y2"])
        if cur and math.dist(cur[-1], a) <= tol:
            cur.append(b)
        else:
            if len(cur) >= 2:
                out.append(LineString(cur))
            cur = [a, b]
    if len(cur) >= 2:
        out.append(LineString(cur))
    return out

def _gcol(items):
    items = [i for i in items if i is not None and not i.is_empty]
    return GeometryCollection(items) if items else None

def _apply(g, fn):
    return None if g is None else shapely.transform(g, fn)

def _copies(pc):
    cs = [("", int(pc.get("qty_s") or 0)), ("-FX", int(pc.get("qty_fx") or 0)),
          ("-FY", int(pc.get("qty_fy") or 0)), ("-FXY", int(pc.get("qty_fxy") or 0))]
    cs = [(suf, q) for suf, q in cs if q > 0]
    if not cs:
        q = max(int(pc.get("quantity") or 1), 1)
        cs = [("", q)] + ([("-FX", q)] if pc.get("mirror_pair") else list())
    return cs

def _extract_holes_from_piece(pc, k, smooth):
    """Extract genuine enclosed hole polygons from pc['holes'] / pc['cutouts']."""
    hole_polys = list()
    raw_holes = list(pc.get("holes") or list()) + list(pc.get("cutouts") or list())
    for h_obj in raw_holes:
        if isinstance(h_obj, dict) and "points" in h_obj:
            h_pts = [dict(pt) for pt in h_obj["points"]]
            if len(h_pts) >= 3:
                for pt in h_pts:
                    for ax_k, ay_k in (("x", "y"), ("ctrl_x", "ctrl_y"), ("ctrl2_x", "ctrl2_y")):
                        if pt.get(ax_k) is not None:
                            pt[ax_k] = float(pt[ax_k]) * k
                            pt[ay_k] = float(pt[ay_k]) * k
                hr, he, _ = _flatten(h_pts, smooth)
                hr, _ = _clean_ring(hr, he)
                if len(hr) >= 3:
                    hp = _poly(hr, warn_label="hole")
                    if hp.geom_type == "Polygon":
                        hole_polys.append(hp)
        elif isinstance(h_obj, (list, tuple)) and len(h_obj) >= 3:
            coords = list()
            for pair in h_obj:
                px_h, py_h = pair
                coords.append((float(px_h) * k, float(py_h) * k))
            hp = _poly(coords, warn_label="hole_coords")
            if hp.geom_type == "Polygon":
                hole_polys.append(hp)
    return hole_polys

# ------------------------------------------------------------------ main loader
def load_pieces(path, size=None, unit="mm", smooth=True, line_types=("internal",),
                seam_line=False, include_aux=False):
    """Returns list[Piece] for ONE size; Piece.qty = copies per garment."""
    d = load_project(path)
    proj = d["project"]
    sizes_avail = project_sizes(proj)
    size = size or proj.get("base_size") or next(iter(sizes_avail))
    k = _resolve_coord_scale(proj, unit)
    x9 = proj.get("x9_size_set") or (d.get("__spd_x9_grading__") or dict()).get("x9_size_set") or dict()
    xbase = canon(x9.get("base_size") or proj.get("base_size") or "")
    grading_fallback = (d.get("__spd_x9_grading__") or dict()).get("pieces", list())
    out = list()
    for pi, pc in enumerate(proj.get("pieces", list())):
        if pc.get("is_auxiliary") and not include_aux:
            continue
        pts = [dict(p) for p in pc.get("points", list())]
        if len(pts) < 3:
            continue
        deltas = list()
        for i, p in enumerate(pts):
            g = p.get("x9_grade")
            if not g and pi < len(grading_fallback):
                try:
                    g = grading_fallback[pi]["points"][i]["x9_grade"]
                except (IndexError, KeyError):
                    g = None
            dx = dy = 0.0
            if g:
                gm = {canon(a): b for a, b in g.items()}
                cur = gm.get(canon(size))
                base = gm.get(xbase, (0.0, 0.0))
                if cur is not None:
                    cx_g, cy_g = cur
                    bx_g, by_g = base
                    dx = float(cx_g) - float(bx_g)
                    dy = float(cy_g) - float(by_g)
            deltas.append((dx, dy))
        src = np.array([[p["x"], p["y"]] for p in pts], float) * k
        dl = np.array(deltas, float) * k
        graded = bool(np.any(np.abs(dl) > 1e-9))
        for p, (dx, dy) in zip(pts, deltas):
            for a, b in (("x", "y"), ("ctrl_x", "ctrl_y"), ("ctrl2_x", "ctrl2_y")):
                if p.get(a) is not None:
                    p[a] = (float(p[a]) + dx) * k
                    p[b] = (float(p[b]) + dy) * k
        ring, eidx, edges = _flatten(pts, smooth)
        ring, eidx = _clean_ring(ring, eidx)
        seam = _poly(ring, warn_label=pc.get("name") or f"Piece_{pi+1}")

        def warp(a):
            if not graded:
                return a
            res = np.empty_like(a)
            for j, q in enumerate(a):
                dist = np.hypot(*(src - q).T)
                if dist.min() < 1e-6:
                    res[j] = q + dl[dist.argmin()]
                    continue
                w = 1.0 / (dist ** 2)
                res[j] = q + (w[:, None] * dl).sum(0) / w.sum()
            return res

        hole_polys = _extract_holes_from_piece(pc, k, smooth)
        if hole_polys:
            if graded:
                hole_polys = [_apply(hp, warp) for hp in hole_polys]
            seam = _extract_polygonal(seam.difference(unary_union(hole_polys)), warn_label=pc.get("name") or "")

        aux = dict()
        gl = pc.get("grainline")
        if gl and len(gl) >= 2:
            g0x, g0y = gl[0]
            g1x, g1y = gl[1]
            aux["grain"] = LineString([(float(g0x)*k, float(g0y)*k), (float(g1x)*k, float(g1y)*k)])
        nots = list()
        for o in pc.get("notches", list()):
            xy = _xy(o)
            if xy:
                nx_p, ny_p = xy
                pt = Point(nx_p * k, ny_p * k)
                if graded:
                    pt = _apply(pt, warp)
            else:
                pt = _on_edge(o, edges)
            if pt is not None:
                nots.append(pt)
        drills = list()
        for o in pc.get("drill_holes", list()):
            xy = _xy(o)
            if xy:
                dx_p, dy_p = xy
                pt = Point(dx_p * k, dy_p * k)
                if graded:
                    pt = _apply(pt, warp)
            else:
                pt = _on_edge(o, edges)
            if pt is None:
                continue
            if o.get("radius_mm") is not None:
                r_mm = float(o["radius_mm"])
            elif o.get("diameter_mm") is not None:
                r_mm = float(o["diameter_mm"]) * 0.5
            elif o.get("radius") is not None or o.get("r") is not None:
                raw_r = o.get("radius") if o.get("radius") is not None else o.get("r")
                r_mm = float(raw_r) * k
            elif any(o.get(dk) is not None for dk in ("diameter", "dia", "d")):
                raw_d = next(o[dk] for dk in ("diameter", "dia", "d") if o.get(dk) is not None)
                r_mm = (float(raw_d) * k) * 0.5
            else:
                warnings.warn(f"SPD Importer: Drill hole missing radius/diameter in '{pc.get('name')}'; skipping silent default.", RuntimeWarning)
                continue
            if r_mm > 1e-6:
                drills.append(pt.buffer(r_mm, 12))
        lines = [l for l in pc.get("internal_lines", list()) if l.get("line_type") in line_types]
        lines = [{"x1": float(l["x1"])*k, "y1": float(l["y1"])*k, "x2": float(l["x2"])*k, "y2": float(l["y2"])*k} for l in lines]
        if nots:
            aux["notch"] = MultiPoint(nots)
        if drills:
            aux["drill"] = _gcol(drills)
        ch = _chains(lines)
        if ch:
            int_g = _gcol(ch)
            aux["internal"] = _apply(int_g, warp) if graded else int_g
        if graded and "grain" in aux:
            aux["grain"] = _apply(aux["grain"], warp)

        fe = pc.get("fold_edge_idx", -1)
        if pc.get("is_symmetrical_fold") and fe is not None and 0 <= int(fe) < len(pts):
            A = np.array([pts[int(fe)]["x"], pts[int(fe)]["y"]], float)
            B = np.array([pts[(int(fe) + 1) % len(pts)]["x"], pts[(int(fe) + 1) % len(pts)]["y"]], float)
            u = (B - A) / (np.linalg.norm(B - A) or 1.0)
            refl = lambda a: 2 * (A + np.outer((a - A) @ u, u)) - a
            unfolded = unary_union([seam, shapely.transform(seam, refl)])
            seam = _extract_polygonal(unfolded, warn_label=f"{pc.get('name')}_unfolded")
            if seam.geom_type == "Polygon":
                ring = list(seam.exterior.coords)[:-1]
                eidx = [-1] * len(ring)
            for n_key in ("notch", "drill", "internal"):
                if n_key in aux and aux[n_key] is not None:
                    ref_g = shapely.transform(aux[n_key], refl)
                    g1_list = list(getattr(aux[n_key], "geoms", [aux[n_key]]))
                    g2_list = list(getattr(ref_g, "geoms", [ref_g]))
                    if n_key == "notch":
                        aux[n_key] = MultiPoint([g for g in (g1_list + g2_list) if g.geom_type == "Point"])
                    else:
                        aux[n_key] = _gcol(g1_list + g2_list)

        sa = float(pc.get("seam_allowance_mm") or 0.0)
        cut = cut_outline(seam, ring, eidx, sa, _parse_overrides(pc.get("edge_sa_overrides"), k_scale=k),
                          pc.get("join_style", "mitre"), float(pc.get("mitre_limit") or 2.5))
        if seam_line:
            if seam.geom_type == "Polygon":
                s_lines = [LineString(list(seam.exterior.coords))] + [LineString(list(ir.coords)) for ir in seam.interiors]
            else:
                s_lines = [LineString(list(sp.exterior.coords)) for sp in getattr(seam, "geoms", list())]
            aux["seam"] = _gcol(s_lines)

        for suffix, qty in _copies(pc):
            poly, ax = cut, dict(aux)
            if suffix:
                c = cut.envelope.centroid
                o = (c.x, c.y)
                fx = -1 if suffix in ("-FX", "-FXY") else 1
                fy = -1 if suffix in ("-FY", "-FXY") else 1
                poly = sscale(cut, fx, fy, origin=o)
                ax = {n: sscale(g, fx, fy, origin=o) for n, g in aux.items() if g is not None}
            name = pc.get("name") or pc.get("code") or f"P{pi+1}"
            out.append(Piece(f"{size}-{name}{suffix}", poly, qty, (0, 180), False, size=str(size),
                             base_name=f"{name}{suffix}", aux={n: g for n, g in ax.items() if g is not None},
                             grain_mode="bi", grain_tol=float(pc.get("tilt_deg") or 0.0),
                             material=pc.get("material") or "", gap=float(pc.get("gap_cm") or 0.0) * 10.0))
    return out
