import os, math, uuid
from models.project import PatternPiece, PatternPoint, InternalLine

def _extract_dxf_and_rul_grading(file_path: str, msp, pieces: list, total_scale: float, opts: dict = None) -> dict:
    """Extract multi-size grading rules from companion .RUL file or ANY-layer graded nest contours inside DXF."""
    opts = opts or dict()
    from Tools.Grading.sub_tools.Gemini_X9_Exact_Grading.module import get_unique_default_size_colors

    sizes_found = list()
    base_size = ""

    # 1. Read companion .RUL file if present alongside DXF
    base_no_ext = os.path.splitext(file_path)[0]
    for ext_cand in (".rul", ".RUL"):
        rul_path = base_no_ext + ext_cand
        if os.path.isfile(rul_path):
            try:
                with open(rul_path, "r", encoding="utf-8", errors="ignore") as rf:
                    for raw_ln in rf:
                        ln = raw_ln.strip()
                        uln = ln.upper()
                        if uln.startswith("SIZE LIST:") or uln.startswith("SIZES:"):
                            parts = ln.split(":", 1)[1].replace(",", " ").split()
                            if parts:
                                sizes_found = [x.strip() for x in parts if x.strip()]
                        elif uln.startswith("SAMPLE SIZE:") or uln.startswith("BASE SIZE:"):
                            base_size = ln.split(":", 1)[1].strip()
            except Exception:
                pass

    # 2. Read SIZE LIST / SAMPLE SIZE from DXF TEXT entities
    if not sizes_found:
        for e in msp:
            if e.dxftype() in ("TEXT", "MTEXT"):
                tv = (e.dxf.text if e.dxftype() == "TEXT" else e.text).strip()
                utv = tv.upper()
                if utv.startswith("SIZE LIST:") or utv.startswith("SIZES:"):
                    parts = tv.split(":", 1)[1].replace(",", " ").split()
                    if len(parts) >= 2:
                        sizes_found = [x.strip() for x in parts if x.strip()]
                elif utv.startswith("SAMPLE SIZE:") or utv.startswith("BASE SIZE:"):
                    base_size = tv.split(":", 1)[1].strip()

    def _collect_closed_loops(root_entities) -> list:
        loops = list()
        raw_segs = dict()

        def _walk(ent):
            dt = ent.dxftype()
            lyr = str(getattr(ent.dxf, "layer", "1")).strip()
            if dt == "INSERT":
                for ve in ent.virtual_entities():
                    _walk(ve)
                return
            if dt in ("LWPOLYLINE", "POLYLINE"):
                pts_r = list(ent.get_points("xy")) if dt == "LWPOLYLINE" else [(v.dxf.location.x, v.dxf.location.y) for v in ent.vertices]
                if len(pts_r) >= 4:
                    pts_s = [(x * total_scale, -y * total_scale) for x, y in pts_r]
                    if math.hypot(pts_s[0][0] - pts_s[-1][0], pts_s[0][1] - pts_s[-1][1]) < 1.0:
                        pts_s = pts_s[:-1]
                    if len(pts_s) >= 3:
                        area = abs(sum(pts_s[i][0] * pts_s[(i + 1) % len(pts_s)][1] - pts_s[(i + 1) % len(pts_s)][0] * pts_s[i][1] for i in range(len(pts_s))))
                        if area > 100.0:
                            loops.append((area, pts_s))
            elif dt == "LINE" and lyr not in ("4", "7", "8", "13", "15"):
                p1 = (ent.dxf.start.x * total_scale, -ent.dxf.start.y * total_scale)
                p2 = (ent.dxf.end.x * total_scale, -ent.dxf.end.y * total_scale)
                raw_segs.setdefault(lyr, list()).append((p1, p2))

        for e_item in root_entities:
            _walk(e_item)

        for lyr, segs in raw_segs.items():
            if len(segs) < 3:
                continue
            unused = list(segs)
            while len(unused) >= 3:
                chain = [unused[0][0], unused[0][1]]
                unused.pop(0)
                grew = True
                while grew and unused:
                    grew = False
                    tail = chain[-1]
                    for idx_s, (a_pt, b_pt) in enumerate(unused):
                        if math.hypot(a_pt[0] - tail[0], a_pt[1] - tail[1]) < 0.8:
                            chain.append(b_pt); unused.pop(idx_s); grew = True; break
                        elif math.hypot(b_pt[0] - tail[0], b_pt[1] - tail[1]) < 0.8:
                            chain.append(a_pt); unused.pop(idx_s); grew = True; break
                if len(chain) >= 4 and math.hypot(chain[0][0] - chain[-1][0], chain[0][1] - chain[-1][1]) < 1.0:
                    chain = chain[:-1]
                    area = abs(sum(chain[i][0] * chain[(i + 1) % len(chain)][1] - chain[(i + 1) % len(chain)][0] * chain[i][1] for i in range(len(chain))))
                    if area > 100.0:
                        loops.append((area, chain))
        return loops

    # 3. Extract multi-size graded nest from INSERT blocks OR modelspace
    inserts = [e for e in msp if e.dxftype() == "INSERT"]
    if inserts and len(inserts) == len(pieces):
        for pc_idx, ins in enumerate(inserts):
            pc = pieces[pc_idx]
            block_loops = _collect_closed_loops([ins])
            if len(block_loops) >= 2:
                block_loops.sort(key=lambda item: item[0])
                if not sizes_found or len(sizes_found) != len(block_loops):
                    sizes_found = [f"SZ-{k+1}" for k in range(len(block_loops))]
                if not base_size or base_size not in sizes_found:
                    base_size = sizes_found[len(sizes_found) // 2]
                base_idx = sizes_found.index(base_size)
                base_loop = block_loops[base_idx][1]
                b_min_x = min(p[0] for p in base_loop)
                b_min_y = min(p[1] for p in base_loop)

                for pt in pc.points:
                    if not isinstance(getattr(pt, "x9_grade", None), dict): pt.x9_grade = dict()
                    if not isinstance(getattr(pt, "_x9_assigned_sizes", None), set): pt._x9_assigned_sizes = set()
                    best_bi = min(range(len(base_loop)), key=lambda bi: math.hypot((base_loop[bi][0] - b_min_x) - pt.x, (base_loop[bi][1] - b_min_y) - pt.y))
                    bx_abs, by_abs = base_loop[best_bi][0], base_loop[best_bi][1]
                    for s_i, sz_name in enumerate(sizes_found):
                        if s_i == base_idx:
                            pt.x9_grade[sz_name] = [0.0, 0.0]
                        else:
                            cand_loop = block_loops[s_i][1]
                            best_ci = best_bi if len(cand_loop) == len(base_loop) else min(range(len(cand_loop)), key=lambda ci: math.hypot(cand_loop[ci][0] - bx_abs, cand_loop[ci][1] - by_abs))
                            dx_mm = round(cand_loop[best_ci][0] - bx_abs, 3)
                            dy_raw = cand_loop[best_ci][1] - by_abs
                            dy_mm = round((-dy_raw if opts.get("switch_grading_sign") else dy_raw), 3)
                            pt.x9_grade[sz_name] = [dx_mm, dy_mm]
                            if abs(dx_mm) > 1e-4 or abs(dy_mm) > 1e-4:
                                pt._x9_assigned_sizes.add(sz_name)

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
    """Zero-distortion DXF importer honoring Units, Scaling, Annotations, Seam/Internal filters, Rearrange & Grading rules."""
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
    smooth_crv = bool(opts.get("smooth_curves", True))
    det_main = bool(opts.get("detect_main_90", True))
    det_ang = float(opts.get("detect_angle_deg", 90.0))
    no_grd_to_crv = bool(opts.get("no_grade_to_curve", True))
    use_annot = bool(opts.get("name_from_annotation", True))
    cut_lyr = str(opts.get("cut_layer", 1))
    seam_lyr = str(opts.get("seam_layer", 14))
    grain_lyr = str(opts.get("grain_layer", 7))
    notch_lyr = str(opts.get("notch_layer", 4))

    IGNORE_PREFIXES = ("STYLE", "AUTHOR", "CREATION", "SAMPLE", "UNITS", "MATERIAL", "QUANTITY", "CATEGORY", "DESCRIPTION", "SIZE LIST")

    loose_texts = list()
    for e in msp:
        if e.dxftype() in ("TEXT", "MTEXT"):
            tv = (e.dxf.text if e.dxftype() == "TEXT" else e.text).strip()
            if tv and not tv.upper().startswith(IGNORE_PREFIXES):
                clean_lbl = tv.replace("Piece Name:", "").strip()
                if clean_lbl:
                    loose_texts.append((e.dxf.insert.x * total_scale, -e.dxf.insert.y * total_scale, clean_lbl))

    def _rdp_simplify(pts: list, eps: float) -> list:
        if len(pts) < 3:
            return pts
        x1, y1 = pts[0]
        x2, y2 = pts[-1]
        dx, dy = x2 - x1, y2 - y1
        norm = math.hypot(dx, dy)
        max_d, idx = -1.0, 0
        for i in range(1, len(pts) - 1):
            px, py = pts[i]
            d = abs(dy * px - dx * py + x2 * y1 - y2 * x1) / norm if norm > 1e-6 else math.hypot(px - x1, py - y1)
            if d > max_d:
                max_d, idx = d, i
        if max_d > eps:
            left = _rdp_simplify(pts[:idx + 1], eps)
            right = _rdp_simplify(pts[idx:], eps)
            return left[:-1] + right
        return [pts[0], pts[-1]]

    def _classify_points(raw_pts: list) -> list:
        pts_clean = _rdp_simplify(raw_pts, 0.45) if smooth_crv else raw_pts
        n = len(pts_clean)
        if n < 3:
            pts_clean = raw_pts
            n = len(pts_clean)
        thresh_deg = min(45.0, det_ang * 0.35) if det_main else 45.0
        out = list()
        for i in range(n):
            p_prev = pts_clean[(i - 1) % n]
            p_cur = pts_clean[i]
            p_next = pts_clean[(i + 1) % n]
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
                if tv and not tv.upper().startswith(IGNORE_PREFIXES):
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
        pattern_pts = _classify_points([(x - min_x, y - min_y) for x, y in main_loop])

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

        return PatternPiece(
            id=f"dxf_{uuid.uuid4().hex[:6]}",
            name=final_name,
            code=f"PC-{idx_num:02d}",
            points=pattern_pts,
            position=(round(min_x, 2), round(min_y, 2)),
            grainline=(g1, g2),
            internal_lines=norm_internals,
            seam_allowance_mm=10.0 if imp_seam else 0.0,
        )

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
        if imp_grade:
            extracted_ss = _extract_dxf_and_rul_grading(file_path, msp, pieces, total_scale, opts)
            if extracted_ss:
                main_win.project.x9_size_set = extracted_ss
        main_win.undo_stack.push_state("Import DXF", main_win.project)
        main_win.project.pieces.extend(pieces)
        main_win.canvas.render_project(main_win.project)
        if imp_grade and hasattr(main_win, "_x9_grading_props_dock"):
            main_win._x9_grading_props_dock.refresh_panel()
        if imp_grade and hasattr(main_win, "_x9_grading_table_dlg"):
            main_win._x9_grading_table_dlg.refresh_from_selection()
    return pieces
