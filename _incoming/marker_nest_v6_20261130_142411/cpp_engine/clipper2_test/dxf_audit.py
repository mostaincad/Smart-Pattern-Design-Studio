import os
import math
import ezdxf
from ezdxf.path import make_path
from shapely.geometry import Polygon

ROOT = r"C:\Users\Mostain\Desktop\markernest\sample_order"

print("\n=== MARKERNEST REAL DXF GEOMETRY AUDIT ===")

files = [
    os.path.join(ROOT, f)
    for f in os.listdir(ROOT)
    if f.lower().endswith(".dxf")
]

if not files:
    raise SystemExit("FAIL: No DXF files found.")

for filename in sorted(files):
    print("\n----------------------------------------")
    print("DXF:", os.path.basename(filename))

    doc = ezdxf.readfile(filename)
    msp = doc.modelspace()

    counts = {}
    loops = []

    for entity in msp:
        typ = entity.dxftype()
        counts[typ] = counts.get(typ, 0) + 1

        try:
            if typ == "CIRCLE":
                center = entity.dxf.center
                radius = entity.dxf.radius
                coords = [
                    (
                        center.x + radius * math.cos(2 * math.pi * i / 128),
                        center.y + radius * math.sin(2 * math.pi * i / 128)
                    )
                    for i in range(128)
                ]
                poly = Polygon(coords)
                loops.append((entity.dxf.layer, typ, poly))
                continue

            if typ == "LWPOLYLINE":
                closed = entity.closed
            elif typ == "POLYLINE":
                closed = entity.is_closed
            else:
                continue

            if not closed:
                continue

            path = make_path(entity)
            points = list(path.flattening(distance=0.05, segments=8))
            coords = [(p.x, p.y) for p in points]

            if len(coords) < 4:
                continue

            poly = Polygon(coords)

            if poly.is_empty or poly.area <= 0:
                continue

            loops.append((entity.dxf.layer, typ, poly))

        except Exception as exc:
            print("[WARNING] Entity skipped:", typ, str(exc))

    print("Entity counts:", counts)
    print("Closed geometry loops:", len(loops))

    for i, (layer, typ, poly) in enumerate(loops):
        parent_candidates = []

        for j, (other_layer, other_type, other) in enumerate(loops):
            if i == j:
                continue

            if other.area <= poly.area:
                continue

            if other.contains(poly.representative_point()):
                if other.covers(poly):
                    parent_candidates.append((other.area, j))

        parent = min(parent_candidates) if parent_candidates else None

        print(
            f"LOOP {i+1}: layer={layer}, type={typ}, "
            f"area={poly.area:.3f}, "
            f"bounds={tuple(round(v, 3) for v in poly.bounds)}, "
            f"valid={poly.is_valid}, "
            f"contained_by={(parent[1]+1) if parent else 'NONE'}"
        )

    print("NOTE: Containment is a candidate relationship,")
    print("not proof that a loop is a genuine fabric cutout.")

print("\n=== DXF AUDIT COMPLETE ===")
