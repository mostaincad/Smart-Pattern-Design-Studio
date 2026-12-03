"""Complete Industrial CAD View Menu, Overlays, Seam/Sewing Lines, 2-Click Measure Tool (cm) & cm/cm² Piece Info Card."""
import math
import tkinter as tk
from . import io

VIEW_TOGGLES = (
    ("cartridge", "Show/Hide cartridge", True),
    ("piece_size", "Show/Hide piece size", True),
    ("piece_name", "Show/Hide piece name", True),
    ("piece_desc", "Show/Hide piece description", False),
    ("grain", "Show/Hide grain axis", True),
    ("internal_text", "Show/Hide internal text", True),
    ("notch", "Show/Hide notches", True),
    ("drill", "Show/Hide internal points", True),
    ("matching_pts", "Show/Hide matching points", False),
    ("attached_pcs", "Show/Hide attached pieces", True),
    ("internal", "Show/Hide internal lines", True),
    ("seam", "Show/Hide sewing lines", True),
    ("gap", "Show/Hide gap", False),
)

def init_view_state(app):
    """Initialize all industrial View toggles, tray modes, custom views, 2-click Measure Tool & cm Info Card."""
    for key, _, default_val in VIEW_TOGGLES:
        if key not in app.show:
            app.show[key] = tk.BooleanVar(value=default_val)
    app.show["labels"] = app.show["piece_name"]
    app.show["all_internal"] = tk.BooleanVar(value=True)
    app.show["artworks"] = tk.BooleanVar(value=False)
    app.show["fabric_prints"] = tk.BooleanVar(value=False)
    app.show["regions"] = tk.BooleanVar(value=False)
    app.show["rulers"] = tk.BooleanVar(value=True)
    app.show["aux_grid"] = tk.BooleanVar(value=False)
    app.show["wrap_toolbar"] = tk.BooleanVar(value=False)
    app.tray_mode = tk.StringVar(value="instance_type")
    app.custom_views = {1: None, 2: None}

    # 2-Click Measure Tool state (`Measured distance: XX.XX cm` + `M` key snap)
    app.measure_active = False
    app.measure_snap_all = False
    app.measure_pts_mm = list()
    app.measure_hover_mm = None

    # Bottom-left `Measured distance: ... cm` badge on status bar
    if "placed" in getattr(app, "st", {}) and "meas_dist" not in app.st:
        sb = app.st["placed"].master
        lbl_md = tk.Label(sb, text="Measured distance: 0.00 cm", bd=1, relief="sunken", anchor="w", padx=6, font=("Segoe UI", 8))
        lbl_md.pack(side="left", padx=1, pady=1, fill="y", before=app.st["placed"])
        app.st["meas_dist"] = lbl_md

    # Floating Bottom-Right Selected Piece Info Card (always in cm & cm² as in `image_hH6u5n.png`)
    if getattr(app, "info_card_lbl", None) is None:
        app.info_card = tk.Frame(app, bg="#f8f9fa", bd=1, relief="solid", padx=8, pady=5)
        app.info_card_lbl = tk.Label(
            app.info_card, text="", bg="#f8f9fa", fg="#111111",
            justify="left", anchor="w", font=("Segoe UI", 8)
        )
        app.info_card_lbl.pack(fill="both", expand=True)

def _snap_to_nearest_vertex(app, wx, wy, tol_mm=35.0):
    """Snap to nearest pattern polygon vertex, midpoint, or boundary edge point."""
    from shapely.geometry import Point
    from shapely.ops import nearest_points
    if not getattr(app, "result", None) or not app.result.placements:
        return wx, wy, False
    best_d = tol_mm
    best_pt = (wx, wy)
    snapped = False
    cursor_pt = Point(wx, wy)
    for pl in app.result.placements:
        bx0, by0, bx1, by1 = pl.poly.bounds
        if wx < bx0 - tol_mm or wx > bx1 + tol_mm or wy < by0 - tol_mm or wy > by1 + tol_mm:
            continue
        # 1. Exact polygon vertices & bounding corners (highest priority)
        cands = list(pl.poly.exterior.coords) + [(bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1)]
        for vx, vy in cands:
            d = math.hypot(vx - wx, vy - wy)
            if d <= best_d * 0.85:
                best_d = d
                best_pt = (vx, vy)
                snapped = True
        # 2. Nearest point on actual pattern exterior boundary curve/edge
        try:
            _, edge_pt = nearest_points(cursor_pt, pl.poly.exterior)
            d_e = math.hypot(edge_pt.x - wx, edge_pt.y - wy)
            if d_e < best_d:
                best_d = d_e
                best_pt = (edge_pt.x, edge_pt.y)
                snapped = True
        except Exception:
            pass
    return best_pt.__getitem__(0), best_pt.__getitem__(1), snapped

def toggle_measure_tool(app):
    """Activate or deactivate the 2-click Measure Tool (measurements always displayed in cm)."""
    app.measure_active = not getattr(app, "measure_active", False)
    app.measure_pts_mm = list()
    app.measure_hover_mm = None
    if app.measure_active:
        app.canvas.config(cursor="crosshair")
        app.st["sel"].config(text="Measure Tool: Click start point on marker (Press M to toggle vertex/max-point snap)")
    else:
        app.canvas.config(cursor="")
        app.canvas.delete("two_click_meas")
        app.st["sel"].config(text="Measure Tool closed")

def attach_measure_tool_events(app):
    """Bind 2-click measurement and `M` key snap without removing existing piece click/drag measurements."""
    def _c2w(ev):
        ox, oy = app.origin
        z = max(app.zoom, 1e-6)
        wx = (app.canvas.canvasx(ev.x) - ox) / z
        wy = app.width_mm - (app.canvas.canvasy(ev.y) - oy) / z
        tol = 45.0 if getattr(app, "measure_snap_all", False) else (22.0 / max(z, 0.05))
        wx, wy, sn = _snap_to_nearest_vertex(app, wx, wy, tol_mm=tol)
        app.measure_snapped = sn
        return wx, wy

    def _on_meas_click(ev):
        if not getattr(app, "measure_active", False):
            return
        wx, wy = _c2w(ev)
        if len(app.measure_pts_mm) >= 2:
            app.measure_pts_mm = [(wx, wy)]
        else:
            app.measure_pts_mm.append((wx, wy))
        if len(app.measure_pts_mm) == 2:
            p1, p2 = app.measure_pts_mm.__getitem__(0), app.measure_pts_mm.__getitem__(1)
            dist_cm = math.hypot(p2.__getitem__(0) - p1.__getitem__(0), p2.__getitem__(1) - p1.__getitem__(1)) / 10.0
            app.st["meas_dist"].config(text=f"Measured distance: {dist_cm:.2f} cm", fg="#003a8c", font=("Segoe UI", 8, "bold"))
            app.st["sel"].config(text=f"Measured distance: {dist_cm:.2f} cm (Click again for new measurement or Esc to exit)")
        draw_view_overlays(app)
        return "break"

    def _on_meas_move(ev):
        if not getattr(app, "measure_active", False):
            return
        wx, wy = _c2w(ev)
        app.measure_hover_mm = (wx, wy)
        if len(app.measure_pts_mm) == 1:
            p1 = app.measure_pts_mm.__getitem__(0)
            dist_cm = math.hypot(wx - p1.__getitem__(0), wy - p1.__getitem__(1)) / 10.0
            app.st["meas_dist"].config(text=f"Measured distance: {dist_cm:.2f} cm")
        draw_view_overlays(app)

    def _on_key_m(ev=None):
        app.measure_snap_all = not getattr(app, "measure_snap_all", False)
        state_txt = "ON (Snapping to all maximum & corner points)" if app.measure_snap_all else "OFF"
        app.st["sel"].config(text=f"Measure Snap Points (M): {state_txt}")
        draw_view_overlays(app)

    app.canvas.bind("<Button-1>", _on_meas_click, add="+")
    app.canvas.bind("<Motion>", _on_meas_move, add="+")
    app.bind("<m>", _on_key_m)
    app.bind("<M>", _on_key_m)
    app.bind("<Escape>", lambda e: toggle_measure_tool(app) if getattr(app, "measure_active", False) else None)

def build_industrial_view_menu(app, menubar):
    """Populate the complete industrial CAD `View` menu matching `image_TFrqrM.png`."""
    init_view_state(app)
    v = tk.Menu(menubar, tearoff=0)

    def _zoom_marker_length():
        if app.result and app.result.length > 1.0:
            cw = max(app.canvas.winfo_width(), 400)
            app.auto_fit = False
            app.zoom = max(0.01, min(5.0, (cw - 40) / app.result.length))
            app.draw_marker()
        else:
            app.fit_view()

    def _zoom_marker_width():
        app.fit_view()

    def _zoom_selected():
        idx = getattr(app, "sel", None)
        if idx is not None and app.result and 0 <= idx < len(app.result.placements):
            pl = app.result.placements[idx]
            minx, miny, maxx, maxy = pl.poly.bounds
            pw = max(10.0, maxx - minx)
            ph = max(10.0, maxy - miny)
            cw = max(app.canvas.winfo_width(), 300)
            ch = max(app.canvas.winfo_height(), 200)
            app.auto_fit = False
            app.zoom = max(0.02, min(5.0, min((cw - 80) / pw, (ch - 80) / ph)))
            app.draw_marker()
            ox, oy = app.origin
            cx = ox + minx * app.zoom
            total_w = max(cw, ox + (app.result.length if app.result else 1000.0) * app.zoom + 80)
            app.canvas.xview_moveto(max(0.0, min(1.0, (cx - 40) / total_w)))

    def _apply_tray_mode():
        if not app.show["cartridge"].get():
            app.tray_frame.pack_forget()
            return
        if not app.tray_frame.winfo_ismapped():
            app.tray_frame.pack(side="top", fill="x", before=app.canvas_frame if hasattr(app, "canvas_frame") else None)
        mode = app.tray_mode.get()
        h = 230 if mode in ("instance_type", "size_type") else 98
        app.tray.config(height=h)
        app.refresh_tray()

    def _toggle_all_internal():
        val = app.show["all_internal"].get()
        for k in ("grain", "internal_text", "notch", "drill", "matching_pts", "internal", "seam"):
            app.show[k].set(val)
        app.draw_marker()

    def _custom_view(slot, record=False):
        if record or app.custom_views.get(slot) is None:
            app.custom_views[slot] = (app.zoom, app.canvas.xview().__getitem__(0))
            app.st["sel"].config(text=f"Custom view {slot} recorded")
        else:
            z_saved, x_saved = app.custom_views[slot]
            app.auto_fit = False
            app.zoom = z_saved
            app.draw_marker()
            app.canvas.xview_moveto(x_saved)
            app.st["sel"].config(text=f"Restored Custom view {slot}")

    # 1. Zoom & View modes
    v.add_command(label="Zoom rectangle", command=lambda: app.zoom_by(1.35))
    v.add_command(label="Zoom marker length", accelerator="F4", command=_zoom_marker_length)
    v.add_command(label="Zoom marker width", accelerator="F5", command=_zoom_marker_width)
    v.add_command(label="Zoom selected pieces", accelerator="F6", command=_zoom_selected)
    v.add_separator()

    # 2. 4 Piece Tray Display Modes
    v.add_radiobutton(label="View pieces in instance/type table", variable=app.tray_mode, value="instance_type", command=_apply_tray_mode)
    v.add_radiobutton(label="View pieces in size/type table", variable=app.tray_mode, value="size_type", command=_apply_tray_mode)
    v.add_radiobutton(label="View pieces as piece collection", variable=app.tray_mode, value="collection", command=_apply_tray_mode)
    v.add_radiobutton(label="View pieces as pieces collection instance by instance", variable=app.tray_mode, value="collection_instance", command=_apply_tray_mode)
    v.add_separator()

    # 3. All Show / Hide Overlays
    for key, label, _ in VIEW_TOGGLES:
        cmd = _apply_tray_mode if key == "cartridge" else app.draw_marker
        v.add_checkbutton(label=label, variable=app.show[key], command=cmd)
    v.add_checkbutton(label="Show/Hide all internal elements", variable=app.show["all_internal"], command=_toggle_all_internal)
    v.add_separator()

    # 4. Custom Views 1 & 2 (`Ctrl pressed to record`)
    v.add_command(label="Custom view 1 (Restore)", command=lambda: _custom_view(1, record=False))
    v.add_command(label="Custom view 1 (Ctrl pressed to record)", command=lambda: _custom_view(1, record=True))
    v.add_command(label="Custom view 2 (Restore)", command=lambda: _custom_view(2, record=False))
    v.add_command(label="Custom view 2 (Ctrl pressed to record)", command=lambda: _custom_view(2, record=True))
    v.add_separator()

    # 5. Artworks, Fabric Prints, Regions, Rulers, Grids & Toolbar Wrap
    v.add_checkbutton(label="Show/Hide artworks", variable=app.show["artworks"], command=app.draw_marker)
    v.add_checkbutton(label="Show/Hide fabric prints", variable=app.show["fabric_prints"], command=app.draw_marker)
    v.add_checkbutton(label="Show/Hide regions", variable=app.show["regions"], command=app.draw_marker)
    v.add_checkbutton(label="Show/Hide rulers", accelerator="Ctrl+Alt+R", variable=app.show["rulers"], command=app.draw_marker)
    v.add_checkbutton(label="Show/Hide auxiliary grids", accelerator="Ctrl+G", variable=app.show["aux_grid"], command=app.draw_marker)
    v.add_checkbutton(label="Wrap the main toolbar", variable=app.show["wrap_toolbar"], command=app.draw_marker)
    v.add_separator()
    v.add_command(label="Measure Tool (2-Click in cm)", accelerator="M (Snap)", command=lambda: toggle_measure_tool(app))
    v.add_checkbutton(label="Nesting results panel", variable=app.show_panel, command=app.toggle_panel)

    # Accelerators
    app.bind("<F4>", lambda e: _zoom_marker_length())
    app.bind("<F6>", lambda e: _zoom_selected())
    app.bind("<Control-Alt-r>", lambda e: (app.show["rulers"].set(not app.show["rulers"].get()), app.draw_marker()))
    app.bind("<Control-g>", lambda e: (app.show["aux_grid"].set(not app.show["aux_grid"].get()), app.draw_marker()))

    menubar.add_cascade(label="View", menu=v)

def draw_view_overlays(app):
    """Render Seam Allowance / Sewing lines, Internal Text, Matching Points, Grids, Rulers, 2-Click Measure Tool (cm) & Bottom-Right cm/cm² Info Card."""
    c = app.canvas
    if not getattr(app, '_meas_bound', False):
        app._meas_bound = True
        attach_measure_tool_events(app)
        from markernest.interactive_tools import attach_interactive_suite
        attach_interactive_suite(app)
    c.delete("view_overlay")
    c.delete("two_click_meas")
    ox, oy = app.origin
    z = app.zoom
    W = app.width_mm
    r = app.result
    L = max(r.length if (r and r.length > 0) else 2500.0, 2500.0)
    u = app.unit.get()
    k = app.umm()

    # 1. Auxiliary Grid (`Ctrl+G`)
    if app.show.get("aux_grid") and app.show["aux_grid"].get():
        step_mm = 100.0
        gx = 0.0
        while gx <= L:
            cx = ox + gx * z
            c.create_line(cx, oy, cx, oy + W * z, fill="#e2e8f0", dash=(2, 3), tags="view_overlay")
            gx += step_mm
        gy = 0.0
        while gy <= W:
            cy = oy + (W - gy) * z
            c.create_line(ox, cy, ox + L * z, cy, fill="#e2e8f0", dash=(2, 3), tags="view_overlay")
            gy += step_mm

    # 2. Fabric Prints / Regions
    if app.show.get("fabric_prints") and app.show["fabric_prints"].get():
        gy = 50.0
        while gy < W:
            cy = oy + (W - gy) * z
            c.create_line(ox, cy, ox + L * z, cy, fill="#dbeafe", width=1, tags="view_overlay")
            gy += 50.0

    # 3. Piece-level overlays (Seam Allowance / Sewing lines, Internal Text, Matching Points, Description)
    if r and r.placements:
        show_seam = app.show.get("seam") and app.show["seam"].get()
        show_itext = app.show.get("internal_text") and app.show["internal_text"].get()
        show_mpts = app.show.get("matching_pts") and app.show["matching_pts"].get()
        show_desc = app.show.get("piece_desc") and app.show["piece_desc"].get()

        for i, pl in enumerate(r.placements):
            # Sewing line / Seam allowance inner contour when `Show/Hide sewing lines` is ON
            if show_seam:
                if pl.aux.get("seam") is None:
                    try:
                        in_poly = pl.poly.buffer(-8.0, join_style=2)
                        if not in_poly.is_empty and in_poly.geom_type == "Polygon":
                            spts = [v for x, y in in_poly.exterior.coords for v in (ox + x * z, oy + (W - y) * z)]
                            c.create_polygon(spts, fill="", outline="#595959", dash=(3, 2), tags="view_overlay")
                    except Exception:
                        pass

            # Internal dimension text (`Body length / Chest width` in cm) when `Show/Hide internal text` is ON
            if show_itext and z >= 0.14:
                bx0, by0, bx1, by1 = pl.poly.bounds
                w_cm = (bx1 - bx0) / 10.0
                h_cm = (by1 - by0) / 10.0
                if w_cm >= 25.0 and h_cm >= 25.0:
                    cx_p = ox + ((bx0 + bx1) * 0.5) * z
                    cy_p = oy + (W - (by0 + by1) * 0.5 + 14.0) * z
                    c.create_text(cx_p, cy_p, text=f"L:{w_cm:.1f} W:{h_cm:.1f} cm", fill="#475569", font=("Segoe UI", 7), tags="view_overlay")

            # Matching points (`Show/Hide matching points`)
            if show_mpts:
                for n_pt in io._parts(pl.aux.get("notch")):
                    nx, ny = ox + n_pt.x * z, oy + (W - n_pt.y) * z
                    c.create_oval(nx - 3, ny - 3, nx + 3, ny + 3, fill="#ff4d4f", outline="#820014", tags="view_overlay")

            # Piece description (`Show/Hide piece description`)
            if show_desc and z >= 0.14:
                cx_d = ox + pl.poly.centroid.x * z
                cy_d = oy + (W - pl.poly.centroid.y - 14.0) * z
                c.create_text(cx_d, cy_d, text=f"[{pl.size or 'STD'} | Rot:{pl.rotation:.0f}°]", fill="#334155", font=("Segoe UI", 7), tags="view_overlay")

        # Gap buffer visualization
        if app.show.get("gap") and app.show["gap"].get():
            sp_half = float(app.v["spacing"].get() or 0.0) * 0.5
            if sp_half > 0:
                for pl in r.placements:
                    buf = pl.poly.buffer(sp_half, join_style=2)
                    pts = [v for x, y in buf.exterior.coords for v in (ox + x * z, oy + (W - y) * z)]
                    c.create_polygon(pts, fill="", outline="#ff7875", dash=(3, 2), tags="view_overlay")

    # 4. Top Graduated Rulers (`Ctrl+Alt+R`)
    if app.show.get("rulers") and app.show["rulers"].get():
        step_u = 10.0 if u in ("cm", "inch") else 100.0
        step_mm = step_u * k
        gx = 0.0
        while gx <= L:
            cx = ox + gx * z
            c.create_line(cx, max(2, oy - 16), cx, oy, fill="#64748b", tags="view_overlay")
            c.create_text(cx + 2, max(8, oy - 10), text=f"{gx / k:.0f}", anchor="w", fill="#475569", font=("Segoe UI", 7), tags="view_overlay")
            gx += step_mm

    # 5. `M`-key Maximum / Vertex Snap Points & 2-Click Measure Tool Line (always in cm!)
    if getattr(app, "measure_snap_all", False) and r and r.placements:
        for pl in r.placements:
            bx0, by0, bx1, by1 = pl.poly.bounds
            for vx, vy in ((bx0, by0), (bx1, by0), (bx1, by1), (bx0, by1)):
                sx, sy = ox + vx * z, oy + (W - vy) * z
                c.create_rectangle(sx - 2, sy - 2, sx + 2, sy + 2, fill="#faad14", outline="#874d00", tags="two_click_meas")

    if getattr(app, "measure_active", False):
        # Show live green snap indicator ring at cursor when hovering near any pattern point/edge
        if app.measure_hover_mm is not None and len(app.measure_pts_mm) < 2:
            hx, hy = app.measure_hover_mm
            shx, shy = ox + hx * z, oy + (W - hy) * z
            ring_col = "#137333" if getattr(app, "measure_snapped", False) else "#1890ff"
            c.create_oval(shx - 5, shy - 5, shx + 5, shy + 5, outline=ring_col, width=2, tags="two_click_meas")

        if app.measure_pts_mm:
            p1 = app.measure_pts_mm.__getitem__(0)
            p2 = app.measure_pts_mm.__getitem__(1) if len(app.measure_pts_mm) >= 2 else app.measure_hover_mm
            sx1, sy1 = ox + p1.__getitem__(0) * z, oy + (W - p1.__getitem__(1)) * z
            c.create_oval(sx1 - 4, sy1 - 4, sx1 + 4, sy1 + 4, fill="#137333", outline="white", tags="two_click_meas")
            if p2 is not None:
                sx2, sy2 = ox + p2.__getitem__(0) * z, oy + (W - p2.__getitem__(1)) * z
                dist_cm = math.hypot(p2.__getitem__(0) - p1.__getitem__(0), p2.__getitem__(1) - p1.__getitem__(1)) / 10.0
                is_locked = len(app.measure_pts_mm) >= 2
                line_col = "#003a8c" if is_locked else "#cf1322"
                c.create_line(sx1, sy1, sx2, sy2, fill=line_col, width=2, dash=(4, 2) if not is_locked else (), tags="two_click_meas")
                c.create_oval(sx2 - 4, sy2 - 4, sx2 + 4, sy2 + 4, fill="#137333", outline="white", tags="two_click_meas")
                if dist_cm >= 0.05:
                    mx, my = (sx1 + sx2) * 0.5, (sy1 + sy2) * 0.5 - 12.0
                    c.create_rectangle(mx - 42, my - 9, mx + 42, my + 9, fill="#e6f7ff", outline=line_col, tags="two_click_meas")
                    c.create_text(mx, my, text=f"{dist_cm:.2f} cm", fill="#003a8c", font=("Segoe UI", 8, "bold"), tags="two_click_meas")

    # 6. Floating Bottom-Right Selected Piece Info Card — ALWAYS in `cm` & `cm²` (matching `image_hH6u5n.png`)
    if getattr(app, "info_card", None) is None:
        app.info_card = tk.Frame(app, bg="#f8f9fa", bd=1, relief="solid", padx=8, pady=5)
        app.info_card_lbl = tk.Label(app.info_card, text="", bg="#f8f9fa", fg="#111111", justify="left", anchor="w", font=("Segoe UI", 8))
        app.info_card_lbl.pack(fill="both", expand=True)
    idx = getattr(app, "sel", None)
    if idx is not None and r and 0 <= idx < len(r.placements):
        pl = r.placements[idx]
        minx, miny, maxx, maxy = pl.poly.bounds
        l_cm = (maxx - minx) / 10.0
        w_cm = (maxy - miny) / 10.0
        a_cm2 = pl.poly.area / 100.0
        flip_txt = "Flipped" if pl.flipped else "No flip"
        card_txt = (
            f"{pl.size or 'STD'}   {pl.base or pl.name}\n"
            f"{pl.rotation:.1f}°   {flip_txt}\n"
            f"L: {l_cm:.2f} x W: {w_cm:.2f} cm\n"
            f"A: {a_cm2:.2f} cm²"
        )
        app.info_card_lbl.config(text=card_txt)
        app.info_card.place(relx=1.0, rely=1.0, x=-18, y=-34, anchor="se")
        app.info_card.lift()
    else:
        app.info_card.place_forget()
