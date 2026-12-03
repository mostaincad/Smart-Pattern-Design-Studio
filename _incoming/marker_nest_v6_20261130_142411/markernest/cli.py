import argparse, re, sys
from .nesting import nest
from . import io, order, spd

def _safe(s):
    return re.sub(r"[^A-Za-z0-9_-]+", "_", s).strip("_") or "mat"

def main(argv=None):
    a = argparse.ArgumentParser(prog="markernest", description="Garment marker nesting (DXF, SPD, order JSON)")
    a.add_argument("input", nargs="?", help="a .dxf or .spd file")
    a.add_argument("--order", help="size-run JSON order file")
    a.add_argument("--demo", action="store_true")
    a.add_argument("--width", type=float, help="usable fabric width in mm")
    a.add_argument("--sizes", help='sizes and garment quantity, e.g. "S:2,M:3,L:2" (for .spd)')
    a.add_argument("--qty", type=int, default=1)
    a.add_argument("--spacing", type=float, default=3.0)
    a.add_argument("--margin", type=float, default=0.0)
    a.add_argument("--rot", default="0,180", help="rotations for pieces WITHOUT a grain line")
    a.add_argument("--flip", action="store_true", help="inactive: automatic nesting never mirrors pieces")
    a.add_argument("--oneway", action="store_true", help="one-way fabric (nap)")
    a.add_argument("--ignore-grain", action="store_true")
    a.add_argument("--grain-tol", type=float, default=0.0)
    a.add_argument("--notch-len", type=float, default=6.0)
    a.add_argument("--text-height", type=float, default=10.0)
    a.add_argument("--layer")
    a.add_argument("--material", help="(.spd) nest only this material")
    a.add_argument("--spd-unit", default="mm", choices=["mm", "cm", "in", "m"], help="unit of the coordinates inside the .spd")
    a.add_argument("--spd-lines", default="internal", help="line types to keep as internal marks, e.g. internal,curve")
    a.add_argument("--no-smooth", action="store_true", help="(.spd) treat curve points as straight vertices")
    a.add_argument("--show-seam", action="store_true", help="draw the sewing line too")
    a.add_argument("--info", action="store_true", help="(.spd) print project summary and exit")
    a.add_argument("--out", default="marker")
    n = a.parse_args(argv)

    if n.info and n.input and spd.is_spd(n.input):
        i = spd.read_info(n.input)
        print(f"Project: {i['name']} | unit label: {i['unit']} | sizes: {', '.join(i['sizes'])} | materials: {', '.join(i['materials'])}")
        for p in i["pieces"]:
            print(f"  {p['name']}: {p['w']:.0f} x {p['h']:.0f} | SA {p['sa']} | copies/garment {sum(c[1] for c in p['copies'])} "
                  f"| notches {p['notches']} drills {p['drills']} internal-lines {p['internal']} | material {p['material']}"
                  f"{' | AUXILIARY' if p['aux'] else ''}{' | fold' if p['fold'] else ''}")
        return

    rots = tuple(float(r) for r in n.rot.split(","))
    width, spacing, margin = n.width, n.spacing, n.margin
    mode = "none" if n.ignore_grain else ("oneway" if n.oneway else "bi")
    tol, nl, th = n.grain_tol, n.notch_len, n.text_height
    spd_opts = {"unit": n.spd_unit, "smooth": not n.no_smooth, "line_types": tuple(n.spd_lines.split(",")),
                "seam_line": n.show_seam}
    if n.order:
        d, sizes = order.load_order(n.order)
        width = width or d.get("width"); spacing = d.get("spacing", spacing); margin = d.get("margin", margin)
        rots = tuple(d.get("rotations", rots)); tol = d.get("grain_tol", tol)
        nl = d.get("notch_len", nl); th = d.get("text_height", th)
        if not n.oneway and not n.ignore_grain:
            mode = d.get("fabric", mode)
    elif n.demo:
        sizes = [{"size": "M", "qty": n.qty}]
    elif n.input and spd.is_spd(n.input):
        if n.sizes:
            sizes = [{"size": s.split(":")[0].strip(), "file": n.input, "qty": int(s.split(":")[1]) if ":" in s else 1}
                     for s in n.sizes.split(",") if s.strip()]
        else:
            sizes = [{"size": s, "file": n.input, "qty": n.qty} for s in spd.read_info(n.input)["sizes"]]
    elif n.input:
        sizes = [{"size": "X", "file": n.input, "qty": n.qty}]
    else:
        sys.exit("Give a .dxf/.spd file, --order file, or --demo")
    if not width: sys.exit("--width required (mm)")
    pcs = order.build_pieces(sizes, rots, n.layer, n.flip, demo=n.demo, grain_mode=mode, grain_tol=tol, spd_opts=spd_opts)
    if n.material:
        pcs = [p for p in pcs if p.material == n.material]
    if not pcs:
        sys.exit("No pieces to nest.")
    mats = sorted({p.material for p in pcs})
    for m in mats:
        group = [p for p in pcs if p.material == m]
        out = n.out if len(mats) == 1 else f"{n.out}_{_safe(m)}"
        r = nest(group, width, spacing, margin)
        io.write_dxf(r, out + ".dxf", nl, th); io.write_svg(r, out + ".svg", nl, th)
        print(f"[{m or 'all'}] Placed {len(r.placements)} | length {r.length:.1f} mm | width {r.width:.1f} | "
              f"efficiency {r.efficiency:.1f}% | fabric: {mode} -> {out}.dxf/.svg")
        if r.unplaced: print("UNPLACED:", r.unplaced)

if __name__ == "__main__":
    main()
