"""Compaction of a finished layout, by sliding pieces and moving tail pieces into gaps.

Safety rules: pieces are only moved, never rotated or mirrored (grain and bundle rules are
kept), locked pieces stay put, moves must be collision-free, the marker never gets longer.
"""
import time
from dataclasses import replace
from shapely.affinity import translate
from shapely.prepared import prep
from .nesting import Result, _collides, _scan_pockets, _tight_slide, _map, piece_gap_mm

MIN_GAIN = 1.5   # mm a piece must move back to be worth relocating (tighter for industrial markers)
GRID_MM = 4.0    # finer grid to find small inter-piece gaps
GRID_POINTS = 3500  # more candidate positions per piece for high-efficiency packing

def compact_result(result, pieces, fabric_width, spacing=0.0, edge_margin=0.0,
                   time_limit=10.0, should_stop=None, on_step=None):
    W = fabric_width - 2.0 * edge_margin
    if not result.placements or W <= 0 or time_limit <= 0:
        return result
    deadline = time.monotonic() + time_limit
    gaps = {p.name: piece_gap_mm(p) for p in pieces}

    def stop():
        return time.monotonic() >= deadline or bool(should_stop and should_stop())

    items = []
    for pl in result.placements:
        half = max(spacing / 2.0, gaps.get(pl.name, 0.0) / 2.0)
        col = pl.poly.buffer(half, join_style=2, mitre_limit=2.0) if half > 0 else pl.poly
        x0, y0, x1, y1 = col.bounds
        it = dict(pl=pl, norm=translate(col, -x0, -y0), w=x1 - x0, h=y1 - y0,
                  x=x0, y=y0 - edge_margin, x0=x0, y0=y0 - edge_margin,
                  right=pl.poly.bounds[2] - x0)
        it["max_y"] = W - it["h"]
        it["fixed"] = pl.locked or it["max_y"] < -1e-6 or x0 < -1e-6
        items.append(it)

    def occupy(it):
        g = translate(it["norm"], it["x"], it["y"])
        it["entry"] = (g, prep(g), None, None)
    for it in items:
        occupy(it)

    def others(it):
        return [o["entry"] for o in items if o is not it]

    def length():
        return max(i["x"] + i["right"] for i in items)

    def current():
        out = []
        for i in items:
            dx, dy = i["x"] - i["x0"], i["y"] - i["y0"]
            pl = i["pl"]
            if dx or dy:
                pl = replace(pl, poly=translate(pl.poly, dx, dy),
                             aux=_map(pl.aux, lambda g: translate(g, dx, dy)))
            out.append(pl)
        return out

    def find_gap(it, rest, stop):
        """Left-most free spot at least MIN_GAIN before the piece's current position."""
        limit = it["x"] - MIN_GAIN
        max_y = max(0.0, it["max_y"])
        if limit < 0:
            return None
        pockets = _scan_pockets(it["norm"], it["w"], it["h"], max_y, rest, limit + it["w"])
        # coarsen the grid on long markers so one piece cannot use up the whole time budget
        coarse = (limit * max_y / GRID_POINTS) ** 0.5
        step_x = max(GRID_MM, coarse)
        step_y = max(GRID_MM, coarse)
        grid = [(i * step_x, j * step_y) for i in range(int(limit / step_x) + 1)
                for j in range(int(max_y / step_y) + 1)]
        grid += [(i * step_x, max_y) for i in range(int(limit / step_x) + 1)]
        best = None
        # exact edge pockets first, then a regular grid that also finds concave gaps
        for candidates in (sorted(pockets), grid):
            for x, y in candidates:
                if x > limit or (best is not None and x >= best[0]):
                    break
                if stop():
                    return best
                if not _collides(translate(it["norm"], x, y), rest):
                    best = _tight_slide(it["norm"], x, y, max_y, rest)
                    break
        return best

    shown = time.monotonic()
    def show(force=False):
        nonlocal shown
        if on_step is not None and (force or time.monotonic() - shown >= 0.3):
            shown = time.monotonic()
            on_step(len(items), len(items), current())

    start_length = length()
    changed = True
    while changed and not stop():
        changed = False
        # 1. slide every piece toward the start of the marker
        for it in sorted(items, key=lambda i: i["x"]):
            if stop():
                break
            if it["fixed"]:
                continue
            nx, ny = _tight_slide(it["norm"], it["x"], it["y"], it["max_y"], others(it))
            if nx < it["x"] - 0.25:
                it["x"], it["y"] = nx, ny
                occupy(it)
                changed = True
                show()
        # 2. move pieces from the far end into earlier gaps (rightmost first)
        failed = {}  # shape -> position limit that already had no gap in this sweep
        for it in sorted(items, key=lambda i: -(i["x"] + i["right"])):
            if stop():
                break
            if it["fixed"]:
                continue
            shape = (it["pl"].name, it["pl"].rotation, it["pl"].flipped)
            if it["x"] <= failed.get(shape, -1.0):
                continue
            found = find_gap(it, others(it), stop)
            if found is None:
                failed[shape] = it["x"]
            else:
                failed.clear()
                it["x"], it["y"] = found
                occupy(it)
                changed = True
                show()

    new_length = length()
    if new_length > start_length - 1e-6:
        return result
    placements = current()
    area = sum(p.poly.area for p in placements)
    show(force=True)
    return Result(placements=placements, unplaced=list(result.unplaced), length=new_length,
                  width=result.width, efficiency=100.0 * area / (new_length * W))
