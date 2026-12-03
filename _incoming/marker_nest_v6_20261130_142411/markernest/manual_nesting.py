"""Interactive manual nesting geometry helpers for MarkerNest.

Provides tray-to-canvas safe placement, non-overlapping drag-and-drop snapping,
and per-piece CAD operations (flip, rotate, align to grain, replicate group,
pack left/bottom, delete) without modifying the C++17 or automatic nesting core.
"""
import math
from shapely.affinity import rotate, scale, translate
from shapely.geometry import Point
from shapely.prepared import prep

from .nesting import (
    Placement,
    Result,
    _map,
    _rotations_for,
    _variants,
    grain_angle,
    piece_gap_mm,
)


def _buffer_col(poly, spacing, piece_gap=0.0):
    half = max(0.0, float(spacing) / 2.0, float(piece_gap) / 2.0)
    if half > 1e-6:
        return poly.buffer(half, join_style=2, mitre_limit=2.0)
    return poly


def _build_placed_cols(placements, exclude_idx=-1, spacing=0.0, gap_lookup=None):
    cols = []
    half_sp = max(0.0, float(spacing) / 2.0)
    for idx, pl in enumerate(placements):
        if idx == exclude_idx:
            continue
        pgap = gap_lookup(pl) if gap_lookup else 0.0
        half = max(half_sp, float(pgap) / 2.0)
        b = pl.poly.buffer(half, join_style=2, mitre_limit=2.0) if half > 1e-6 else pl.poly
        cols.append((b, prep(b), pl))
    return cols


def _overlaps_cols(col_poly, placed_cols):
    mb0, mb1, mb2, mb3 = col_poly.bounds
    for b, pb, _ in placed_cols:
        bb0, bb1, bb2, bb3 = b.bounds
        if mb0 >= bb2 - 1e-6 or mb2 <= bb0 + 1e-6 or mb1 >= bb3 - 1e-6 or mb3 <= bb1 + 1e-6:
            continue
        if pb.intersects(col_poly) and b.intersection(col_poly).area > 1e-5:
            return True
    return False


def _in_fabric_bounds(poly, fabric_width, edge_margin=0.0):
    minx, miny, _, maxy = poly.bounds
    return (
        minx >= -1e-6
        and miny >= edge_margin - 1e-6
        and maxy <= fabric_width - edge_margin + 1e-6
    )


def _slide_directional(poly_n, col_n, x, y, dx_poly_col, dy_poly_col, min_x, min_y, max_y, placed_cols, dirs):
    """Slide (x, y) in `dirs` without colliding or leaving fabric bounds."""
    for dx, dy in dirs:
        step = max(32.0, min(max(x, 64.0), 256.0))
        while step >= 0.25:
            moved = False
            for _ in range(256):
                nx = x + dx * step
                ny = y + dy * step
                if nx < min_x - 1e-6 or ny < min_y - 1e-6 or ny > max_y + 1e-6:
                    break
                cand_col = translate(col_n, nx + dx_poly_col, ny + dy_poly_col)
                if _overlaps_cols(cand_col, placed_cols):
                    break
                x, y = nx, ny
                moved = True
            if not moved:
                step *= 0.5
            else:
                step *= 0.5
    return max(min_x, x), max(min_y, min(max_y, y))


def recompute_result(result, pieces, fabric_width, edge_margin=0.0):
    """Recalculate marker length, efficiency %, width, and unplaced list."""
    if result is None:
        return Result(width=float(fabric_width))
    W = max(1e-6, float(fabric_width) - 2.0 * float(edge_margin))
    result.width = float(fabric_width)
    if result.placements:
        result.length = max(pl.poly.bounds[2] for pl in result.placements)
        usable = max(1e-6, result.length * W)
        result.efficiency = (sum(pl.poly.area for pl in result.placements) / usable) * 100.0
    else:
        result.length = 0.0
        result.efficiency = 0.0

    placed_counts = {}
    for pl in result.placements:
        placed_counts[pl.name] = placed_counts.get(pl.name, 0) + 1
    unplaced = []
    for p in pieces or []:
        rem = max(0, int(p.qty) - placed_counts.get(p.name, 0))
        for _ in range(rem):
            unplaced.append(p.name)
    result.unplaced = unplaced
    return result


def make_piece_label(piece, placements):
    """Build display label like 'S FRONT (1/2)' for the next placed copy."""
    base = piece.base_name or piece.name
    n_same = sum(1 for pl in placements if pl.name == piece.name) + 1
    if piece.qty > 1:
        return f"{piece.size} {base}".strip() + f" ({n_same}/{piece.qty})"
    return f"{piece.size} {base}".strip()


def refresh_piece_labels(placements, pieces):
    """Keep `(k/qty)` labels consistent after additions or deletions."""
    qty_map = {p.name: int(p.qty) for p in (pieces or [])}
    seen = {}
    for pl in placements:
        seen[pl.name] = seen.get(pl.name, 0) + 1
        idx = seen[pl.name]
        qty = qty_map.get(pl.name, 1)
        base = pl.base or pl.name
        prefix = f"{pl.size} {base}".strip()
        pl.label = f"{prefix} ({idx}/{qty})" if qty > 1 else prefix


def _piece_variants_ordered(piece, prefer_rot=None, prefer_flip=None):
    """Return piece variants with preferred rotation/flip prioritized."""
    variants = _variants(piece)
    if prefer_rot is None and prefer_flip is None:
        return variants

    def _pref_key(v):
        rot, _, _, fl = v
        flip_pen = 0 if (prefer_flip is None or fl == prefer_flip) else 1
        rot_diff = 0.0 if prefer_rot is None else abs(((rot - prefer_rot + 180.0) % 360.0) - 180.0)
        return (flip_pen, round(rot_diff, 3))

    return sorted(variants, key=_pref_key)


def _direct_variant(piece, rot, flipped):
    """Build a variant explicitly at `(rot, flipped)` even if outside default rotations."""
    base_poly = piece.poly
    base_aux = piece.aux
    if flipped:
        c = base_poly.envelope.centroid
        o = (c.x, c.y)
        base_poly = scale(base_poly, -1, 1, origin=o)
        base_aux = _map(base_aux, lambda g: scale(g, -1, 1, origin=o))
    cen = base_poly.centroid
    o = (cen.x, cen.y)
    sh = rotate(base_poly, rot, origin=o)
    ax = _map(base_aux, lambda g: rotate(g, rot, origin=o))
    minx, miny, _, _ = sh.bounds
    sh = translate(sh, -minx, -miny)
    ax = _map(ax, lambda g: translate(g, -minx, -miny))
    return (float(rot) % 360.0, sh, ax, bool(flipped))


def find_first_safe_spot(
    piece,
    placements,
    fabric_width,
    spacing=0.0,
    edge_margin=0.0,
    prefer_rot=None,
    prefer_flip=None,
    gap_lookup=None,
):
    """Find the first empty non-overlapping safe spot (smallest X, then Y) for `piece`."""
    W = float(fabric_width) - 2.0 * float(edge_margin)
    if W <= 1.0:
        return None

    placed_cols = _build_placed_cols(placements, exclude_idx=-1, spacing=spacing, gap_lookup=gap_lookup)
    variants = _piece_variants_ordered(piece, prefer_rot=prefer_rot, prefer_flip=prefer_flip)
    if prefer_rot is not None or prefer_flip is not None:
        dv = _direct_variant(piece, prefer_rot or 0.0, bool(prefer_flip))
        variants = [dv] + variants

    cur_len = max((pl.poly.bounds[2] for pl in placements), default=0.0)
    best = None

    for rot, shape, aux, fl in variants:
        sx0, sy0, sx1, sy1 = shape.bounds
        pw, ph = sx1 - sx0, sy1 - sy0
        if ph > W + 1e-6:
            continue
        shape_n = translate(shape, -sx0, -sy0)
        aux_n = _map(aux, lambda g: translate(g, -sx0, -sy0))
        col_n_raw = _buffer_col(shape_n, spacing, piece_gap_mm(piece))
        cx0, cy0, _, _ = col_n_raw.bounds
        col_n = translate(col_n_raw, -cx0, -cy0)
        dx_pc, dy_pc = cx0, cy0

        min_y = float(edge_margin)
        max_y = max(min_y, float(fabric_width) - float(edge_margin) - ph)

        xs = {0.0, round(cur_len + (spacing if cur_len > 0 else 0.0), 3)}
        ys = {round(min_y, 3), round(max_y, 3)}
        for _, _, pl in placed_cols:
            bx0, by0, bx1, by1 = pl.poly.bounds
            xs.add(round(max(0.0, bx0), 3))
            xs.add(round(bx1 + spacing, 3))
            if bx0 >= pw + spacing:
                xs.add(round(bx0 - pw - spacing, 3))
            ys.add(round(min(max_y, max(min_y, by0)), 3))
            ys.add(round(min(max_y, max(min_y, by1 + spacing)), 3))
            ys.add(round(min(max_y, max(min_y, by0 - ph - spacing)), 3))

        if max_y > min_y + 1.0:
            n_y = 10
            for k in range(1, n_y):
                ys.add(round(min_y + (max_y - min_y) * (k / float(n_y)), 3))

        xs_l = sorted(x for x in xs if x >= -1e-6)
        ys_l = sorted(y for y in ys if min_y - 1e-6 <= y <= max_y + 1e-6)

        if len(xs_l) > 64:
            step_x = max(1, len(xs_l) // 48)
            xs_l = sorted(set(xs_l[:24] + xs_l[::step_x] + xs_l[-12:]))

        found_xy = None
        for x in xs_l:
            if best is not None and x > best[0] + 1.0:
                break
            for y in ys_l:
                cand_col = translate(col_n, x + dx_pc, y + dy_pc)
                if not _overlaps_cols(cand_col, placed_cols):
                    fx, fy = _slide_directional(
                        shape_n, col_n, x, y, dx_pc, dy_pc,
                        0.0, min_y, max_y, placed_cols,
                        dirs=((-1.0, 0.0), (0.0, -1.0), (-0.707, -0.707), (-1.0, 0.0), (0.0, -1.0)),
                    )
                    found_xy = (fx, fy)
                    break
            if found_xy is not None:
                break

        if found_xy is not None:
            fx, fy = found_xy
            score = (round(fx, 2), round(fy, 2))
            if best is None or score < best[:2]:
                best = (score[0], score[1], fx, fy, rot, shape_n, aux_n, fl)
            if prefer_rot is not None and abs(((rot - prefer_rot + 180.0) % 360.0) - 180.0) < 1e-3:
                if prefer_flip is None or fl == prefer_flip:
                    if fx <= cur_len + 1.0:
                        break

    if best is None:
        return None

    _, _, fx, fy, rot, shape_n, aux_n, fl = best
    final_poly = translate(shape_n, fx, fy)
    final_aux = _map(aux_n, lambda g: translate(g, fx, fy))
    base = piece.base_name or piece.name
    label = make_piece_label(piece, placements)
    return Placement(
        name=piece.name,
        poly=final_poly,
        rotation=float(rot),
        aux=final_aux,
        label=label,
        flipped=bool(fl),
        grain_mode=piece.grain_mode,
        size=piece.size,
        base=base,
        locked=False,
    )


def snap_placement_position(
    piece_idx,
    target_dx,
    target_dy,
    placements,
    fabric_width,
    spacing=0.0,
    edge_margin=0.0,
    snap_radius=18.0,
    piece_gap=0.0,
    gap_lookup=None,
):
    """Compute `(final_dx, final_dy)` from `placements[piece_idx]`'s current position
    so it stays inside fabric bounds, snaps cleanly to neighbors, and never overlaps."""
    orig_pl = placements[piece_idx]
    ox0, oy0, ox1, oy1 = orig_pl.poly.bounds
    pw, ph = ox1 - ox0, oy1 - oy0
    W = float(fabric_width) - 2.0 * float(edge_margin)
    min_y = float(edge_margin)
    max_y = max(min_y, float(fabric_width) - float(edge_margin) - ph)

    shape_n = translate(orig_pl.poly, -ox0, -oy0)
    col_raw = _buffer_col(shape_n, spacing, piece_gap)
    cx0, cy0, _, _ = col_raw.bounds
    col_n = translate(col_raw, -cx0, -cy0)
    dx_pc, dy_pc = cx0, cy0

    drop_x = max(0.0, ox0 + target_dx)
    drop_y = max(min_y, min(max_y, oy0 + target_dy))

    placed_cols = _build_placed_cols(placements, exclude_idx=piece_idx, spacing=spacing, gap_lookup=gap_lookup)

    def _is_valid(x, y):
        if x < -1e-6 or y < min_y - 1e-6 or y > max_y + 1e-6:
            return False
        if ph > W + 1e-6 and abs(y - min_y) > 1e-5:
            return False
        return not _overlaps_cols(translate(col_n, x + dx_pc, y + dy_pc), placed_cols)

    # Collect nearby neighbor bounding edges
    snap_xs = [0.0]
    snap_ys = [min_y, max_y]
    for _, _, npl in placed_cols:
        nx0, ny0, nx1, ny1 = npl.poly.bounds
        snap_xs.extend([nx1 + spacing, max(0.0, nx0 - pw - spacing), nx0, max(0.0, nx1 - pw)])
        snap_ys.extend([
            min(max_y, max(min_y, ny1 + spacing)),
            min(max_y, max(min_y, ny0 - ph - spacing)),
            min(max_y, max(min_y, ny0)),
            min(max_y, max(min_y, ny1 - ph)),
        ])

    if _is_valid(drop_x, drop_y):
        # Collect nearby neighbor bounding edges (only neighbors reasonably close in perpendicular axis)
        local_xs = [0.0]
        local_ys = [min_y, max_y]
        for _, _, npl in placed_cols:
            nx0, ny0, nx1, ny1 = npl.poly.bounds
            if not (ny1 < drop_y - snap_radius - 30.0 or ny0 > drop_y + ph + snap_radius + 30.0):
                local_xs.extend([nx1 + spacing, max(0.0, nx0 - pw - spacing), nx0, max(0.0, nx1 - pw)])
            if not (nx1 < drop_x - snap_radius - 30.0 or nx0 > drop_x + pw + snap_radius + 30.0):
                local_ys.extend([
                    min(max_y, max(min_y, ny1 + spacing)),
                    min(max_y, max(min_y, ny0 - ph - spacing)),
                    min(max_y, max(min_y, ny0)),
                    min(max_y, max(min_y, ny1 - ph)),
                ])

        near_xs = sorted({sx for sx in local_xs if abs(sx - drop_x) <= snap_radius}, key=lambda v: abs(v - drop_x))
        near_ys = sorted({sy for sy in local_ys if abs(sy - drop_y) <= snap_radius}, key=lambda v: abs(v - drop_y))

        best_snap = None
        # 1. Magnetic axis / corner snap (skip zero-delta no-ops so one already-aligned axis doesn't block the other)
        cands = []
        if near_xs and near_ys:
            cands.extend((sx, sy) for sx in near_xs[:3] for sy in near_ys[:3])
        cands.extend((sx, drop_y) for sx in near_xs[:3])
        cands.extend((drop_x, sy) for sy in near_ys[:3])
        for cx, cy in cands:
            d = math.hypot(cx - drop_x, cy - drop_y)
            if d <= 1e-4 or d > snap_radius * 1.42:
                continue
            if _is_valid(cx, cy):
                # Prefer snapping both axes when both are within snap_radius
                axes_snapped = (1 if abs(cx - drop_x) > 1e-4 else 0) + (1 if abs(cy - drop_y) > 1e-4 else 0)
                score = (-axes_snapped, d)
                if best_snap is None or score < best_snap[0]:
                    best_snap = (score, cx, cy)

        # 2. Polygon-to-polygon touch snap along cardinal axes (curved edges)
        for dir_x, dir_y in ((-1.0, 0.0), (1.0, 0.0), (0.0, -1.0), (0.0, 1.0)):
            lo, hi = 0.0, float(snap_radius)
            hit = False
            for frac in (0.15, 0.35, 0.6, 0.85, 1.0):
                tx = drop_x + dir_x * snap_radius * frac
                ty = drop_y + dir_y * snap_radius * frac
                if not _is_valid(tx, ty):
                    hit = True
                    hi = snap_radius * frac
                    break
            if not hit:
                continue
            for _ in range(14):
                mid = 0.5 * (lo + hi)
                if _is_valid(drop_x + dir_x * mid, drop_y + dir_y * mid):
                    lo = mid
                else:
                    hi = mid
            sx = max(0.0, drop_x + dir_x * lo)
            sy = max(min_y, min(max_y, drop_y + dir_y * lo))
            d = math.hypot(sx - drop_x, sy - drop_y)
            if d > 1e-3 and _is_valid(sx, sy):
                score = (-1, d)
                if best_snap is None or score < best_snap[0]:
                    best_snap = (score, sx, sy)

        fx, fy = (best_snap[1], best_snap[2]) if best_snap is not None else (drop_x, drop_y)
        return fx - ox0, fy - oy0

    # Overlapping at drop point: push out cleanly to nearest valid non-overlapping spot
    candidates = []
    # 1. Ray-cast in 8 directions to find nearest exact boundary outside collision
    max_search = max(pw, ph, 120.0) * 3.0
    for dir_x, dir_y in (
        (1.0, 0.0), (-1.0, 0.0), (0.0, 1.0), (0.0, -1.0),
        (0.707, 0.707), (-0.707, 0.707), (0.707, -0.707), (-0.707, -0.707),
    ):
        step = max(4.0, min(pw, ph) * 0.15)
        dist = step
        found_hi = None
        while dist <= max_search:
            tx = drop_x + dir_x * dist
            ty = drop_y + dir_y * dist
            if tx < -1e-6 or ty < min_y - 1e-6 or ty > max_y + 1e-6:
                if dir_x < 0 and tx < 0:
                    break
                if dir_y != 0 and (ty < min_y or ty > max_y):
                    break
            if _is_valid(tx, ty):
                found_hi = dist
                break
            dist += step
        if found_hi is not None:
            lo = max(0.0, found_hi - step)
            hi = found_hi
            for _ in range(14):
                mid = 0.5 * (lo + hi)
                if _is_valid(drop_x + dir_x * mid, drop_y + dir_y * mid):
                    hi = mid
                else:
                    lo = mid
            sx = max(0.0, drop_x + dir_x * hi)
            sy = max(min_y, min(max_y, drop_y + dir_y * hi))
            if _is_valid(sx, sy):
                candidates.append((sx, sy))

    # 2. Adjacent bounding positions around all placed pieces
    for sx in snap_xs:
        if _is_valid(sx, drop_y):
            candidates.append((sx, drop_y))
    for sy in snap_ys:
        if _is_valid(drop_x, sy):
            candidates.append((drop_x, sy))
    for sx in snap_xs:
        for sy in snap_ys:
            if _is_valid(sx, sy):
                candidates.append((sx, sy))

    if candidates:
        best_x, best_y = min(candidates, key=lambda c: math.hypot(c[0] - drop_x, c[1] - drop_y))
        return best_x - ox0, best_y - oy0

    # 3. Ultimate fallback: scan rightwards beyond current marker length
    cur_len = max((pl.poly.bounds[2] for _, _, pl in placed_cols), default=0.0)
    fx = cur_len + spacing
    fy = min_y
    return fx - ox0, fy - oy0


def _resolve_after_transform(idx, new_poly, new_aux, placements, fabric_width, spacing=0.0, edge_margin=0.0):
    """Clamp transformed piece into fabric bounds and resolve overlap if any."""
    tmp = list(placements)
    pl = placements[idx]
    tmp[idx] = Placement(
        name=pl.name, poly=new_poly, rotation=pl.rotation, aux=new_aux,
        label=pl.label, flipped=pl.flipped, grain_mode=pl.grain_mode,
        size=pl.size, base=pl.base, locked=pl.locked,
    )
    dx, dy = snap_placement_position(
        idx, 0.0, 0.0, tmp, fabric_width, spacing=spacing, edge_margin=edge_margin, snap_radius=0.0
    )
    if abs(dx) > 1e-6 or abs(dy) > 1e-6:
        new_poly = translate(new_poly, dx, dy)
        new_aux = _map(new_aux, lambda g: translate(g, dx, dy))
    return new_poly, new_aux


def flip_placement(idx, placements, fabric_width, spacing=0.0, edge_margin=0.0):
    """Mirror placement `idx` horizontally around its centroid without overlap."""
    pl = placements[idx]
    cen = pl.poly.centroid
    o = (cen.x, cen.y)
    fp = scale(pl.poly, -1.0, 1.0, origin=o)
    fa = _map(pl.aux, lambda g: scale(g, -1.0, 1.0, origin=o))
    fp, fa = _resolve_after_transform(idx, fp, fa, placements, fabric_width, spacing, edge_margin)
    pl.poly = fp
    pl.aux = fa
    pl.flipped = not pl.flipped
    return pl


def rotate_placement(idx, angle_deg, placements, fabric_width, spacing=0.0, edge_margin=0.0):
    """Rotate placement `idx` by `angle_deg` CCW around its centroid if it fits fabric width."""
    pl = placements[idx]
    cen = pl.poly.centroid
    o = (cen.x, cen.y)
    rp = rotate(pl.poly, angle_deg, origin=o)
    W = float(fabric_width) - 2.0 * float(edge_margin)
    if (rp.bounds[3] - rp.bounds[1]) > W + 1e-4:
        return False, "Rotated piece height exceeds usable fabric width."
    ra = _map(pl.aux, lambda g: rotate(g, angle_deg, origin=o))
    rp, ra = _resolve_after_transform(idx, rp, ra, placements, fabric_width, spacing, edge_margin)
    pl.poly = rp
    pl.aux = ra
    pl.rotation = (pl.rotation + float(angle_deg)) % 360.0
    return True, ""


def align_placement_to_grain(idx, placements, fabric_width, spacing=0.0, edge_margin=0.0):
    """Rotate placement `idx` by minimal angle so its grain line aligns with fabric grain."""
    pl = placements[idx]
    g = (pl.aux or {}).get("grain")
    if g is not None and not g.is_empty:
        ang = grain_angle(g)
        d0 = ((-ang + 180.0) % 360.0) - 180.0
        if pl.grain_mode == "oneway":
            delta = d0
        else:
            d180 = ((180.0 - ang + 180.0) % 360.0) - 180.0
            delta = d0 if abs(d0) <= abs(d180) else d180
    else:
        r = pl.rotation % 360.0
        d0 = ((-r + 180.0) % 360.0) - 180.0
        if pl.grain_mode == "oneway":
            delta = d0
        else:
            d180 = ((180.0 - r + 180.0) % 360.0) - 180.0
            delta = d0 if abs(d0) <= abs(d180) else d180
    if abs(delta) < 1e-4:
        return True, "Already aligned to grain."
    return rotate_placement(idx, delta, placements, fabric_width, spacing, edge_margin)


def pack_left_bottom(idx, placements, fabric_width, spacing=0.0, edge_margin=0.0, piece_gap=0.0):
    """Compact placement `idx` tightly toward Left (-X) and Bottom (-Y) without overlap."""
    pl = placements[idx]
    ox0, oy0, _, oy1 = pl.poly.bounds
    ph = oy1 - oy0
    min_y = float(edge_margin)
    max_y = max(min_y, float(fabric_width) - float(edge_margin) - ph)

    shape_n = translate(pl.poly, -ox0, -oy0)
    col_raw = _buffer_col(shape_n, spacing, piece_gap)
    cx0, cy0, _, _ = col_raw.bounds
    col_n = translate(col_raw, -cx0, -cy0)
    dx_pc, dy_pc = cx0, cy0

    cur_x = max(0.0, ox0)
    cur_y = max(min_y, min(max_y, oy0))
    placed_cols = _build_placed_cols(placements, exclude_idx=idx, spacing=spacing)

    fx, fy = _slide_directional(
        shape_n, col_n, cur_x, cur_y, dx_pc, dy_pc,
        0.0, min_y, max_y, placed_cols,
        dirs=((-1.0, 0.0), (0.0, -1.0), (-0.707, -0.707), (-1.0, 0.0), (0.0, -1.0)),
    )
    dx, dy = fx - ox0, fy - oy0
    pl.poly = translate(pl.poly, dx, dy)
    pl.aux = _map(pl.aux, lambda g: translate(g, dx, dy))
    return pl


def replicate_group(idx, placements, pieces, groups, fabric_width, spacing=0.0, edge_margin=0.0):
    """Place remaining unplaced pieces in the selected piece's group, or clone one copy if full."""
    pl = placements[idx]
    target_base = pl.base or pl.name
    group_pieces = [p for p in pieces if (p.base_name or p.name) == target_base]
    # Prioritize same piece/size first, then sibling sizes in the same group
    group_pieces.sort(key=lambda p: (0 if p.name == pl.name else 1, p.size))

    placed_counts = {}
    for item in placements:
        placed_counts[item.name] = placed_counts.get(item.name, 0) + 1

    added = []
    for piece in group_pieces:
        rem = max(0, int(piece.qty) - placed_counts.get(piece.name, 0))
        for _ in range(rem):
            new_pl = find_first_safe_spot(
                piece,
                placements,
                fabric_width,
                spacing=spacing,
                edge_margin=edge_margin,
                prefer_rot=pl.rotation,
                prefer_flip=pl.flipped,
            )
            if new_pl is None:
                break
            placements.append(new_pl)
            added.append(new_pl)
            placed_counts[piece.name] = placed_counts.get(piece.name, 0) + 1

    if not added:
        # All instances in the group are already placed -> clone 1 copy of selected piece
        match_piece = next((p for p in group_pieces if p.name == pl.name), None)
        if match_piece is not None:
            new_pl = find_first_safe_spot(
                match_piece,
                placements,
                fabric_width,
                spacing=spacing,
                edge_margin=edge_margin,
                prefer_rot=pl.rotation,
                prefer_flip=pl.flipped,
            )
            if new_pl is not None:
                match_piece.qty += 1
                for g in groups or []:
                    if g.get("base") == target_base:
                        g["need"][match_piece.size] = g["need"].get(match_piece.size, 0) + 1
                placements.append(new_pl)
                added.append(new_pl)
        else:
            # Fallback clone directly from placement geometry if Piece definition missing
            ox0, oy0, _, _ = pl.poly.bounds
            cur_len = max((item.poly.bounds[2] for item in placements), default=0.0)
            dx = (cur_len + spacing) - ox0
            clone_pl = Placement(
                name=pl.name,
                poly=translate(pl.poly, dx, 0.0),
                rotation=pl.rotation,
                aux=_map(pl.aux, lambda g: translate(g, dx, 0.0)),
                label=pl.label,
                flipped=pl.flipped,
                grain_mode=pl.grain_mode,
                size=pl.size,
                base=pl.base,
                locked=False,
            )
            placements.append(clone_pl)
            added.append(clone_pl)

    if added:
        refresh_piece_labels(placements, pieces)
    return added


def delete_placement(idx, placements, pieces):
    """Remove placement `idx` and refresh remaining piece labels."""
    removed = placements.pop(idx)
    refresh_piece_labels(placements, pieces)
    return removed
