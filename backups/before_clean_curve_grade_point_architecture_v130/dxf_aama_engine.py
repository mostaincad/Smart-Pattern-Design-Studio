import os, re, math, uuid
from models.project import PatternPiece, PatternPoint, InternalLine, Notch

def _extract_dxf_and_rul_grading(file_path: str, msp, pieces: list, total_scale: float, opts: dict = None) -> dict:
    """Exact ANSI/AAMA 1.0.0 .RUL ('RULE: DELTA <n>') + DXF '#<n>' Point Rule Mapper."""
    opts = opts or dict()
    from Tools.Grading.sub_tools.Gemini_X9_Exact_Grading.module import get_unique_default_size_colors

    sizes_found = list()
    base_size = ""
    rule_table = dict()  # "1" -> [(dx_mm, dy_mm), ...] across all sizes_found

    # 1. Locate companion .RUL file (case-insensitive match in same directory)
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
            raw_lines = [ln.strip() for ln in open(rul_path, "r", encoding="utf-8", errors="ignore").readlines() if ln.strip()]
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

        markers = list()
        def _collect_markers(ent):
            dt = ent.dxftype()
            if dt == "INSERT":
                for ve in ent.virtual_entities():
                    _collect_markers(ve)
                return
            if dt in ("TEXT", "MTEXT"):
                tv = (ent.dxf.text if dt == "TEXT" else ent.text).strip()
                m_id = re.match(r"^#?(\d+)$", tv)
                if m_id and m_id.group(1) in rule_table:
                    markers.append((ent.dxf.insert.x * total_scale, -ent.dxf.insert.y * total_scale, m_id.group(1)))

        for e in msp:
            _collect_markers(e)

        for pc in pieces:
            bbox = getattr(pc, "_orig_dxf_bbox", None)
            if not bbox or not pc.points:
                continue
            bx1, by1, bx2, by2 = bbox
            used_pt_indices = set()
            # Prefer Main Points (POINT:2 / corner) first so curve points never get accidental spikes
            cand_indices = [idx for idx, pt in enumerate(pc.points) if getattr(pt, "is_grade_point", False)] or list(range(len(pc.points)))
            for mx, my, rid in markers:
                if (bx1 - 15.0) <= mx <= (bx2 + 15.0) and (by1 - 15.0) <= my <= (by2 + 15.0):
                    rel_x, rel_y = mx - bx1, my - by1
                    avail = [idx for idx in cand_indices if idx not in used_pt_indices]
                    if not avail:
                        continue
                    best_idx = min(avail, key=lambda idx: math.hypot(pc.points[idx].x - rel_x, pc.points[idx].y - rel_y))
                    best_pt = pc.points[best_idx]
                    if math.hypot(best_pt.x - rel_x, best_pt.y - rel_y) <= 12.0:
                        used_pt_indices.add(best_idx)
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
                                raw_dy_delta = -(deltas[s_i].__getitem__(1) - b_dy)
                                d_y = round((-raw_dy_delta if opts.get("switch_grading_sign") else raw_dy_delta), 3)
                                best_pt.x9_grade[sz_name] = [d_x, d_y]
                                if abs(d_x) > 1e-4 or abs(d_y) > 1e-4:
                                    best_pt._x9_assigned_sizes.add(sz_name)

            # Smoothly interpolate (dX, dY) across intermediate Curve Points between graded Main Points
            n_pts = len(pc.points)
            graded_idxs = sorted(used_pt_indices)
            if len(graded_idxs) >= 2:
                m_g = len(graded_idxs)
                for g_k in range(m_g):
                    i_start = graded_idxs[g_k]
                    i_end = graded_idxs[(g_k + 1) % m_g]
                    span = list()
                    cur = i_start
                    while True:
                        span.append(cur)
                        if cur == i_end:
                            break
                        cur = (cur + 1) % n_pts
                    if len(span) <= 2:
                        continue
                    cum_len = [0.0]
                    for step_i in range(1, len(span)):
                        p_a, p_b = pc.points[span[step_i - 1]], pc.points[span[step_i]]
                        cum_len.append(cum_len[-1] + math.hypot(p_b.x - p_a.x, p_b.y - p_a.y))
                    tot_l = cum_len[-1]
                    if tot_l <= 1e-6:
                        continue
                    pt_a, pt_b = pc.points[i_start], pc.points[i_end]
                    for step_i in range(1, len(span) - 1):
                        mid_idx = span[step_i]
                        if mid_idx in used_pt_indices:
                            continue
                        t_ratio = cum_len[step_i] / tot_l
                        mid_pt = pc.points[mid_idx]
                        if not isinstance(getattr(mid_pt, "x9_grade", None), dict):
                            mid_pt.x9_grade = dict()
                        for sz_name in sizes_found:
                            dxa, dya = pt_a.x9_grade.get(sz_name, [0.0, 0.0])
                            dxb, dyb = pt_b.x9_grade.get(sz_name, [0.0, 0.0])
                            mid_pt.x9_grade[sz_name] = [
                                round(dxa + t_ratio * (dxb - dxa), 3),
                                round(dya + t_ratio * (dyb - dya), 3),
                            ]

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
    """Zero-distortion AAMA/ASTM DXF importer with POINT:2/3/4 role classification & full .RUL grading sync."""
    import ezdxf
    from Tools.Grading.sub_tools.Gemini_X9_Exact_Grading.module import ensure_size_set, ensure_point_grading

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
        notch_pts_dxf = list()  # POINT:4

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
                elif lyr in (notch_lyr, "4"):
                    notch_pts_dxf.append((px_pt, py_pt))
            elif dt in ("LWPOLYLINE", "POLYLINE"):
                pts_r = list(e.get_points("xy")) if dt == "LWPOLYLINE" else [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
                if len(pts_r) < 2:
                    return
                pts_s = [(x * total_scale, -y * total_scale) for x, y in pts_r]
                if len(pts_s) >= 4 and math.hypot(pts_s.__getitem__(0).__getitem__(0) - pts_s[-1].__getitem__(0), pts_s.__getitem__(0).__getitem__(1) - pts_s[-1].__getitem__(1)) < 0.5:
                    pts_s = pts_s[:-1]
                if lyr in (cut_lyr, "1", "0", "CUT", "BOUNDARY") and len(pts_s) >= 3:
                    cut_loops.append(pts_s)
                elif lyr in (grain_lyr, "7") and len(pts_s) >= 2:
                    grain_pair = (pts_s.__getitem__(0), pts_s[-1])
                elif lyr in (seam_lyr, "14", "3"):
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
                elif lyr in (seam_lyr, "14", "3"):
                    if imp_seam:
                        internal_segs.append(InternalLine(p1.__getitem__(0), p1.__getitem__(1), p2.__getitem__(0), p2.__getitem__(1), "seam"))
                elif lyr != notch_lyr:
                    if imp_int:
                        internal_segs.append(InternalLine(p1.__getitem__(0), p1.__getitem__(1), p2.__getitem__(0), p2.__getitem__(1), "construction"))
            elif dt in ("TEXT", "MTEXT"):
                tv = (e.dxf.text if dt == "TEXT" else e.text).strip()
                if tv and ("MATERIAL:" not in tv.upper()) and not tv.upper().startswith(IGNORE_PREFIXES) and not re.match(r"^#?\d+$", tv):
                    clean_t = tv.replace("Piece Name:", "").strip()
                    if clean_t and not annot_name:
                        annot_name = clean_t

        for ent in ent_list:
            _visit(ent)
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

        # Classify vertices using explicit AAMA POINT:2 (Main) & POINT:3 (Curve) markers + corner angle fallback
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
            seam_allowance_mm=10.0 if imp_seam else 0.0,
        )
        pc._orig_dxf_bbox = (min_x, min_y, max_x, max_y)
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

    if pieces and main_win is not None:
        main_win.undo_stack.push_state("Import DXF", main_win.project)
        main_win.project.pieces.extend(pieces)
        if hasattr(main_win, "_x9_refresh_all_grading_ui"):
            main_win._x9_refresh_all_grading_ui()
        else:
            main_win.canvas.render_project(main_win.project)
    return pieces
