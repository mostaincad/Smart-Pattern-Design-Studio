"""Connects MarkerNest to the benchmark.
python benchmark.py --engine "python markernest_adapter.py --project C:/path/to/markernest_py" ...
--threads sets MARKERNEST_WORKERS; the number of SA trials is fixed so timings are comparable."""
import argparse, json, os, sys
import geometry as g

def build_pieces(case, Piece):
    from shapely.geometry import Polygon
    pieces, source = [], {}
    for p in case["pieces"]:
        rots = tuple(float(r) for r in p.get("rotations", [0]))
        for mirrored, key in ((False, "quantity"), (True, "mirrored_quantity")):
            qty = int(p.get(key, 0))
            if qty:
                name = f"{p['id']}|{int(mirrored)}"
                outline = g.clean(g.transform(p["points"], 0, 0, 0, mirrored))
                source[name] = (p["id"], mirrored, p["points"])
                pieces.append(Piece(name, Polygon(outline), qty, rots, False, base_name=name,
                                    grain_mode="oneway" if len(rots) == 1 else "bi"))
    return pieces, source

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    ap.add_argument("--threads", type=int, required=True)
    ap.add_argument("--trials", type=int, default=64)
    ap.add_argument("--compact", type=float, default=0.0, help="compaction seconds (0 = search only)")
    ap.add_argument("--backend", choices=["thread", "process"], default="thread")
    a = ap.parse_args()
    os.environ["MARKERNEST_WORKERS"] = str(a.threads)
    os.environ["MARKERNEST_BACKEND"] = a.backend
    sys.path.insert(0, os.path.abspath(a.project))
    from markernest.nesting import Piece, nest
    from markernest.cpp_bridge import _get_lib

    if _get_lib() is None:
        sys.exit("C++ engine DLL not found under <project>/cpp_engine/build: refusing to benchmark the Python fallback")
    with open(a.input, encoding="utf-8") as f:
        case = json.load(f)
    pieces, source = build_pieces(case, Piece)
    res = nest(pieces, float(case["fabric_width"]), float(case.get("spacing", 0)), 0.0, search_trials=a.trials, compact_seconds=a.compact)
    placements = []
    for pl in res.placements:
        pid, mirrored, pts = source[pl.name]
        b = g.bbox(g.transform(pts, 0, 0, pl.rotation, mirrored))
        placements.append(dict(id=pid, mirrored=mirrored, rotation=pl.rotation,
                               x=pl.poly.bounds[0] - b[0], y=pl.poly.bounds[1] - b[1]))
    with open(a.output, "w", encoding="utf-8") as f:
        json.dump(dict(placements=placements, unplaced=sorted({source[n][0] for n in res.unplaced})), f)

if __name__ == "__main__":
    main()
