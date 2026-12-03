"""Very simple single-thread column packer. Only proves the test kit works; not a real nester."""
import argparse, json
import geometry as g
from validate import load_case

ap = argparse.ArgumentParser()
ap.add_argument("--input"); ap.add_argument("--output"); ap.add_argument("--threads", type=int)
a = ap.parse_args()
with open(a.input, encoding="utf-8") as f:
    width, gap, pieces = load_case(json.load(f))
items, unplaced = [], []
for pid, p in pieces.items():
    for m, q in ((False, p["qty"]), (True, p["mqty"])):
        if not q:
            continue
        options = []
        for r in p["rot"]:
            b = g.bbox(g.transform(p["poly"], 0, 0, r, m))
            if b[3]-b[1] <= width + 1e-6:
                options.append((b[2]-b[0], b[3]-b[1], r, b))
        if not options:
            unplaced.append(pid); continue
        items += [(pid, m, min(options))] * q
items.sort(key=lambda i: -i[2][0])
x = y = column = 0.0
placements = []
for pid, m, (w, h, r, b) in items:
    if y + h > width + 1e-6:
        x, y, column = x + column + gap, 0.0, 0.0
    placements.append(dict(id=pid, x=x-b[0], y=y-b[1], rotation=r, mirrored=m))
    y, column = y + h + gap, max(column, w)
with open(a.output, "w", encoding="utf-8") as f:
    json.dump(dict(placements=placements, unplaced=unplaced), f)
