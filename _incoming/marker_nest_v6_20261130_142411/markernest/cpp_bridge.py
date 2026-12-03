import os
import re
import ctypes
import glob
import time
from shapely.affinity import rotate, translate, scale

_LIB = None

IntPtr = ctypes.POINTER(ctypes.c_int)
DblPtr = ctypes.POINTER(ctypes.c_double)

MN_PROGRESS_CB = ctypes.CFUNCTYPE(
    None,
    ctypes.c_int,
    ctypes.c_double,
    ctypes.c_double,
    DblPtr,
    DblPtr,
    IntPtr,
    IntPtr,
    ctypes.c_void_p,
)
MN_STOP_CB = ctypes.CFUNCTYPE(ctypes.c_int, ctypes.c_void_p)


def get_cpp_engine_info():
    lib = _get_lib()
    if lib is None:
        return None
    try:
        lib.markernest_engine_version.restype = ctypes.c_char_p
        return lib.markernest_engine_version().decode("utf-8", errors="ignore")
    except Exception:
        return "MarkerNest C++17 Solver"


def _get_lib():
    global _LIB
    if _LIB is not None:
        return _LIB
    base_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    dlls = glob.glob(os.path.join(base_dir, "cpp_engine", "build", "**", "*markernest_engine*.dll"), recursive=True)
    if not dlls:
        return None
    try:
        lib = ctypes.CDLL(dlls[0])
        lib.mn_solve_nesting.argtypes = [
            ctypes.c_int, IntPtr, DblPtr, DblPtr, IntPtr,
            ctypes.c_double, ctypes.c_int,
            DblPtr, DblPtr, IntPtr, IntPtr
        ]
        lib.mn_solve_nesting.restype = ctypes.c_double
        if hasattr(lib, "mn_solve_nesting_sa"):
            lib.mn_solve_nesting_sa.argtypes = [
                ctypes.c_int, IntPtr, IntPtr, DblPtr, DblPtr, IntPtr, IntPtr,
                ctypes.c_double, ctypes.c_int, ctypes.c_int,
                ctypes.c_double, ctypes.c_double, ctypes.c_int,
                MN_PROGRESS_CB, MN_STOP_CB, ctypes.c_void_p,
                DblPtr, DblPtr, IntPtr, IntPtr
            ]
            lib.mn_solve_nesting_sa.restype = ctypes.c_double
        _LIB = lib
        return _LIB
    except Exception:
        return None


def _normalize_pair_family(name):
    s = (name or "").upper().strip()
    s = re.sub(r"^PIECE\s*NAME\s*:\s*", "", s)
    s = re.sub(r"(-FXY|-FY|-FX|_FXY|_FY|_FX|-LEFT|-RIGHT|_LEFT|_RIGHT|-L|-R|_L|_R)$", "", s)
    s = re.sub(r"^(LEFT|RIGHT)[\s_-]+", "", s)
    s = re.sub(r"(FY\d*|FX\d*)$", "", s)
    return s.strip() or (name or "").upper()


def _assign_pair_keys(items):
    """Assign integer pair_keys so complementary L/R, mirror -FY, twin qty>=2, or Front/Back pairs cluster."""
    raw_groups = {}
    for idx, (p, _) in enumerate(items):
        fam = _normalize_pair_family(p.base_name or p.name)
        key = (str(p.size), fam)
        raw_groups.setdefault(key, []).append(idx)

    # Pair unmatched singletons of FRONT + BACK in the same size if both exist as singletons
    sizes_seen = sorted({str(p.size) for p, _ in items})
    for sz in sizes_seen:
        front_k = (sz, "FRONT")
        back_k = (sz, "BACK")
        if len(raw_groups.get(front_k, [])) == 1 and len(raw_groups.get(back_k, [])) == 1:
            idx_b = raw_groups.pop(back_k)[0]
            raw_groups[front_k].append(idx_b)

    key_map = {}
    pair_keys = [-1] * len(items)
    for gk, idxs in raw_groups.items():
        if len(idxs) >= 2:
            if gk not in key_map:
                key_map[gk] = len(key_map) + 1
            kid = key_map[gk]
            for i in idxs:
                pair_keys[i] = kid
    return pair_keys


def _build_piece_variants(p, half, _rotations_for, _map):

    _fa_ov = getattr(p, "_forced_angle", None)
    if _fa_ov is not None:
        rotations = (float(_fa_ov),)
        p.grain_mode = "one"
    """Build exact Shapely shapes and collision polygons for all allowed rotations & flips."""
    bases = [(p.poly, p.aux, False)]
    if p.allow_flip:
        c = p.poly.envelope.centroid
        o = (c.x, c.y)
        bases.append((scale(p.poly, -1, 1, origin=o), _map(p.aux, lambda g: scale(g, -1, 1, origin=o)), True))

    hp = max(half, p.gap / 2.0)
    variants = []
    for base, aux, fl in bases:
        cen = base.centroid
        o = (cen.x, cen.y)
        for r in _rotations_for(p, aux):
            sh = rotate(base, r, origin=o)
            ax = _map(aux, lambda g: rotate(g, r, origin=o))
            minx, miny, _, _ = sh.bounds
            sh = translate(sh, -minx, -miny)
            ax = _map(ax, lambda g: translate(g, -minx, -miny))

            n_pts = len(sh.exterior.coords)
            if n_pts > 120:
                col_base = sh.simplify(0.05, preserve_topology=True)
                buf_r = hp + 0.05
            else:
                col_base = sh
                buf_r = hp

            col = col_base.buffer(buf_r, join_style=2, mitre_limit=2.0) if buf_r > 0.0 else col_base
            if col.geom_type == "MultiPolygon":
                col = max(col.geoms, key=lambda g: g.area)
            cx0, cy0, cx1, cy1 = col.bounds
            col_norm = translate(col, -cx0, -cy0)
            coords = [(float(xv), float(yv)) for xv, yv in list(col_norm.exterior.coords)[:-1]]
            cw_v = float(cx1 - cx0)
            ch_v = float(cy1 - cy0)
            variants.append((float(r), sh, ax, fl, float(cx0), float(cy0), cw_v, ch_v, coords))
    return variants


def _assemble_result(items, item_variants, out_x, out_y, out_var, out_ok, fabric_width, edge_margin, W, _map, Placement, Result):
    res = Result(width=fabric_width)
    same_cnt = {}
    for idx, (p, _) in enumerate(items):
        if not out_ok[idx]:
            res.unplaced.append(p.name)
            continue
        vars_i = item_variants[idx]
        vi = int(out_var[idx])
        if vi < 0 or vi >= len(vars_i):
            res.unplaced.append(p.name)
            continue
        rot_deg, sh, ax, fl, cx0, cy0, _, _, _ = vars_i[vi]
        ox = float(out_x[idx]) - cx0
        oy = float(out_y[idx]) - cy0 + edge_margin
        final = translate(sh, ox, oy)
        aux_f = _map(ax, lambda g: translate(g, ox, oy))
        same_cnt[p.name] = same_cnt.get(p.name, 0) + 1
        base = p.base_name or p.name
        label = f"{p.size} {base}".strip() + (f" ({same_cnt[p.name]}/{p.qty})" if p.qty > 1 else "")
        res.placements.append(Placement(p.name, final, rot_deg, aux_f, label, fl, p.grain_mode, p.size, base))

    if res.placements:
        res.length = max(pl.poly.bounds[2] for pl in res.placements)
        usable = max(1e-6, res.length * W)
        res.efficiency = (sum(pl.poly.area for pl in res.placements) / usable) * 100.0
    return res


def _solve_legacy(lib, items, fabric_width, W, half, edge_margin, seed, _rotations_for, _map, Placement, Result):
    n = len(items)
    offsets = [0]
    vx_all = []
    vy_all = []
    allow_180 = []
    base_shapes = []

    shape_cache = {}
    for p, _ in items:
        cache_key = (id(p.poly), getattr(p, "_forced_angle", None), round(half, 4), round(p.gap, 4), p.grain_mode, round(p.grain_tol, 3))
        if cache_key in shape_cache:
            r0, has_180, sh0, ax0, cx0, cy0, cw, ch, coords = shape_cache[cache_key]
        else:
            rots = _rotations_for(p, p.aux)
            r0 = rots[0] if rots else 0.0
            has_180 = 0 if getattr(p, "_forced_angle", None) is not None else (1 if len(rots) > 1 else 0)
            cen = p.poly.centroid
            o = (cen.x, cen.y)
            sh0 = rotate(p.poly, r0, origin=o)
            ax0 = _map(p.aux, lambda g: rotate(g, r0, origin=o))
            minx0, miny0, _, _ = sh0.bounds
            sh0 = translate(sh0, -minx0, -miny0)
            ax0 = _map(ax0, lambda g: translate(g, -minx0, -miny0))

            hp = max(half, p.gap / 2.0)
            n_pts = len(sh0.exterior.coords)
            col_base = sh0.simplify(0.03, preserve_topology=True) if n_pts > 160 else sh0
            buf_r = hp + (0.03 if n_pts > 160 else 0.0)
            col = col_base.buffer(buf_r, join_style=2, mitre_limit=2.0) if buf_r > 0 else col_base
            if col.geom_type == "MultiPolygon":
                col = max(col.geoms, key=lambda g: g.area)
            cx0, cy0, cx1, cy1 = col.bounds
            col_norm = translate(col, -cx0, -cy0)
            coords = [(float(xv), float(yv)) for xv, yv in list(col_norm.exterior.coords)[:-1]]
            cw, ch = float(cx1 - cx0), float(cy1 - cy0)
            shape_cache[cache_key] = (r0, has_180, sh0, ax0, cx0, cy0, cw, ch, coords)

        for xv, yv in coords:
            vx_all.append(xv)
            vy_all.append(yv)
        offsets.append(len(vx_all))
        allow_180.append(has_180)
        base_shapes.append((p, r0, sh0, ax0, cx0, cy0, cw, ch))

    c_offsets = (ctypes.c_int * len(offsets))(*offsets)
    c_vx = (ctypes.c_double * len(vx_all))(*vx_all)
    c_vy = (ctypes.c_double * len(vy_all))(*vy_all)
    c_180 = (ctypes.c_int * n)(*allow_180)
    out_x = (ctypes.c_double * n)()
    out_y = (ctypes.c_double * n)()
    out_rot = (ctypes.c_int * n)()
    out_ok = (ctypes.c_int * n)()

    c_seed = 0 if seed is None else int(seed)
    lib.mn_solve_nesting(n, c_offsets, c_vx, c_vy, c_180, float(W), c_seed, out_x, out_y, out_rot, out_ok)

    res = Result(width=fabric_width)
    same_cnt = {}
    for idx in range(n):
        p, r0, sh0, ax0, cx0, cy0, cw, ch = base_shapes[idx]
        if not out_ok[idx]:
            res.unplaced.append(p.name)
            continue
        x = float(out_x[idx])
        y = float(out_y[idx])
        rot_extra = int(out_rot[idx])
        if rot_extra == 180:
            w0, h0 = sh0.bounds[2], sh0.bounds[3]
            sh_use = scale(sh0, -1, -1, origin=(w0 * 0.5, h0 * 0.5))
            ax_use = _map(ax0, lambda g: scale(g, -1, -1, origin=(w0 * 0.5, h0 * 0.5)))
            ox = x + cw + cx0 - w0
            oy = y + ch + cy0 - h0 + edge_margin
            tot_rot = (r0 + 180.0) % 360.0
        else:
            sh_use = sh0
            ax_use = ax0
            ox = x - cx0
            oy = y - cy0 + edge_margin
            tot_rot = r0

        final = translate(sh_use, ox, oy)
        aux_f = _map(ax_use, lambda g: translate(g, ox, oy))
        same_cnt[p.name] = same_cnt.get(p.name, 0) + 1
        base = p.base_name or p.name
        label = f"{p.size} {base}".strip() + (f" ({same_cnt[p.name]}/{p.qty})" if p.qty > 1 else "")
        res.placements.append(Placement(p.name, final, tot_rot, aux_f, label, False, p.grain_mode, p.size, base))

    if res.placements:
        res.length = max(pl.poly.bounds[2] for pl in res.placements)
        usable = max(1e-6, res.length * W)
        res.efficiency = (sum(pl.poly.area for pl in res.placements) / usable) * 100.0
    return res





def _effective_piece_for_solver(p, seed_int, idx_in_order=0, size_rank=0):
    """Enforce BUNDLE (One Gmt One Way), FREE (All Parts), STRAIGHT/MOVE (All Gmt One Way), Instance, Group & Pair."""
    from copy import copy
    from shapely.affinity import scale
    pc = copy(p)
    sx = float(getattr(pc, "shrink_x", 0.0) or 0.0)
    sy = float(getattr(pc, "shrink_y", 0.0) or 0.0)
    if abs(sx) > 1e-4 or abs(sy) > 1e-4:
        pc.poly = scale(pc.poly, xfact=1.0 + sx / 100.0, yfact=1.0 + sy / 100.0, origin=(0.0, 0.0))

    # Gap only widens the collision outline (see _build_piece_variants), never pc.poly.
    from markernest.nesting import piece_gap_mm
    pc.gap = piece_gap_mm(pc)
    # Mirroring rule: automatic nesting never mirrors (all rotation modes).
    pc.allow_flip = False

    # Strictly disable mirror/flip across all 3 modes (0? and 180? rotation only)
    pc.flip_mode = "None"
    pc.init_flip = "None"

    rot_type = str(getattr(pc, "rot_type", "Instance") or "Instance").upper()
    grp_name = str(getattr(pc, "group_name", "-") or "-")
    gmode = str(getattr(pc, "grain_mode", "bi") or "bi")

    # Mode 3: STRAIGHT / MOVE -> All Garments One Way (all pieces share single direction 0? or 180? per pass, no flip)
    if rot_type in ("STRAIGHT", "MOVE") or (gmode in ("one", "oneway") and grp_name == "Grouped"):
        ang = 180.0 if (int(seed_int) & 1) == 1 else 0.0
        pc.grain_mode = "one"
        pc._forced_angle = ang
        pc._free_flip_bias = 0
        pc._bundle_key = "ALL_STRAIGHT"
    # Mode 1: BUNDLE -> One Garment One Way (all parts of same garment/size stay together in one direction 0?/180?, no flip)
    elif rot_type == "BUNDLE" or (rot_type == "GROUP" and grp_name not in ("-", "")):
        sz_bit = (int(size_rank) + int(seed_int)) & 1
        pc.grain_mode = "one"
        pc._forced_angle = 180.0 if sz_bit == 1 else 0.0
        pc._free_flip_bias = 0
        pc._bundle_key = f"BUNDLE_{pc.size}"
    # Mode 2: FREE (and Instance / Pair) -> Independent 0? or 180? rotation only, no flip
    else:
        pc.grain_mode = gmode  # keep the fabric rule (one-way must stay one-way)
        pc._forced_angle = None
        pc._free_flip_bias = (int(idx_in_order) + int(seed_int)) & 1
        pc._bundle_key = None
    return pc


def solve_with_cpp_engine(
    pieces,
    fabric_width,
    spacing=0.0,
    edge_margin=0.0,
    seed=None,
    should_stop=None,
    on_step=None,
    use_sa=True,
    max_iters=80,
    t0=0.0,
    alpha=0.94,
    tabu_tenure=10,
):

    _s_val = 0 if seed is None else int(seed)
    _sz_list = list(dict.fromkeys(str(getattr(_p, "size", "STD")) for _p in pieces))
    _sz_map = {s: i for i, s in enumerate(_sz_list)}
    _sz_list = list(dict.fromkeys(str(getattr(_p, "size", "STD")) for _p in pieces))
    _sz_map = {s: i for i, s in enumerate(_sz_list)}
    pieces = [_effective_piece_for_solver(_p, _s_val, idx_i, _sz_map.get(str(getattr(_p, "size", "STD")), 0)) for idx_i, _p in enumerate(pieces)]
    if any(getattr(_p, "_bundle_key", None) for _p in pieces):
        pieces = sorted(pieces, key=lambda _p: (str(getattr(_p, "_bundle_key", "")), -_p.poly.area))
    lib = _get_lib()
    if lib is None:
        return None
    W = fabric_width - 2.0 * edge_margin
    if W <= 1.0:
        return None

    from markernest.nesting import Placement, Result, _map, _rotations_for

    items = []
    for p in pieces:
        for i in range(max(0, int(p.qty))):
            items.append((p, i))
    n = len(items)
    if n == 0:
        return Result(width=fabric_width)

    half = spacing / 2.0
    if not use_sa or not hasattr(lib, "mn_solve_nesting_sa"):
        return _solve_legacy(lib, items, fabric_width, W, half, edge_margin, seed, _rotations_for, _map, Placement, Result)

    variant_cache = {}
    item_var_offsets = [0]
    var_poly_offsets = [0]
    vx_all = []
    vy_all = []
    item_variants = []

    for p, _ in items:
        cache_key = (id(p.poly), getattr(p, "_forced_angle", None), round(half, 4), round(p.gap, 4),
            p.grain_mode, round(p.grain_tol, 3), bool(p.allow_flip), tuple(p.rotations)
        )
        vars_p = variant_cache.get(cache_key)
        if vars_p is None:
            vars_p = _build_piece_variants(p, half, _rotations_for, _map)
            variant_cache[cache_key] = vars_p
        item_variants.append(vars_p)
        for v in vars_p:
            coords = v[8]
            for xv, yv in coords:
                vx_all.append(xv)
                vy_all.append(yv)
            var_poly_offsets.append(len(vx_all))
        item_var_offsets.append(len(var_poly_offsets) - 1)

    pair_keys = _assign_pair_keys(items)
    item_flags = [1 if "-F" in (p.base_name or p.name).upper() else 0 for p, _ in items]

    c_item_var_offsets = (ctypes.c_int * len(item_var_offsets))(*item_var_offsets)
    c_var_poly_offsets = (ctypes.c_int * len(var_poly_offsets))(*var_poly_offsets)
    c_vx = (ctypes.c_double * len(vx_all))(*vx_all)
    c_vy = (ctypes.c_double * len(vy_all))(*vy_all)
    c_pair_keys = (ctypes.c_int * n)(*pair_keys)
    c_flags = (ctypes.c_int * n)(*item_flags)

    out_x = (ctypes.c_double * n)()
    out_y = (ctypes.c_double * n)()
    out_var = (ctypes.c_int * n)()
    out_ok = (ctypes.c_int * n)()

    last_stream_t = [0.0]

    def _on_improve(_iter, _cur_len, _best_len, bx, by, bvar, bok, _ud):
        if on_step is None:
            return
        now = time.time()
        if now - last_stream_t[0] < 0.08 and _iter >= 0:
            return
        last_stream_t[0] = now
        try:
            tmp_res = _assemble_result(
                items, item_variants, bx, by, bvar, bok,
                fabric_width, edge_margin, W, _map, Placement, Result
            )
            on_step(len(tmp_res.placements), n, tmp_res.placements)
        except Exception:
            pass

    def _should_stop(_ud):
        if should_stop is None:
            return 0
        try:
            return 1 if should_stop() else 0
        except Exception:
            return 0

    cb_improve = MN_PROGRESS_CB(_on_improve) if on_step is not None else MN_PROGRESS_CB()
    cb_stop = MN_STOP_CB(_should_stop) if should_stop is not None else MN_STOP_CB()

    c_seed = 0 if seed is None else int(seed)
    lib.mn_solve_nesting_sa(
        n,
        c_item_var_offsets,
        c_var_poly_offsets,
        c_vx,
        c_vy,
        c_pair_keys,
        c_flags,
        float(W),
        c_seed,
        int(max_iters),
        float(t0),
        float(alpha),
        int(tabu_tenure),
        cb_improve,
        cb_stop,
        None,
        out_x,
        out_y,
        out_var,
        out_ok,
    )

    res = _assemble_result(
        items, item_variants, out_x, out_y, out_var, out_ok,
        fabric_width, edge_margin, W, _map, Placement, Result
    )
    if on_step is not None and res.placements:
        try:
            on_step(len(res.placements), n, res.placements)
        except Exception:
            pass
    return res
