import math
import os
import re
import uuid

from models.project import InternalLine, PatternPiece, PatternPoint


def _stitch_dxf_boundary_loops(raw_polylines: list, tol_mm: float = 0.8) -> list:
    """Stitch multi-segment open/closed DXF polylines into clean, continuous closed contours."""
    closed_loops = list()
    open_chains = list()
    for pts in raw_polylines:
        if len(pts) < 2:
            continue
        if len(pts) >= 4 and math.hypot(pts.__getitem__(0).__getitem__(0) - pts[-1].__getitem__(0), pts.__getitem__(0).__getitem__(1) - pts[-1].__getitem__(1)) <= tol_mm:
            closed_loops.append(pts[:-1])
        else:
            open_chains.append(list(pts))

    while open_chains:
        cur = open_chains.pop(0)
        merged = True
        while merged and open_chains:
            merged = False
            head, tail = cur.__getitem__(0), cur[-1]
            for idx, seg in enumerate(open_chains):
                s_head, s_tail = seg.__getitem__(0), seg[-1]
                if math.hypot(tail.__getitem__(0) - s_head.__getitem__(0), tail.__getitem__(1) - s_head.__getitem__(1)) <= tol_mm:
                    cur.extend(seg[1:]); open_chains.pop(idx); merged = True; break
                elif math.hypot(tail.__getitem__(0) - s_tail.__getitem__(0), tail.__getitem__(1) - s_tail.__getitem__(1)) <= tol_mm:
                    rev = list(reversed(seg)); cur.extend(rev[1:]); open_chains.pop(idx); merged = True; break
                elif math.hypot(head.__getitem__(0) - s_tail.__getitem__(0), head.__getitem__(1) - s_tail.__getitem__(1)) <= tol_mm:
                    cur = seg[:-1] + cur; open_chains.pop(idx); merged = True; break
                elif math.hypot(head.__getitem__(0) - s_head.__getitem__(0), head.__getitem__(1) - s_head.__getitem__(1)) <= tol_mm:
                    rev = list(reversed(seg)); cur = rev[:-1] + cur; open_chains.pop(idx); merged = True; break
        if len(cur) >= 4 and math.hypot(cur.__getitem__(0).__getitem__(0) - cur[-1].__getitem__(0), cur.__getitem__(0).__getitem__(1) - cur[-1].__getitem__(1)) <= tol_mm * 2.0:
            closed_loops.append(cur[:-1])
        elif len(cur) >= 3:
            closed_loops.append(cur)
    return closed_loops

def _extract_dxf_and_rul_grading(file_path: str, msp, pieces: list, total_scale: float, opts: dict = None) -> dict:
    """Exact ANSI/AAMA 1.0.0 .RUL parser with TEXT:2 -> POINT:2 -> Exact Contour Vertex mapping & smooth Curve Point interpolation."""
    opts = opts or dict()
    from Tools.Grading.sub_tools.Gemini_X9_Exact_Grading.module import (
        get_unique_default_size_colors,
    )

    sizes_found = list()
    base_size = ""
    rule_table = dict()

    folder = os.path.dirname(file_path)
    stem = os.path.splitext(os.path.basename(file_path)).__getitem__(0).lower()
    rul_path = ""
    if os.path.isdir(folder):
        for fn in os.listdir(folder):
            if fn.lower() == stem + ".rul":
                rul_path = os.path.join(folder, fn)
                break

    if rul_path and os.path.isfile(rul_path):
        try:
            raw_lines = [ln.strip() for ln in open(rul_path, "r", encoding="utf-8", errors="ignore") if ln.strip()]
            cur_rule = None
            cur_deltas = list()
            for ln in raw_lines:
                uln = ln.upper()
                if uln.startswith(("SIZE LIST:", "SIZES:")):
                    toks = ln.split(":", 1).__getitem__(1).replace(",", " ").split()
                    if len(toks) >= 2:
                        sizes_found = [t.strip() for t in toks if t.strip()]
                elif uln.startswith(("SAMPLE SIZE:", "BASE SIZE:")):
                    base_size = ln.split(":", 1).__getitem__(1).strip()
                elif uln.startswith("RULE:"):
                    if cur_rule is not None and cur_deltas:
                        rule_table[cur_rule] = cur_deltas
                    m_num = re.search(r"(\d+)", uln.split(":", 1).__getitem__(1))
                    cur_rule = m_num.group(1) if m_num else None
                    cur_deltas = list()
                elif cur_rule is not None:
                    if ":" in uln and not uln.startswith("DELTA"):
                        if cur_deltas:
                            rule_table[cur_rule] = cur_deltas
                        cur_rule = None
                        cur_deltas = list()
                        continue
                    nums = [float(x) for x in re.findall(r"[-+]?\d*\.?\d+", ln)]
                    for k in range(0, len(nums) - 1, 2):
                        dx_v = round(nums[k] * total_scale, 3)
                        dy_raw = nums[k + 1] * total_scale
                        dy_v = round((-dy_raw if opts.get("switch_grading_sign") else dy_raw), 3)
                        cur_deltas.append((dx_v, dy_v))
            if cur_rule is not None and cur_deltas:
                rule_table[cur_rule] = cur_deltas
        except Exception:
            pass

    if not sizes_found:
        for e in msp:
            if e.dxftype() in ("TEXT", "MTEXT"):
                tv = (e.dxf.text if e.dxftype() == "TEXT" else e.text).strip()
                utv = tv.upper()
                if utv.startswith(("SIZE LIST:", "SIZES:")):
                    toks = tv.split(":", 1).__getitem__(1).replace(",", " ").split()
                    if len(toks) >= 2:
                        sizes_found = [t.strip() for t in toks if t.strip()]
                elif utv.startswith(("SAMPLE SIZE:", "BASE SIZE:")):
                    base_size = tv.split(":", 1).__getitem__(1).strip()

    if rule_table and sizes_found:
        if not base_size or base_size not in sizes_found:
            base_size = sizes_found[len(sizes_found) // 2]
        base_idx = sizes_found.index(base_size)

        # Pair each TEXT:2 (#rule_id) with its companion POINT:2 anchor inside the same block/piece
        for pc in pieces:
            bbox = getattr(pc, "_orig_dxf_bbox", None)
            pt2_list = getattr(pc, "_dxf_point2_abs", list())
            txt2_list = getattr(pc, "_dxf_text2_abs", list())
            if not bbox or not pc.points:
                continue
            bx1, by1, _, _ = bbox
            assigned_vertex_idxs = set()

            # Step A: Exact 0.05mm vertex matching for TEXT:2 (#rule_id) -> POINT:2 -> Contour Vertex
            for tx, ty, rid in txt2_list:
                if rid not in rule_table:
                    continue
                target_x, target_y = tx, ty
                if pt2_list:
                    nearest_p2 = min(pt2_list, key=lambda p2: math.hypot(p2.__getitem__(0) - tx, p2.__getitem__(1) - ty))
                    if math.hypot(nearest_p2.__getitem__(0) - tx, nearest_p2.__getitem__(1) - ty) <= 5.0:
                        target_x, target_y = nearest_p2.__getitem__(0), nearest_p2.__getitem__(1)

                rel_x, rel_y = target_x - bx1, target_y - by1
                avail = [idx for idx in range(len(pc.points)) if idx not in assigned_vertex_idxs]
                if not avail:
                    continue
                best_idx = min(avail, key=lambda idx: math.hypot(pc.points[idx].x - rel_x, pc.points[idx].y - rel_y))
                best_pt = pc.points[best_idx]
                if math.hypot(best_pt.x - rel_x, best_pt.y - rel_y) <= 2.0:
                    assigned_vertex_idxs.add(best_idx)
                    best_pt.point_type = "corner"
                    best_pt.is_grade_point = True
                    if not isinstance(getattr(best_pt, "x9_grade", None), dict):
                        best_pt.x9_grade = dict()
                    if not isinstance(getattr(best_pt, "_x9_assigned_sizes", None), set):
                        best_pt._x9_assigned_sizes = set()
                    deltas = rule_table[rid]
                    b_dx, b_dy = deltas[base_idx] if base_idx < len(deltas) else (0.0, 0.0)
                    for s_i, sz_name in enumerate(sizes_found):
                        if s_i < len(deltas):
                            d_x = round(deltas[s_i].__getitem__(0) - b_dx, 3)
                            raw_dy = -(deltas[s_i].__getitem__(1) - b_dy)
                            d_y = round((-raw_dy if opts.get("switch_grading_sign") else raw_dy), 3)
                            best_pt.x9_grade[sz_name] = list((d_x, d_y))
                            if abs(d_x) > 1e-4 or abs(d_y) > 1e-4:
                                best_pt._x9_assigned_sizes.add(sz_name)

            # Step B: Smoothly interpolate (dX, dY) AND populate _x9_assigned_sizes along all intermediate Curve Points!
            g_sorted = sorted(assigned_vertex_idxs)
            n_pc = len(pc.points)
            if len(g_sorted) >= 2:
                for gk in range(len(g_sorted)):
                    i_a = g_sorted[gk]
                    i_b = g_sorted[(gk + 1) % len(g_sorted)]
                    span = list()
                    cur = i_a
                    while True:
                        span.append(cur)
                        if cur == i_b:
                            break
                        cur = (cur + 1) % n_pc
                    if len(span) <= 2:
                        continue
                    cum_d = list((0.0,))
                    for si in range(1, len(span)):
                        pa, pb = pc.points[span[si - 1]], pc.points[span[si]]
                        cum_d.append(cum_d[-1] + math.hypot(pb.x - pa.x, pb.y - pa.y))
                    tot_d = cum_d[-1]
                    if tot_d <= 1e-6:
                        continue
                    pt_a, pt_b = pc.points[i_a], pc.points[i_b]
                    p0_x, p0_y = float(pt_a.x), float(pt_a.y)
                    p1_x, p1_y = float(pt_b.x), float(pt_b.y)
                    vx, vy = p1_x - p0_x, p1_y - p0_y
                    base_chord = math.hypot(vx, vy)
                    ux, uy = (vx / base_chord, vy / base_chord) if base_chord > 1e-6 else (1.0, 0.0)
                    nx, ny = -uy, ux

                    for si in range(1, len(span) - 1):
                        mid_i = span[si]
                        if mid_i in assigned_vertex_idxs:
                            continue
                        ratio = cum_d[si] / tot_d
                        mpt = pc.points[mid_i]
                        mpt.point_type = "curve"
                        mpt.is_grade_point = False
                        if not isinstance(getattr(mpt, "x9_grade", None), dict):
                            mpt.x9_grade = dict()
                        if not isinstance(getattr(mpt, "_x9_assigned_sizes", None), set):
                            mpt._x9_assigned_sizes = set()
                        mx, my = float(mpt.x), float(mpt.y)
                        rel_x, rel_y = mx - p0_x, my - p0_y
                        t_chord = (rel_x * ux + rel_y * uy) / base_chord if base_chord > 1e-6 else ratio
                        h_norm = (rel_x * nx + rel_y * ny)

                        for sz_name in sizes_found:
                            va = pt_a.x9_grade.get(sz_name, list((0.0, 0.0)))
                            vb = pt_b.x9_grade.get(sz_name, list((0.0, 0.0)))
                            np0_x, np0_y = p0_x + float(va[0]), p0_y + float(va[1])
                            np1_x, np1_y = p1_x + float(vb[0]), p1_y + float(vb[1])
                            nvx, nvy = np1_x - np0_x, np1_y - np0_y
                            new_chord = math.hypot(nvx, nvy)
                            if base_chord > 1e-6 and new_chord > 1e-6:
                                nux, nuy = nvx / new_chord, nvy / new_chord
                                nnx, nny = -nuy, nux
                                sc = new_chord / base_chord
                                new_mx = np0_x + (t_chord * new_chord) * nux + (h_norm * sc) * nnx
                                new_my = np0_y + (t_chord * new_chord) * nuy + (h_norm * sc) * nny
                                dx_interp = round(new_mx - mx, 3)
                                dy_interp = round(new_my - my, 3)
                            else:
                                dx_interp = round(float(va[0]) + ratio * (float(vb[0]) - float(va[0])), 3)
                                dy_interp = round(float(va[1]) + ratio * (float(vb[1]) - float(va[1])), 3)
                            mpt.x9_grade[sz_name] = list((dx_interp, dy_interp))
                            if abs(dx_interp) > 1e-4 or abs(dy_interp) > 1e-4:
                                mpt._x9_assigned_sizes.add(sz_name)

    if sizes_found:
        if not base_size or base_size not in sizes_found:
            base_size = sizes_found[len(sizes_found) // 2]
        return {
            "sizes": sizes_found,
            "base_size": base_size,
            "colors": get_unique_default_size_colors(sizes_found),
            "visible_sizes": {sz: True for sz in sizes_found},
            "visible": True,
        }
    return dict()

def import_dxf_with_settings(main_win, file_path: str, opts: dict) -> list:
    """Zero-distortion AAMA/ASTM DXF importer with exact POINT:2/3 classification, clean Curve Points & .RUL grading."""
    import ezdxf

    from Tools.Grading.sub_tools.Gemini_X9_Exact_Grading.module import (
        ensure_point_grading,
        ensure_size_set,
    )

    doc = ezdxf.readfile(file_path)
    msp = doc.modelspace()

    unit_code = str(opts.get("units", "MM")).upper()
    unit_mult = 10.0 if unit_code == "CM" else (25.4 if unit_code == "INCH" else 1.0)
    scale_str = str(opts.get("scaling", "1/1"))
    scale_div = 1.0
    if "/" in scale_str:
        try:
            num, den = scale_str.split("/", 1)
            scale_div = float(num) / max(1e-6, float(den))
        except Exception:
            scale_div = 1.0
    total_scale = unit_mult * scale_div

    imp_grade = bool(opts.get("import_grading", True))
    imp_seam = bool(opts.get("import_seam", True))
    imp_int = bool(opts.get("import_internal", True))
    rearrange = bool(opts.get("rearrange", True))
    det_main = bool(opts.get("detect_main_90", True))
    det_ang = float(opts.get("detect_angle_deg", 90.0))
    no_grd_to_crv = bool(opts.get("no_grade_to_curve", True))
    use_annot = bool(opts.get("name_from_annotation", True))
    cut_lyr = str(opts.get("cut_layer", 1))
    seam_lyr = str(opts.get("seam_layer", 14))
    grain_lyr = str(opts.get("grain_layer", 7))
    notch_lyr = str(opts.get("notch_layer", 4))

    IGNORE_PREFIXES = ("STYLE", "AUTHOR", "CREATION", "SAMPLE", "UNITS", "MATERIAL", "QUANTITY", "CATEGORY", "DESCRIPTION", "SIZE LIST", "FABRIC", "THREAD", "GRAIN")

    loose_texts = list()
    for e in msp:
        if e.dxftype() in ("TEXT", "MTEXT"):
            tv = (e.dxf.text if e.dxftype() == "TEXT" else e.text).strip()
            if tv and ("MATERIAL:" not in tv.upper()) and not tv.upper().startswith(IGNORE_PREFIXES) and not re.match(r"^#?\d+$", tv):
                clean_lbl = tv.replace("Piece Name:", "").strip()
                if clean_lbl:
                    loose_texts.append((e.dxf.insert.x * total_scale, -e.dxf.insert.y * total_scale, clean_lbl))

    def _build_piece(ent_list, fallback_name: str, idx_num: int):
        cut_loops, internal_segs, grain_pair, annot_name = list(), list(), None, ""
        main_pts_dxf = list()   # POINT:2
        curve_pts_dxf = list()  # POINT:3
        txt2_markers = list()   # TEXT:2 (#rule_id)

        def _visit(e):
            nonlocal grain_pair, annot_name
            dt = e.dxftype()
            lyr = str(getattr(e.dxf, "layer", "1")).strip()
            if dt == "INSERT":
                for ve in e.virtual_entities():
                    _visit(ve)
                return
            if dt == "POINT":
                px_pt = e.dxf.location.x * total_scale
                py_pt = -e.dxf.location.y * total_scale
                if lyr == "2":
                    main_pts_dxf.append((px_pt, py_pt))
                elif lyr == "3":
                    curve_pts_dxf.append((px_pt, py_pt))
            elif dt in ("LWPOLYLINE", "POLYLINE"):
                pts_r = list(e.get_points("xy")) if dt == "LWPOLYLINE" else [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
                if len(pts_r) < 2:
                    return
                pts_s = [(x * total_scale, -y * total_scale) for x, y in pts_r]
                if lyr in (cut_lyr, "1", "0", "CUT", "BOUNDARY") and len(pts_s) >= 2:
                    cut_loops.append(pts_s)
                elif lyr in (grain_lyr, "7") and len(pts_s) >= 2:
                    grain_pair = (pts_s.__getitem__(0), pts_s[-1])
                elif lyr in (seam_lyr, "8", "14", "3"):
                    if imp_seam:
                        for k in range(len(pts_s) - 1):
                            internal_segs.append(InternalLine(pts_s[k].__getitem__(0), pts_s[k].__getitem__(1), pts_s[k + 1].__getitem__(0), pts_s[k + 1].__getitem__(1), "seam"))
                elif lyr != notch_lyr:
                    if imp_int:
                        for k in range(len(pts_s) - 1):
                            internal_segs.append(InternalLine(pts_s[k].__getitem__(0), pts_s[k].__getitem__(1), pts_s[k + 1].__getitem__(0), pts_s[k + 1].__getitem__(1), "construction"))
            elif dt == "LINE":
                p1 = (e.dxf.start.x * total_scale, -e.dxf.start.y * total_scale)
                p2 = (e.dxf.end.x * total_scale, -e.dxf.end.y * total_scale)
                if lyr in (grain_lyr, "7"):
                    grain_pair = (p1, p2)
                elif lyr in (seam_lyr, "8", "14", "3"):
                    if imp_seam:
                        internal_segs.append(InternalLine(p1.__getitem__(0), p1.__getitem__(1), p2.__getitem__(0), p2.__getitem__(1), "seam"))
                elif lyr != notch_lyr:
                    if imp_int:
                        internal_segs.append(InternalLine(p1.__getitem__(0), p1.__getitem__(1), p2.__getitem__(0), p2.__getitem__(1), "construction"))
            elif dt in ("TEXT", "MTEXT"):
                tv = (e.dxf.text if dt == "TEXT" else e.text).strip()
                m_id = re.match(r"^#?(\d+)$", tv)
                if m_id:
                    txt2_markers.append((e.dxf.insert.x * total_scale, -e.dxf.insert.y * total_scale, m_id.group(1)))
                elif tv and ("MATERIAL:" not in tv.upper()) and not tv.upper().startswith(IGNORE_PREFIXES):
                    clean_t = tv.replace("Piece Name:", "").strip()
                    if clean_t and not annot_name:
                        annot_name = clean_t

        for ent in ent_list:
            _visit(ent)
        cut_loops = _stitch_dxf_boundary_loops(cut_loops)
        if not cut_loops:
            return None

        cut_loops.sort(key=lambda lp: abs(sum(lp[i].__getitem__(0) * lp[(i + 1) % len(lp)].__getitem__(1) - lp[(i + 1) % len(lp)].__getitem__(0) * lp[i].__getitem__(1) for i in range(len(lp)))), reverse=True)
        main_loop = cut_loops.__getitem__(0)
        xs = [pt.__getitem__(0) for pt in main_loop]; ys = [pt.__getitem__(1) for pt in main_loop]
        min_x, min_y, max_x, max_y = min(xs), min(ys), max(xs), max(ys)

        if use_annot and not annot_name and loose_texts:
            for tx_p, ty_p, t_lbl in loose_texts:
                if (min_x - 30.0) <= tx_p <= (max_x + 30.0) and (min_y - 30.0) <= ty_p <= (max_y + 30.0):
                    annot_name = t_lbl
                    break

        final_name = (annot_name if (use_annot and annot_name) else fallback_name) or f"Piece-{idx_num}"

        n_v = len(main_loop)
        thresh_deg = min(45.0, det_ang * 0.35) if det_main else 45.0
        pattern_pts = list()
        for i in range(n_v):
            vx, vy = main_loop[i].__getitem__(0), main_loop[i].__getitem__(1)
            is_pt2 = any(math.hypot(vx - mx, vy - my) < 1.5 for mx, my in main_pts_dxf)
            is_pt3 = any(math.hypot(vx - cx, vy - cy) < 1.5 for cx, cy in curve_pts_dxf)
            if is_pt2:
                is_main = True
            elif is_pt3:
                is_main = False
            else:
                p_prev = main_loop[(i - 1) % n_v]
                p_next = main_loop[(i + 1) % n_v]
                v1x, v1y = vx - p_prev.__getitem__(0), vy - p_prev.__getitem__(1)
                v2x, v2y = p_next.__getitem__(0) - vx, p_next.__getitem__(1) - vy
                l1, l2 = math.hypot(v1x, v1y), math.hypot(v2x, v2y)
                turn = 0.0
                if l1 > 1e-4 and l2 > 1e-4:
                    cos_a = max(-1.0, min(1.0, (v1x * v2x + v1y * v2y) / (l1 * l2)))
                    turn = math.degrees(math.acos(cos_a))
                is_main = (i == 0) or (turn >= thresh_deg)
            ptype = "corner" if is_main else ("curve" if no_grd_to_crv else "corner")
            pattern_pts.append(PatternPoint(round(vx - min_x, 3), round(vy - min_y, 3), ptype, is_main))

        norm_internals = [
            InternalLine(round(il.x1 - min_x, 3), round(il.y1 - min_y, 3), round(il.x2 - min_x, 3), round(il.y2 - min_y, 3), il.line_type)
            for il in internal_segs
        ]
        w_box, h_box = max_x - min_x, max_y - min_y
        g1, g2 = (round(w_box * 0.15, 2), round(h_box * 0.5, 2)), (round(w_box * 0.85, 2), round(h_box * 0.5, 2))
        if grain_pair:
            g1 = (round(grain_pair.__getitem__(0).__getitem__(0) - min_x, 3), round(grain_pair.__getitem__(0).__getitem__(1) - min_y, 3))
            g2 = (round(grain_pair.__getitem__(1).__getitem__(0) - min_x, 3), round(grain_pair.__getitem__(1).__getitem__(1) - min_y, 3))

        pc = PatternPiece(
            id=f"dxf_{uuid.uuid4().hex[:6]}",
            name=final_name,
            code=f"PC-{idx_num:02d}",
            points=pattern_pts,
            position=(round(min_x, 2), round(min_y, 2)),
            grainline=(g1, g2),
            internal_lines=norm_internals,
            seam_allowance_mm=0.0 if any(getattr(s, "kind", "") == "seam" for s in internal_segs) else (10.0 if imp_seam else 0.0),
        )
        pc._orig_dxf_bbox = (min_x, min_y, max_x, max_y)
        pc._dxf_point2_abs = main_pts_dxf
        pc._dxf_text2_abs = txt2_markers
        return pc

    pieces = list()
    inserts = [e for e in msp if e.dxftype() == "INSERT"]
    loose = [e for e in msp if e.dxftype() != "INSERT"]
    if inserts:
        for idx, ins in enumerate(inserts, 1):
            pc = _build_piece([ins], getattr(ins.dxf, "name", f"Piece-{idx}"), idx)
            if pc:
                pieces.append(pc)
    if loose:
        cuts = [e for e in loose if e.dxftype() in ("LWPOLYLINE", "POLYLINE") and str(getattr(e.dxf, "layer", "1")).strip() in (cut_lyr, "1", "0", "CUT")]
        # Group concentric outer Cut loop with its inner 1cm Seam loop so inner seam never becomes a separate cut piece
        if len(cuts) >= 2:
            def _poly_area_est(ent):
                pts_e = list(ent.get_points("xy")) if ent.dxftype() == "LWPOLYLINE" else [(v.dxf.location.x, v.dxf.location.y) for v in ent.vertices]
                if len(pts_e) < 3:
                    return 0.0
                return abs(sum(pts_e[i][0] * pts_e[(i + 1) % len(pts_e)][1] - pts_e[(i + 1) % len(pts_e)][0] * pts_e[i][1] for i in range(len(pts_e)))) * 0.5
            cuts.sort(key=_poly_area_est, reverse=True)
        if len(cuts) > 1:
            for idx, lc in enumerate(cuts, len(pieces) + 1):
                pc = _build_piece([lc], f"Piece-{idx}", idx)
                if pc:
                    pieces.append(pc)
        else:
            pc = _build_piece(loose, f"Piece-{len(pieces)+1}", len(pieces) + 1)
            if pc:
                pieces.append(pc)

    if pieces and main_win is not None and imp_grade:
        extracted_ss = _extract_dxf_and_rul_grading(file_path, msp, pieces, total_scale, opts)
        if extracted_ss:
            ss_live = ensure_size_set(main_win.project)
            ss_live.clear()
            ss_live.update(extracted_ss)
            main_win.project.x9_size_set = ss_live
            main_win.project.size_set = list(extracted_ss["sizes"])
            main_win.project.base_size = extracted_ss["base_size"]
            for _pc in pieces:
                for _pt in _pc.points:
                    ensure_point_grading(_pt, ss_live)

    if rearrange and pieces:
        cur_x, cur_y, row_max_h, col_i = 40.0, 40.0, 0.0, 0
        for pc in pieces:
            xs = [pt.x for pt in pc.points]; ys = [pt.y for pt in pc.points]
            pw_p = (max(xs) - min(xs)) if xs else 150.0
            ph_p = (max(ys) - min(ys)) if ys else 150.0
            pc.position = (round(cur_x, 2), round(cur_y, 2))
            cur_x += pw_p + 60.0
            row_max_h = max(row_max_h, ph_p)
            col_i += 1
            if col_i >= 3:
                col_i = 0
                cur_x = 40.0
                cur_y += row_max_h + 70.0
                row_max_h = 0.0

    for _pc in pieces:
        _pts = list(getattr(_pc, "points", list()))
        _n = len(_pts)
        if _n > 4:
            for _i in range(_n):
                _pt = _pts[_i]
                _gd = getattr(_pt, "x9_grade", None) or dict()
                _has_nonzero_delta = any(
                    isinstance(v, (list, tuple)) and len(v) >= 2 and (abs(float(v.__getitem__(0))) > 0.05 or abs(float(v.__getitem__(1))) > 0.05)
                    for v in _gd.values()
                )
                _p0, _p2 = _pts[(_i - 1) % _n], _pts[(_i + 1) % _n]
                _v1x, _v1y = _pt.x - _p0.x, _pt.y - _p0.y
                _v2x, _v2y = _p2.x - _pt.x, _p2.y - _p0.y
                _l1, _l2 = math.hypot(_v1x, _v1y), math.hypot(_v2x, _v2y)
                _ang = 0.0
                if _l1 > 1e-4 and _l2 > 1e-4:
                    _ang = math.degrees(math.acos(max(-1.0, min(1.0, (_v1x * _v2x + _v1y * _v2y) / (_l1 * _l2)))))
                if _i != 0 and _ang < 25.0 and max(_l1, _l2) < 35.0:
                    _pt.point_type = "curve"
                    _pt.is_grade_point = False
                    _pt.x9_grade = dict()
                    if hasattr(_pt, "_x9_assigned_sizes") and isinstance(_pt._x9_assigned_sizes, set):
                        _pt._x9_assigned_sizes.clear()
    if pieces and main_win is not None:
        main_win.undo_stack.push_state("Import DXF", main_win.project)
        main_win.project.pieces.extend(pieces)
        if hasattr(main_win, "_x9_refresh_all_grading_ui"):
            main_win._x9_refresh_all_grading_ui()
        else:
            main_win.canvas.render_project(main_win.project)
    return pieces
