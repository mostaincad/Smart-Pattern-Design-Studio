"""Gemini-style Magnetic Collision Drag, Multi-Select Group Move, Tray Click-to-Drop & Context Menu."""
import tkinter as tk
from tkinter import simpledialog, messagebox
from shapely.affinity import translate, rotate, scale
from shapely.prepared import prep
from .nesting import Placement, Result, _collides, _tight_slide, grain_angle, _map, _rotations_for

def _recompute_result(placements, fabric_width):
    if not placements:
        return Result(width=fabric_width)
    max_x = max(p.poly.bounds.__getitem__(2) for p in placements)
    area_sum = sum(p.poly.area for p in placements)
    eff = (area_sum / (max_x * fabric_width) * 100.0) if max_x > 1e-6 and fabric_width > 1e-6 else 0.0
    return Result(placements=placements, unplaced=list(), length=max_x, width=fabric_width, efficiency=eff)

def pack_placements_directional(placements, fabric_width, spacing=0.0, edge_margin=0.0, mode="float"):
    if not placements:
        return placements
    half = spacing * 0.5
    max_y_fab = fabric_width - edge_margin
    order = sorted(range(len(placements)), key=lambda i: (placements[i].poly.bounds.__getitem__(0), placements[i].poly.bounds.__getitem__(1)))
    if mode == "bottom":
        order = sorted(range(len(placements)), key=lambda i: (placements[i].poly.bounds.__getitem__(1), placements[i].poly.bounds.__getitem__(0)))

    new_pls = list(placements)
    placed_cols = list()
    for idx in order:
        pl = new_pls[idx]
        if getattr(pl, "locked", False):
            col = pl.poly.buffer(half, join_style=2, mitre_limit=2.0) if half > 0 else pl.poly
            placed_cols.append((col, prep(col), pl, None))
            continue
        col0 = pl.poly.buffer(half, join_style=2, mitre_limit=2.0) if half > 0 else pl.poly
        bx0, by0, bx1, by1 = col0.bounds
        col_norm = translate(col0, -bx0, -by0)
        ch = by1 - by0
        max_y = max(0.0, max_y_fab - edge_margin - ch)
        cur_x = max(0.0, bx0 - edge_margin)
        cur_y = max(0.0, min(max_y, by0 - edge_margin))

        dirs = ((-1.0, 0.0),) if mode == "left" else (((0.0, -1.0),) if mode == "bottom" else ((-1.0, 0.0), (0.0, -1.0), (-0.707, -0.707), (-0.707, 0.707)))
        nx, ny = cur_x, cur_y
        for dx, dy in dirs:
            step = 16.0
            while step >= 0.5:
                tx, ty = nx + dx * step, ny + dy * step
                if tx >= -1e-7 and ty >= -1e-7 and ty <= max_y + 1e-7 and not _collides(translate(col_norm, tx, ty), placed_cols):
                    nx, ny = tx, ty
                else:
                    step *= 0.5
        dx_move = (edge_margin + nx) - bx0
        dy_move = (edge_margin + ny) - by0
        moved_poly = translate(pl.poly, dx_move, dy_move)
        moved_aux = _map(pl.aux, lambda g: translate(g, dx_move, dy_move))
        updated = Placement(
            name=pl.name, poly=moved_poly, rotation=pl.rotation, aux=moved_aux,
            label=pl.label, flipped=pl.flipped, grain_mode=pl.grain_mode,
            size=pl.size, base=pl.base, locked=pl.locked
        )
        new_pls[idx] = updated
        col_final = translate(col_norm, nx, ny)
        placed_cols.append((col_final, prep(col_final), updated, None))
    return new_pls

def attach_interactive_suite(app):
    """Attach Gemini-style Magnetic Collision Drag, Multi-Select Group Move & Select Same Type/Size."""
    if getattr(app, "_gemini_drag_attached", False):
        return
    app._gemini_drag_attached = True
    app.multi_sel = set()

    def _apply_updated_placements(new_pls, msg=""):
        app.result = _recompute_result(new_pls, app.width_mm)
        app.refresh_all()
        _highlight_multi_sel()
        if msg:
            app.st["sel"].config(text=msg)

    def _highlight_multi_sel():
        app.canvas.delete("multi_hl")
        if not getattr(app, "result", None) or len(app.multi_sel) <= 1:
            return
        ox, oy = app.origin
        z = app.zoom
        W = app.width_mm
        for idx in app.multi_sel:
            if 0 <= idx < len(app.result.placements):
                pts = [v for x, y in app.result.placements[idx].poly.exterior.coords for v in (ox + x * z, oy + (W - y) * z)]
                app.canvas.create_polygon(pts, fill="", outline="#d01010", width=2, tags="multi_hl")

    drag_state = {"active_indices": list(), "start_cx": 0.0, "start_cy": 0.0, "cur_dx_mm": 0.0, "cur_dy_mm": 0.0, "moved": False, "marquee": None}

    def _on_canvas_press(ev):
        if getattr(app, "running", False) or getattr(app, "measure_active", False) or not getattr(app, "result", None):
            return
        items = app.canvas.find_withtag("current")
        idx_found = None
        if items:
            for t in app.canvas.gettags(items.__getitem__(0)):
                if t.startswith("pc") and t[2:].isdigit():
                    idx_found = int(t[2:])
                    break

        cx = app.canvas.canvasx(ev.x)
        cy = app.canvas.canvasy(ev.y)

        if idx_found is None or not (0 <= idx_found < len(app.result.placements)):
            app.multi_sel.clear()
            app.canvas.delete("multi_hl")
            drag_state["active_indices"] = list()
            drag_state["marquee"] = (cx, cy)
            return

        ctrl_held = bool(ev.state & 0x0004)
        if ctrl_held:
            if idx_found in app.multi_sel:
                app.multi_sel.remove(idx_found)
            else:
                app.multi_sel.add(idx_found)
        elif idx_found not in app.multi_sel:
            app.multi_sel = {idx_found}

        app.sel = idx_found
        app.on_piece_click(ev)
        _highlight_multi_sel()

        unlocked = [i for i in sorted(app.multi_sel) if 0 <= i < len(app.result.placements) and not getattr(app.result.placements[i], "locked", False)]
        if not unlocked:
            return

        drag_state["active_indices"] = unlocked
        drag_state["start_cx"] = cx
        drag_state["start_cy"] = cy
        drag_state["cur_dx_mm"] = 0.0
        drag_state["cur_dy_mm"] = 0.0
        drag_state["moved"] = False
        drag_state["marquee"] = None
        return "break"

    def _on_canvas_drag(ev):
        if getattr(app, "measure_active", False) or not getattr(app, "result", None):
            return
        cx = app.canvas.canvasx(ev.x)
        cy = app.canvas.canvasy(ev.y)

        if drag_state["marquee"] is not None:
            mx0, my0 = drag_state["marquee"]
            app.canvas.delete("marquee_box")
            app.canvas.create_rectangle(mx0, my0, cx, cy, outline="#003a8c", dash=(3, 2), tags="marquee_box")
            return "break"

        active = drag_state["active_indices"]
        if not active:
            return
        z = max(app.zoom, 1e-6)
        raw_dx_mm = (cx - drag_state["start_cx"]) / z
        raw_dy_mm = -(cy - drag_state["start_cy"]) / z
        if abs(raw_dx_mm) > 0.5 or abs(raw_dy_mm) > 0.5:
            drag_state["moved"] = True

        mg = float(app.v["margin"].get() or 0.0)
        sp = float(app.v["spacing"].get() or 0.0)
        half = sp * 0.5
        active_set = set(active)

        others = list()
        for j, op in enumerate(app.result.placements):
            if j in active_set:
                continue
            oc = op.poly.buffer(half, join_style=2, mitre_limit=2.0) if half > 0 else op.poly
            others.append((oc, prep(oc), op, None))

        min_x_grp = min(app.result.placements[i].poly.bounds.__getitem__(0) for i in active)
        min_y_grp = min(app.result.placements[i].poly.bounds.__getitem__(1) for i in active)
        max_y_grp = max(app.result.placements[i].poly.bounds.__getitem__(3) for i in active)
        cand_dx = max(mg - min_x_grp, raw_dx_mm)
        cand_dy = max(mg - min_y_grp, min((app.width_mm - mg) - max_y_grp, raw_dy_mm))

        def _grp_valid(tx, ty):
            for i in active:
                p_sh = translate(app.result.placements[i].poly, tx, ty)
                p_col = p_sh.buffer(half, join_style=2, mitre_limit=2.0) if half > 0 else p_sh
                if _collides(p_col, others):
                    return False
            return True

        best_dx, best_dy = drag_state["cur_dx_mm"], drag_state["cur_dy_mm"]
        if _grp_valid(cand_dx, cand_dy):
            best_dx, best_dy = cand_dx, cand_dy
        else:
            lo, hi = 0.0, 1.0
            for _ in range(8):
                mid = (lo + hi) * 0.5
                tx = best_dx + (cand_dx - best_dx) * mid
                ty = best_dy + (cand_dy - best_dy) * mid
                if _grp_valid(tx, ty):
                    lo = mid
                else:
                    hi = mid
            best_dx = best_dx + (cand_dx - best_dx) * lo
            best_dy = best_dy + (cand_dy - best_dy) * lo
            if _grp_valid(cand_dx, best_dy):
                best_dx = cand_dx
            elif _grp_valid(best_dx, cand_dy):
                best_dy = cand_dy

        step_canvas_x = (best_dx - drag_state["cur_dx_mm"]) * z
        step_canvas_y = -(best_dy - drag_state["cur_dy_mm"]) * z
        if abs(step_canvas_x) > 1e-4 or abs(step_canvas_y) > 1e-4:
            for i in active:
                app.canvas.move(f"pc{i}", step_canvas_x, step_canvas_y)
            app.canvas.move("multi_hl", step_canvas_x, step_canvas_y)
            app.canvas.delete("meas")
            drag_state["cur_dx_mm"] = best_dx
            drag_state["cur_dy_mm"] = best_dy
        return "break"

    def _on_canvas_release(ev):
        if drag_state["marquee"] is not None:
            mx0, my0 = drag_state["marquee"]
            mx1, my1 = app.canvas.canvasx(ev.x), app.canvas.canvasy(ev.y)
            app.canvas.delete("marquee_box")
            drag_state["marquee"] = None
            if abs(mx1 - mx0) > 6 and abs(my1 - my0) > 6 and getattr(app, "result", None):
                ox, oy = app.origin
                z = max(app.zoom, 1e-6)
                W = app.width_mm
                wx0, wx1 = sorted([(mx0 - ox) / z, (mx1 - ox) / z])
                wy0, wy1 = sorted([W - (my0 - oy) / z, W - (my1 - oy) / z])
                from shapely.geometry import box
                sel_box = box(wx0, wy0, wx1, wy1)
                app.multi_sel = {i for i, pl in enumerate(app.result.placements) if sel_box.intersects(pl.poly)}
                if app.multi_sel:
                    app.sel = min(app.multi_sel)
                    _highlight_multi_sel()
                    app.st["sel"].config(text=f"Selected {len(app.multi_sel)} pieces (Drag any to move group)")
            return "break"

        active = drag_state["active_indices"]
        drag_state["active_indices"] = list()
        if not active or not drag_state["moved"] or not getattr(app, "result", None):
            return

        sdx, sdy = drag_state["cur_dx_mm"], drag_state["cur_dy_mm"]
        pls = list(app.result.placements)
        for i in active:
            pl = pls[i]
            pls[i] = Placement(
                name=pl.name, poly=translate(pl.poly, sdx, sdy), rotation=pl.rotation,
                aux=_map(pl.aux, lambda g: translate(g, sdx, sdy)), label=pl.label,
                flipped=pl.flipped, grain_mode=pl.grain_mode, size=pl.size, base=pl.base, locked=pl.locked
            )
        _apply_updated_placements(pls, f"Moved {len(active)} piece(s)")
        return "break"

    app.canvas.bind("<ButtonPress-1>", _on_canvas_press)
    app.canvas.bind("<B1-Motion>", _on_canvas_drag)
    app.canvas.bind("<ButtonRelease-1>", _on_canvas_release)

    def _select_by(mode):
        idx = getattr(app, "sel", None)
        if idx is None or not app.result or not (0 <= idx < len(app.result.placements)):
            return
        ref = app.result.placements[idx]
        if mode == "same_type":
            app.multi_sel = {i for i, p in enumerate(app.result.placements) if (p.base or p.name) == (ref.base or ref.name)}
        elif mode == "same_size":
            app.multi_sel = {i for i, p in enumerate(app.result.placements) if p.size == ref.size}
        elif mode == "all":
            app.multi_sel = set(range(len(app.result.placements)))
        _highlight_multi_sel()
        app.st["sel"].config(text=f"Selected {len(app.multi_sel)} pieces (Drag to move group or press Delete)")

    def _transform_selected(kind):
        targets = sorted(app.multi_sel) if getattr(app, "multi_sel", None) else ([app.sel] if getattr(app, "sel", None) is not None else list())
        if not targets or not app.result:
            return
        pls = list(app.result.placements)
        if kind == "delete":
            for idx in reversed(targets):
                if 0 <= idx < len(pls):
                    pls.pop(idx)
            app.sel = None
            app.multi_sel.clear()
            _apply_updated_placements(pls, f"Deleted {len(targets)} piece(s)")
            return

        for idx in targets:
            if not (0 <= idx < len(pls)):
                continue
            pl = pls[idx]
            c = pl.poly.centroid
            o = (c.x, c.y)
            if kind == "flip_x":
                pls[idx] = Placement(pl.name, scale(pl.poly, -1, 1, origin=o), pl.rotation, _map(pl.aux, lambda g: scale(g, -1, 1, origin=o)), pl.label, not pl.flipped, pl.grain_mode, pl.size, pl.base, pl.locked)
            elif kind == "flip_y":
                pls[idx] = Placement(pl.name, scale(pl.poly, 1, -1, origin=o), pl.rotation, _map(pl.aux, lambda g: scale(g, 1, -1, origin=o)), pl.label, not pl.flipped, pl.grain_mode, pl.size, pl.base, pl.locked)
            elif kind in ("rot_90", "rot_180"):
                ang = 90.0 if kind == "rot_90" else 180.0
                pls[idx] = Placement(pl.name, rotate(pl.poly, ang, origin=o), (pl.rotation + ang) % 360.0, _map(pl.aux, lambda g: rotate(g, ang, origin=o)), pl.label, pl.flipped, pl.grain_mode, pl.size, pl.base, pl.locked)
            elif kind == "align_grain":
                g = pl.aux.get("grain")
                if g is not None and not g.is_empty:
                    ang = -grain_angle(g)
                    pls[idx] = Placement(pl.name, rotate(pl.poly, ang, origin=o), (pl.rotation + ang) % 360.0, _map(pl.aux, lambda gm: rotate(gm, ang, origin=o)), pl.label, pl.flipped, pl.grain_mode, pl.size, pl.base, pl.locked)
            elif kind == "toggle_lock":
                pls[idx] = Placement(pl.name, pl.poly, pl.rotation, pl.aux, pl.label, pl.flipped, pl.grain_mode, pl.size, pl.base, not pl.locked)
        _apply_updated_placements(pls, f"Updated {len(targets)} piece(s)")

    def _run_pack(mode):
        if not app.result or not app.result.placements:
            return
        sp = float(app.v["spacing"].get() or 0.0)
        mg = float(app.v["margin"].get() or 0.0)
        new_pls = pack_placements_directional(app.result.placements, app.width_mm, spacing=sp, edge_margin=mg, mode=mode)
        _apply_updated_placements(new_pls, f"Packed ({mode.upper()}) | Length: {app.fmt(app.result.length)}")

    ctx = tk.Menu(app, tearoff=0)
    sel_m = tk.Menu(ctx, tearoff=0)
    sel_m.add_command(label="Select all pieces of this type", command=lambda: _select_by("same_type"))
    sel_m.add_command(label="Select all pieces of this size", command=lambda: _select_by("same_size"))
    sel_m.add_command(label="Select all placed pieces", command=lambda: _select_by("all"))
    ctx.add_cascade(label="Select", menu=sel_m)
    ctx.add_separator()
    ctx.add_command(label="Flip Horizontal (X)", command=lambda: _transform_selected("flip_x"))
    ctx.add_command(label="Flip Vertical (Y)", command=lambda: _transform_selected("flip_y"))
    ctx.add_separator()
    ctx.add_command(label="Rotate +90°", command=lambda: _transform_selected("rot_90"))
    ctx.add_command(label="Rotate 180°", command=lambda: _transform_selected("rot_180"))
    ctx.add_command(label="Align to Grain Axis", command=lambda: _transform_selected("align_grain"))
    ctx.add_separator()
    ctx.add_command(label="Lock / Unlock Selected", command=lambda: _transform_selected("toggle_lock"))
    ctx.add_separator()
    ctx.add_command(label="Pack All Left", command=lambda: _run_pack("left"))
    ctx.add_command(label="Pack All Bottom", command=lambda: _run_pack("bottom"))
    ctx.add_command(label="Float Compact", command=lambda: _run_pack("float"))
    ctx.add_separator()
    ctx.add_command(label="Delete Selected", command=lambda: _transform_selected("delete"))

    def _on_right_click(ev):
        app.canvas.focus_set()
        items = app.canvas.find_withtag("current")
        if items:
            tags = app.canvas.gettags(items.__getitem__(0))
            for t in tags:
                if t.startswith("pc") and t[2:].isdigit():
                    idx_r = int(t[2:])
                    app.sel = idx_r
                    if idx_r not in app.multi_sel:
                        app.multi_sel = {idx_r}
                    _highlight_multi_sel()
                    break
        ctx.tk_popup(ev.x_root, ev.y_root)

    app.canvas.bind("<Button-3>", _on_right_click)
