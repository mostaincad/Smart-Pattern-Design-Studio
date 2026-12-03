"""Independent checker for a nesting result. Units: mm. x = fabric length, y = fabric width."""
import json, math, sys
import geometry as g

LINEAR_TOL = 0.01   # mm
AREA_TOL = 0.5      # mm^2

def load_case(case):
    width, gap = float(case["fabric_width"]), float(case.get("spacing", 0))
    pieces = {}
    for p in case["pieces"]:
        if p["id"] in pieces:
            raise ValueError(f"duplicate piece id {p['id']}")
        poly = g.clean(p["points"])
        if not g.is_simple(poly):
            raise ValueError(f"piece {p['id']} outline crosses or touches itself")
        pieces[p["id"]] = dict(poly=poly, area=g.signed_area(poly),
                               qty=int(p.get("quantity", 0)), mqty=int(p.get("mirrored_quantity", 0)),
                               rot=[float(r) % 360 for r in p.get("rotations", [0])])
    return width, gap, pieces

def fits(piece, width):
    for r in piece["rot"]:
        for m, q in ((False, piece["qty"]), (True, piece["mqty"])):
            if q:
                b = g.bbox(g.transform(piece["poly"], 0, 0, r, m))
                if b[3]-b[1] <= width + LINEAR_TOL:
                    return True
    return False

def validate(case, result):
    width, gap, pieces = load_case(case)
    errors, placed, count = [], [], {}
    for n, pl in enumerate(result["placements"]):
        pid, m = pl["id"], bool(pl.get("mirrored", False))
        x, y, r = float(pl["x"]), float(pl["y"]), float(pl.get("rotation", 0))
        if pid not in pieces:
            errors.append(f"#{n}: unknown piece {pid}"); continue
        if not all(math.isfinite(v) for v in (x, y, r)):
            errors.append(f"#{n} {pid}: non-finite position"); continue
        pc = pieces[pid]
        if not any(abs((r - a + 180) % 360 - 180) < 1e-6 for a in pc["rot"]):
            errors.append(f"#{n} {pid}: rotation {r} breaks grain rule {pc['rot']}")
        count[(pid, m)] = count.get((pid, m), 0) + 1
        poly = g.transform(pc["poly"], x, y, r, m)
        b = g.bbox(poly)
        if b[0] < -LINEAR_TOL or b[1] < -LINEAR_TOL or b[3] > width + LINEAR_TOL:
            errors.append(f"#{n} {pid}: outside fabric")
        tris = [(t, g.bbox(t)) for t in g.triangulate(g.clean(poly))]
        placed.append(dict(n=n, id=pid, poly=poly, box=b, tris=tris, area=pc["area"]))

    for pid, pc in pieces.items():
        for m, want in ((False, pc["qty"]), (True, pc["mqty"])):
            have = count.get((pid, m), 0)
            if have == want:
                continue
            if have < want and not fits(pc, width) and pid in result.get("unplaced", []):
                continue    # correctly reported as too wide for the fabric
            errors.append(f"{pid} (mirrored={m}): wanted {want}, placed {have}")

    order = sorted(placed, key=lambda q: q["box"][0])
    for i, a in enumerate(order):
        for b in order[i+1:]:
            if b["box"][0] > a["box"][2] + gap:
                break
            if not g.boxes_near(a["box"], b["box"], gap):
                continue
            ov = g.overlap_area(a["tris"], b["tris"])
            if ov > AREA_TOL:
                errors.append(f"#{a['n']} {a['id']} overlaps #{b['n']} {b['id']} by {ov:.1f} mm2")
            elif gap > 0:
                d = g.poly_distance(a["poly"], b["poly"], gap)
                if d < gap - LINEAR_TOL:
                    errors.append(f"#{a['n']} {a['id']} / #{b['n']} {b['id']}: gap {d:.3f} < {gap} mm")

    length = max((q["box"][2] for q in placed), default=0.0)
    used = sum(q["area"] for q in placed)
    return dict(valid=not errors, errors=errors, pieces_placed=len(placed),
                marker_length_mm=round(length, 3),
                efficiency_pct=round(100*used/(width*length), 3) if length > 0 else 0.0)

if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("usage: python validate.py case.json result.json")
    with open(sys.argv[1], encoding="utf-8") as a, open(sys.argv[2], encoding="utf-8") as b:
        report = validate(json.load(a), json.load(b))
    print(json.dumps(report, indent=2))
    sys.exit(0 if report["valid"] else 1)
