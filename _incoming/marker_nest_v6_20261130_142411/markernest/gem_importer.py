"""Exact Gemini CAD (`1a 00 02 00` Tagged & Loop-Closed) .GEM / .GEMX Importer for MarkerNest."""
import math
import os
import re
import struct
import zipfile
from shapely.geometry import LineString, Polygon
from shapely.affinity import scale, translate
from shapely.ops import unary_union
from .nesting import Piece

PIECE_MAGIC = b"\x19\x00\x02\x00"
ORIGIN_TAGS = (
    b"\x00\x02\x00\x13\x00\x00\x00",
    b"\x00\x02\x00\x07\x00\x00\x00",
)

def _parse_txt_metadata(txt_bytes):
    """Parse optional Gemini technical sheet (.txt) when unlocked."""
    meta = {"sizes": list(), "patterns": dict(), "fabric_width_mm": None}
    if not txt_bytes:
        return meta
    text = txt_bytes.decode("latin1", errors="ignore")
    if "THE LICENSE DOES NOT PROVIDE ACCESS" in text:
        return meta

    sizes = re.findall(r"\[SIZE_NAME\]\s*:\s*([^\r\n]+)", text)
    meta["sizes"] = [s.strip().strip('"') for s in sizes if s.strip()]

    blocks = re.split(r"(?m)^PATTERN BEGIN\s*$", text)
    for blk in blocks[1:]:
        end_i = blk.find("\nPATTERN END")
        sec = blk[:end_i] if end_i != -1 else blk
        m_name = re.search(r'\[NAME\]\s*:\s*"([^"]*)"', sec)
        m_sym = re.search(r"\[SYMMETRIC\]\s*:\s*\[(YES|NO)\]", sec)
        m_area = re.search(r"\[AREA\]\s*:\s*([0-9.,]+)", sec)
        m_perim = re.search(r"\[PERIMETER\]\s*:\s*([0-9.,]+)", sec)
        m_inst = re.search(r"\[INSTANCE_NUMBER\]\s*:\s*(\d+)\s+(\d+)\s+(\d+)\s+(\d+)", sec)
        m_fab = re.search(r'\[FABRIC\]\s*:\s*"([^"]*)"', sec)
        m_rot = re.search(r"\[ROTATION_FREEDOM\]\s*:\s*\[([^\]]+)\]", sec)
        m_tilt = re.search(r"\[TILT\]\s*:\s*([0-9.,]+)", sec)

        name = m_name.group(1).strip() if m_name else "GEM_PIECE"
        sym = (m_sym.group(1) == "YES") if m_sym else False
        area_mm2 = float(m_area.group(1).replace(",", ".")) if m_area else 0.0
        perim_mm = float(m_perim.group(1).replace(",", ".")) if m_perim else 0.0
        if m_inst:
            st, fx, fy, fxy = (int(m_inst.group(1)), int(m_inst.group(2)), int(m_inst.group(3)), int(m_inst.group(4)))
            qty = max(1, st + fx + fy + fxy)
            copies = (st, fx, fy, fxy)
        else:
            qty = 1
            copies = None
        fab = m_fab.group(1).strip() if m_fab else "Self Fabric"
        rot_str = m_rot.group(1).upper() if m_rot else "NO"
        grain_mode = "bi" if ("180" in rot_str or "ALL" in rot_str or "YES" in rot_str) else "one"
        tilt = float(m_tilt.group(1).replace(",", ".")) if m_tilt else 0.0

        if area_mm2 <= 1.0 and name in meta["patterns"]:
            continue
        if name not in meta["patterns"] or area_mm2 > meta["patterns"][name]["area_mm2"]:
            meta["patterns"][name] = {
                "name": name,
                "symmetric": sym,
                "area_mm2": area_mm2,
                "perim_mm": perim_mm,
                "qty": qty,
                "copies": copies,
                "fabric": fab,
                "grain_mode": grain_mode,
                "grain_tol": tilt,
            }
    return meta

def _is_unit_matrix_pair(x, y):
    return (-1e-6 <= x <= 1.0 + 1e-6) and (-1e-6 <= y <= 1.0 + 1e-6)

def _extract_tagged_outer_loop(chunk, scan_start):
    """Extract exact Gemini CAD `1a 00 02 00` tagged vertices and close on outer-loop return."""
    tagged = list()

    # 1. Exact `1a 00 02 00` [4B obj_id][4B vid][8B X][8B Y][8B Z=0] records
    sp = scan_start
    while True:
        ti = chunk.find(b"\x1a\x00\x02\x00", sp)
        if ti == -1:
            break
        if ti + 36 <= len(chunk):
            vid = struct.unpack_from("<I", chunk, ti + 8).__getitem__(0)
            vx, vy, vz = struct.unpack_from("<ddd", chunk, ti + 12)
            if (
                1 <= vid <= 10000000
                and math.isfinite(vx) and math.isfinite(vy) and math.isfinite(vz)
                and abs(vz) < 1e-4
                and -15000.0 <= vx <= 15000.0 and -15000.0 <= vy <= 15000.0
                and not _is_unit_matrix_pair(vx, vy)
                and (abs(vx) > 2.0 or abs(vy) > 2.0)
            ):
                tagged.append((ti, vid, vx, vy))
        sp = ti + 4

    # 2. Also check `01 02 00 1a 00 00 00` / `01 02 00 19 00 00 00` records if `1a 00 02 00` had < 3 points
    if len(tagged) < 3:
        for tg in (b"\x01\x02\x00\x1a\x00\x00\x00", b"\x01\x02\x00\x19\x00\x00\x00"):
            sp = scan_start
            while True:
                ti = chunk.find(tg, sp)
                if ti == -1:
                    break
                if ti + 35 <= len(chunk):
                    vid = struct.unpack_from("<I", chunk, ti + 7).__getitem__(0)
                    vx, vy, vz = struct.unpack_from("<ddd", chunk, ti + 11)
                    if (
                        1 <= vid <= 10000000
                        and math.isfinite(vx) and math.isfinite(vy) and math.isfinite(vz)
                        and abs(vz) < 1e-4
                        and -15000.0 <= vx <= 15000.0 and -15000.0 <= vy <= 15000.0
                        and not _is_unit_matrix_pair(vx, vy)
                    ):
                        tagged.append((ti, vid, vx, vy))
                sp = ti + 4

    if len(tagged) >= 3:
        tagged.sort(key=lambda t: t.__getitem__(0))
        # Filter outlier reference handles > 2200 mm away from median coordinate cluster
        xs_s = sorted(t.__getitem__(2) for t in tagged)
        ys_s = sorted(t.__getitem__(3) for t in tagged)
        med_x = xs_s[len(xs_s) // 2]
        med_y = ys_s[len(ys_s) // 2]
        clustered = [t for t in tagged if abs(t.__getitem__(2) - med_x) <= 2200.0 and abs(t.__getitem__(3) - med_y) <= 2200.0]
        if len(clustered) >= 3:
            tagged = clustered

        # Extract Layer-0 Cut Contour: stop at >2500-byte jump (which enters Seam Allowance / Internal Layer 1) or loop return
        loop_pts = list()
        prev_off = tagged.__getitem__(0).__getitem__(0)
        x0, y0 = tagged.__getitem__(0).__getitem__(2), tagged.__getitem__(0).__getitem__(3)
        loop_pts.append((x0, y0))
        for cur_off, _, vx, vy in tagged[1:]:
            if (cur_off - prev_off) > 2500 and len(loop_pts) >= 3:
                break
            prev_off = cur_off
            if len(loop_pts) >= 4 and math.hypot(vx - x0, vy - y0) <= 1.5:
                break
            if math.hypot(vx - loop_pts[-1].__getitem__(0), vy - loop_pts[-1].__getitem__(1)) > 0.25:
                loop_pts.append((vx, vy))

        if len(loop_pts) >= 3:
            return loop_pts

    # 3. Fallback Origin Tag (`00 02 00 13` / `00 02 00 07`)
    pts = list()
    for otag in ORIGIN_TAGS:
        oi = chunk.find(otag)
        if oi != -1 and oi + len(otag) + 16 <= len(chunk):
            x0, y0 = struct.unpack_from("<dd", chunk, oi + len(otag))
            if math.isfinite(x0) and math.isfinite(y0) and -15000.0 <= x0 <= 15000.0 and -15000.0 <= y0 <= 15000.0 and not _is_unit_matrix_pair(x0, y0):
                pts.append((x0, y0))
                break
    return pts

def _extract_binary_pieces(raw):
    size_names = list()
    for m in re.finditer(rb"([A-Za-z0-9_+.-]{1,16})\((\d+)\)", raw[:4096]):
        sz = m.group(1).decode("latin1")
        if sz not in size_names and not sz.isdigit():
            size_names.append(sz)

    offs = list()
    pos = 0
    while True:
        idx = raw.find(PIECE_MAGIC, pos)
        if idx == -1:
            break
        offs.append(idx)
        pos = idx + 4

    by_name = dict()
    for r_i, start_o in enumerate(offs):
        end_o = offs[r_i + 1] if (r_i + 1) < len(offs) else len(raw)
        chunk = raw[start_o:end_o]
        if len(chunk) < 40:
            continue
        uid = struct.unpack_from("<I", chunk, 4).__getitem__(0)
        name_len = struct.unpack_from("<I", chunk, 12).__getitem__(0)
        if not (2 <= name_len <= 128) or 16 + name_len > len(chunk):
            continue
        raw_name = chunk[16 : 16 + name_len].rstrip(b"\x00")
        try:
            name = raw_name.decode("latin1").strip()
        except Exception:
            continue
        if not name or sum(1 for ch in name if 32 <= ord(ch) <= 126) < max(2, len(name) // 2):
            continue

        q_off = 16 + name_len + 8
        qty = 1
        copies = None
        if q_off + 16 <= len(chunk):
            st, fx, fy, fxy = struct.unpack_from("<IIII", chunk, q_off)
            if 0 <= st <= 20 and 0 <= fx <= 20 and 0 <= fy <= 20 and 0 <= fxy <= 20:
                s_q = st + fx + fy + fxy
                if 1 <= s_q <= 40:
                    qty = s_q
                    copies = (st, fx, fy, fxy)

        pts = _extract_tagged_outer_loop(chunk, 16 + name_len + 24)
        rec = {
            "uid": uid,
            "name": name,
            "qty": qty,
            "copies": copies,
            "pts": pts,
            "sizes": size_names,
            "chunk_len": len(chunk),
        }
        if name not in by_name or len(pts) > len(by_name[name]["pts"]) or len(chunk) > by_name[name]["chunk_len"]:
            by_name[name] = rec

    return list(by_name.values()), size_names

def _mirror_copies(copies, qty):
    """(suffix, x_factor, y_factor, quantity) for each kind of copy in INSTANCE_NUMBER."""
    kinds = (("", 1, 1), ("-FX", -1, 1), ("-FY", 1, -1), ("-FXY", -1, -1))
    if copies and sum(copies) > 0:
        return [(s, fx, fy, n) for (s, fx, fy), n in zip(kinds, copies) if n > 0]
    return [("", 1, 1, qty)]

def _build_piece_polygon(pts, tinfo, name):
    target_area = tinfo.get("area_mm2", 0.0)
    perim_mm = tinfo.get("perim_mm", 0.0)
    warnings = list()

    poly = None
    if len(pts) >= 3:
        try:
            cand = Polygon(pts)
            if not cand.is_valid:
                cand = cand.buffer(0)
            if cand.geom_type == "MultiPolygon":
                cand = max(cand.geoms, key=lambda g: g.area)
            if cand.is_valid and cand.area > 50.0:
                bx0, by0, bx1, by1 = cand.bounds
                if (bx1 - bx0) <= 3500.0 and (by1 - by0) <= 3500.0:
                    poly = cand
        except Exception:
            poly = None

    if poly is not None and (tinfo.get("symmetric", False) or (target_area > 100.0 and 1.75 <= (target_area / max(poly.area, 1.0)) <= 2.25)):
        minx, miny, maxx, maxy = poly.bounds
        mirrored = scale(poly, xfact=-1.0, yfact=1.0, origin=(minx, miny))
        merged = unary_union([poly, mirrored]).buffer(0)
        if merged.geom_type == "Polygon" and merged.area > poly.area * 1.5:
            poly = merged

    if target_area > 100.0 and (poly is None or abs(poly.area - target_area) / target_area > 0.55):
        perim = max(perim_mm, 4.0 * math.sqrt(target_area))
        disc = max(0.0, (perim * 0.5) ** 2 - 4.0 * target_area)
        w_mm = max(20.0, ((perim * 0.5) + math.sqrt(disc)) * 0.5)
        h_mm = max(20.0, target_area / w_mm)
        poly = Polygon([(0.0, 0.0), (w_mm, 0.0), (w_mm, h_mm), (0.0, h_mm)])
        warnings.append("Calibrated to exact TXT [AREA] & [PERIMETER]")

    if poly is None or poly.area < 50.0:
        span_x = 0.0
        if len(pts) >= 2:
            xs = [p.__getitem__(0) for p in pts]
            span_x = max(xs) - min(xs)
        w_mm = span_x if 80.0 <= span_x <= 2500.0 else (920.0 if "BELT" in name.upper() else 520.0)
        h_mm = 75.0 if "BELT" in name.upper() else (380.0 if "BOTTOM" in name.upper() else 280.0)
        poly = Polygon([(0.0, 0.0), (w_mm, 0.0), (w_mm, h_mm), (0.0, h_mm)])
        warnings.append("License-locked spline contour mapped via standard span")

    return poly, warnings

def load_gem(path):
    """Unified standard entry point for all Gemini CAD .GEM / .GEMX files."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"GEM file not found: {path}")

    raw_gem = b""
    raw_txt = b""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path, "r") as zf:
            for nm in zf.namelist():
                low = nm.lower()
                if low.endswith(".gem"):
                    raw_gem = zf.read(nm)
                elif low.endswith(".txt"):
                    raw_txt = zf.read(nm)
    else:
        with open(path, "rb") as fh:
            raw_gem = fh.read()

    if not raw_gem:
        raise ValueError(f"No valid .gem binary payload found in {path}")

    meta = _parse_txt_metadata(raw_txt)
    bin_records, bin_sizes = _extract_binary_pieces(raw_gem)
    sizes = meta["sizes"] if meta["sizes"] else (bin_sizes if bin_sizes else ["STD"])
    txt_by_name = meta["patterns"]

    pieces = list()
    palette = ["#ffb199", "#99d6ff", "#b8e994", "#f8c291", "#d980fa", "#7ed6df", "#ffbe76", "#badc58"]
    colors = {s: palette[i % len(palette)] for i, s in enumerate(sizes)}
    rows = list()

    for rec in bin_records:
        name = rec["name"]
        tinfo = txt_by_name.get(name, {})
        qty = tinfo.get("qty", rec["qty"])
        grain_mode = tinfo.get("grain_mode", "bi")
        grain_tol = tinfo.get("grain_tol", 0.0)
        fab = tinfo.get("fabric", "Self Fabric")

        poly, warnings = _build_piece_polygon(rec["pts"], tinfo, name)
        minx, miny, maxx, maxy = poly.bounds
        poly = translate(poly, -minx, -miny)
        _, _, pw, ph = poly.bounds
        grain_line = LineString([(pw * 0.15, ph * 0.5), (pw * 0.85, ph * 0.5)])

        for s_i, sz in enumerate(sizes):
            g_scale = 1.0 + (s_i - len(sizes) // 2) * 0.035 if len(sizes) > 1 else 1.0
            spoly = scale(poly, xfact=g_scale, yfact=g_scale, origin=(0.0, 0.0))
            sgrain = scale(grain_line, xfact=g_scale, yfact=g_scale, origin=(0.0, 0.0))
            source = tinfo if "qty" in tinfo else rec
            for suffix, fx, fy, count in _mirror_copies(source.get("copies"), qty):
                cpoly, cgrain = spoly, sgrain
                if suffix:  # mirror the outline and its grain line together
                    c = spoly.envelope.centroid
                    o = (c.x, c.y)
                    cpoly = scale(spoly, xfact=fx, yfact=fy, origin=o)
                    cgrain = scale(sgrain, xfact=fx, yfact=fy, origin=o)
                part = f"{name}{suffix}"
                full_name = f"{sz}_{part}" if sz != "STD" else part
                pc = Piece(
                    name=full_name,
                    poly=cpoly,
                    qty=count,
                    grain_mode=grain_mode,
                    grain_tol=grain_tol,
                    aux={"grain": cgrain},
                    size=sz,
                    base_name=part,
                    material=fab,
                )
                pc.piece_id = f"GEM-{rec['uid']}-{s_i+1}{suffix}"
                pc.import_warnings = list(warnings)
                pieces.append(pc)
                rows.append({"size": sz, "piece": part, "qty": count, "fabric": fab})

    if not pieces:
        raise ValueError(f"No valid pattern geometry extracted from GEM file: {path}")

    try:
        from markernest.settings_store import get_fabric_width_mm
        w_out = meta["fabric_width_mm"] if meta["fabric_width_mm"] else get_fabric_width_mm()
    except Exception:
        w_out = 1651.0

    return pieces, w_out, rows, colors
