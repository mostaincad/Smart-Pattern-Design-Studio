"""Native Smart Marker Nesting (.smn) project & marker layout file codec."""
import json
import time
from shapely import to_wkt, from_wkt
from .nesting import Piece, Placement, Result

SMN_FORMAT = "SMART_MARKER_NESTING"
SMN_VERSION = 1

def _serialize_aux(aux_dict):
    out = dict()
    for k, g in (aux_dict or dict()).items():
        if g is None:
            continue
        if hasattr(g, "geom_type") and not g.is_empty:
            out[k] = {"wkt": to_wkt(g, rounding_precision=6)}
        elif isinstance(g, (list, tuple, str, int, float)):
            out[k] = {"val": g}
    return out

def _deserialize_aux(raw_aux):
    out = dict()
    for k, item in (raw_aux or dict()).items():
        if isinstance(item, dict) and "wkt" in item:
            out[k] = from_wkt(item["wkt"])
        elif isinstance(item, dict) and "val" in item:
            out[k] = item["val"]
    return out

def save_smn_marker(path, app):
    """Save complete MarkerNest project, pieces, settings, and nested placements into a .smn file."""
    if not str(path).lower().endswith(".smn"):
        path = str(path) + ".smn"

    pieces_data = list()
    for p in getattr(app, "pieces", list()):
        pieces_data.append({
            "name": p.name,
            "poly_wkt": to_wkt(p.poly, rounding_precision=6),
            "qty": int(p.qty),
            "rotations": list(p.rotations),
            "allow_flip": bool(p.allow_flip),
            "size": p.size,
            "base_name": p.base_name,
            "aux": _serialize_aux(p.aux),
            "grain_mode": p.grain_mode,
            "grain_tol": float(p.grain_tol),
            "material": p.material,
            "gap": float(p.gap),
        })

    result_data = None
    res = getattr(app, "result", None)
    if res is not None:
        pls_data = list()
        for pl in res.placements:
            pls_data.append({
                "name": pl.name,
                "poly_wkt": to_wkt(pl.poly, rounding_precision=6),
                "rotation": float(pl.rotation),
                "aux": _serialize_aux(pl.aux),
                "label": pl.label,
                "flipped": bool(pl.flipped),
                "grain_mode": pl.grain_mode,
                "size": pl.size,
                "base": pl.base,
                "locked": bool(getattr(pl, "locked", False)),
            })
        result_data = {
            "length": float(res.length),
            "width": float(res.width),
            "efficiency": float(res.efficiency),
            "unplaced": list(res.unplaced),
            "placements": pls_data,
        }

    payload = {
        "format": SMN_FORMAT,
        "version": SMN_VERSION,
        "saved_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "settings": {
            "width_mm": float(app.width_mm),
            "unit": app.unit.get(),
            "vars": {k: v.get() for k, v in app.v.items()},
            "flags": {k: bool(v.get()) for k, v in app.b.items()},
            "show": {k: bool(v.get()) for k, v in app.show.items()},
        },
        "rows": list(getattr(app, "rows", list())),
        "spd_colors": dict(getattr(app, "spd_colors", dict())),
        "pieces": pieces_data,
        "result": result_data,
    }
    with open(path, "w", encoding="utf-8") as f:
        json.dump(payload, f, indent=2)
    return path

def load_smn_marker(path):
    """Load and validate a .smn Smart Marker Nesting file."""
    with open(path, "r", encoding="utf-8-sig") as f:
        d = json.load(f)
    if not isinstance(d, dict) or d.get("format") != SMN_FORMAT:
        raise ValueError("Invalid .smn file: header format mismatch.")

    pieces = list()
    for pd in d.get("pieces", list()):
        pieces.append(Piece(
            name=pd["name"],
            poly=from_wkt(pd["poly_wkt"]),
            qty=int(pd.get("qty", 1)),
            rotations=tuple(pd.get("rotations", (0, 180))),
            allow_flip=bool(pd.get("allow_flip", False)),
            size=pd.get("size", ""),
            base_name=pd.get("base_name", ""),
            aux=_deserialize_aux(pd.get("aux")),
            grain_mode=pd.get("grain_mode", "bi"),
            grain_tol=float(pd.get("grain_tol", 0.0)),
            material=pd.get("material", ""),
            gap=float(pd.get("gap", 0.0)),
        ))

    result = None
    rd = d.get("result")
    if isinstance(rd, dict):
        placements = list()
        for pld in rd.get("placements", list()):
            placements.append(Placement(
                name=pld["name"],
                poly=from_wkt(pld["poly_wkt"]),
                rotation=float(pld.get("rotation", 0.0)),
                aux=_deserialize_aux(pld.get("aux")),
                label=pld.get("label", pld["name"]),
                flipped=bool(pld.get("flipped", False)),
                grain_mode=pld.get("grain_mode", "bi"),
                size=pld.get("size", ""),
                base=pld.get("base", ""),
                locked=bool(pld.get("locked", False)),
            ))
        result = Result(
            placements=placements,
            unplaced=list(rd.get("unplaced", list())),
            length=float(rd.get("length", 0.0)),
            width=float(rd.get("width", 0.0)),
            efficiency=float(rd.get("efficiency", 0.0)),
        )

    return {
        "settings": d.get("settings") or dict(),
        "rows": d.get("rows") or list(),
        "spd_colors": d.get("spd_colors") or dict(),
        "pieces": pieces,
        "result": result,
    }
