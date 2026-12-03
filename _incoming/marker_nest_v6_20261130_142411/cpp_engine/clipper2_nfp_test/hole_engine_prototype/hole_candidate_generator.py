from shapely.geometry import Polygon, MultiPolygon

def generate_hole_candidates(
    col_norm, col_w, col_h, max_y, placed, cur_len,
    grid_step=2.0
):
    """
    Generate candidate translations from genuine interior rings.
    Final collision and fabric-boundary validation remains
    the responsibility of the existing nesting engine.
    """
    bx0, by0, bx1, by1 = col_norm.bounds

    xs = set()
    ys = set()

    def add_x(value):
        xs.add(round(float(value) - bx0, 6))

    def add_y(value):
        ys.add(round(float(value) - by0, 6))

    for entry in placed:
        poly = entry[0]

        if poly is None or poly.is_empty:
            continue

        polygons = (
            [poly] if poly.geom_type == "Polygon"
            else list(poly.geoms)
            if poly.geom_type == "MultiPolygon"
            else []
        )

        for polygon in polygons:
            for ring in polygon.interiors:
                hole = Polygon(ring)

                if hole.is_empty or not hole.is_valid:
                    continue

                hx0, hy0, hx1, hy1 = hole.bounds

                if col_w > hx1 - hx0 + 1e-7:
                    continue
                if col_h > hy1 - hy0 + 1e-7:
                    continue

                # Hole bounding-box aligned positions
                add_x(hx0)
                add_x(hx1 - col_w)
                add_x((hx0 + hx1 - col_w) / 2)

                add_y(hy0)
                add_y(hy1 - col_h)
                add_y((hy0 + hy1 - col_h) / 2)

                # Hole vertex and edge coordinates
                coords = list(ring.coords)

                for vx, vy in coords:
                    add_x(vx)
                    add_x(vx - col_w)
                    add_y(vy)
                    add_y(vy - col_h)

                # Interior grid candidates
                step = max(1.0, float(grid_step))

                x = hx0
                while x + col_w <= hx1 + 1e-7:
                    add_x(x)
                    x += step

                y = hy0
                while y + col_h <= hy1 + 1e-7:
                    add_y(y)
                    y += step

    candidates = []

    for x in xs:
        for y in ys:
            if x < -1e-7 or y < -1e-7:
                continue
            if y + col_h > max_y + 1e-7:
                continue

            candidates.append((x, y))

    return candidates
