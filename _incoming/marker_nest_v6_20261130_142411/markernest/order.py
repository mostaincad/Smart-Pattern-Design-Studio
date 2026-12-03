"""Size-run orders. Each size has its own DXF and a quantity (number of garments)."""
import json, os
from shapely.affinity import scale as sc
from .nesting import Piece
from . import io, spd

def build_pieces(sizes, rotations=(0, 180), layer=None, flip=False, demo=False,
                 grain_mode="bi", grain_tol=0.0, spd_opts=None):

    gem_rows = [r for r in sizes if str(r.get("file", "")).lower().endswith(".gem")]
    other_rows = [r for r in sizes if not str(r.get("file", "")).lower().endswith(".gem")]
    gem_out = list()
    if gem_rows:
        from markernest.gem_importer import load_gem
        _cache = dict()
        for r in gem_rows:
            fp = r["file"]
            if fp not in _cache:
                _cache[fp] = load_gem(fp)[0]
            gpcs = _cache[fp]
            rsz = r.get("size", "")
            rq = max(1, int(r.get("qty", 1)))
            matched = [p for p in gpcs if not rsz or p.size == rsz] or gpcs
            for p in matched:
                from copy import copy
                pc = copy(p)
                pc.qty = max(1, int(p.qty)) * rq
                if grain_mode:
                    pc.grain_mode = grain_mode
                if grain_tol is not None:
                    pc.grain_tol = float(grain_tol)
                gem_out.append(pc)
    if not other_rows:
        return gem_out
    sizes = other_rows
    pieces = []
    for s in sizes:
        if s.get("file") and spd.is_spd(s["file"]) and not demo:
            for p in spd.load_pieces(s["file"], s["size"], **(spd_opts or {})):
                p.qty *= int(s["qty"])
                p.rotations = tuple(rotations)
                p.grain_mode = grain_mode
                p.grain_tol = max(grain_tol, p.grain_tol)
                pieces.append(p)
            continue
        raw = io.demo_pieces() if (demo or not s.get("file")) else io.read_dxf(s["file"], layer)
        k = float(s.get("scale", 1.0))
        for item in raw:
            nm, poly = item[0], item[1]
            aux = item[2] if len(item) > 2 else {}
            if k != 1.0:
                poly = sc(poly, k, k, origin=(0, 0))
                aux = {a: (sc(g, k, k, origin=(0, 0)) if g is not None else None) for a, g in aux.items()}
            pieces.append(Piece(f"{s['size']}-{nm}", poly, int(s["qty"]), tuple(rotations), flip,
                                size=str(s["size"]), base_name=nm, aux=aux,
                                grain_mode=grain_mode, grain_tol=grain_tol))
    return gem_out + pieces

def load_order(path):
    d = json.load(open(path, encoding="utf-8"))
    base = os.path.dirname(os.path.abspath(path))
    sizes = []
    for s in d["sizes"]:
        f = s.get("file")
        sizes.append({**s, "file": f if not f or os.path.isabs(f) else os.path.join(base, f)})
    return d, sizes
