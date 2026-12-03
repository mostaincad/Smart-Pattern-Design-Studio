import os
import ezdxf

ROOT = r"C:\Users\Mostain\Desktop\markernest\sample_order"

for fn in sorted(os.listdir(ROOT)):
    if not fn.lower().endswith(".dxf"):
        continue

    doc = ezdxf.readfile(os.path.join(ROOT, fn))
    msp = doc.modelspace()

    print("\n==========", fn, "==========")

    for i, e in enumerate(msp):
        typ = e.dxftype()
        layer = e.dxf.layer
        details = []

        if typ == "LWPOLYLINE":
            details.append(f"closed={e.closed}")
            details.append(f"vertices={len(e)}")
            bulges = [v[4] for v in e]
            details.append(f"nonzero_bulges={sum(abs(b)>1e-9 for b in bulges)}")

        elif typ == "POLYLINE":
            details.append(f"closed={e.is_closed}")
            details.append(f"vertices={len(e.vertices)}")

        elif typ in ("CIRCLE", "ARC"):
            details.append(f"center={e.dxf.center}")
            details.append(f"radius={e.dxf.radius}")

        elif typ == "INSERT":
            details.append(f"block={e.dxf.name}")

        elif typ == "SPLINE":
            details.append(f"closed={e.closed}")
            details.append(f"control_points={len(e.control_points)}")

        print(
            f"{i+1:03d} | {typ:12s} | layer={layer:15s} | "
            + " | ".join(details)
        )

print("\n=== FULL ENTITY AUDIT COMPLETE ===")
