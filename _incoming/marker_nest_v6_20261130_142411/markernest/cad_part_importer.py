"""Unified Industrial CAD Part Importer: Gemini (.gem/.gemx), Lectra Modaris (V7/V8 .mdl), Gerber AccuMark (V8/V15), & Optitex (.pds/.sty)."""
import math
import os
import re
import struct
import tempfile
import zipfile
import xml.etree.ElementTree as ET
from shapely.geometry import LineString, Polygon
from shapely.affinity import translate
from .nesting import Piece
from .gem_importer import load_gem
from . import io, spd

CAD_FILETYPES = [
    ("All Supported CAD Files", "*.gem;*.gemx;*.mdl;*.pds;*.sty;*.pce;*.tmp;*.ama;*.dxf;*.spd;*.zip"),
    ("Gemini CAD (*.gem, *.gemx)", "*.gem;*.gemx"),
    ("Lectra Modaris V7 / V8 (*.mdl)", "*.mdl"),
    ("Gerber AccuMark V8 / V15 (*.zip, *.pce, *.tmp, *.ama, *.dxf)", "*.zip;*.pce;*.tmp;*.ama;*.dxf"),
    ("Optitex PDS / Style (*.pds, *.sty, *.dxf)", "*.pds;*.sty;*.dxf"),
    ("Smart Pattern (.spd) & DXF (.dxf)", "*.spd;*.dxf"),
    ("All files", "*.*"),
]

def _finalize_polygon_to_piece(name, pts, size="STD", qty=1, grain_mode="bi", fabric="Self Fabric"):
    if len(pts) < 3:
        return None
    try:
        poly = Polygon(pts).buffer(0)
        if poly.geom_type == "MultiPolygon":
            poly = max(poly.geoms, key=lambda g: g.area)
        if not poly.is_valid or poly.area < 50.0:
            return None
    except Exception:
        return None
    minx, miny, maxx, maxy = poly.bounds
    poly = translate(poly, -minx, -miny)
    _, _, pw, ph = poly.bounds
    gline = LineString([(pw * 0.15, ph * 0.5), (pw * 0.85, ph * 0.5)])
    full_name = f"{size}_{name}" if size and size != "STD" else name
    return Piece(
        name=full_name,
        poly=poly,
        qty=max(1, int(qty)),
        grain_mode=grain_mode,
        grain_tol=0.0,
        aux={"grain": gline},
        size=size or "STD",
        base_name=name,
    )

def _load_optitex_xml_or_binary(path):
    """Parse Optitex (.pds / .sty) XML-based or binary contour records."""
    raw = b""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path, "r") as zf:
            for nm in zf.namelist():
                if nm.lower().endswith((".xml", ".pds", ".sty", ".dxf")):
                    cand = zf.read(nm)
                    if nm.lower().endswith(".dxf"):
                        with tempfile.NamedTemporaryFile(suffix=".dxf", delete=False) as tf:
                            tf.write(cand)
                            tmp_dxf = tf.name
                        try:
                            return io.load_dxf(tmp_dxf)
                        finally:
                            if os.path.exists(tmp_dxf):
                                os.remove(tmp_dxf)
                    if b"<" in cand[:200]:
                        raw = cand
                        break
            if not raw and zf.namelist():
                raw = zf.read(zf.namelist().__getitem__(0))
    else:
        with open(path, "rb") as fh:
            raw = fh.read()

    pieces = list()
    rows = list()
    colors = {"STD": "#ffb199"}
    base_title = os.path.splitext(os.path.basename(path)).__getitem__(0)

    # 1. Optitex XML format (<PIECE> / <CONTOUR> / <POINT X="..." Y="...">)
    if b"<" in raw[:512] and (b"PIECE" in raw.upper() or b"POINT" in raw.upper()):
        try:
            text = raw.decode("utf-8", errors="ignore")
            root = ET.fromstring(text)
            for idx, p_el in enumerate(root.iter()):
                if p_el.tag.upper().endswith("PIECE"):
                    pname = p_el.attrib.get("Name") or p_el.attrib.get("NAME") or f"{base_title}_{idx+1}"
                    qty = int(float(p_el.attrib.get("Quantity") or p_el.attrib.get("QTY") or 1))
                    pts = list()
                    for pt_el in p_el.iter():
                        if pt_el.tag.upper().endswith("POINT") or pt_el.tag.upper().endswith("VERTEX"):
                            xs = pt_el.attrib.get("X") or pt_el.attrib.get("x")
                            ys = pt_el.attrib.get("Y") or pt_el.attrib.get("y")
                            if xs is not None and ys is not None:
                                pts.append((float(xs) * 10.0, float(ys) * 10.0))  # Optitex stores cm -> mm
                    pc = _finalize_polygon_to_piece(pname, pts, size="STD", qty=qty)
                    if pc is not None:
                        pieces.append(pc)
                        rows.append({"size": "STD", "piece": pname, "qty": qty, "fabric": "Self Fabric"})
        except Exception:
            pass

    if not pieces:
        pieces, rows = _extract_binary_cad_contours(raw, base_title, scale_to_mm=10.0)

    if not pieces:
        raise ValueError(f"Could not extract readable vector contours from Optitex file '{os.path.basename(path)}'. Export as Optitex XML/PDS or AAMA/ASTM DXF.")
    return pieces, 1651.0, rows, colors

def _extract_binary_cad_contours(raw, base_title, scale_to_mm=1.0):
    """Extract contiguous IEEE-754 double (x, y) contour rings from Lectra Modaris (.mdl) or Gerber (.pce/.tmp) binary streams."""
    pieces = list()
    rows = list()
    names = [m.group(0).decode("latin1").strip() for m in re.finditer(rb"[A-Za-z][A-Za-z0-9 _-]{2,32}", raw)]
    clean_names = [nm for nm in names if nm.lower() not in ("lectra", "modaris", "gerber", "accumark", "version", "default", "self")]

    # Scan for contiguous double-precision (x, y) loops (>= 4 vertices)
    n = len(raw)
    pos = 0
    ring_idx = 0
    while pos + 64 <= n:
        pts = list()
        cur = pos
        while cur + 16 <= n:
            x, y = struct.unpack_from("<dd", raw, cur)
            if math.isfinite(x) and math.isfinite(y) and -5000.0 <= x <= 5000.0 and -5000.0 <= y <= 5000.0:
                if abs(x) > 1e-4 or abs(y) > 1e-4:
                    if not pts or math.hypot(x - pts[-1].__getitem__(0), y - pts[-1].__getitem__(1)) > 0.1:
                        pts.append((x * scale_to_mm, y * scale_to_mm))
                    cur += 16
                    continue
            break
        if len(pts) >= 4:
            pname = clean_names[ring_idx] if ring_idx < len(clean_names) else f"{base_title}_P{ring_idx+1}"
            pc = _finalize_polygon_to_piece(pname, pts, size="STD", qty=1)
            if pc is not None:
                pieces.append(pc)
                rows.append({"size": "STD", "piece": pname, "qty": 1, "fabric": "Self Fabric"})
                ring_idx += 1
            pos = cur
        else:
            pos += 8
    return pieces, rows

def _load_lectra_mdl(path):
    """Parse Lectra Modaris V7 / V8 (.mdl) pattern files (plus companion .dxf if present)."""
    base_dir = os.path.dirname(path)
    base_title = os.path.splitext(os.path.basename(path)).__getitem__(0)
    companion_dxf = os.path.join(base_dir, base_title + ".dxf")
    if os.path.isfile(companion_dxf):
        return io.load_dxf(companion_dxf)

    with open(path, "rb") as fh:
        raw = fh.read()
    # Lectra Modaris internal units are typically mm or 0.1 mm; auto-calibrate scale
    pieces, rows = _extract_binary_cad_contours(raw, base_title, scale_to_mm=1.0)
    if pieces:
        max_dim = max(max(p.poly.bounds.__getitem__(2), p.poly.bounds.__getitem__(3)) for p in pieces)
        if max_dim > 3500.0:
            pieces, rows = _extract_binary_cad_contours(raw, base_title, scale_to_mm=0.1)
        elif max_dim < 120.0:
            pieces, rows = _extract_binary_cad_contours(raw, base_title, scale_to_mm=10.0)
    if not pieces:
        raise ValueError(f"Lectra Modaris file '{os.path.basename(path)}' uses proprietary encrypted binary blocks without readable contour streams. Export as AAMA/ASTM DXF from Modaris V7/V8.")
    return pieces, 1651.0, rows, {"STD": "#ffb199"}

def _load_gerber_package(path):
    """Parse Gerber AccuMark V8 / V15 (.zip, .pce, .tmp, .ama, .dxf) packages."""
    low = path.lower()
    if low.endswith(".dxf"):
        return io.load_dxf(path)

    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path, "r") as zf:
            dxf_entries = [nm for nm in zf.namelist() if nm.lower().endswith(".dxf")]
            if dxf_entries:
                with tempfile.TemporaryDirectory() as td:
                    all_pcs = list()
                    all_rows = list()
                    all_cols = dict()
                    w_mm = 1651.0
                    for de in dxf_entries:
                        out_p = zf.extract(de, td)
                        pcs, w_mm, rows, cols = io.load_dxf(out_p)
                        all_pcs.extend(pcs)
                        all_rows.extend(rows)
                        all_cols.update(cols)
                    if all_pcs:
                        return all_pcs, w_mm, all_rows, all_cols

    with open(path, "rb") as fh:
        raw = fh.read()
    base_title = os.path.splitext(os.path.basename(path)).__getitem__(0)
    pieces, rows = _extract_binary_cad_contours(raw, base_title, scale_to_mm=1.0)
    if pieces:
        max_dim = max(max(p.poly.bounds.__getitem__(2), p.poly.bounds.__getitem__(3)) for p in pieces)
        if max_dim < 120.0:
            pieces, rows = _extract_binary_cad_contours(raw, base_title, scale_to_mm=25.4)  # Gerber inch -> mm
    if not pieces:
        raise ValueError(f"Gerber AccuMark file '{os.path.basename(path)}' contains proprietary binary records. Export as AccuMark ZIP/AAMA/ASTM DXF (V8/V15).")
    return pieces, 1651.0, rows, {"STD": "#ffb199"}

def load_cad_part(path):
    """Unified dispatcher for Gemini (.gem/.gemx), Lectra (.mdl), Gerber (V8/V15), Optitex (.pds/.sty), SPD & DXF."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"CAD file not found: {path}")
    ext = os.path.splitext(path).__getitem__(1).lower()
    if ext in (".gem", ".gemx"):
        return load_gem(path)
    if ext == ".mdl":
        return _load_lectra_mdl(path)
    if ext in (".pds", ".sty"):
        return _load_optitex_xml_or_binary(path)
    if ext in (".zip", ".pce", ".tmp", ".ama"):
        return _load_gerber_package(path)
    if ext == ".spd":
        return spd.load_spd(path)
    if ext == ".dxf":
        return io.load_dxf(path)
    raise ValueError(f"Unsupported CAD format '{ext}'. Supported: .gem, .gemx, .mdl, .pds, .sty, .pce, .tmp, .ama, .dxf, .spd, .zip")
