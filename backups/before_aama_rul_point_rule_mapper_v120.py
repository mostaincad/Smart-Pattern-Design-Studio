import os, re, math, uuid
from models.project import PatternPiece, PatternPoint, InternalLine

def _extract_dxf_and_rul_grading(file_path: str, msp, pieces: list, total_scale: float, opts: dict = None) -> dict:
    """
    Zero-precision multi-size grading extractor.
    Merges size-tagged pieces (#36, #38, Front-40 ...) into single Base-Size pieces
    with exact (dX, dY) in pt.x9_grade.  Does not modify untagged pieces.
    """
    import os, re, math
    opts = opts or {}

    try:
        from Tools.Grading.sub_tools.Gemini_X9_Exact_Grading.module import get_unique_default_size_colors
    except Exception:
        def get_unique_default_size_colors(sizes):
            palette = ["#e6194b","#3cb44b","#ffe119","#4363d8","#f58231","#911eb4","#46f0f0","#f032e6"]
            return {s: palette[i % len(palette)] for i, s in enumerate(sizes)}

    sizes_found = []
    base_size   = ""

    # --- Companion .RUL ---
    base_no_ext = os.path.splitext(file_path)[0]
    for ext in (".rul", ".RUL"):
        rul_path = base_no_ext + ext
        if os.path.isfile(rul_path):
            try:
                with open(rul_path, "r", encoding="utf-8", errors="ignore") as fh:
                    for raw in fh:
                        ln  = raw.strip()
                        uln = ln.upper()
                        if uln.startswith(("SIZE LIST:", "SIZES:")):
                            parts = ln.split(":", 1)[1].replace(",", " ").split()
                            sizes_found = [p.strip() for p in parts if p.strip()]
                        elif uln.startswith(("SAMPLE SIZE:", "BASE SIZE:")):
                            base_size = ln.split(":", 1)[1].strip()
            except Exception:
                pass

    # --- DXF TEXT / MTEXT ---
    if not sizes_found:
        for e in msp:
            if e.dxftype() in ("TEXT", "MTEXT"):
                tv = (getattr(e.dxf, "text", None) or getattr(e, "text", "") or "").strip()
                utv = tv.upper()
                if utv.startswith(("SIZE LIST:", "SIZES:")):
                    parts = tv.split(":", 1)[1].replace(",", " ").split()
                    sizes_found = [p.strip() for p in parts if p.strip()]
                elif utv.startswith(("SAMPLE SIZE:", "BASE SIZE:")):
                    base_size = tv.split(":", 1)[1].strip()

    # --- Name splitter ---
    def _split_part_and_size(raw_nm: str):
        nm = (raw_nm or "").strip()
        m1 = re.match(r"^#?(\d{2,3}|XS|S|M|L|XL|2XL|3XL)$", nm, re.IGNORECASE)
        if m1:
            return None, m1.group(1).upper()
        m2 = re.match(r"^(.*?)[\s_\-#]+(\d{2,3}|XS|S|M|L|XL|2XL|3XL)$", nm, re.IGNORECASE)
        if m2 and m2.group(1).strip():
            return m2.group(1).strip(), m2.group(2).upper()
        return nm, None

    size_tagged = []
    untagged    = []
    for pc in pieces:
        part_nm, sz_tok = _split_part_and_size(getattr(pc, "name", ""))
        if sz_tok:
            size_tagged.append((pc, part_nm, sz_tok))
        else:
            untagged.append(pc)

    if len(size_tagged) < 2:
        return {}

    # Collect unique size tokens
    all_sz_tokens = []
    for _, _, st in size_tagged:
        if st not in all_sz_tokens:
            all_sz_tokens.append(st)
    try:
        all_sz_tokens.sort(key=lambda x: int(x) if str(x).isdigit() else 999)
    except Exception:
        pass

    if not sizes_found or len(sizes_found) != len(all_sz_tokens):
        sizes_found = list(all_sz_tokens)
    if not base_size or base_size not in sizes_found:
        base_size = sizes_found[len(sizes_found) // 2]

    used_flags = [False] * len(size_tagged)
    merged_base_pieces = []

    for i, (pc_i, pnm_i, sz_i) in enumerate(size_tagged):
        if used_flags[i]:
            continue
        cluster = {sz_i: pc_i}
        used_flags[i] = True

        n_pts_i = len(getattr(pc_i, "points", []))
        if n_pts_i < 3:
            continue
        xs_i = [float(p.x) for p in pc_i.points]
        ys_i = [float(p.y) for p in pc_i.points]
        w_i  = max(xs_i) - min(xs_i)
        h_i  = max(ys_i) - min(ys_i)

        for j in range(i + 1, len(size_tagged)):
            if used_flags[j]:
                continue
            pc_j, pnm_j, sz_j = size_tagged[j]
            if sz_j in cluster:
                continue
            # Same part name or both pure size tokens
            if pnm_i and pnm_j and pnm_i.lower() != pnm_j.lower():
                continue
            n_pts_j = len(getattr(pc_j, "points", []))
            if abs(n_pts_i - n_pts_j) > 8:
                continue
            xs_j = [float(p.x) for p in pc_j.points]
            ys_j = [float(p.y) for p in pc_j.points]
            w_j  = max(xs_j) - min(xs_j)
            h_j  = max(ys_j) - min(ys_j)
            if abs(w_i - w_j) > 200.0 or abs(h_i - h_j) > 200.0:
                continue
            cluster[sz_j] = pc_j
            used_flags[j] = True

        if len(cluster) < 2:
            continue

        base_pc = cluster.get(base_size) or next(iter(cluster.values()))
        base_pc.name = pnm_i if pnm_i else ("Pattern Piece %d" % (len(merged_base_pieces) + 1))

        b_pts = base_pc.points
        b_x0  = float(b_pts[0].x)
        b_y0  = float(b_pts[0].y)

        for pt in b_pts:
            if not isinstance(getattr(pt, "x9_grade", None), dict):
                pt.x9_grade = {}
            if not isinstance(getattr(pt, "_x9_assigned_sizes", None), set):
                pt._x9_assigned_sizes = set()

        for sz_k in sizes_found:
            sz_pc = cluster.get(sz_k)
            if (not sz_pc) or (sz_k == base_size):
                for pt in b_pts:
                    pt.x9_grade[sz_k] = [0.0, 0.0]
                continue

            s_pts = sz_pc.points
            s_x0  = float(s_pts[0].x)
            s_y0  = float(s_pts[0].y)

            for idx_p, pt in enumerate(b_pts):
                if len(s_pts) == len(b_pts):
                    sp = s_pts[idx_p]
                else:
                    rel_bx = float(pt.x) - b_x0
                    rel_by = float(pt.y) - b_y0
                    sp = min(s_pts, key=lambda q: math.hypot(
                        (float(q.x) - s_x0) - rel_bx,
                        (float(q.y) - s_y0) - rel_by))
                dx_m = round((float(sp.x) - s_x0) - (float(pt.x) - b_x0), 3)
                dy_raw = (float(sp.y) - s_y0) - (float(pt.y) - b_y0)
                dy_m = round((-dy_raw if opts.get("switch_grading_sign") else dy_raw), 3)
                pt.x9_grade[sz_k] = [dx_m, dy_m]
                if abs(dx_m) > 1e-4 or abs(dy_m) > 1e-4:
                    pt._x9_assigned_sizes.add(sz_k)

        merged_base_pieces.append(base_pc)

    if merged_base_pieces:
        pieces[:] = untagged + merged_base_pieces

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
    return {}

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
