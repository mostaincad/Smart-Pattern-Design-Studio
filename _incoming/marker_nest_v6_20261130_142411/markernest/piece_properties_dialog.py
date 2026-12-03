"""Complete 27-Column Industrial `Piece properties` Master Table (`image_rJCd0h.png` full feature set) for MarkerNest."""
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from shapely.affinity import scale
from .settings_store import load_user_settings, save_user_settings

COLUMNS = (
    ("no", "No", 38),
    ("name", "Name", 136),
    ("size", "Size", 64),
    ("qty", "Quantity", 62),
    ("placed_total", "Placed / Total", 84),
    ("rot_type", "Rotation type", 88),
    ("rotation", "Rotation", 68),
    ("flip_type", "Flip type", 84),
    ("flip", "Flip", 58),
    ("tilt", "Tilt (°)", 54),
    ("init_ang", "Init. Ang (°)", 76),
    ("init_flip", "Initial flip", 74),
    ("blk_top", "Block upper edge (cm)", 122),
    ("blk_bot", "Block lower edge (cm)", 122),
    ("blk_left", "Block left (cm)", 92),
    ("blk_right", "Block right (cm)", 94),
    ("gap_cm", "Gap (cm)", 64),
    ("shrink_x", "Shrink X (%)", 78),
    ("shrink_y", "Shrink Y (%)", 78),
    ("weft_g", "Weft align g.", 84),
    ("warp_g", "Warp align g.", 84),
    ("ww_dep", "Warp & Weft dependency", 132),
    ("ww_grid", "Warp & Weft grid", 106),
    ("group", "Group", 80),
    ("shade_type", "Shade Type", 84),
    ("shade_area", "Shade Area", 78),
    ("desc", "Piece description", 160),
)

DROPDOWN_CHOICES = {
    "rot_type": ("Instance", "Group", "Pair", "bundle", "free", "straight"),
    "rotation": ("180°", "0°", "90°", "Any"),
    "flip_type": ("Independent", "Pair"),
    "flip": ("None", "X", "Y", "XY"),
    "init_flip": ("None", "X", "Y", "XY"),
    "weft_g": ("Independent", "Grouped"),
    "warp_g": ("Independent", "Grouped"),
    "ww_dep": ("Independent", "Grouped"),
    "ww_grid": ("Independent", "Grouped"),
    "group": ("-", "Grouped"),
    "shade_type": ("Independent", "Group", "Size"),
    "shade_area": ("None", "Fabric", "Roll"),
}

EDITABLE_COLS = set(DROPDOWN_CHOICES.keys()) | {
    "name", "size", "qty", "tilt", "init_ang", "blk_top", "blk_bot",
    "blk_left", "blk_right", "gap_cm", "shrink_x", "shrink_y", "desc"
}

def build_master_piece_rows(app, show_instances=False, name_filter=""):
    """Build live table rows for all loaded pieces (including `[FY]` mirrored instances when `show_instances=True`)."""
    pieces = list(getattr(app, "pieces", None) or getattr(app, "parts", None) or list())
    if not pieces and getattr(app, "groups", None):
        from markernest.nesting import Piece
        for g in app.groups:
            b_nm = g.get("base", "PIECE")
            poly_g = g.get("thumb")
            for sz_k, q_v in (g.get("need") or {}).items():
                if int(q_v) > 0 and poly_g is not None:
                    pieces.append(Piece(name=f"{sz_k}_{b_nm}", poly=poly_g, qty=int(q_v), size=sz_k, base_name=b_nm))
    placements = list(app.result.placements) if getattr(app, "result", None) else list()
    placed_counts = dict()
    for pl in placements:
        k = (pl.size or "STD", pl.base or pl.name)
        placed_counts[k] = placed_counts.get(k, 0) + 1

    saved_overrides = load_user_settings().get("piece_overrides", {})
    flt = name_filter.strip().lower()
    rows = list()
    row_no = 1

    for p_idx, pc in enumerate(pieces):
        bname = pc.base_name or pc.name
        sz = pc.size or "STD"
        ov = saved_overrides.get(f"{sz}::{bname}", {})
        if flt and flt not in bname.lower() and flt not in sz.lower():
            continue

        tot_q = max(1, int(pc.qty))
        pl_q = placed_counts.get((sz, bname), 0)
        gmode = pc.grain_mode or "bi"
        rot_str = ov.get("rotation") or ("180°" if gmode == "bi" else ("0°" if gmode in ("one", "oneway") else "Any"))
        grp_val = getattr(pc, "group_name", None) or ov.get("group") or "-"

        iter_count = tot_q if show_instances else 1
        for inst_i in range(iter_count):
            inst_placed = (1 if inst_i < pl_q else 0) if show_instances else min(pl_q, tot_q)
            inst_tot = 1 if show_instances else tot_q
            is_fy_copy = False  # never label a copy as mirrored unless its geometry really is
            disp_name = f"{bname} [FY]" if is_fy_copy else (f"{bname} #{inst_i+1}" if (show_instances and tot_q > 1) else bname)
            flip_val = "Y" if is_fy_copy else (getattr(pc, "flip_mode", None) or ov.get("flip", "None"))

            rows.append({
                "piece_idx": p_idx,
                "piece_obj": pc,
                "no": str(row_no),
                "name": disp_name,
                "size": sz,
                "qty": str(inst_tot),
                "placed_total": f"{inst_placed}/{inst_tot}",
                "rot_type": getattr(pc, "rot_type", None) or ov.get("rot_type", "Instance"),
                "rotation": rot_str,
                "flip_type": getattr(pc, "flip_type", None) or ov.get("flip_type", "Independent"),
                "flip": flip_val,
                "tilt": f"{float(getattr(pc, 'grain_tol', ov.get('tilt', 0.0))):g}",
                "init_ang": f"{float(getattr(pc, 'init_ang', ov.get('init_ang', 0.0))):g}",
                "init_flip": getattr(pc, "init_flip", None) or ov.get("init_flip", "None"),
                "blk_top": f"{float(getattr(pc, 'blk_top', ov.get('blk_top', 0.0))):g}",
                "blk_bot": f"{float(getattr(pc, 'blk_bot', ov.get('blk_bot', 0.0))):g}",
                "blk_left": f"{float(getattr(pc, 'blk_left', ov.get('blk_left', 0.0))):g}",
                "blk_right": f"{float(getattr(pc, 'blk_right', ov.get('blk_right', 0.0))):g}",
                "gap_cm": f"{float(getattr(pc, 'gap_cm', ov.get('gap_cm', 0.0))):g}",
                "shrink_x": f"{float(getattr(pc, 'shrink_x', ov.get('shrink_x', 0.0))):g}",
                "shrink_y": f"{float(getattr(pc, 'shrink_y', ov.get('shrink_y', 0.0))):g}",
                "weft_g": getattr(pc, "weft_g", None) or ov.get("weft_g", "Independent"),
                "warp_g": getattr(pc, "warp_g", None) or ov.get("warp_g", "Independent"),
                "ww_dep": getattr(pc, "ww_dep", None) or ov.get("ww_dep", "Independent"),
                "ww_grid": getattr(pc, "ww_grid", None) or ov.get("ww_grid", "Independent"),
                "group": grp_val,
                "shade_type": getattr(pc, "shade_type", None) or ov.get("shade_type", "Independent"),
                "shade_area": getattr(pc, "shade_area", None) or ov.get("shade_area", "None"),
                "desc": getattr(pc, "description", None) or ov.get("desc", ""),
            })
            row_no += 1
    return rows

def apply_master_table_changes(app, table_rows):
    """Apply all table edits to real Piece objects AND persist them into `user_settings.json`."""
    if not table_rows:
        return
    qty_acc = dict()
    for r in table_rows:
        idx = r["piece_idx"]
        qty_acc[idx] = qty_acc.get(idx, 0) + max(1, int(float(r.get("qty", 1))))

    settings = load_user_settings()
    overrides = dict(settings.get("piece_overrides", {}))
    applied_pcs = set()

    for r in table_rows:
        idx = r["piece_idx"]
        pc = r["piece_obj"]
        if idx in applied_pcs:
            continue
        applied_pcs.add(idx)

        raw_n = str(r["name"]).replace(" [FY]", "").split(" #").__getitem__(0).strip()
        clean_name = raw_n or (pc.base_name or pc.name)
        sz = str(r["size"]).strip() or (pc.size or "STD")
        pc.base_name = clean_name
        pc.size = sz
        pc.name = f"{sz}_{clean_name}" if sz != "STD" else clean_name
        pc.qty = qty_acc[idx]

        rot_txt = str(r["rotation"]).strip()
        if "180" in rot_txt:
            pc.grain_mode = "bi"
        elif "0" in rot_txt and "180" not in rot_txt:
            pc.grain_mode = "one"
        else:
            pc.grain_mode = "none"

        pc.rot_type = str(r["rot_type"]).strip()
        pc.flip_type = str(r["flip_type"]).strip()
        pc.flip_mode = str(r["flip"]).strip()
        pc.grain_tol = float(r.get("tilt", 0.0) or 0.0)
        pc.init_ang = float(r.get("init_ang", 0.0) or 0.0)
        pc.init_flip = str(r.get("init_flip", "None")).strip()
        pc.blk_top = float(r.get("blk_top", 0.0) or 0.0)
        pc.blk_bot = float(r.get("blk_bot", 0.0) or 0.0)
        pc.blk_left = float(r.get("blk_left", 0.0) or 0.0)
        pc.blk_right = float(r.get("blk_right", 0.0) or 0.0)
        pc.gap_cm = float(r.get("gap_cm", 0.0) or 0.0)
        pc.shrink_x = float(r.get("shrink_x", 0.0) or 0.0)
        pc.shrink_y = float(r.get("shrink_y", 0.0) or 0.0)
        pc.weft_g = str(r.get("weft_g", "Independent")).strip()
        pc.warp_g = str(r.get("warp_g", "Independent")).strip()
        pc.ww_dep = str(r.get("ww_dep", "Independent")).strip()
        pc.ww_grid = str(r.get("ww_grid", "Independent")).strip()
        pc.group_name = str(r.get("group", "-")).strip()
        pc.shade_type = str(r.get("shade_type", "Independent")).strip()
        pc.shade_area = str(r.get("shade_area", "None")).strip()
        pc.description = str(r.get("desc", "")).strip()

        overrides[f"{sz}::{clean_name}"] = {
            "rot_type": pc.rot_type,
            "rotation": rot_txt,
            "flip_type": pc.flip_type,
            "flip": pc.flip_mode,
            "tilt": pc.grain_tol,
            "init_ang": pc.init_ang,
            "init_flip": pc.init_flip,
            "blk_top": pc.blk_top,
            "blk_bot": pc.blk_bot,
            "blk_left": pc.blk_left,
            "blk_right": pc.blk_right,
            "gap_cm": pc.gap_cm,
            "shrink_x": pc.shrink_x,
            "shrink_y": pc.shrink_y,
            "weft_g": pc.weft_g,
            "warp_g": pc.warp_g,
            "ww_dep": pc.ww_dep,
            "ww_grid": pc.ww_grid,
            "group": pc.group_name,
            "shade_type": pc.shade_type,
            "shade_area": pc.shade_area,
            "desc": pc.description,
        }

    save_user_settings({"piece_overrides": overrides})
    if hasattr(app, "b") and "oneway" in app.b and "nograin" in app.b:
        all_one = all(r.get("rotation") == "0?" and r.get("group") == "Grouped" for r in table_rows)
        app.b["oneway"].set(bool(all_one))
        app.b["nograin"].set(False)
    if hasattr(app, "refresh_all"):
        app.refresh_all()

def open_piece_properties_dialog(app, piece_idx=None, placement_idx=None):
    """Open the Full 27-Column Industrial `Piece properties` Master Table (`image_rJCd0h.png`)."""
    if not (getattr(app, "pieces", None) or getattr(app, "parts", None) or getattr(app, "groups", None) or getattr(app, "_tray_piece_map", None) or getattr(getattr(app, "result", None), "placements", None)):
        messagebox.showinfo("Piece properties", "No pattern file imported yet. Please import a file (.spd, .gem, .dxf) first.")
        return

    win = tk.Toplevel(app)
    win.title("Piece properties")
    win.geometry("1280x680")
    win.transient(app)
    win.grab_set()

    top_bar = tk.Frame(win, bg="#f3f4f6", bd=1, relief="raised", padx=6, pady=4)
    top_bar.pack(side="top", fill="x")

    tk.Label(top_bar, text="Search by piece name", bg="#f3f4f6", font=("Segoe UI", 8)).pack(side="left", padx=(2, 6))
    search_var = tk.StringVar(value="")
    ent_search = ttk.Entry(top_bar, textvariable=search_var, width=22)
    ent_search.pack(side="left", padx=(0, 4))

    show_inst_var = tk.BooleanVar(value=False)
    current_rows = list()

    mid_frame = tk.Frame(win, bg="white")
    mid_frame.pack(side="top", fill="both", expand=True)

    style = ttk.Style(win)
    style.configure("PieceProp.Treeview", rowheight=22, font=("Segoe UI", 8))
    style.configure("PieceProp.Treeview.Heading", font=("Segoe UI", 8, "bold"))

    col_ids = [c.__getitem__(0) for c in COLUMNS]
    tree = ttk.Treeview(mid_frame, columns=col_ids, show="headings", style="PieceProp.Treeview", selectmode="extended")
    tree.tag_configure("grouped_row", background="#fed7aa")

    for cid, htext, cwidth in COLUMNS:
        tree.heading(cid, text=htext)
        tree.column(cid, width=cwidth, minwidth=36, anchor="center" if cid not in ("name", "desc") else "w")

    vsb = ttk.Scrollbar(mid_frame, orient="vertical", command=tree.yview)
    hsb = ttk.Scrollbar(mid_frame, orient="horizontal", command=tree.xview)
    tree.configure(yscrollcommand=vsb.set, xscrollcommand=hsb.set)
    vsb.pack(side="right", fill="y")
    hsb.pack(side="bottom", fill="x")
    tree.pack(side="left", fill="both", expand=True)

    def _refresh_row_visual(iid):
        idx_r = int(iid)
        r = current_rows[idx_r]
        tags = ("grouped_row",) if r["group"] == "Grouped" else ()
        tree.item(iid, values=[r[cid] for cid in col_ids], tags=tags)

    def _reload_table():
        nonlocal current_rows
        tree.delete(*tree.get_children())
        current_rows = build_master_piece_rows(app, show_instances=show_inst_var.get(), name_filter=search_var.get())
        for idx_r, r in enumerate(current_rows):
            tags = ("grouped_row",) if r["group"] == "Grouped" else ()
            tree.insert("", "end", iid=str(idx_r), values=[r[cid] for cid in col_ids], tags=tags)

    ttk.Button(top_bar, text="Search", width=8, command=_reload_table).pack(side="left", padx=(0, 12))
    ttk.Checkbutton(top_bar, text="Show all piece instances", variable=show_inst_var, command=_reload_table).pack(side="left", padx=(0, 16))

    ent_search.bind("<Return>", lambda e: _reload_table())

    def _get_target_iids():
        sel = tree.selection()
        return sel if sel else tree.get_children()

    def _batch_set(col_key, val):
        for iid in _get_target_iids():
            current_rows[int(iid)][col_key] = val
            _refresh_row_visual(iid)

    def _batch_cycle_rot():
        order = ("180°", "0°", "90°", "Any")
        for iid in _get_target_iids():
            cur = current_rows[int(iid)]["rotation"]
            nxt = order[(order.index(cur) + 1) % len(order)] if cur in order else "180°"
            current_rows[int(iid)]["rotation"] = nxt
            _refresh_row_visual(iid)

    def _batch_set_gap():
        g_val = simpledialog.askfloat("Piece Gap (cm)", "Enter Gap (cm) for selected rows:", initialvalue=0.0, minvalue=0.0, maxvalue=50.0, parent=win)
        if g_val is not None:
            _batch_set("gap_cm", f"{g_val:g}")

    def _batch_reset():
        for iid in _get_target_iids():
            r = current_rows[int(iid)]
            r.update({"rotation": "180°", "flip": "None", "tilt": "0", "init_ang": "0", "init_flip": "None", "blk_top": "0", "blk_bot": "0", "blk_left": "0", "blk_right": "0", "gap_cm": "0", "shrink_x": "0", "shrink_y": "0", "group": "-"})
            _refresh_row_visual(iid)

    # 7 Industrial Batch Toolbar Actions (`image_rJCd0h.png` top-right icons)

    def _select_all_rows(e=None):
        all_items = tree.get_children()
        if all_items:
            tree.focus_set()
            tree.selection_set(*all_items)
            tree.focus(all_items.__getitem__(0))
        return "break"

    def _preset_bundle_one_gmt():
        targs = tree.selection() or tree.get_children()
        size_order = list()
        grp_palette = ("Group 1", "Group 2", "Group 3", "Group 4", "Grouped")
        for iid in targs:
            r = current_rows[int(iid)]
            sz = r.get("size", "STD")
            if sz not in size_order:
                size_order.append(sz)
            g_lbl = grp_palette[size_order.index(sz) % len(grp_palette)]
            r["rot_type"] = "bundle"
            r["rotation"] = "180?"
            r["flip"] = "None"
            r["init_flip"] = "None"
            r["group"] = g_lbl
            _refresh_row_visual(iid)

    def _preset_free_all_part():
        targs = tree.selection() or tree.get_children()
        for iid in targs:
            r = current_rows[int(iid)]
            r["rot_type"] = "free"
            r["rotation"] = "180?"
            r["flip"] = "None"
            r["init_flip"] = "None"
            r["group"] = "-"
            _refresh_row_visual(iid)

    def _preset_straight_move():
        targs = tree.selection() or tree.get_children()
        for iid in targs:
            r = current_rows[int(iid)]
            r["rot_type"] = "straight"
            r["rotation"] = "180?"
            r["flip"] = "None"
            r["init_flip"] = "None"
            r["group"] = "Grouped"
            _refresh_row_visual(iid)

    ttk.Button(top_bar, text="bundle (one gmt)", width=16, command=_preset_bundle_one_gmt).pack(side="left", padx=(0, 3))
    ttk.Button(top_bar, text="free (all part)", width=13, command=_preset_free_all_part).pack(side="left", padx=(0, 3))
    ttk.Button(top_bar, text="straight / move", width=15, command=_preset_straight_move).pack(side="left", padx=(0, 6))

    for b_lbl, b_cmd in (
        ("Reset", _batch_reset),
        ("Gap (cm)", _batch_set_gap),
        ("Ungroup", lambda: _batch_set("group", "-")),
        ("Group", lambda: _batch_set("group", "Grouped")),
        ("Flip Y", lambda: _batch_set("flip", "Y")),
        ("Flip X", lambda: _batch_set("flip", "X")),
        ("Rot ↻", _batch_cycle_rot),
    ):
        ttk.Button(top_bar, text=b_lbl, width=8, command=b_cmd).pack(side="right", padx=2)

    # Inline Double-Click Cell Editor (Combobox for dropdowns, Entry for numeric/text)
    def _on_cell_double_click(ev):
        if tree.identify("region", ev.x, ev.y) != "cell":
            return
        row_iid = tree.identify_row(ev.y)
        col_ref = tree.identify_column(ev.x)
        if not row_iid or not col_ref:
            return
        col_idx = int(col_ref.replace("#", "")) - 1
        cid = col_ids[col_idx]
        if cid not in EDITABLE_COLS:
            return
        bbox = tree.bbox(row_iid, col_ref)
        if not bbox:
            return
        x0, y0, bw, bh = bbox
        idx_r = int(row_iid)
        edit_var = tk.StringVar(value=current_rows[idx_r][cid])

        if cid in DROPDOWN_CHOICES:
            ed = ttk.Combobox(tree, textvariable=edit_var, values=DROPDOWN_CHOICES[cid], state="readonly")
        else:
            ed = ttk.Entry(tree, textvariable=edit_var)
        ed.place(x=x0, y=y0, width=max(bw, 76), height=bh)
        ed.focus_set()

        def _commit(e=None):
            current_rows[idx_r][cid] = edit_var.get()
            _refresh_row_visual(row_iid)
            ed.destroy()

        ed.bind("<<ComboboxSelected>>", _commit)
        ed.bind("<Return>", _commit)
        ed.bind("<FocusOut>", _commit)
        ed.bind("<Escape>", lambda e: ed.destroy())

    tree.bind("<Double-1>", _on_cell_double_click)

    bot_bar = tk.Frame(win, bg="#f3f4f6", bd=1, relief="raised", padx=8, pady=6)
    bot_bar.pack(side="bottom", fill="x")

    def _preview_selected():
        sel_iids = tree.selection()
        idx_r = int(sel_iids.__getitem__(0)) if sel_iids else 0
        if not current_rows:
            return
        r_item = current_rows[idx_r]
        pc = r_item["piece_obj"]
        pv = tk.Toplevel(win)
        pv.title(f"Piece Preview — {r_item['name']} ({r_item['size']})")
        pv.geometry("420x380")
        pv.transient(win)
        cv = tk.Canvas(pv, bg="white", width=400, height=300)
        cv.pack(fill="both", expand=True, padx=8, pady=8)
        bx0, by0, bx1, by1 = pc.poly.bounds
        sc_k = min(340.0 / max(bx1 - bx0, 1e-6), 240.0 / max(by1 - by0, 1e-6))
        disp_poly = scale(pc.poly, 1.0, -1.0, origin="center") if r_item["flip"] == "Y" else pc.poly
        pts = [v for x, y in disp_poly.exterior.coords for v in (30 + (x - bx0) * sc_k, 270 - (y - by0) * sc_k)]
        cv.create_polygon(pts, fill="#ffb199", outline="#111111", width=2)
        info_s = f"Name: {r_item['name']} | Size: {r_item['size']} | Qty: {r_item['qty']} | Area: {pc.poly.area/100.0:.2f} cm² | W×H: {(bx1-bx0)/10.0:.1f}×{(by1-by0)/10.0:.1f} cm"
        tk.Label(pv, text=info_s, font=("Segoe UI", 8, "bold")).pack(pady=(0, 6))

    def _on_ok():
        try:
            apply_master_table_changes(app, current_rows)
            win.destroy()
        except Exception as ex:
            messagebox.showerror("Save Properties Error", str(ex), parent=win)

    ttk.Button(bot_bar, text="Preview", width=11, command=_preview_selected).pack(side="left")
    ttk.Button(bot_bar, text="Cancel", width=10, command=win.destroy).pack(side="right", padx=(6, 0))
    ttk.Button(bot_bar, text="OK", width=10, command=_on_ok).pack(side="right")

    _reload_table()
