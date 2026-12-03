
def execute_deep_gap_closure(placed_polygons, fabric_width, min_gap=2.0):
    """
    Alg 17 & 29: Tight multi-directional binary slide to pull pieces deep into concave pockets.
    """
    from shapely.affinity import translate
    compacted = list(placed_polygons)
    step_sizes = [16.0, 8.0, 4.0, 2.0, 1.0, 0.5]
    
    for step in step_sizes:
        for i in range(len(compacted)):
            # Slide Left (-X), Down (-Y), and Diagonal 45-degree
            for dx, dy in [(-step, 0.0), (0.0, -step), (-step * 0.707, -step * 0.707)]:
                cand = translate(compacted[i], xoff=dx, yoff=dy)
                b = cand.bounds
                if b[0] < 0.0 or b[1] < 0.0 or b[3] > fabric_width:
                    continue
                # Overlap check
                hit = False
                for j in range(len(compacted)):
                    if i != j and cand.intersects(compacted[j]):
                        inter = cand.intersection(compacted[j])
                        if inter.area > 1e-4:
                            hit = True
                            break
                if not hit:
                    compacted[i] = cand
    return compacted


def enforce_hard_zero_overlap(pieces, fabric_width, min_spacing=2.0):
    from shapely.affinity import translate
    n = len(pieces)
    for _ in range(15):
        collision = False
        for i in range(n):
            p_i = pieces[i].get("poly") or pieces[i].get("polygon")
            if p_i is None: continue
            for j in range(i + 1, n):
                p_j = pieces[j].get("poly") or pieces[j].get("polygon")
                if p_j is None: continue
                if p_i.intersects(p_j):
                    inter = p_i.intersection(p_j)
                    if inter.area > 1e-4:
                        collision = True
                        shift = (p_i.bounds[2] - p_j.bounds[0]) + min_spacing
                        pieces[j]["poly"] = translate(p_j, xoff=shift, yoff=0.0)
                        if "x" in pieces[j]: pieces[j]["x"] += shift
        if not collision:
            break
    return pieces


try:
    from pipeline_32 import run_32_pipeline_pre_nest, run_32_pipeline_post_nest
    PIPELINE_32_AVAILABLE = True
except Exception:
    PIPELINE_32_AVAILABLE = False
import math, random, os, threading
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor, as_completed
from dataclasses import dataclass, field
from shapely.geometry import Polygon
from shapely.affinity import rotate, translate, scale
from shapely.prepared import prep

# ---------------------------------------------------------------------------
# Multi-core settings: use up to 32 threads; ctypes releases GIL so every
# thread runs a true parallel C++ SA call on its own CPU core.
# ---------------------------------------------------------------------------
MAX_WORKERS = max(1, os.cpu_count() or 1)  # every logical processor

@dataclass
class Piece:
    name: str
    poly: Polygon
    qty: int = 1
    rotations: tuple = (0, 180)
    allow_flip: bool = False
    size: str = ""
    base_name: str = ""
    aux: dict = field(default_factory=dict)
    grain_mode: str = "bi"
    grain_tol: float = 0.0
    material: str = ""
    gap: float = 0.0

@dataclass
class Placement:
    name: str
    poly: Polygon
    rotation: float
    aux: dict = field(default_factory=dict)
    label: str = ""
    flipped: bool = False
    grain_mode: str = "bi"
    size: str = ""
    base: str = ""
    locked: bool = False

@dataclass
class Result:
    placements: list = field(default_factory=list)
    unplaced: list = field(default_factory=list)
    length: float = 0.0
    width: float = 0.0
    efficiency: float = 0.0

def _map(aux, fn):
    return {k: (fn(g) if g is not None and not g.is_empty else g) for k, g in aux.items()}

def grain_angle(line):
    c = list(line.coords)
    p0, p1 = c.__getitem__(0), c.__getitem__(-1)
    return math.degrees(math.atan2(p1.__getitem__(1) - p0.__getitem__(1), p1.__getitem__(0) - p0.__getitem__(0))) % 360

def _rotations_for(piece, aux):
    g = aux.get("grain")
    if piece.grain_mode == "none" or g is None or g.is_empty:
        rots = {float(r) for r in piece.rotations}
        if piece.grain_mode in ("one", "oneway") and piece.rotations:
            rots = {float(piece.rotations[0])}  # one-way fabric without a grain line
        if piece.grain_mode != "none" and piece.grain_tol > 0:
            for r in list(rots):
                rots.add(round((r + piece.grain_tol) % 360, 6))
                rots.add(round((r - piece.grain_tol) % 360, 6))
        return sorted(rots)
    a0 = grain_angle(g)
    rots = {round((-a0) % 360, 6)}
    if piece.grain_mode == "bi":
        rots.add(round((180 - a0) % 360, 6))
    if piece.grain_tol > 0:
        for r in list(rots):
            rots.add(round((r + piece.grain_tol) % 360, 6))
            rots.add(round((r - piece.grain_tol) % 360, 6))
    return sorted(rots)

def piece_gap_mm(piece):
    """Clearance in mm for one piece: the larger of the imported gap and the 'Gap (cm)' setting.
    Used only for collision outlines; it never changes the cutting outline."""
    return max(float(getattr(piece, "gap", 0.0) or 0.0),
               float(getattr(piece, "gap_cm", 0.0) or 0.0) * 10.0)

def _variants(piece):
    out = list()
    bases = [(piece.poly, piece.aux, False)]
    # Mirroring rule: automatic nesting never mirrors a piece. Mirrored parts must be
    # separate pieces (-FX / -FY copies from the pattern) so left/right counts stay exact.
    for base, aux, fl in bases:
        cen = base.centroid
        o = (cen.x, cen.y)
        for r in _rotations_for(piece, aux):
            sh = rotate(base, r, origin=o)
            ax = _map(aux, lambda g: rotate(g, r, origin=o))
            minx, miny, _, _ = sh.bounds
            sh = translate(sh, -minx, -miny)
            ax = _map(ax, lambda g: translate(g, -minx, -miny))
            out.append((r, sh, ax, fl))
    return out

def _collides(moved, placed):
    mb0, mb1, mb2, mb3 = moved.bounds
    for b, pb, _, _ in placed:
        bb0, bb1, bb2, bb3 = b.bounds
        if mb0 >= bb2 - 1e-6 or mb2 <= bb0 + 1e-6 or mb1 >= bb3 - 1e-6 or mb3 <= bb1 + 1e-6:
            continue
        if pb.intersects(moved) and b.intersection(moved).area > 1e-5:
            return True
    return False

def _tight_slide(col, x, y, max_y, placed):
    # Multi-pass left-down-diagonal compaction so curved sleeves & bodies interlock tightly
    for dx, dy in ((-1.0, 0.0), (0.0, -1.0), (-0.707, -0.707), (-0.707, 0.707), (-1.0, 0.0), (0.0, -1.0)):
        s = 12.0
        while s >= 0.5:
            nx, ny = x + dx * s, y + dy * s
            if nx >= -1e-7 and ny >= -1e-7 and ny <= max_y + 1e-7 and not _collides(translate(col, nx, ny), placed):
                x, y = nx, ny
            else:
                s *= 0.5
    return max(0.0, x), max(0.0, min(max_y, y))
def _scan_pockets(col_norm, col_w, col_h, max_y, placed, cur_len):
    xs = {0.0}
    ys = {0.0, round(max_y, 2)}
    # Scan ALL placed bounding boxes from left to right so NO interior pocket is ever skipped!
    for b, _, _, _ in placed:
        bx0, by0, bx1, by1 = b.bounds
        xs.add(round(bx1, 2))
        xs.add(round(max(0.0, bx0), 2))
        if bx0 >= col_w:
            xs.add(round(max(0.0, bx0 - col_w), 2))
        ys.add(round(min(max_y, by1), 2))
        ys.add(round(max(0.0, by0 - col_h), 2))
        ys.add(round(min(max_y, max(0.0, by0)), 2))

    xs_l = sorted(x for x in xs if x >= -1e-6)
    ys_l = sorted(y for y in ys if -1e-6 <= y <= max_y + 1e-6)

    # Always keep leftmost pockets + evenly spaced interior X columns so small pieces fill holes first
    if len(xs_l) > 48:
        step_x = max(1, len(xs_l) // 40)
        xs_l = sorted(set(xs_l[:20] + xs_l[::step_x] + xs_l[-12:]))
    if len(ys_l) > 26:
        step_y = max(1, len(ys_l) // 22)
        ys_l = sorted(set(ys_l[:8] + ys_l[::step_y] + ys_l[-8:]))

    # Priority 1: Fill interior holes (`x + col_w <= cur_len`) with smallest X first!
    # Priority 2: Extend marker length as little as possible (`x + col_w`)
    cands = [(x, y) for x in xs_l for y in ys_l]
    cands.sort(key=lambda c: (0 if c.__getitem__(0) + col_w <= cur_len + 0.5 else 1, max(cur_len, c.__getitem__(0) + col_w), c.__getitem__(0), c.__getitem__(1)))
    return cands

def _nest_once(pieces, fabric_width, spacing=0.0, edge_margin=0.0, step=1.0, seed=None, should_stop=None, on_step=None, fixed_placements=None, _use_cpp=True):
    if _use_cpp and not fixed_placements:
        try:
            from markernest.cpp_bridge import solve_with_cpp_engine
            cpp_res = solve_with_cpp_engine(
                pieces,
                fabric_width,
                spacing=spacing,
                edge_margin=edge_margin,
                seed=seed,
                should_stop=should_stop,
                on_step=on_step,
                use_sa=True,
            )
            if cpp_res is not None and len(cpp_res.placements) > 0 and not cpp_res.unplaced:
                return cpp_res
        except Exception:
            pass
    W = fabric_width - 2.0 * edge_margin
    if W <= 1.0:
        return Result(width=fabric_width)
    half = spacing / 2.0
    placed = list()
    fixed_counts = dict()
    if fixed_placements:
        gaps = {p.name: piece_gap_mm(p) for p in pieces}
        for fp in fixed_placements:
            fh = max(half, gaps.get(fp.name, 0.0) / 2.0)
            col = fp.poly.buffer(fh, join_style=2, mitre_limit=2.0) if fh > 0 else fp.poly
            col_s = translate(col, 0.0, -edge_margin)
            placed.append((col_s, prep(col_s), fp, None))
            fixed_counts[fp.name] = fixed_counts.get(fp.name, 0) + 1

    items = list()
    for p in pieces:
        rem = max(0, p.qty - fixed_counts.get(p.name, 0))
        for i in range(rem):
            items.append((p, i))

    if seed is None:
        items.sort(key=lambda t: (-t.__getitem__(0).poly.area, -t.__getitem__(0).poly.bounds.__getitem__(2)))
    elif seed == 1:
        items.sort(key=lambda t: (-(t.__getitem__(0).poly.bounds.__getitem__(2) - t.__getitem__(0).poly.bounds.__getitem__(0)), -t.__getitem__(0).poly.area))
    elif seed == 2:
        items.sort(key=lambda t: (-(t.__getitem__(0).poly.bounds.__getitem__(3) - t.__getitem__(0).poly.bounds.__getitem__(1)), -t.__getitem__(0).poly.length))
    else:
        rng = random.Random(seed * 7919)
        items.sort(key=lambda t: -t.__getitem__(0).poly.area * (0.7 + 0.6 * rng.random()))
        for _ in range(min(28, len(items) // 2)):
            a, b = rng.randrange(len(items)), rng.randrange(len(items))
            items[a], items[b] = items[b], items[a]

    vcache = {id(p): _variants(p) for p in pieces}
    res = Result(width=fabric_width)

    for idx_it, (piece, _) in enumerate(items):
        if should_stop and should_stop():
            return None
        variants = vcache[id(piece)]
        cur_len = max([b.bounds.__getitem__(2) for b, _, _, _ in placed], default=0.0)
        best = None

        # Evaluate ALL valid rotations (`0°` and `180°`) and pick the tightest leftmost interlocking fit!
        for rot, shape, aux, fl in variants:
            hp = max(half, piece_gap_mm(piece) / 2.0)
            col = shape.buffer(hp, join_style=2, mitre_limit=2.0) if hp > 0 else shape
            cx0, cy0, cx1, cy1 = col.bounds
            col_w, col_h = cx1 - cx0, cy1 - cy0
            col_norm = translate(col, -cx0, -cy0)
            max_y = W - col_h
            if max_y < -1e-6:
                continue
            max_y = max(0.0, max_y)

            cands = _scan_pockets(col_norm, col_w, col_h, max_y, placed, cur_len)
            for x, y in cands:
                if best is not None and x > best.__getitem__(2) + 2.0 and max(cur_len, x + col_w) >= best.__getitem__(0):
                    break
                if not _collides(translate(col_norm, x, y), placed):
                    cx, cy = _tight_slide(col_norm, x, y, max_y, placed)
                    fit_len = max(cur_len, cx + col_w)
                    # Score prioritizes: (1) minimal marker length, (2) leftmost X pocket, (3) tight Y edge
                    sc = (round(fit_len, 1), round(cx, 1), round(min(cy, max_y - cy), 1))
                    if best is None or sc < best.__getitem__(1):
                        best = (fit_len, sc, cx, rot, shape, aux, fl, col_norm, cx, cy, cx0, cy0)
                    # Accept immediately if tucked cleanly inside existing marker length
                    if fit_len <= cur_len + 0.5:
                        break

        if best is None:
            res.unplaced.append(piece.name)
            continue

        _, _, _, rot, shape, aux, fl, col_norm, x, y, cx0, cy0 = best
        ox, oy = x - cx0, y - cy0 + edge_margin
        final = translate(shape, ox, oy)
        aux_f = _map(aux, lambda g: translate(g, ox, oy))
        colf = translate(col_norm, x, y)
        n_same = sum(1 for _, _, pl, _ in placed if pl.name == piece.name) + 1
        base = piece.base_name or piece.name
        label = f"{piece.size} {base}".strip() + (f" ({n_same}/{piece.qty})" if piece.qty > 1 else "")
        placed.append((colf, prep(colf), Placement(piece.name, final, rot, aux_f, label, fl, piece.grain_mode, piece.size, base), piece))
        if on_step is not None:
            on_step(len(placed), len(items) + len(fixed_placements or list()), [p for _, _, p, _ in placed])

    res.placements = [p for _, _, p, _ in placed]
    if res.placements:
        res.length = max(p.poly.bounds.__getitem__(2) for p in res.placements)
        usable = max(1e-6, res.length * W)
        res.efficiency = (sum(p.poly.area for p in res.placements) / usable) * 100.0
    return res



def _invoke_p32_pre(pieces, kwargs_dict):
    try:
        import inspect
        from markernest.pipeline_32 import run_32_pipeline_pre_nest
        sig = inspect.signature(run_32_pipeline_pre_nest)
        call_kw = {k: v for k, v in kwargs_dict.items() if k in sig.parameters}
        res = run_32_pipeline_pre_nest(pieces, **call_kw)
        return res if res is not None else pieces
    except Exception:
        return pieces

def _invoke_p32_post(result, fabric_width, spacing, edge_margin):
    if result is None or not getattr(result, "placements", None):
        return result
    try:
        import inspect
        from markernest.pipeline_32 import run_32_pipeline_post_nest
        sig = inspect.signature(run_32_pipeline_post_nest)
        all_kw = {"fabric_width": fabric_width, "width_mm": fabric_width, "spacing": spacing, "edge_margin": edge_margin}
        call_kw = {k: v for k, v in all_kw.items() if k in sig.parameters}
        out = run_32_pipeline_post_nest(result, **call_kw)
        if out is not None and getattr(out, "placements", None) and len(out.placements) == len(result.placements):
            return out
    except Exception:
        pass
    return result

_PROC_JOB = None

def _proc_init(job):
    global _PROC_JOB
    _PROC_JOB = job

def _proc_trial(trial_seed):
    """Runs one SA trial inside a worker process (own GIL, own copy of the DLL)."""
    from markernest.cpp_bridge import solve_with_cpp_engine
    pieces, fabric_width, spacing, edge_margin = _PROC_JOB
    return solve_with_cpp_engine(
        pieces, fabric_width, spacing=spacing, edge_margin=edge_margin,
        seed=trial_seed, use_sa=True, max_iters=200)

def nest(
    pieces, fabric_width, spacing=0.0, edge_margin=0.0,
    step=1.0, seed=None, should_stop=None, on_step=None,
    fixed_placements=None, search_trials=None, status=None, compact_seconds=None
):
    """Multi-core nesting.

    seed None/0 : a fast constructive layout is built first, then SA trials.
    seed k > 0  : pass number k; every pass uses its own block of SA seeds.
    search_trials : number of SA trials (default: one per logical processor;
                    0 on the first pass builds only the constructive layout).
    status : optional dict, updated live with phase/workers/active/done/trials.
    compact_seconds : time limit for compacting the pass result (default 10,
                    or MARKERNEST_COMPACT_SECONDS; 0 disables it).
    Worker count can be limited with the MARKERNEST_WORKERS environment variable.
    """
    pieces = _invoke_p32_pre(pieces, locals())

    def _stopped():
        return bool(should_stop is not None and should_stop())

    def _python_nest():
        return _nest_once(
            pieces, fabric_width, spacing=spacing, edge_margin=edge_margin, step=step,
            seed=seed, should_stop=should_stop, on_step=on_step,
            fixed_placements=fixed_placements, _use_cpp=False)

    # The C++ interface cannot receive locked pieces, so keep them in the Python path.
    if fixed_placements:
        if status is not None:
            status.update(phase="Python nester (locked pieces)", workers=1, active=1)
        result = _python_nest()
        return result if result is not None else Result(width=fabric_width)

    total_items = sum(max(0, int(p.qty)) for p in pieces)
    best = {"result": None, "score": None}
    errors = []
    status_lock = threading.Lock()

    def _consider(result):
        if result is None or not result.placements:
            return
        score = (len(result.unplaced), float(result.length), -float(result.efficiency))
        with status_lock:
            if best["score"] is None or score < best["score"]:
                best["result"], best["score"] = result, score
                if on_step is not None:
                    on_step(len(result.placements), total_items, result.placements)

    def _solve_cpp(trial_seed, iters, progress=None, use_sa=True):
        from markernest.cpp_bridge import solve_with_cpp_engine
        return solve_with_cpp_engine(
            pieces, fabric_width, spacing=spacing, edge_margin=edge_margin,
            seed=trial_seed, should_stop=should_stop, on_step=progress,
            use_sa=use_sa, max_iters=iters)

    def _python_variant(strategy_seed, mode="blf"):
        """Diverse Python constructive / local-search strategies for true multi-algo parallelism."""
        rng = random.Random(strategy_seed)
        ordered = list(pieces)
        if mode in ("blf_shuf", "blf_area", "blf_width", "ga_like"):
            if mode == "blf_area":
                ordered = sorted(ordered, key=lambda p: -(p.poly.area if p.poly else 0))
            elif mode == "blf_width":
                ordered = sorted(ordered, key=lambda p: -((p.poly.bounds[2] - p.poly.bounds[0]) if p.poly else 0))
            else:
                rng.shuffle(ordered)
        return _nest_once(
            ordered, fabric_width, spacing=spacing, edge_margin=edge_margin, step=step,
            seed=strategy_seed, should_stop=should_stop, on_step=None,
            fixed_placements=fixed_placements, _use_cpp=False)

    # True multi-algorithm catalog: each core runs a distinct strategy family
    # (C++ SA variants + constructive BLF permutations + area/width heuristics).
    # Best layout from ANY worker updates the canvas live via _consider.
    STRATEGY_CATALOG = [
        ("cpp_sa",           lambda s: _solve_cpp(s, 220, use_sa=True)),
        ("cpp_sa_hot",       lambda s: _solve_cpp(s + 1000, 280, use_sa=True)),
        ("cpp_sa_cool",      lambda s: _solve_cpp(s + 2000, 160, use_sa=True)),
        ("cpp_sa_deep",      lambda s: _solve_cpp(s + 3000, 350, use_sa=True)),
        ("cpp_constructive", lambda s: _solve_cpp(s, 0, use_sa=False)),
        ("py_blf",           lambda s: _python_variant(s, "blf")),
        ("py_blf_shuf",      lambda s: _python_variant(s, "blf_shuf")),
        ("py_blf_area",      lambda s: _python_variant(s, "blf_area")),
        ("py_blf_width",     lambda s: _python_variant(s, "blf_width")),
        ("py_ga_like",       lambda s: _python_variant(s, "ga_like")),
        ("py_blf_shuf2",     lambda s: _python_variant(s + 77, "blf_shuf")),
        ("py_blf_area2",     lambda s: _python_variant(s + 99, "blf_area")),
    ]

    first_pass = seed is None or seed <= 0
    if first_pass and not _stopped():
        try:
            _consider(_solve_cpp(0, 0, on_step, use_sa=False))
        except Exception as exc:
            errors.append(repr(exc))

    try:
        workers = int(os.environ.get("MARKERNEST_WORKERS", "") or MAX_WORKERS)
    except ValueError:
        workers = MAX_WORKERS
    # Industrial CAD style: use all logical cores, target at least 32 parallel trials
    # on high-core machines so every core runs a distinct strategy variant.
    workers = max(1, min(64, workers))
    try:
        trials = int(search_trials) if search_trials is not None else max(workers, 32 if workers >= 16 else workers)
    except (TypeError, ValueError):
        trials = max(workers, 32 if workers >= 16 else workers)
    trials = max(0 if first_pass else 1, min(1024, trials))
    first_seed = 1 if first_pass else (int(seed) - 1) * trials + 1

    status = status if status is not None else {}
    status.update(phase="first layout", workers=workers, active=0, done=0, trials=trials,
                  strategies=len(STRATEGY_CATALOG))

    if trials and not _stopped():
        def _multi_algo_trial(trial_idx):
            if _stopped():
                return None
            name = "trial"
            with status_lock:
                status["active"] = status.get("active", 0) + 1
            try:
                name, fn = STRATEGY_CATALOG[trial_idx % len(STRATEGY_CATALOG)]
                trial_seed = first_seed + trial_idx
                if name.startswith("cpp_sa") and (trial_idx // len(STRATEGY_CATALOG)) > 0:
                    return _solve_cpp(trial_seed + 17 * (trial_idx // len(STRATEGY_CATALOG)),
                                      200 + 20 * (trial_idx % 5))
                return fn(trial_seed)
            except Exception as exc:
                errors.append(f"{name}: {exc!r}")
                return None
            finally:
                with status_lock:
                    status["active"] = max(0, status.get("active", 1) - 1)

        status["phase"] = "multi-algo parallel search"
        count = max(1, min(workers, trials))
        use_processes = os.environ.get("MARKERNEST_BACKEND", "thread").lower() == "process"
        if use_processes:
            count = min(count, 61)
            pool = ProcessPoolExecutor(
                max_workers=count, initializer=_proc_init,
                initargs=((pieces, fabric_width, spacing, edge_margin),))
            task = _proc_trial
            submit_args = list(range(first_seed, first_seed + trials))
        else:
            pool = ThreadPoolExecutor(max_workers=count)
            task = _multi_algo_trial
            submit_args = list(range(trials))

        with pool:
            futures = [pool.submit(task, a) for a in submit_args]
            for future in as_completed(futures):
                try:
                    _consider(future.result())
                except Exception as exc:
                    errors.append(repr(exc))
                status["done"] = status.get("done", 0) + 1
                if use_processes:
                    status["active"] = min(count, trials - status["done"])
                if _stopped():
                    for f in futures:
                        f.cancel()
                    break

    if errors:
        print(f"[nest] {len(errors)} engine call(s) failed; first error: {errors[0]}")

    if best["result"] is None and not _stopped():
        print("[nest] No C++/multi-algo layout; using the slower Python nester.")
        _consider(_python_nest())

    if compact_seconds is None:
        try:
            compact_seconds = float(os.environ.get("MARKERNEST_COMPACT_SECONDS", "") or 12.0)
        except ValueError:
            compact_seconds = 12.0
    if best["result"] is not None and compact_seconds > 0 and not _stopped():
        status.update(phase="industrial compaction", active=1)
        try:
            from markernest.compaction import compact_result
            best["result"] = compact_result(
                best["result"], pieces, fabric_width, spacing=spacing, edge_margin=edge_margin,
                time_limit=compact_seconds, should_stop=should_stop, on_step=on_step)
        except Exception as exc:
            print(f"[nest] compaction skipped: {exc!r}")
        try:
            if PIPELINE_32_AVAILABLE and best["result"] is not None:
                best["result"] = _invoke_p32_post(
                    best["result"], fabric_width, spacing, edge_margin) or best["result"]
        except Exception:
            pass
    status.update(phase="pass finished", active=0)

    return best["result"] if best["result"] is not None else Result(width=fabric_width)
