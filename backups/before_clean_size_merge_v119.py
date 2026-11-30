import os, re, math, uuid
from models.project import PatternPiece, PatternPoint, InternalLine

def _extract_dxf_and_rul_grading(file_path: str, msp, pieces: list, total_scale: float, opts: dict = None) -> dict:
    """Universal AAMA/ASTM .RUL + Multi-Size DXF Block & Layer-5 Grading Nest Extractor."""
    opts = opts or dict()
    from Tools.Grading.sub_tools.Gemini_X9_Exact_Grading.module import get_unique_default_size_colors

    sizes_found = list()
    base_size = ""
    rule_table = dict()  # rule_id_str -> list of (dx, dy) per size

    # 1. Parse companion .RUL file (supports both 'RULE: n' and AAMA '1: dx,dy dx,dy...' formats)
    base_no_ext = os.path.splitext(file_path)
    for ext_cand in (".rul", ".RUL"):
        rul_path = base_no_ext + ext_cand
        if os.path.isfile(rul_path):
            try:
                lines = [ln.strip() for ln in open(rul_path, "r", encoding="utf-8", errors="ignore").readlines() if ln.strip()]
                cur_rule_id = None
                cur_pairs = list()
                for ln in lines:
                    uln = ln.upper()
                    if uln.startswith(("SIZE LIST:", "SIZES:")):
                        parts = ln.split(":", 1).replace(",", " ").split()
                        if len(parts) >= 2:
                            sizes_found = [x.strip() for x in parts if x.strip()]
                    elif uln.startswith(("SAMPLE SIZE:", "BASE SIZE:")):
                        base_size = ln.split(":", 1).strip()
                    elif re.match(r"^(RULE\s*:?\s*|#)?(\d+)\s*[:\-]?$", uln):
                        if cur_rule_id is not None and cur_pairs:
                            rule_table[cur_rule_id] = cur_pairs
                        m_id = re.search(r"(\d+)", uln)
                        cur_rule_id = m_id.group(1) if m_id else None
                        cur_pairs = list()
                    elif cur_rule_id is not None:
                        nums = [float(x) for x in re.findall(r"[-+]?\d*\.?\d+", ln)]
                        for k in range(0, len(nums) - 1, 2):
                            dx_v = round(nums[k] * total_scale, 3)
                            dy_raw = nums[k + 1] * total_scale
                            dy_v = round((-dy_raw if opts.get("switch_grading_sign") else dy_raw), 3)
                            cur_pairs.append((dx_v, dy_v))
                if cur_rule_id is not None and cur_pairs:
                    rule_table[cur_rule_id] = cur_pairs
            except Exception:
                pass

    # 2. Scan DXF TEXT entities for SIZE LIST / SAMPLE SIZE
    if not sizes_found:
        for e in msp:
            if e.dxftype() in ("TEXT", "MTEXT"):
                tv = (e.dxf.text if e.dxftype() == "TEXT" else e.text).strip()
                utv = tv.upper()
                if utv.startswith(("SIZE LIST:", "SIZES:")):
                    parts = tv.split(":", 1).replace(",", " ").split()
                    if len(parts) >= 2:
                        sizes_found = [x.strip() for x in parts if x.strip()]
                elif utv.startswith(("SAMPLE SIZE:", "BASE SIZE:")):
                    base_size = tv.split(":", 1).strip()

    # 3. If .RUL rule_table was loaded, match Layer-2 Rule ID markers (#1, #2...) to nearest piece contour points!
    if rule_table and sizes_found:
        if not base_size or base_size not in sizes_found:
            base_size = sizes_found[len(sizes_found) // 2]
        base_idx = sizes_found.index(base_size)

        rule_markers = list()  # (abs_x, abs_y, rule_id_str)
        def _find_rule_texts(ent):
            dt = ent.dxftype()
            lyr = str(getattr(ent.dxf, "layer", "")).strip()
            if dt == "INSERT":
                for ve in ent.virtual_entities():
                    _find_rule_texts(ve)
                return
            if dt in ("TEXT", "MTEXT") and lyr in ("2", "3", "5", "8", "15"):
                tv = (ent.dxf.text if dt == "TEXT" else ent.text).strip()
                m_r = re.match(r"^#?(\d+)$", tv)
                if m_r and m_r.group(1) in rule_table:
                    rule_markers.append((ent.dxf.insert.x * total_scale, -ent.dxf.insert.y * total_scale, m_r.group(1)))

        for e in msp:
            _find_rule_texts(e)

        for pc in pieces:
            bbox = getattr(pc, "_orig_dxf_bbox", None)
            if not bbox:
                continue
            bx1, by1, bx2, by2 = bbox
            for mx, my, rid in rule_markers:
                if (bx1 - 15.0) <= mx <= (bx2 + 15.0) and (by1 - 15.0) <= my <= (by2 + 15.0):
                    rel_x, rel_y = mx - bx1, my - by1
                    if not pc.points:
                        continue
                    best_pt = min(pc.points, key=lambda pt: math.hypot(pt.x - rel_x, pt.y - rel_y))
                    if math.hypot(best_pt.x - rel_x, best_pt.y - rel_y) <= 15.0:
                        if not isinstance(getattr(best_pt, "x9_grade", None), dict):
                            best_pt.x9_grade = dict()
                        if not isinstance(getattr(best_pt, "_x9_assigned_sizes", None), set):
                            best_pt._x9_assigned_sizes = set()
                        deltas = rule_table[rid]
                        b_dx, b_dy = deltas[base_idx] if base_idx < len(deltas) else (0.0, 0.0)
                        for s_i, sz_name in enumerate(sizes_found):
                            if s_i < len(deltas):
                                d_x = round(deltas[s_i] - b_dx, 3)
                                d_y = round(deltas[s_i] - b_dy, 3)
                                best_pt.x9_grade[sz_name] = [d_x, d_y]
                                if abs(d_x) > 1e-4 or abs(d_y) > 1e-4:
                                    best_pt._x9_assigned_sizes.add(sz_name)

    # 4. Also extract multi-size nested loops inside INSERT blocks OR Layer 5 grading contours
    def _collect_closed_loops(root_entities) -> list:
        loops = list()
        def _walk(ent):
            dt = ent.dxftype()
            lyr = str(getattr(ent.dxf, "layer", "1")).strip()
            if dt == "INSERT":
                for ve in ent.virtual_entities():
                    _walk(ve)
                return
            if dt in ("LWPOLYLINE", "POLYLINE") and lyr in ("1", "0", "5", "CUT", "GRADE"):
                pts_r = list(ent.get_points("xy")) if dt == "LWPOLYLINE" else [(v.dxf.location.x, v.dxf.location.y) for v in ent.vertices]
                if len(pts_r) >= 4:
                    pts_s = [(x * total_scale, -y * total_scale) for x, y in pts_r]
                    if math.hypot(pts_s - pts_s[-1], pts_s - pts_s[-1]) < 1.0:
                        pts_s = pts_s[:-1]
                    if len(pts_s) >= 3:
                        area = abs(sum(pts_s[i] * pts_s[(i + 1) % len(pts_s)] - pts_s[(i + 1) % len(pts_s)] * pts_s[i] for i in range(len(pts_s))))
                        if area > 100.0:
                            loops.append((area, pts_s))
        for e_item in root_entities:
            _walk(e_item)
        return loops

    inserts = [e for e in msp if e.dxftype() == "INSERT"]
    if inserts and len(inserts) == len(pieces):
        for pc_idx, ins in enumerate(inserts):
            pc = pieces[pc_idx]
            block_loops = _collect_closed_loops([ins])
            if len(block_loops) >= 2:
                block_loops.sort(key=lambda item: item)
                if not sizes_found or len(sizes_found) != len(block_loops):
                    sizes_found = [f"SZ-{k+1}" for k in range(len(block_loops))]
                if not base_size or base_size not in sizes_found:
                    base_size = sizes_found[len(sizes_found) // 2]
                base_idx = sizes_found.index(base_size)
                base_loop = block_loops[base_idx]
                b_min_x = min(p for p in base_loop)
                b_min_y = min(p for p in base_loop)
                for pt in pc.points:
                    if not isinstance(getattr(pt, "x9_grade", None), dict): pt.x9_grade = dict()
                    if not isinstance(getattr(pt, "_x9_assigned_sizes", None), set): pt._x9_assigned_sizes = set()
                    best_bi = min(range(len(base_loop)), key=lambda bi: math.hypot((base_loop[bi] - b_min_x) - pt.x, (base_loop[bi] - b_min_y) - pt.y))
                    bx_abs, by_abs = base_loop[best_bi], base_loop[best_bi]
                    for s_i, sz_name in enumerate(sizes_found):
                        if s_i == base_idx:
                            pt.x9_grade[sz_name] = list((0.0, 0.0))
                        else:
                            cand_loop = block_loops[s_i]
                            best_ci = best_bi if len(cand_loop) == len(base_loop) else min(range(len(cand_loop)), key=lambda ci: math.hypot(cand_loop[ci] - bx_abs, cand_loop[ci] - by_abs))
                            dx_mm = round(cand_loop[best_ci] - bx_abs, 3)
                            dy_raw = cand_loop[best_ci] - by_abs
                            dy_mm = round((-dy_raw if opts.get("switch_grading_sign") else dy_raw), 3)
                            pt.x9_grade[sz_name] = [dx_mm, dy_mm]
                            if abs(dx_mm) > 1e-4 or abs(dy_mm) > 1e-4:
                                pt._x9_assigned_sizes.add(sz_name)

    # 5. Group size-tagged pieces (e.g. '#36', '#38', '#40', '#42', '#44', '#46' or 'Front-36', 'Front-38') into graded nests!
    import re as _re_sz
    from Tools.Grading.sub_tools.Gemini_X9_Exact_Grading.module import get_unique_default_size_colors

    def _split_part_and_size(raw_nm: str):
        nm = raw_nm.strip()
        # Match '#38', '38', 'Front-38', 'Front_38', 'Back 40'
        m1 = _re_sz.match(r"^#?(\d{2,3}|XS|S|M|L|XL|2XL|3XL)$", nm, _re_sz.IGNORECASE)
        if m1:
            return None, m1.group(1).upper()
        m2 = _re_sz.match(r"^(.*?)[\s_\-#]+(\d{2,3}|XS|S|M|L|XL|2XL|3XL)$", nm, _re_sz.IGNORECASE)
        if m2 and m2.group(1).strip():
            return m2.group(1).strip(), m2.group(2).upper()
        return nm, None

    size_tagged_pcs = list()
    untagged_pcs = list()
    for pc in pieces:
        part_nm, sz_tok = _split_part_and_size(pc.name)
        if sz_tok:
            size_tagged_pcs.append((pc, part_nm, sz_tok))
        else:
            untagged_pcs.append(pc)

    if len(size_tagged_pcs) >= 2:
        # Preserve size order as found or sorted numerically/standardly
        all_sz_tokens = list()
        for _, _, st in size_tagged_pcs:
            if st not in all_sz_tokens:
                all_sz_tokens.append(st)
        try:
            all_sz_tokens.sort(key=lambda x: int(x))
        except Exception:
            pass

        if len(all_sz_tokens) >= 2:
            if not sizes_found or len(sizes_found) != len(all_sz_tokens):
                sizes_found = list(all_sz_tokens)
            if not base_size or base_size not in sizes_found:
                base_size = sizes_found[len(sizes_found) // 2]

            # Cluster pieces belonging to the same garment part across sizes by point count & aspect ratio
            used_flags = [False] * len(size_tagged_pcs)
            merged_base_pieces = list()

            for i, (pc_i, pnm_i, sz_i) in enumerate(size_tagged_pcs):
                if used_flags[i]:
                    continue
                cluster = {sz_i: pc_i}
                used_flags[i] = True
                n_pts_i = len(pc_i.points)
                w_i = max(p.x for p in pc_i.points) - min(p.x for p in pc_i.points)
                h_i = max(p.y for p in pc_i.points) - min(p.y for p in pc_i.points)

                for j in range(i + 1, len(size_tagged_pcs)):
                    if used_flags[j]:
                        continue
                    pc_j, pnm_j, sz_j = size_tagged_pcs[j]
                    if sz_j in cluster:
                        continue
                    if pnm_i and pnm_j and pnm_i.lower() != pnm_j.lower():
                        continue
                    n_pts_j = len(pc_j.points)
                    w_j = max(p.x for p in pc_j.points) - min(p.x for p in pc_j.points)
                    h_j = max(p.y for p in pc_j.points) - min(p.y for p in pc_j.points)
                    if abs(n_pts_i - n_pts_j) <= 4 and abs(w_i - w_j) <= 120.0 and abs(h_i - h_j) <= 120.0:
                        cluster[sz_j] = pc_j
                        used_flags[j] = True

                base_pc = cluster.get(base_size) or next(iter(cluster.values()))
                if pnm_i:
                    base_pc.name = pnm_i
                else:
                    base_pc.name = f"Pattern Piece {len(merged_base_pieces)+1}"

                # Align every size contour to base_pc anchor (point 0) and record exact (dX, dY) per point!
                b_pts = base_pc.points
                b_x0, b_y0 = b_pts.x, b_pts.y
                for pt in b_pts:
                    if not isinstance(getattr(pt, "x9_grade", None), dict):
                        pt.x9_grade = dict()
                    if not isinstance(getattr(pt, "_x9_assigned_sizes", None), set):
                        pt._x9_assigned_sizes = set()

                for sz_k in sizes_found:
                    sz_pc = cluster.get(sz_k)
                    if not sz_pc or sz_k == base_size:
                        for pt in b_pts:
                            pt.x9_grade[sz_k] = list((0.0, 0.0))
                        continue
                    s_pts = sz_pc.points
                    s_x0, s_y0 = s_pts.x, s_pts.y
                    for idx_p, pt in enumerate(b_pts):
                        if len(s_pts) == len(b_pts):
                            sp = s_pts[idx_p]
                        else:
                            rel_bx, rel_by = pt.x - b_x0, pt.y - b_y0
                            sp = min(s_pts, key=lambda q: math.hypot((q.x - s_x0) - rel_bx, (q.y - s_y0) - rel_by))
                        dx_m = round((sp.x - s_x0) - (pt.x - b_x0), 3)
                        dy_raw = (sp.y - s_y0) - (pt.y - b_y0)
                        dy_m = round((-dy_raw if opts.get("switch_grading_sign") else dy_raw), 3)
                        pt.x9_grade[sz_k] = [dx_m, dy_m]
                        if abs(dx_m) > 1e-4 or abs(dy_m) > 1e-4:
                            pt._x9_assigned_sizes.add(sz_k)

                merged_base_pieces.append(base_pc)

            if merged_base_pieces:
                pieces[:] = untagged_pcs + merged_base_pieces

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
    """Zero-distortion DXF importer preserving 100% exact pattern silhouettes, curves, internal lines & graded sizes."""
    import ezdxf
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
            if tv and ("MATERIAL:" not in tv.upper()) and not tv.upper().startswith(IGNORE_PREFIXES):
                clean_lbl = tv.replace("Piece Name:", "").strip()
                if clean_lbl:
                    loose_texts.append((e.dxf.insert.x * total_scale, -e.dxf.insert.y * total_scale, clean_lbl))

    def _classify_exact_vertices(raw_pts: list) -> list:
        n = len(raw_pts)
        thresh_deg = min(45.0, det_ang * 0.35) if det_main else 45.0
        out = list()
        for i in range(n):
            p_prev = raw_pts[(i - 1) % n]
            p_cur = raw_pts[i]
            p_next = raw_pts[(i + 1) % n]
            v1x, v1y = p_cur[0] - p_prev[0], p_cur[1] - p_prev[1]
            v2x, v2y = p_next[0] - p_cur[0], p_next[1] - p_cur[1]
            l1, l2 = math.hypot(v1x, v1y), math.hypot(v2x, v2y)
            turn = 0.0
            if l1 > 1e-4 and l2 > 1e-4:
                cos_a = max(-1.0, min(1.0, (v1x * v2x + v1y * v2y) / (l1 * l2)))
                turn = math.degrees(math.acos(cos_a))
            is_main = (i == 0) or (turn >= thresh_deg)
            ptype = "corner" if is_main else ("curve" if no_grd_to_crv else "corner")
            out.append(PatternPoint(round(p_cur[0], 3), round(p_cur[1], 3), ptype, is_main))
        return out

    def _build_piece(ent_list, fallback_name: str, idx_num: int):
        cut_loops, internal_segs, grain_pair, annot_name = list(), list(), None, ""

        def _visit(e):
            nonlocal grain_pair, annot_name
            dt = e.dxftype()
            lyr = str(getattr(e.dxf, "layer", "1")).strip()
            if dt == "INSERT":
                for ve in e.virtual_entities():
                    _visit(ve)
                return
            if dt in ("LWPOLYLINE", "POLYLINE"):
                pts_r = list(e.get_points("xy")) if dt == "LWPOLYLINE" else [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
                if len(pts_r) < 2:
                    return
                pts_s = [(x * total_scale, -y * total_scale) for x, y in pts_r]
                if len(pts_s) >= 4 and math.hypot(pts_s[0][0] - pts_s[-1][0], pts_s[0][1] - pts_s[-1][1]) < 0.5:
                    pts_s = pts_s[:-1]
                if lyr in (cut_lyr, "1", "0", "CUT", "BOUNDARY") and len(pts_s) >= 3:
                    cut_loops.append(pts_s)
                elif lyr in (grain_lyr, "7") and len(pts_s) >= 2:
                    grain_pair = (pts_s[0], pts_s[-1])
                elif lyr in (seam_lyr, "14", "3"):
                    if imp_seam:
                        for k in range(len(pts_s) - 1):
                            internal_segs.append(InternalLine(pts_s[k][0], pts_s[k][1], pts_s[k + 1][0], pts_s[k + 1][1], "seam"))
                elif lyr != notch_lyr:
                    if imp_int:
                        for k in range(len(pts_s) - 1):
                            internal_segs.append(InternalLine(pts_s[k][0], pts_s[k][1], pts_s[k + 1][0], pts_s[k + 1][1], "construction"))
            elif dt == "LINE":
                p1 = (e.dxf.start.x * total_scale, -e.dxf.start.y * total_scale)
                p2 = (e.dxf.end.x * total_scale, -e.dxf.end.y * total_scale)
                if lyr in (grain_lyr, "7"):
                    grain_pair = (p1, p2)
                elif lyr in (seam_lyr, "14", "3"):
                    if imp_seam:
                        internal_segs.append(InternalLine(p1[0], p1[1], p2[0], p2[1], "seam"))
                elif lyr != notch_lyr:
                    if imp_int:
                        internal_segs.append(InternalLine(p1[0], p1[1], p2[0], p2[1], "construction"))
            elif dt in ("TEXT", "MTEXT"):
                tv = (e.dxf.text if dt == "TEXT" else e.text).strip()
                if tv and ("MATERIAL:" not in tv.upper()) and not tv.upper().startswith(IGNORE_PREFIXES):
                    clean_t = tv.replace("Piece Name:", "").strip()
                    if clean_t and not annot_name:
                        annot_name = clean_t

        for ent in ent_list:
            _visit(ent)
        if not cut_loops:
            return None

        cut_loops.sort(key=lambda lp: abs(sum(lp[i][0] * lp[(i + 1) % len(lp)][1] - lp[(i + 1) % len(lp)][0] * lp[i][1] for i in range(len(lp)))), reverse=True)
        main_loop = cut_loops[0]
        xs = [pt[0] for pt in main_loop]; ys = [pt[1] for pt in main_loop]
        min_x, min_y, max_x, max_y = min(xs), min(ys), max(xs), max(ys)

        if use_annot and not annot_name and loose_texts:
            for tx_p, ty_p, t_lbl in loose_texts:
                if (min_x - 30.0) <= tx_p <= (max_x + 30.0) and (min_y - 30.0) <= ty_p <= (max_y + 30.0):
                    annot_name = t_lbl
                    break

        final_name = (annot_name if (use_annot and annot_name) else fallback_name) or f"Piece-{idx_num}"
        pattern_pts = _classify_exact_vertices([(x - min_x, y - min_y) for x, y in main_loop])

        if not imp_grade:
            for pt in pattern_pts:
                pt.x9_grade = dict()

        norm_internals = [
            InternalLine(round(il.x1 - min_x, 3), round(il.y1 - min_y, 3), round(il.x2 - min_x, 3), round(il.y2 - min_y, 3), il.line_type)
            for il in internal_segs
        ]
        w_box, h_box = max_x - min_x, max_y - min_y
        g1, g2 = (round(w_box * 0.15, 2), round(h_box * 0.5, 2)), (round(w_box * 0.85, 2), round(h_box * 0.5, 2))
        if grain_pair:
            g1 = (round(grain_pair[0][0] - min_x, 3), round(grain_pair[0][1] - min_y, 3))
            g2 = (round(grain_pair[1][0] - min_x, 3), round(grain_pair[1][1] - min_y, 3))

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
            main_win.project.x9_size_set = extracted_ss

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
        main_win.canvas.render_project(main_win.project)
        if imp_grade and hasattr(main_win, "_x9_grading_props_dock"):
            main_win._x9_grading_props_dock.refresh_panel()
        if imp_grade and hasattr(main_win, "_x9_grading_table_dlg"):
            main_win._x9_grading_table_dlg.refresh_from_selection()
    return pieces
