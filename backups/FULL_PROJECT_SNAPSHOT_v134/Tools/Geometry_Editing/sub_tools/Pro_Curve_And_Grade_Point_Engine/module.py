import math

def interpolate_curve_points_grading(piece, size_names: list) -> int:
    """Smoothly distribute grading (dX, dY) along intermediate Curve Points between Main/Grade Points by arc-length."""
    pts = list(getattr(piece, "points", list()))
    n = len(pts)
    if n < 3 or not size_names:
        return 0

    main_indices = [i for i, pt in enumerate(pts) if getattr(pt, "is_grade_point", False) or getattr(pt, "point_type", "corner") != "curve"]
    if len(main_indices) < 2:
        return 0

    updated_curves = 0
    m = len(main_indices)
    for k in range(m):
        i_start = main_indices[k]
        i_end = main_indices[(k + 1) % m]
        span = list()
        cur = i_start
        while True:
            span.append(cur)
            if cur == i_end:
                break
            cur = (cur + 1) % n
        if len(span) <= 2:
            continue

        cum_dist = list((0.0,))
        for s_i in range(1, len(span)):
            pa, pb = pts[span[s_i - 1]], pts[span[s_i]]
            cum_dist.append(cum_dist[-1] + math.hypot(pb.x - pa.x, pb.y - pa.y))
        total_len = cum_dist[-1]
        if total_len <= 1e-6:
            continue

        pt_a, pt_b = pts[i_start], pts[i_end]
        gd_a = getattr(pt_a, "x9_grade", None)
        gd_b = getattr(pt_b, "x9_grade", None)
        if not isinstance(gd_a, dict) or not isinstance(gd_b, dict):
            continue

        for s_i in range(1, len(span) - 1):
            mid_idx = span[s_i]
            mid_pt = pts[mid_idx]
            if getattr(mid_pt, "is_grade_point", False):
                continue
            t = cum_dist[s_i] / total_len
            if not isinstance(getattr(mid_pt, "x9_grade", None), dict):
                mid_pt.x9_grade = dict()
            for sz in size_names:
                va = gd_a.get(sz, list((0.0, 0.0)))
                vb = gd_b.get(sz, list((0.0, 0.0)))
                dxa = float(va.__getitem__(0)) if isinstance(va, (list, tuple)) and len(va) >= 2 else 0.0
                dya = float(va.__getitem__(1)) if isinstance(va, (list, tuple)) and len(va) >= 2 else 0.0
                dxb = float(vb.__getitem__(0)) if isinstance(vb, (list, tuple)) and len(vb) >= 2 else 0.0
                dyb = float(vb.__getitem__(1)) if isinstance(vb, (list, tuple)) and len(vb) >= 2 else 0.0
                mid_pt.x9_grade[sz] = list((round(dxa + t * (dxb - dxa), 3), round(dya + t * (dyb - dya), 3)))
            updated_curves += 1
    return updated_curves

def attach_pro_curve_and_grade_point_engine(main_win):
    """Synchronize smooth curve-point grading interpolation across canvas renders."""
    orig_render = main_win.canvas.render_project

    def _clean_curve_grade_render(project):
        ss = getattr(project, "x9_size_set", None)
        sizes = ss.get("sizes", list()) if isinstance(ss, dict) else list()
        if sizes:
            for pc in getattr(project, "pieces", list()):
                interpolate_curve_points_grading(pc, sizes)
        return orig_render(project)

    main_win.canvas.render_project = _clean_curve_grade_render
