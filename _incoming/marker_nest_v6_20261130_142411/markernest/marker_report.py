"""VBA-Preserving Excel CAD Marker Report Generator + Complete Marker Package Exporter."""
import csv
import datetime
import json
import os
import shutil
import tempfile
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
from . import io
from .plt_exporter import write_plt, load_plotter_settings

REPORT_CFG_PATH = os.path.join(os.path.dirname(__file__), "excel_report_settings.json")

DEFAULT_REPORT_CFG = {
    "template_path": "",
    "user_name": "Mostain - Apparels Village",
    "company_name": "Apparels Village Ltd",
    "allowance_pct": 5.0,
}

def load_report_settings():
    cfg = dict(DEFAULT_REPORT_CFG)
    if os.path.isfile(REPORT_CFG_PATH):
        try:
            with open(REPORT_CFG_PATH, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                cfg.update(saved)
        except Exception:
            pass
    # Auto-detect default C: drive template if not yet saved
    if not cfg.get("template_path") or not os.path.isfile(cfg["template_path"]):
        candidates = [
            r"C:\Program Files (x86)\Gemini v.X9\Gemini Nest Expert v.X9\Cad Marker Report.xls",
            r"C:\Program Files (x86)\Gemini v.X9\Gemini Nest Expert v.X9\MarkerReport.xls",
            r"C:\Cad Marker Report.xls",
            r"C:\MarkerReport.xls",
        ]
        for c_path in candidates:
            if os.path.isfile(c_path):
                cfg["template_path"] = c_path
                break
    return cfg

def save_report_settings(cfg):
    with open(REPORT_CFG_PATH, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)

def render_minimarker_png(result, png_path, img_w=980):
    """Render high-resolution color-coded minimarker layout PNG (`Picture 1`) for Excel report."""
    from PIL import Image, ImageDraw
    L = max(float(result.length), 1.0)
    W = max(float(result.width), 1.0)
    sc = (img_w - 20) / L
    img_h = max(140, int(round(W * sc + 20)))
    im = Image.new("RGB", (img_w, img_h), "white")
    dr = ImageDraw.Draw(im)

    ox, oy = 10.0, 10.0
    dr.rectangle([ox, oy, ox + L * sc, oy + W * sc], outline=(0, 58, 140), width=2)
    palette = [
        (179, 229, 252), (200, 230, 201), (255, 224, 178),
        (225, 190, 231), (255, 249, 196), (187, 222, 251), (255, 205, 210)
    ]
    size_cols = dict()
    for pl in result.placements:
        sz = pl.size or "BASE"
        if sz not in size_cols:
            size_cols[sz] = palette.__getitem__(len(size_cols) % len(palette))
        pts = [(ox + x * sc, oy + (W - y) * sc) for x, y in pl.poly.exterior.coords]
        if len(pts) >= 3:
            dr.polygon(pts, fill=size_cols[sz], outline=(30, 30, 30))
        for ring in pl.poly.interiors:
            hpts = [(ox + x * sc, oy + (W - y) * sc) for x, y in ring.coords]
            if len(hpts) >= 3:
                dr.polygon(hpts, fill=(255, 255, 255), outline=(180, 20, 20))
    im.save(png_path, "PNG")
    return png_path

def build_report_metrics(app):
    r = app.result
    cfg = load_report_settings()
    pieces = list(getattr(app, "pieces", list()))
    total_qty = sum(p.qty for p in pieces)
    placed_qty = len(r.placements) if r else 0
    unplaced_qty = max(0, total_qty - placed_qty)

    width_mm = float(r.width if (r and r.width > 0) else app.width_mm)
    length_mm = float(r.length if (r and r.length > 0) else 0.0)
    eff_ratio = float(r.efficiency) / 100.0 if (r and r.efficiency > 0) else 0.0
    eff_pct = eff_ratio * 100.0

    allow = float(cfg.get("allowance_pct", 5.0))
    width_in = width_mm / 25.4
    length_in = length_mm / 25.4
    net_yards = length_in / 36.0
    gross_yards = net_yards * (1.0 + allow / 100.0)
    net_meters = length_mm / 1000.0
    gross_meters = net_meters * (1.0 + allow / 100.0)

    sizes_order = list()
    size_bundles = dict()
    for row in getattr(app, "rows", list()):
        sz = str(row.get("size") or "").strip()
        q = int(row.get("qty") or 0)
        if sz:
            if sz not in size_bundles:
                sizes_order.append(sz)
                size_bundles[sz] = 0
            size_bundles[sz] += q

    if not sizes_order:
        for p in pieces:
            sz = p.size or "BASE"
            if sz not in size_bundles:
                sizes_order.append(sz)
                size_bundles[sz] = 1

    total_bundles = max(1, sum(size_bundles.values()))
    piece_rows = list()
    placed_counts = dict()
    if r:
        for pl in r.placements:
            placed_counts[pl.name] = placed_counts.get(pl.name, 0) + 1

    seen_base = dict()
    for p in pieces:
        b = p.poly.bounds
        w_in = (b.__getitem__(2) - b.__getitem__(0)) / 25.4
        h_in = (b.__getitem__(3) - b.__getitem__(1)) / 25.4
        area_sq_in = p.poly.area / (25.4 * 25.4)
        pl_c = placed_counts.get(p.name, 0)
        bname = p.base_name or p.name
        piece_rows.append({
            "name": bname,
            "size": p.size or "N/A",
            "qty": p.qty,
            "placed": pl_c,
            "unplaced": max(0, p.qty - pl_c),
            "area_sq_in": round(area_sq_in, 2),
            "w_in": round(w_in, 2),
            "h_in": round(h_in, 2),
        })
        if bname not in seen_base:
            seen_base[bname] = {"name": bname, "qty_per_garment": p.qty, "total_qty": p.qty, "grouped": "-"}
        else:
            seen_base[bname]["total_qty"] += p.qty
    part_table = list(seen_base.values())

    raw_title = app.title().replace("MarkerNest - ", "")
    ord_name = os.path.splitext(os.path.basename(raw_title)).__getitem__(0) or "Marker_Order"
    parts = ord_name.split()
    order_code = parts.__getitem__(0) if len(parts) > 1 else ord_name
    style_name = " ".join(parts[1:]) if len(parts) > 1 else ord_name

    # Excel serial date (days since 1899-12-30)
    now_dt = datetime.datetime.now()
    excel_serial = (now_dt - datetime.datetime(1899, 12, 30)).total_seconds() / 86400.0

    return {
        "company": cfg.get("company_name", "Apparels Village Ltd"),
        "user_name": cfg.get("user_name", "Mostain - Apparels Village"),
        "title": "Cad Marker Report",
        "order_code": order_code,
        "style_name": style_name,
        "order_name": ord_name,
        "marker_ratio": "M1:" + ";".join(f"{s}({size_bundles[s]})" for s in sizes_order),
        "ratio_short": ";".join(sizes_order),
        "generated_at": now_dt.strftime("%A, %B %d, %Y %I:%M %p"),
        "excel_serial": excel_serial,
        "nesting_time_min": round(float(getattr(app, "last_time", 0.0)) / 60.0, 2),
        "width_in": round(width_in, 2),
        "length_in": round(length_in, 2),
        "width_mm": round(width_mm, 2),
        "length_mm": round(length_mm, 2),
        "efficiency_ratio": round(eff_ratio, 4),
        "efficiency": round(eff_pct, 2),
        "spacing_mm": app.v["spacing"].get(),
        "margin_mm": app.v["margin"].get(),
        "total_bundles": total_bundles,
        "total_patterns": total_qty,
        "placed_patterns": placed_qty,
        "unplaced_patterns": unplaced_qty,
        "net_yards": round(net_yards, 6),
        "gross_yards_5": round(gross_yards, 6),
        "net_meters": round(net_meters, 6),
        "gross_meters_5": round(gross_meters, 6),
        "per_garment_yards_net": round(net_yards / total_bundles, 6),
        "per_garment_yards_5": round(gross_yards / total_bundles, 6),
        "per_garment_meters_net": round(net_meters / total_bundles, 6),
        "per_garment_meters_5": round(gross_meters / total_bundles, 6),
        "sizes_order": sizes_order,
        "size_bundles": size_bundles,
        "part_table": part_table,
        "piece_rows": piece_rows,
    }

def generate_vba_excel_report(app, out_path, png_path=None, open_in_excel=True):
    """Copy user's C: drive VBA Excel template, populate all exact cells & `Picture 1` via Excel COM, and preserve all VBA macros!"""
    cfg = load_report_settings()
    tpl = cfg.get("template_path", "")
    if not tpl or not os.path.isfile(tpl):
        raise FileNotFoundError("Default C: drive Excel template not selected or not found. Click 'Select C: Template (.xls/.xlsm)...' first.")

    m = build_report_metrics(app)
    tmp_png = png_path or os.path.join(tempfile.gettempdir(), f"mn_pic1_{int(time.time())}.png")
    render_minimarker_png(app.result, tmp_png, img_w=1050)

    # Preserve exact template extension (.xls or .xlsm) so Excel keeps VBA Project intact
    tpl_ext = os.path.splitext(tpl).__getitem__(1).lower()
    if not out_path.lower().endswith(tpl_ext):
        out_path = os.path.splitext(out_path).__getitem__(0) + tpl_ext

    shutil.copy2(tpl, out_path)

    import win32com.client
    excel = win32com.client.Dispatch("Excel.Application")
    excel.DisplayAlerts = False
    excel.Visible = bool(open_in_excel)
    wb = excel.Workbooks.Open(os.path.abspath(out_path))
    ws = wb.ActiveSheet

    # Populate exact cell coordinates verified from uploaded `[source: 1]` & `[source: 2]`
    ws.Range("D1").Value = m["company"]
    ws.Range("B2").Value = m["style_name"]
    ws.Range("D3").Value = m["order_code"]
    ws.Range("C5").Value = m["order_name"]
    ws.Range("I5").Value = m["excel_serial"]
    ws.Range("J7").Value = round(m["gross_yards_5"], 3)
    ws.Range("C8").Value = m["marker_ratio"]
    ws.Range("J8").Value = f"{m['nesting_time_min']:.2f} Minute"
    ws.Range("I10").Value = m["user_name"]

    # Marker Info & Pattern Counts
    ws.Range("C12").Value = m["width_in"]
    ws.Range("C13").Value = m["length_in"]
    ws.Range("C14").Value = m["efficiency_ratio"]
    ws.Range("I12").Value = 1
    ws.Range("I13").Value = m["total_bundles"]
    ws.Range("I14").Value = m["total_patterns"]
    ws.Range("I15").Value = m["placed_patterns"]

    # Consumption in Yards (Row 19) & Meter (Row 20)
    ws.Range("C19").Value = m["net_yards"]
    ws.Range("D19").Value = 0.05
    ws.Range("E19").Value = m["gross_yards_5"]
    ws.Range("G19").Value = m["per_garment_yards_net"]
    ws.Range("I19").Value = m["per_garment_yards_5"]

    ws.Range("C20").Value = m["net_meters"]
    ws.Range("D20").Value = 0.05
    ws.Range("E20").Value = m["gross_meters_5"]
    ws.Range("G20").Value = m["per_garment_meters_net"]
    ws.Range("I20").Value = m["per_garment_meters_5"]

    # Right-side Piece Table (N8:P18)
    for idx_p, pt in enumerate(m["part_table"][:10], start=8):
        ws.Cells(idx_p, 14).Value = pt["name"]
        ws.Cells(idx_p, 15).Value = pt["qty_per_garment"]
        ws.Cells(idx_p, 16).Value = pt["grouped"]
    ws.Range("O18").Value = sum(pt["qty_per_garment"] for pt in m["part_table"])

    # Size Matrix (Rows 25-28)
    ws.Range("A25").Value = f"Model:{m['style_name']}"
    ws.Range("M25").Value = sum(pt["qty_per_garment"] for pt in m["part_table"])
    for idx_s, sz in enumerate(m["sizes_order"][:10], start=2):
        ws.Cells(26, idx_s).Value = sz
        ws.Cells(27, idx_s).Value = m["size_bundles"].get(sz, 1)
        ws.Cells(28, idx_s).Value = sum(pr["qty"] for pr in m["piece_rows"] if pr["size"] == sz)
    ws.Range("M27").Value = m["total_bundles"]
    ws.Range("M28").Value = m["total_patterns"]

    # Summary Rows 29-30 (used by CommandButton11 Google Sheet / Excel sync VBA)
    ws.Range("A29").Value = m["excel_serial"]
    ws.Range("B29").Value = m["order_code"]
    ws.Range("C29").Value = m["style_name"]
    ws.Range("H29").Value = m["length_in"]

    ws.Range("A30").Value = m["width_in"]
    ws.Range("B30").Value = m["efficiency_ratio"]
    ws.Range("E30").Value = round(m["gross_yards_5"], 3)
    ws.Range("F30").Value = round(m["gross_meters_5"], 3)
    ws.Range("G30").Value = m["ratio_short"]
    ws.Range("H30").Value = m["order_code"]

    # Replace any old `Picture 1` with fresh minimarker PNG named `"Picture 1"` (compatible with CommandButton10_Click!)
    for shp in list(ws.Shapes):
        if shp.Name == "Picture 1":
            shp.Delete()
    pic = ws.Shapes.AddPicture(
        Filename=os.path.abspath(tmp_png),
        LinkToFile=False,
        SaveWithDocument=True,
        Left=ws.Range("A31").Left,
        Top=ws.Range("A31").Top,
        Width=540,
        Height=135
    )
    pic.Name = "Picture 1"

    wb.Save()
    if not open_in_excel:
        wb.Close(SaveChanges=True)
    return out_path

def export_complete_marker_package(app, out_dir):
    if not app.result or not app.result.placements:
        raise ValueError("No completed nesting result to export.")
    os.makedirs(out_dir, exist_ok=True)
    m = build_report_metrics(app)
    nl = float(app.v["notch"].get() or 6.0)
    th = float(app.v["th"].get() or 12.0)
    created = list()

    plt_path = os.path.join(out_dir, "Marker.plt")
    write_plt(app.result, plt_path, cfg=load_plotter_settings(), notch_len=nl, text_height=th)
    created.append("Marker.plt")

    svg_path = os.path.join(out_dir, "Marker_Drawing.svg")
    io.write_svg(app.result, svg_path, notch_len=nl, text_height=th)
    created.append("Marker_Drawing.svg")

    png_path = os.path.join(out_dir, "Marker_Preview.png")
    render_minimarker_png(app.result, png_path, img_w=1200)
    created.append("Marker_Preview.png")

    cfg = load_report_settings()
    if cfg.get("template_path") and os.path.isfile(cfg["template_path"]):
        rep_out = generate_vba_excel_report(app, os.path.join(out_dir, "Cad_Marker_Report.xls"), png_path=png_path, open_in_excel=False)
        created.append(os.path.basename(rep_out))

    csv_path = os.path.join(out_dir, "Piece_Summary.csv")
    with open(csv_path, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["Piece Name", "Size", "Required Qty", "Placed Qty", "Unplaced Qty", "Width (in)", "Height (in)", "Area (sq in)"])
        for pr in m["piece_rows"]:
            w.writerow([pr["name"], pr["size"], pr["qty"], pr["placed"], pr["unplaced"], pr["w_in"], pr["h_in"], pr["area_sq_in"]])
    created.append("Piece_Summary.csv")

    return out_dir, created

def open_marker_report_dialog(parent):
    if not parent.result or not parent.result.placements:
        messagebox.showinfo("Marker Report", "Run NEST (F5) first to generate the VBA Excel Marker Report.", parent=parent)
        return
    m = build_report_metrics(parent)
    cfg = load_report_settings()

    win = tk.Toplevel(parent)
    win.title(f"{m['company']} - {m['title']} (VBA Template Engine)")
    win.transient(parent)
    win.grab_set()
    win.geometry("780x550")

    # C: Drive VBA Template Selector Bar
    tpl_frm = tk.LabelFrame(win, text="C: Drive Default VBA Excel Report Template (.xls / .xlsm)", padx=8, pady=6)
    tpl_frm.pack(fill="x", padx=10, pady=(8, 4))
    tpl_v = tk.StringVar(value=cfg.get("template_path", ""))
    tk.Entry(tpl_frm, textvariable=tpl_v, width=78).pack(side="left", padx=(0, 6))

    def _browse_tpl():
        p = filedialog.askopenfilename(
            parent=win,
            title="Select Default C: Drive Excel Marker Report Template (.xls / .xlsm)",
            filetypes=[("Excel Macro Template (*.xls;*.xlsm)", "*.xls;*.xlsm"), ("All files", "*.*")]
        )
        if p:
            tpl_v.set(p)
            cfg["template_path"] = p
            save_report_settings(cfg)

    tk.Button(tpl_frm, text="Browse C: Template...", command=_browse_tpl).pack(side="left")

    grid = tk.Frame(win, padx=12, pady=6)
    grid.pack(fill="x")
    stats = [
        ("Style Name (B2):", m["style_name"], "Order Code (D3):", m["order_code"]),
        ("Marker Width (C12):", f"{m['width_in']:.2f} inch", "Marker Length (C13):", f"{m['length_in']:.2f} inch"),
        ("Efficiency (C14):", f"{m['efficiency']:.2f} %", "Placed / Total (I15/I14):", f"{m['placed_patterns']} / {m['total_patterns']}"),
        ("Gross Yards 5% (E19):", f"{m['gross_yards_5']:.3f} yds", "Gross Meters 5% (E20):", f"{m['gross_meters_5']:.3f} m"),
    ]
    for r_i, (k1, v1, k2, v2) in enumerate(stats):
        tk.Label(grid, text=k1, font=("Segoe UI", 8, "bold"), anchor="w").grid(row=r_i, column=0, sticky="w", padx=4, pady=2)
        tk.Label(grid, text=v1, font=("Segoe UI", 8), anchor="w").grid(row=r_i, column=1, sticky="w", padx=8, pady=2)
        tk.Label(grid, text=k2, font=("Segoe UI", 8, "bold"), anchor="w").grid(row=r_i, column=2, sticky="w", padx=4, pady=2)
        tk.Label(grid, text=v2, font=("Segoe UI", 8), anchor="w").grid(row=r_i, column=3, sticky="w", padx=8, pady=2)

    tree = ttk.Treeview(win, columns=("name", "size", "qty", "placed", "wh", "area"), show="headings", height=10)
    for col, txt, w in (("name", "Piece Name", 180), ("size", "Size", 70), ("qty", "Qty", 60),
                        ("placed", "Placed", 60), ("wh", "W x H (in)", 130), ("area", "Area (sq in)", 110)):
        tree.heading(col, text=txt)
        tree.column(col, width=w, anchor="center" if col not in ("name",) else "w")
    for pr in m["piece_rows"]:
        tree.insert("", "end", values=(pr["name"], pr["size"], pr["qty"], pr["placed"], f"{pr['w_in']:.2f} x {pr['h_in']:.2f}", f"{pr['area_sq_in']:.2f}"))
    tree.pack(fill="both", expand=True, padx=10, pady=6)

    def _run_vba_excel():
        cfg["template_path"] = tpl_v.get().strip()
        save_report_settings(cfg)
        if not cfg["template_path"] or not os.path.isfile(cfg["template_path"]):
            messagebox.showwarning("Select Template", "Please select your C: drive default Excel Marker Report file first.", parent=win)
            return
        ext = os.path.splitext(cfg["template_path"]).__getitem__(1) or ".xls"
        out_f = filedialog.asksaveasfilename(
            parent=win,
            title="Save Generated VBA Excel Marker Report",
            defaultextension=ext,
            initialfile=f"{m['order_code']} {m['style_name']} -MarkerReport{ext}",
            filetypes=[("Excel Macro Report", f"*{ext}"), ("All files", "*.*")]
        )
        if not out_f:
            return
        try:
            saved = generate_vba_excel_report(parent, out_f, open_in_excel=True)
            win.destroy()
        except Exception as exc:
            messagebox.showerror("VBA Excel Report Error", str(exc), parent=win)

    bf = tk.Frame(win, pady=8)
    bf.pack(fill="x", padx=10)
    tk.Button(bf, text="Generate & Open VBA Excel Report", bg="#c8f0c8", font=("Segoe UI", 8, "bold"), command=_run_vba_excel).pack(side="right", padx=4)
    tk.Button(bf, text="Close", width=10, command=win.destroy).pack(side="right", padx=4)
