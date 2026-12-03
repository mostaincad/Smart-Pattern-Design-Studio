"""Industrial HPGL/HPGL2 (.plt) exporter with Gemini-style Plotter Preview & Preview Settings."""
import json
import os
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from . import io

HPGL_UNITS_PER_MM = 40.0
SETTINGS_PATH = os.path.join(os.path.dirname(__file__), "plotter_settings.json")

DEFAULT_PLOTTER_CFG = {
    "profile": "HPGL",
    "unit": "inch",
    "scale_x": 1000,
    "scale_y": 1000,
    "maintain_ratio": True,
    "copies": 1,
    "trim_from": 0.0,
    "trim_to": 0.0,
    "left_end": True,
    "right_end": True,
    "annotations": True,
    "pen_outline": 1,
    "pen_internal": 2,
    "pen_width_mm": 0.30,
    "plot_speed": 40,
    "draw_fabric_border": True,
    "draw_outlines": True,
    "draw_holes": True,
    "draw_internal": True,
    "draw_grain": True,
    "draw_notches": True,
}

def load_plotter_settings():
    cfg = dict(DEFAULT_PLOTTER_CFG)
    if os.path.isfile(SETTINGS_PATH):
        try:
            with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                cfg.update(saved)
        except Exception:
            pass
    return cfg

def save_plotter_settings(cfg):
    with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)

def _to_hpgl_xy(x_mm, y_mm, sx, sy):
    hx = int(round(x_mm * sx * HPGL_UNITS_PER_MM))
    hy = int(round(y_mm * sy * HPGL_UNITS_PER_MM))
    return hx, hy

def _polyline_hpgl(coords, sx, sy, close=False):
    pts = list(coords)
    if len(pts) < 2:
        return list()
    if close and pts.__getitem__(0) != pts.__getitem__(-1):
        pts.append(pts.__getitem__(0))
    p0 = pts.__getitem__(0)
    x0, y0 = _to_hpgl_xy(p0.__getitem__(0), p0.__getitem__(1), sx, sy)
    cmds = [f"PU{x0},{y0};", "PD"]
    seg = list()
    for pt in pts[1:]:
        hx, hy = _to_hpgl_xy(pt.__getitem__(0), pt.__getitem__(1), sx, sy)
        seg.append(f"{hx},{hy}")
    cmds.append(",".join(seg) + ";")
    cmds.append("PU;")
    return cmds

def generate_hpgl_data(result, cfg=None, notch_len=6.0, text_height=10.0):

    try:
        from markernest.pipeline_32 import optimize_cut_sequence_tsp
        if getattr(result, "placements", None) and len(result.placements) > 2:
            ordered = optimize_cut_sequence_tsp(list(result.placements))
            if ordered and len(ordered) == len(result.placements):
                result.placements = ordered
    except Exception:
        pass
    cfg = dict(DEFAULT_PLOTTER_CFG, **(cfg or load_plotter_settings()))
    if result is None or not result.placements:
        raise ValueError("No placed pieces available for PLT export.")

    sx = float(cfg.get("scale_x", 1000)) / 1000.0
    sy = float(cfg.get("scale_y", 1000)) / 1000.0
    if sx <= 0 or sy <= 0:
        raise ValueError("Scaling factors must be greater than 0.")

    pen_out = int(cfg.get("pen_outline", 1))
    pen_int = int(cfg.get("pen_internal", 2))
    speed = int(cfg.get("plot_speed", 40))
    pwidth = float(cfg.get("pen_width_mm", 0.30))
    copies = max(1, int(cfg.get("copies", 1)))

    cmds = [
        "IN;",
        f"VS{max(1, min(100, speed))};",
        f"PW{pwidth:.2f};",
        f"SP{pen_out};",
    ]

    L_mm = float(result.length)
    W_mm = float(result.width)
    exported_pieces = 0
    holes_count = 0

    for copy_i in range(copies):
        x_off = copy_i * (L_mm + 20.0)
        if cfg.get("draw_fabric_border", True) and L_mm > 0 and W_mm > 0:
            cmds.extend(_polyline_hpgl([(x_off, 0.0), (x_off + L_mm, 0.0), (x_off + L_mm, W_mm), (x_off, W_mm)], sx, sy, close=True))
        if cfg.get("left_end", True):
            cmds.extend(_polyline_hpgl([(x_off, 0.0), (x_off, W_mm)], sx, sy, close=False))
        if cfg.get("right_end", True):
            cmds.extend(_polyline_hpgl([(x_off + L_mm, 0.0), (x_off + L_mm, W_mm)], sx, sy, close=False))

        for pl in result.placements:
            poly = pl.poly
            if poly is None or poly.is_empty:
                continue

            cmds.append(f"SP{pen_out};")
            if cfg.get("draw_outlines", True):
                shifted = [(x + x_off, y) for x, y in poly.exterior.coords]
                cmds.extend(_polyline_hpgl(shifted, sx, sy, close=True))

            if cfg.get("draw_holes", True):
                for ring in poly.interiors:
                    h_shifted = [(x + x_off, y) for x, y in ring.coords]
                    cmds.extend(_polyline_hpgl(h_shifted, sx, sy, close=True))
                    if copy_i == 0:
                        holes_count += 1

            cmds.append(f"SP{pen_int};")
            if cfg.get("draw_internal", True):
                for key in ("internal", "seam"):
                    for g in io._parts(pl.aux.get(key)):
                        co = list(g.exterior.coords) if g.geom_type == "Polygon" else list(g.coords)
                        cmds.extend(_polyline_hpgl([(x + x_off, y) for x, y in co], sx, sy, close=(g.geom_type == "Polygon")))

            if cfg.get("draw_grain", True):
                g = pl.aux.get("grain")
                if g is not None and not g.is_empty:
                    cmds.extend(_polyline_hpgl([(x + x_off, y) for x, y in g.coords], sx, sy, close=False))
                    for arr in io.grain_arrows(g, pl.grain_mode != "oneway", max(6.0, notch_len * 1.4)):
                        cmds.extend(_polyline_hpgl([(x + x_off, y) for x, y in arr], sx, sy, close=False))

            if cfg.get("draw_notches", True):
                for n in io._parts(pl.aux.get("notch")):
                    try:
                        a, b = io.notch_segment(poly, n, notch_len)
                        cmds.extend(_polyline_hpgl([(a.__getitem__(0) + x_off, a.__getitem__(1)), (b.__getitem__(0) + x_off, b.__getitem__(1))], sx, sy, close=False))
                    except Exception:
                        pass

            if cfg.get("annotations", True):
                try:
                    pos, _ = io.label_geometry(pl, text_height)
                    lx, ly = _to_hpgl_xy(pos.__getitem__(0) + x_off, pos.__getitem__(1), sx, sy)
                    safe_lbl = "".join(ch for ch in (pl.label or pl.name) if ch.isprintable() and ch != "\x03")
                    cmds.append(f"PU{lx},{ly};LB{safe_lbl}\x03;")
                except Exception:
                    pass

            if copy_i == 0:
                exported_pieces += 1

    cmds.append("PU0,0;")
    cmds.append("SP0;")
    hpgl_text = "\n".join(cmds) + "\n"
    expected = len(result.placements)
    val = {
        "valid": exported_pieces == expected and L_mm > 0 and W_mm > 0,
        "issues": list() if exported_pieces == expected else [f"Piece mismatch: {exported_pieces}/{expected}"],
        "expected_pieces": expected,
        "exported_pieces": exported_pieces,
        "missing_pieces": max(0, expected - exported_pieces),
        "holes_preserved": holes_count,
        "width_mm": round(W_mm * sy, 2),
        "length_mm": round(L_mm * sx, 2),
        "width_inch": round((W_mm * sy) / 25.4, 2),
        "length_inch": round((L_mm * sx) / 25.4, 2),
        "scale_pct": round(sx * 100.0, 2),
        "bytes": len(hpgl_text.encode("utf-8")),
    }
    return hpgl_text, val

def write_plt(result, path, cfg=None, notch_len=6.0, text_height=10.0):
    hpgl_text, val = generate_hpgl_data(result, cfg=cfg, notch_len=notch_len, text_height=text_height)
    if not val["valid"]:
        raise ValueError("PLT Validation Failed: " + "; ".join(val["issues"]))
    with open(path, "w", encoding="ascii", errors="replace", newline="\r\n") as f:
        f.write(hpgl_text)
    return val

def open_plotter_setup_dialog(parent):
    open_plt_preview_and_export(parent, getattr(parent, "result", None))

def open_plt_preview_and_export(parent, result, notch_len=6.0, text_height=10.0):
    if not result or not result.placements:
        messagebox.showinfo("PLT Preview", "Run NEST (F5) first before opening Plotter Preview.", parent=parent)
        return

    cfg = load_plotter_settings()
    win = tk.Toplevel(parent)
    win.title("Preview")
    win.transient(parent)
    win.grab_set()
    win.geometry("1120x640")

    # Main vector plotter canvas
    c_frm = tk.Frame(win, bg="white", bd=1, relief="sunken")
    c_frm.pack(fill="both", expand=True, padx=4, pady=4)
    cv = tk.Canvas(c_frm, bg="white", highlightthickness=0)
    hs = tk.Scrollbar(c_frm, orient="horizontal", command=cv.xview)
    cv.configure(xscrollcommand=hs.set)
    hs.pack(side="bottom", fill="x")
    cv.pack(fill="both", expand=True)

    zoom_state = {"z": None}
    unit_v = tk.StringVar(value=cfg.get("unit", "inch"))
    sx_v = tk.StringVar(value=str(int(cfg.get("scale_x", 1000))))
    sy_v = tk.StringVar(value=str(int(cfg.get("scale_y", 1000))))
    ratio_v = tk.BooleanVar(value=bool(cfg.get("maintain_ratio", True)))
    prof_v = tk.StringVar(value=cfg.get("profile", "HPGL"))
    copies_v = tk.StringVar(value=str(int(cfg.get("copies", 1))))
    tfrom_v = tk.StringVar(value=str(cfg.get("trim_from", 0.0)))
    tto_v = tk.StringVar(value=str(cfg.get("trim_to", 0.0)))
    lend_v = tk.BooleanVar(value=bool(cfg.get("left_end", True)))
    rend_v = tk.BooleanVar(value=bool(cfg.get("right_end", True)))
    ann_v = tk.BooleanVar(value=bool(cfg.get("annotations", True)))
    out_w_lbl = tk.StringVar(value="")
    out_l_lbl = tk.StringVar(value="")

    def _u_div():
        return 25.4 if unit_v.get() == "inch" else 1.0

    def _update_dim_labels(*_):
        k = _u_div()
        try:
            fx = float(sx_v.get() or 1000) / 1000.0
            fy = fx if ratio_v.get() else (float(sy_v.get() or 1000) / 1000.0)
            if ratio_v.get():
                sy_v.set(str(int(round(fx * 1000))))
        except ValueError:
            fx = fy = 1.0
        out_w_lbl.set(f"{(result.width * fy) / k:.2f}")
        out_l_lbl.set(f"{(result.length * fx) / k:.2f}")

    def _draw_plotter_canvas():
        cv.delete("all")
        cw = max(cv.winfo_width(), 1060)
        ch = max(cv.winfo_height(), 360)
        L = max(result.length, 1.0)
        W = max(result.width, 1.0)
        if zoom_state["z"] is None:
            zoom_state["z"] = min((cw - 40) / L, (ch - 40) / W)
        sc = zoom_state["z"]
        ox, oy = 18.0, 24.0
        cv.configure(scrollregion=(0, 0, max(cw, ox + L * sc + 40), max(ch, oy + W * sc + 30)))

        # Fabric boundary & trim end lines
        cv.create_rectangle(ox, oy, ox + L * sc, oy + W * sc, outline="#111111", width=2)
        if lend_v.get():
            cv.create_line(ox, oy - 6, ox, oy + W * sc + 6, fill="#003a8c", width=2)
        if rend_v.get():
            cv.create_line(ox + L * sc, oy - 6, ox + L * sc, oy + W * sc + 6, fill="#003a8c", width=2)

        for pl in result.placements:
            pts = [v for x, y in pl.poly.exterior.coords for v in (ox + x * sc, oy + (W - y) * sc)]
            cv.create_polygon(pts, fill="white", outline="#111111", width=1)
            for ring in pl.poly.interiors:
                hpts = [v for x, y in ring.coords for v in (ox + x * sc, oy + (W - y) * sc)]
                cv.create_polygon(hpts, fill="white", outline="#111111", width=1)
            g = pl.aux.get("grain")
            if g is not None and not g.is_empty:
                cc = list(g.coords)
                cv.create_line(ox + cc.__getitem__(0).__getitem__(0) * sc, oy + (W - cc.__getitem__(0).__getitem__(1)) * sc,
                               ox + cc.__getitem__(-1).__getitem__(0) * sc, oy + (W - cc.__getitem__(-1).__getitem__(1)) * sc,
                               fill="#003a8c", arrow=tk.BOTH)
            if ann_v.get() and sc >= 0.08:
                pos, ang = io.label_geometry(pl, text_height)
                cv.create_text(ox + pos.__getitem__(0) * sc, oy + (W - pos.__getitem__(1)) * sc,
                               text=pl.label or pl.name, fill="#003a8c", font=("Arial", max(6, int(9 * sc * 3.5))), angle=ang)

    # Bottom `Preview Settings` panel matching Gemini CAD `image_o9KMXM.png`
    bot = tk.Frame(win, bg="#f0f0f0", bd=1, relief="raised", padx=8, pady=6)
    bot.pack(fill="x", side="bottom")

    # Left: Marker dimensions box
    dim_box = tk.LabelFrame(bot, text="Marker dimensions", bg="#f0f0f0", padx=6, pady=4, font=("Segoe UI", 8))
    dim_box.pack(side="left", padx=4, fill="y")
    k0 = _u_div()
    tk.Label(dim_box, text="Original nested marker", bg="#f0f0f0", font=("Segoe UI", 7, "bold")).grid(row=0, column=0, columnspan=2, sticky="w")
    tk.Label(dim_box, text="Width", bg="#f0f0f0", font=("Segoe UI", 8)).grid(row=1, column=0, sticky="w")
    tk.Label(dim_box, text=f"{result.width / k0:.2f}", bg="#f0f0f0", font=("Segoe UI", 8, "bold")).grid(row=1, column=1, sticky="e", padx=6)
    tk.Label(dim_box, text="Length", bg="#f0f0f0", font=("Segoe UI", 8)).grid(row=2, column=0, sticky="w")
    tk.Label(dim_box, text=f"{result.length / k0:.2f}", bg="#f0f0f0", font=("Segoe UI", 8, "bold")).grid(row=2, column=1, sticky="e", padx=6)

    tk.Label(dim_box, text="Scaling factors", bg="#f0f0f0", font=("Segoe UI", 7, "bold")).grid(row=0, column=2, padx=8)
    e_sx = tk.Entry(dim_box, textvariable=sx_v, width=7)
    e_sx.grid(row=1, column=2, padx=8)
    e_sy = tk.Entry(dim_box, textvariable=sy_v, width=7)
    e_sy.grid(row=2, column=2, padx=8)
    tk.Button(dim_box, text="Reset", width=7, command=lambda: (sx_v.set("1000"), sy_v.set("1000"), _update_dim_labels())).grid(row=3, column=2, pady=2)

    tk.Label(dim_box, text="Output marker", bg="#f0f0f0", font=("Segoe UI", 7, "bold")).grid(row=0, column=3, columnspan=2, sticky="w")
    tk.Label(dim_box, textvariable=out_w_lbl, bg="white", relief="sunken", width=8).grid(row=1, column=3, padx=2)
    ttk.Combobox(dim_box, textvariable=unit_v, values=["inch", "mm"], width=5, state="readonly").grid(row=1, column=4)
    tk.Label(dim_box, textvariable=out_l_lbl, bg="white", relief="sunken", width=8).grid(row=2, column=3, padx=2)
    tk.Label(dim_box, textvariable=unit_v, bg="#f0f0f0").grid(row=2, column=4)
    tk.Checkbutton(dim_box, text="Maintain ratio", variable=ratio_v, bg="#f0f0f0", command=_update_dim_labels).grid(row=3, column=3, columnspan=2, sticky="w")

    # Center: Plotter profile & trim options
    prof_box = tk.Frame(bot, bg="#f0f0f0", bd=1, relief="groove", padx=8, pady=4)
    prof_box.pack(side="left", padx=4, fill="y")
    tk.Label(prof_box, text="Plotter profile", bg="#f0f0f0", font=("Segoe UI", 8)).grid(row=0, column=0, sticky="w")
    ttk.Combobox(prof_box, textvariable=prof_v, values=["HPGL", "HPGL/2"], width=12, state="readonly").grid(row=1, column=0, sticky="w", pady=2)
    tk.Label(prof_box, text="Number of copies:", bg="#f0f0f0", font=("Segoe UI", 8)).grid(row=1, column=1, padx=(10, 2))
    tk.Spinbox(prof_box, from_=1, to=50, textvariable=copies_v, width=4).grid(row=1, column=2)

    tk.Label(prof_box, text="Marker trim: From", bg="#f0f0f0", font=("Segoe UI", 8)).grid(row=2, column=0, sticky="w", pady=2)
    tk.Entry(prof_box, textvariable=tfrom_v, width=6).grid(row=2, column=1, sticky="w")
    tk.Label(prof_box, text="To", bg="#f0f0f0", font=("Segoe UI", 8)).grid(row=2, column=2, sticky="w")
    tk.Entry(prof_box, textvariable=tto_v, width=6).grid(row=2, column=3, sticky="w")

    tk.Checkbutton(prof_box, text="Left end", variable=lend_v, bg="#f0f0f0", command=_draw_plotter_canvas).grid(row=3, column=0, sticky="w")
    tk.Checkbutton(prof_box, text="Right end", variable=rend_v, bg="#f0f0f0", command=_draw_plotter_canvas).grid(row=3, column=1, sticky="w")
    tk.Checkbutton(prof_box, text="Annotations", variable=ann_v, bg="#f0f0f0", command=_draw_plotter_canvas).grid(row=4, column=0, columnspan=2, sticky="w")

    # Zoom toolbar
    z_box = tk.Frame(bot, bg="#f0f0f0", padx=6)
    z_box.pack(side="left", anchor="n", pady=4)
    tk.Button(z_box, text="+", width=3, command=lambda: (zoom_state.update({"z": zoom_state["z"] * 1.25}), _draw_plotter_canvas())).pack(side="left", padx=2)
    tk.Button(z_box, text="-", width=3, command=lambda: (zoom_state.update({"z": zoom_state["z"] * 0.8}), _draw_plotter_canvas())).pack(side="left", padx=2)
    tk.Button(z_box, text="Fit", width=4, command=lambda: (zoom_state.update({"z": None}), _draw_plotter_canvas())).pack(side="left", padx=2)

    def _export_plt_file():
        new_cfg = dict(cfg)
        new_cfg.update({
            "profile": prof_v.get(),
            "unit": unit_v.get(),
            "scale_x": int(sx_v.get() or 1000),
            "scale_y": int(sy_v.get() or 1000),
            "maintain_ratio": bool(ratio_v.get()),
            "copies": int(copies_v.get() or 1),
            "left_end": bool(lend_v.get()),
            "right_end": bool(rend_v.get()),
            "annotations": bool(ann_v.get()),
        })
        save_plotter_settings(new_cfg)
        p = filedialog.asksaveasfilename(
            parent=win,
            title="Export PLT File",
            defaultextension=".plt",
            filetypes=[("HPGL Plotter File (*.plt)", "*.plt"), ("All files", "*.*")]
        )
        if not p:
            return
        val = write_plt(result, p, cfg=new_cfg, notch_len=notch_len, text_height=text_height)
        messagebox.showinfo("PLT Exported", f"Saved Plotter File:\n{p}\nPieces: {val['exported_pieces']}/{val['expected_pieces']} | Size: {val['length_inch']:.2f} x {val['width_inch']:.2f} in", parent=win)
        win.destroy()

    # Right: Export file & Close buttons
    r_box = tk.Frame(bot, bg="#f0f0f0", padx=8)
    r_box.pack(side="right", anchor="s", pady=4)
    tk.Button(r_box, text="Export file", width=13, bg="#d9ead3", font=("Segoe UI", 8, "bold"), command=_export_plt_file).pack(pady=3)
    tk.Button(r_box, text="Close", width=13, command=win.destroy).pack(pady=3)

    for v_tr in (unit_v, sx_v, sy_v):
        v_tr.trace_add("write", _update_dim_labels)
    _update_dim_labels()
    win.after(60, _draw_plotter_canvas)
