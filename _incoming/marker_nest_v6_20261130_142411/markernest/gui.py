
try:
    from unified_settings import UnifiedApplicationSettingsDialog
    from piece_properties import PiecePropertiesDialog
except Exception:
    try:
        from markernest.unified_settings import UnifiedApplicationSettingsDialog
        from markernest.piece_properties import PiecePropertiesDialog
    except Exception:
        pass

from piece_properties import PiecePropertiesDialog
import math
"""MarkerNest GUI - piece tray on top, marker window in the middle, results panel and status bar
(layout modelled on commercial nesting software)."""
import os, queue, threading, time, traceback
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from shapely.affinity import translate
from shapely.geometry import Point

from . import io, order, spd
from .nesting import Result, _map, nest
from .manual_nesting import (
    _buffer_col,
    _build_placed_cols,
    _in_fabric_bounds,
    _overlaps_cols,
    align_placement_to_grain,
    delete_placement,
    find_first_safe_spot,
    flip_placement,
    pack_left_bottom,
    recompute_result,
    refresh_piece_labels,
    replicate_group,
    rotate_placement,
    snap_placement_position,
)

UNITS = {"mm": 1.0, "cm": 10.0, "inch": 25.4}
PALETTE = ["#ffb199", "#80aaff", "#ffaa66", "#66e6f2", "#ffff80", "#80f0a0", "#c8c8c8", "#f0a0e0"]
BLUE = "#0a1cff"


def lighten(hexcol, f=0.55):
    try:
        h = hexcol.lstrip("#")
        r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
        return "#%02x%02x%02x" % tuple(int(v + (255 - v) * f) for v in (r, g, b))
    except Exception:
        return "#cccccc"


def hms(sec):
    sec = int(max(sec, 0))
    return f"{sec // 3600:02d}:{sec % 3600 // 60:02d}:{sec % 60:02d}"


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title("MarkerNest - Marker Nesting")
        self.geometry("1440x850")
        self.minsize(1000, 640)
        # ---------------- state
        self.rows = []                 # order rows {size,file,qty}
        self.pieces = []               # list[Piece] (after material filter)
        self.groups = []               # tray groups
        self.sizes = []
        self.size_color = {}
        self.spd_colors = {}
        self.materials = []
        self.material = tk.StringVar(value="")
        self.result = None
        self.best_key = None
        self.first_res = None
        self.last_imp = None
        self.last_time = 0.0
        self.history = []
        self.running = False
        self.q = queue.Queue()
        self.stop_ev = threading.Event()
        self.t0 = 0.0
        self.start_clock = ""
        self.passes_done = 0
        self.passes_total = 0
        self.zoom = 0.3
        self.auto_fit = True
        self.width_mm = 1651.0
        self.unit = tk.StringVar(value="inch")
        self.sel = None
        self.sel_item = None
        self._drag = None
        self._tray_piece_map = {}
        self._tray_size_map = {}
        self.origin = (6, 30)
        self.v = {k: tk.StringVar(value=val) for k, val in
                  dict(spacing="0", margin="0", passes="32", gtol="0", notch="6", th="12").items()}
        self.b = {k: tk.BooleanVar(value=val) for k, val in
                  dict(flip=False, oneway=False, nograin=False, r0=True, r90=False, r180=True, r270=False).items()}
        self.show = {k: tk.BooleanVar(value=True) for k in ("labels", "grain", "internal", "notch", "drill")}
        self.show["seam"] = tk.BooleanVar(value=False)
        self.show_panel = tk.BooleanVar(value=True)
        self._build_menu()
        self._build_toolbar()
        self._build_status()
        self._build_tray()
        self._build_marker()
        self._build_results()
        self.bind("<F5>", lambda e: self.start())
        self.bind("<Escape>", lambda e: self.stop())
        self.bind("<Control-o>", lambda e: self.open_spd())
        self.bind("<plus>", lambda e: self.zoom_by(1.25))
        self.bind("<minus>", lambda e: self.zoom_by(0.8))
        self.after(150, self.fit_view)
        try:
            from markernest.settings_store import load_user_settings
            _saved = load_user_settings()
            if "unit" in _saved and _saved["unit"] in UNITS:
                self.unit.set(_saved["unit"])
            for _k in ("spacing", "margin", "passes", "gtol"):
                _sk = "edge_margin" if _k == "margin" else _k
                if _sk in _saved and _k in self.v:
                    self.v[_k].set(str(_saved[_sk]))
            if "fabric_width" in _saved:
                self.w_var.set(str(_saved["fabric_width"]))
                self._apply_width()
        except Exception:
            pass
        self.refresh_all()

    # ------------------------------------------------------------------ units
    def umm(self):
        return UNITS[self.unit.get()]

    def fmt(self, mm):
        return f"{mm / self.umm():.2f} {self.unit.get()}"

    # ------------------------------------------------------------------ UI build
    def _build_menu(self):
        m = tk.Menu(self)
        f = tk.Menu(m, tearoff=0)
        f.add_command(label="Open SPD project...   Ctrl+O", command=self.open_spd)
        f.add_command(label="Open DXF pieces...", command=self.open_dxf)
        f.add_separator()
        f.add_command(label="Open Marker (.smn)...", command=self.open_smn)
        f.add_command(label="Save Marker (.smn)...", command=self.save_smn)
        f.add_command(label="Load order JSON...", command=self.load_order)
        f.add_command(label="Demo (S / M / L)", command=self.demo)
        f.add_separator()
        f.add_command(label="Save marker as DXF...", command=lambda: self.export("dxf"))
        f.add_command(label="Export PLT (HPGL)...", command=self.export_plt_dialog)
        f.add_command(label="Plotter Setup...", command=self.plotter_setup_dialog)
        f.add_separator()
        f.add_command(label="Marker Report & Complete Package...", command=self.marker_report_dialog)
        f.add_command(label="Save marker as SVG...", command=lambda: self.export("svg"))
        f.add_separator()
        f.add_command(label="Exit", command=self.destroy)
        m.add_cascade(label="File", menu=f)
        n = tk.Menu(m, tearoff=0)
        n.add_command(label="Start nesting   F5", command=self.start)
        n.add_command(label="Stop   Esc", command=self.stop)
        m.add_cascade(label="Nest", menu=n)
        p = tk.Menu(m, tearoff=0)
        p.add_command(label="Order: sizes & quantities...", command=self.order_dialog)
        p.add_command(label="Piece properties", command=self.open_piece_properties_dialog)
        self.mat_menu = tk.Menu(p, tearoff=0)
        p.add_cascade(label="Material", menu=self.mat_menu)
        m.add_cascade(label="Piece", menu=p)
        s = tk.Menu(m, tearoff=0)
        s.add_command(label="Marker settings...", command=self.settings_dialog)
        u = tk.Menu(s, tearoff=0)
        for k in UNITS:
            u.add_radiobutton(label=k, variable=self.unit, value=k, command=self.refresh_all)
        s.add_cascade(label="Display unit", menu=u)
        m.add_cascade(label="Marker settings", menu=s)
        v = tk.Menu(m, tearoff=0)
        v.add_command(label="Zoom in   +", command=lambda: self.zoom_by(1.25))
        v.add_command(label="Zoom out   -", command=lambda: self.zoom_by(0.8))
        v.add_command(label="Fit to width", command=self.fit_view)
        v.add_separator()
        for k, lab in (("labels", "Piece labels"), ("grain", "Grain lines"), ("internal", "Internal lines"),
                       ("notch", "Notches"), ("drill", "Drill holes"), ("seam", "Sewing line")):
            v.add_checkbutton(label=lab, variable=self.show[k], command=self.draw_marker)
        v.add_separator()
        v.add_checkbutton(label="Nesting results panel", variable=self.show_panel, command=self.toggle_panel)
        m.add_cascade(label="View", menu=v)
        a = tk.Menu(m, tearoff=0)
        a.add_command(label="Application Settings", command=self.open_master_settings_dialog)
        m.add_cascade(label="Application settings", menu=a)
        ab = tk.Menu(m, tearoff=0)
        ab.add_command(label="About MarkerNest", command=lambda: messagebox.showinfo(
            "About", "MarkerNest 0.5\nGarment marker nesting\nDXF / SPD / order JSON input"))
        m.add_cascade(label="About", menu=ab)
        self.config(menu=m)

    def _build_toolbar(self):
        tb = tk.Frame(self, bg="#e9e9ee", bd=1, relief="raised")
        tb.pack(side="top", fill="x")

        def btn(text, cmd, w=11, bg=None):
            b = tk.Button(tb, text=text, command=cmd, width=w, relief="groove", bg=bg or "#f4f4f8")
            b.pack(side="left", padx=2, pady=3)
            return b
        btn("Open SPD", self.open_spd)
        btn("Open DXF", self.open_dxf)
        btn("Order / Sizes", self.order_dialog, 13)
        btn("Piece Properties", self.open_piece_properties, 14, "#fff7e6")
        btn("Settings", self.settings_dialog, 9)
        tk.Frame(tb, width=8, bg="#e9e9ee").pack(side="left")
        btn("\u25b6  NEST (F5)", self.start, 14, "#c8f0c8")
        btn("\u25a0  Stop", self.stop, 9, "#f4c8c8")
        tk.Frame(tb, width=8, bg="#e9e9ee").pack(side="left")
        btn("Zoom +", lambda: self.zoom_by(1.25), 8)
        btn("Zoom -", lambda: self.zoom_by(0.8), 8)
        btn("Fit", self.fit_view, 6)
        tk.Frame(tb, width=8, bg="#e9e9ee").pack(side="left")
        btn("Save DXF", lambda: self.export("dxf"), 9)
        btn("Save SVG", lambda: self.export("svg"), 9)
        tk.Frame(tb, width=8, bg="#e9e9ee").pack(side="left")
        btn("Open SMN", self.open_smn, 9, "#e6f2ff")
        btn("Save SMN", self.save_smn, 9, "#e6f2ff")
        tk.Frame(tb, width=8, bg="#e9e9ee").pack(side="left")
        btn("Export PLT", self.export_plt_dialog, 10, "#fff2cc")
        btn("Marker Report", self.marker_report_dialog, 12, "#d9ead3")
        btn("Open GEM", self.open_gem, 11, "#e6f7ff")

    def _build_status(self):
        sb = tk.Frame(self, bd=1, relief="sunken")
        sb.pack(side="bottom", fill="x")
        self.pbar = ttk.Progressbar(sb, length=170, mode="determinate")
        self.pbar.pack(side="left", padx=4, pady=2)
        self.st = {}
        for k, w in (("placed", 16), ("eff", 16), ("len", 26), ("wid", 22), ("h", 20), ("v", 20), ("sel", 60)):
            l = tk.Label(sb, text="", width=w, relief="sunken", anchor="center", bd=1)
            l.pack(side="left", padx=1, pady=1, fill="y", expand=(k == "sel"))
            self.st[k] = l

    def _build_tray(self):
        self.tray_frame = tk.Frame(self, bg="white", bd=1, relief="sunken")
        self.tray_frame.pack(side="top", fill="x")
        self.tray = tk.Canvas(self.tray_frame, height=230, bg="white", highlightthickness=0)
        hs = tk.Scrollbar(self.tray_frame, orient="horizontal", command=self.tray.xview)
        self.tray.configure(xscrollcommand=hs.set)
        hs.pack(side="bottom", fill="x")
        self.tray.pack(side="top", fill="x")
        self.tray.bind("<MouseWheel>", lambda e: self.tray.xview_scroll(-1 if e.delta > 0 else 1, "units"))
        self.tray.bind("<Button-1>", self.on_tray_click)
        self.tray.bind("<Motion>", self.on_tray_motion)

    def _build_marker(self):
        fr = tk.Frame(self)
        fr.pack(side="top", fill="both", expand=True)
        self.canvas = tk.Canvas(fr, bg="#808080", highlightthickness=0)
        hs = tk.Scrollbar(fr, orient="horizontal", command=self.canvas.xview)
        vs = tk.Scrollbar(fr, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=hs.set, yscrollcommand=vs.set)
        hs.pack(side="bottom", fill="x")
        vs.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        c = self.canvas
        c.bind("<Configure>", self.on_resize)
        c.bind("<Motion>", self.on_motion)
        c.bind("<MouseWheel>", self.on_wheel)
        c.bind("<Button-4>", lambda e: self.on_wheel(e, 120))
        c.bind("<Button-5>", lambda e: self.on_wheel(e, -120))
        c.bind("<ButtonPress-2>", lambda e: c.scan_mark(e.x, e.y))
        c.bind("<B2-Motion>", lambda e: c.scan_dragto(e.x, e.y, gain=1))
        c.bind("<ButtonPress-1>", self.on_canvas_press)
        c.bind("<B1-Motion>", self.on_canvas_drag)
        c.bind("<ButtonRelease-1>", self.on_canvas_release)
        c.bind("<Button-3>", self.on_canvas_right_click)

    def _build_results(self):
        f = tk.Frame(self, bg="white", bd=1, relief="solid")
        self.res = f
        hdr = tk.Frame(f, bg="white")
        hdr.pack(fill="x")
        tk.Label(hdr, text="Nesting results.", bg="white", anchor="w").pack(side="left", padx=4)
        tk.Button(hdr, text="x", bg="#d01010", fg="white", relief="flat", width=2,
                  command=lambda: (self.show_panel.set(False), self.toggle_panel())).pack(side="right")
        self.graph = tk.Canvas(f, width=420, height=78, bg=BLUE, highlightthickness=0)
        self.graph.pack()
        g = tk.Frame(f, bg="white")
        g.pack(fill="x", padx=4, pady=2)
        for j, t in enumerate(("Efficiency", "Length", "Time")):
            tk.Label(g, text=t, bg="white", anchor="e").grid(row=0, column=j + 1, sticky="e", padx=4)
        self.cells = {}
        for i, nm in enumerate(("Current", "Last improvement", "Draft improvement")):
            tk.Label(g, text=nm, bg="white", anchor="w", width=15).grid(row=i + 1, column=0, sticky="w")
            for j in range(3):
                l = tk.Label(g, text="", bg="#f4f4f4", relief="sunken", width=10 if j else 9, anchor="e")
                l.grid(row=i + 1, column=j + 1, padx=2, pady=1)
                self.cells[(i, j)] = l
        pb = tk.Frame(f, bg="white")
        pb.pack(fill="x", padx=4, pady=3)
        self.pc = tk.Canvas(pb, width=300, height=18, bg="white", highlightthickness=1, highlightbackground="#888")
        self.pc.pack(side="left")
        self.go_btn = tk.Button(pb, text="Start", width=7, command=self.toggle_run)
        self.go_btn.pack(side="right", padx=4)
        self.workers_lbl = tk.Label(f, text="Active workers: 0 (idle)", bg="white", anchor="w")
        self.workers_lbl.pack(fill="x", padx=4)
        self.foot = tk.Label(f, text="Started at --:--:--      ETA --:--:--", bg="white", anchor="w", relief="sunken")
        self.foot.pack(fill="x", padx=4, pady=(0, 4))
        self.show_panel.set(False)
        self._res_pos = None
        self._drag_res = {"x": 0, "y": 0}
        def _res_drag_start(ev):
            self._drag_res["x"] = ev.x_root - self.res.winfo_rootx()
            self._drag_res["y"] = ev.y_root - self.res.winfo_rooty()
        def _res_drag_move(ev):
            nx = max(0, min(self.winfo_width() - 120, ev.x_root - self.winfo_rootx() - self._drag_res["x"]))
            ny = max(0, min(self.winfo_height() - 60, ev.y_root - self.winfo_rooty() - self._drag_res["y"]))
            self._res_pos = (nx, ny)
            self.res.place(x=nx, y=ny, width=430)
            self.res.lift()
        for w_drag in (self.res, hdr, self.graph):
            w_drag.bind("<ButtonPress-1>", _res_drag_start)
            w_drag.bind("<B1-Motion>", _res_drag_move)
        self.toggle_panel()

    def toggle_panel(self):
        if self.show_panel.get():
            if self._res_pos is None:
                self._res_pos = (max(240, self.winfo_width() - 455), 85)
            nx, ny = self._res_pos
            self.res.place(x=nx, y=ny, width=430)
            self.res.lift()
        else:
            self.res.place_forget()

    # ------------------------------------------------------------------ order / loading
    def reset_settings(self):
        self.width_mm = 1651.0
        for k, val in dict(spacing="0", margin="0", passes="32", gtol="0", notch="6", th="12").items():
            self.v[k].set(val)
        self.rebuild()

    def _set_rows(self, rows, colors=None):
        self.rows = rows
        self.spd_colors = colors or {}
        self.rebuild()

    
    def open_master_settings_dialog(self):
        try:
            UnifiedApplicationSettingsDialog(self, getattr(self, "_on_settings_applied", None))
        except Exception as e:
            import tkinter.messagebox as mb
            mb.showerror("Settings Error", f"Cannot open settings: {e}")

    
    def open_piece_properties_dialog(self):
        try:
            from piece_properties import PiecePropertiesDialog
            p_list = []
            # Extract live pieces from order or canvas
            raw_pieces = getattr(self, "pieces", None) or getattr(self, "order_pieces", None)
            if raw_pieces:
                for idx, p in enumerate(raw_pieces):
                    p_name = getattr(p, "name", None) or (p.get("id") if isinstance(p, dict) else f"PIECE_{idx+1}")
                    p_size = getattr(p, "size", None) or (p.get("size") if isinstance(p, dict) else "ALL")
                    p_list.append({"name": str(p_name), "size": str(p_size), "qty": 1})
            
            # Fallback to realistic garment set if no order loaded yet
            if not p_list:
                p_list = [
                    {"name": "BACK 1X1", "size": "ALL", "qty": 4},
                    {"name": "UPPER 1X1", "size": "ALL", "qty": 4},
                    {"name": "LOWER 1X1", "size": "ALL", "qty": 4},
                    {"name": "SLEEVE 1X2", "size": "ALL", "qty": 8},
                    {"name": "COLLAR 1X2", "size": "ALL", "qty": 8},
                    {"name": "BAND 1X2", "size": "ALL", "qty": 8},
                    {"name": "POCKET 1X1", "size": "ALL", "qty": 4},
                    {"name": "CUFF 1X4", "size": "ALL", "qty": 16}
                ]
            PiecePropertiesDialog(self, p_list)
        except Exception as e:
            import tkinter.messagebox as mb
            mb.showerror("Properties Error", f"Cannot open piece properties: {e}")


    def open_gem(self, path=None):
        if not path:
            path = filedialog.askopenfilename(
                title="Open Gemini CAD .GEM Project",
                filetypes=[("Gemini CAD Pattern (*.gem)", "*.gem"), ("All files", "*.*")]
            )
        if not path:
            return
        try:
            from markernest.gem_importer import load_gem
            pcs, w_mm, rows, cols = load_gem(path)
            sizes = list(dict.fromkeys(r.get("size", "STD") for r in rows)) or ["STD"]
        except Exception as ex:
            messagebox.showerror("GEM Import Error", str(ex))
            return
        self.material.set("")
        self._set_rows([{"size": s, "file": path, "qty": 1} for s in sizes], cols)
        self.title(f"MarkerNest - {os.path.basename(path)}")


    def open_piece_properties(self):
        from markernest.piece_properties_dialog import open_piece_properties_dialog
        open_piece_properties_dialog(self)

    def open_spd(self, path=None):
        path = path or filedialog.askopenfilename(filetypes=[("SPD project", "*.spd"), ("All files", "*.*")])
        if not path:
            return
        try:
            info = spd.read_info(path)
            proj = spd.load_project(path)["project"]
            cols = {spd.canon(k): v for k, v in ((proj.get("x9_size_set") or {}).get("colors") or {}).items()}
            n_pieces = len(proj.get("pieces") or [])
            if n_pieces == 0:
                raise ValueError(
                    "SPD opened but contains 0 pieces. File may be empty or a binary variant "
                    "that still needs a deeper parse. Run: python spd_inspect.py \"" + path + "\"")
        except Exception as e:
            messagebox.showerror(
                "SPD error",
                str(e) + "\n\nTip: run  python spd_inspect.py  on this file and send the output "
                "if the SPDBIN / zlib payload still fails.")
            return
        self.material.set("")
        self._set_rows([{"size": s, "file": path, "qty": 1} for s in info["sizes"]], cols)
        self.title(f"MarkerNest - {info['name'] or os.path.basename(path)}")
        try:
            messagebox.showinfo(
                "SPD loaded",
                f"Project: {info.get('name') or os.path.basename(path)}\n"
                f"Sizes: {', '.join(info.get('sizes') or [])}\n"
                f"Pieces in project: {n_pieces}\n"
                f"Materials: {', '.join(info.get('materials') or ['(none)'])}")
        except Exception:
            pass

    def open_dxf(self):
        paths = filedialog.askopenfilenames(filetypes=[("DXF", "*.dxf"), ("All files", "*.*")])
        if paths:
            self._set_rows([{"size": os.path.splitext(os.path.basename(p))[0], "file": p, "qty": 1} for p in paths])

    def load_order(self):
        path = filedialog.askopenfilename(filetypes=[("JSON", "*.json")])
        if not path:
            return
        try:
            d, sizes = order.load_order(path)
        except Exception as e:
            messagebox.showerror("Order error", str(e))
            return
        self.width_mm = float(d.get("width", self.width_mm))
        self.v["spacing"].set(str(d.get("spacing", 3)))
        self.v["margin"].set(str(d.get("margin", 0)))
        self._set_rows([{"size": s["size"], "file": s.get("file") or "", "qty": int(s["qty"])} for s in sizes])

    def demo(self):
        self._set_rows([{"size": "S", "file": "", "qty": 2, "scale": 0.92}, {"size": "M", "file": "", "qty": 2},
                        {"size": "L", "file": "", "qty": 2, "scale": 1.08}])

    def rots(self):
        r = [a for a, k in ((0, "r0"), (90, "r90"), (180, "r180"), (270, "r270")) if self.b[k].get()]
        return r or [0]

    def rebuild(self):
        """Build Piece objects from the order rows; refresh tray and marker."""
        self.stop_run()
        try:
            mode = "none" if self.b["nograin"].get() else ("oneway" if self.b["oneway"].get() else "bi")
            rows = [dict(r) for r in self.rows if int(r.get("qty", 0)) > 0]
            pcs = order.build_pieces(rows, self.rots(), None, self.b["flip"].get(), demo=False, grain_mode=mode,
                                     grain_tol=float(self.v["gtol"].get() or 0),
                                     spd_opts={"seam_line": self.show["seam"].get()}) if rows else []
        except Exception as e:
            messagebox.showerror("Cannot build pieces", f"{e}")
            pcs = []
        self.materials = sorted({p.material for p in pcs})
        if self.material.get() not in self.materials:
            self.material.set(self.materials[0] if self.materials else "")
        if self.material.get():
            pcs = [p for p in pcs if p.material == self.material.get()]
        self.pieces = pcs
        self.mat_menu.delete(0, "end")
        for m in self.materials:
            self.mat_menu.add_radiobutton(label=m or "(none)", variable=self.material, value=m, command=self.rebuild)
        self.sizes = []
        for r in self.rows:
            if r["size"] not in self.sizes:
                self.sizes.append(r["size"])
        self.size_color = {}
        for i, s in enumerate(self.sizes):
            c = self.spd_colors.get(spd.canon(s))
            self.size_color[s] = lighten(c) if c else PALETTE[i % len(PALETTE)]
        self.groups = []
        idx = {}
        for p in pcs:
            key = p.base_name or p.name
            g = idx.get(key)
            if g is None:
                g = {"base": key, "thumb": p.poly, "need": {}}
                idx[key] = g
                self.groups.append(g)
            g["need"][p.size] = g["need"].get(p.size, 0) + p.qty
        self.result = None
        self.best_key = None
        self.history = []
        self.first_res = self.last_imp = None
        self.passes_done = 0
        self.refresh_all()

    # ------------------------------------------------------------------ dialogs
    def settings_dialog(self):
        d = tk.Toplevel(self)
        d.title("Marker settings")
        d.transient(self)
        d.grab_set()
        fr = tk.Frame(d, padx=10, pady=8)
        fr.pack()
        unit = self.unit.get()
        wv = tk.StringVar(value=f"{self.width_mm / UNITS[unit]:.2f}")
        uv = tk.StringVar(value=unit)
        tk.Label(fr, text="Fabric width").grid(row=0, column=0, sticky="w")
        tk.Entry(fr, textvariable=wv, width=10).grid(row=0, column=1)
        ttk.Combobox(fr, textvariable=uv, values=list(UNITS), width=6, state="readonly").grid(row=0, column=2)
        r = 1
        for key, lab in (("spacing", "Piece spacing (mm)"), ("margin", "Edge margin (mm)"), ("passes", "Nesting passes"),
                         ("gtol", "Grain tolerance (deg)"), ("notch", "Notch length (mm)"), ("th", "Label height (mm)")):
            tk.Label(fr, text=lab).grid(row=r, column=0, sticky="w")
            tk.Entry(fr, textvariable=self.v[key], width=10).grid(row=r, column=1)
            r += 1
        rf = tk.Frame(fr)
        rf.grid(row=r, column=0, columnspan=3, sticky="w", pady=4)
        tk.Label(rf, text="Rotations (no grain):").pack(side="left")
        for a, k in ((0, "r0"), (90, "r90"), (180, "r180"), (270, "r270")):
            tk.Checkbutton(rf, text=str(a), variable=self.b[k]).pack(side="left")
        r += 1
        for k, lab in (("flip", "Allow mirrored pieces (inactive: auto-nest never mirrors)"), ("oneway", "One-way fabric (nap)"),
                       ("nograin", "Ignore grain lines")):
            tk.Checkbutton(fr, text=lab, variable=self.b[k]).grid(row=r, column=0, columnspan=3, sticky="w")
            r += 1

        # ── CPU / multi-core info row ────────────────────────────────────
        import os as _os
        _cpu_phys = _os.cpu_count() or 8
        _cpu_max  = _cpu_phys
        tk.Label(
            fr,
            text=f"\u2699  CPU Threads: {_cpu_phys} detected  |  Workers used: {_cpu_max}",
            fg="#2060cc",
            font=("TkDefaultFont", 8),
        ).grid(row=r, column=0, columnspan=3, sticky="w", pady=(6, 0))
        r += 1

        def ok():
            try:
                self.unit.set(uv.get())
                self.width_mm = float(wv.get()) * UNITS[uv.get()]
                for k in ("spacing", "margin", "passes", "gtol", "notch", "th"):
                    float(self.v[k].get())
            except ValueError:
                messagebox.showerror("Settings", "Please enter numbers only.")
                return
            d.destroy()
            self.rebuild()
            self.fit_view()
        bf = tk.Frame(d)
        bf.pack(pady=6)
        tk.Button(bf, text="OK", width=9, command=ok).pack(side="left", padx=4)
        tk.Button(bf, text="Cancel", width=9, command=d.destroy).pack(side="left")

    def order_dialog(self):
        d = tk.Toplevel(self)
        d.title("Order - sizes and quantities")
        d.transient(self)
        d.grab_set()
        top = tk.Frame(d, padx=8, pady=6)
        top.pack(fill="both")
        tk.Label(top, text="Size").grid(row=0, column=0)
        tk.Label(top, text="File (.spd / .dxf, blank = demo)").grid(row=0, column=1)
        tk.Label(top, text="Garments").grid(row=0, column=3)
        body = tk.Frame(top)
        body.grid(row=1, column=0, columnspan=5)
        items = []

        def add(size="", file="", qty="1", extra=None):
            f = tk.Frame(body)
            f.pack(fill="x", pady=1)
            sv, fv, qv = tk.StringVar(value=size), tk.StringVar(value=file), tk.StringVar(value=str(qty))
            tk.Entry(f, textvariable=sv, width=7).pack(side="left")
            tk.Entry(f, textvariable=fv, width=46).pack(side="left", padx=2)
            tk.Button(f, text="...", width=3, command=lambda: fv.set(filedialog.askopenfilename(
                filetypes=[("Pattern files", "*.spd *.dxf"), ("All", "*.*")]) or fv.get())).pack(side="left")
            tk.Entry(f, textvariable=qv, width=6).pack(side="left", padx=2)
            it = (f, sv, fv, qv, extra or {})
            items.append(it)
            tk.Button(f, text="x", width=2, command=lambda: (f.destroy(), items.remove(it))).pack(side="left")

        for r in self.rows:
            add(r["size"], r.get("file") or "", r["qty"], {k: v for k, v in r.items() if k == "scale"})
        bf = tk.Frame(d)
        bf.pack(pady=6)
        tk.Button(bf, text="+ Size", command=lambda: add(f"S{len(items) + 1}")).pack(side="left", padx=3)

        def ok():
            try:
                rows = [{"size": s.get().strip() or "X", "file": f_.get().strip(), "qty": int(q.get()), **ex}
                        for _, s, f_, q, ex in items]
            except ValueError:
                messagebox.showerror("Order", "Quantity must be a whole number.")
                return
            d.destroy()
            self.rows = rows
            self.rebuild()
        tk.Button(bf, text="OK", width=9, command=ok).pack(side="left", padx=10)
        tk.Button(bf, text="Cancel", width=9, command=d.destroy).pack(side="left")

    # ------------------------------------------------------------------ nesting run
    def toggle_run(self):
        self.stop() if self.running else self.start()

    def start(self):
        if self.running:
            return
        if not self.pieces:
            messagebox.showinfo("MarkerNest", "No pieces loaded. Use File > Open SPD project... first.")
            return
        try:
            sp, mg = float(self.v["spacing"].get()), float(self.v["margin"].get())
            total = max(1, int(float(self.v["passes"].get())))
        except ValueError:
            messagebox.showerror("Settings", "Invalid numbers in Marker settings.")
            return
        fixed_pls = list()
        if getattr(self, "result", None) and getattr(self.result, "placements", None):
            opt_win = tk.Toplevel(self)
            opt_win.title("Choose nesting options")
            opt_win.transient(self)
            opt_win.grab_set()
            opt_win.resizable(False, False)
            tk.Label(opt_win, text="Some pieces are placed. What do you want to do?", padx=18, pady=10).pack()
            choice = {"val": "all"}
            def _pick(v):
                choice["val"] = v
                opt_win.destroy()
            for lbl, val in (("Keep manual pieces", "manual"), ("Keep only locked pieces", "locked"), ("Nest marker completely", "all")):
                tk.Button(opt_win, text=lbl, width=26, pady=4, command=lambda v=val: _pick(v)).pack(pady=3, padx=16)
            tk.Button(opt_win, text="Cancel", width=12, command=lambda: _pick("cancel")).pack(pady=8)
            self.wait_window(opt_win)
            if choice["val"] == "cancel":
                return
            elif choice["val"] == "manual":
                fixed_pls = list(self.result.placements)
            elif choice["val"] == "locked":
                fixed_pls = [p for p in self.result.placements if getattr(p, "locked", False)]
        self.result = None
        self.best_key = None
        self.history = []
        self.first_res = self.last_imp = None
        self.passes_done = 0
        self.passes_total = total
        self.stop_ev = threading.Event()
        self.running = True
        self.t0 = time.time()
        self.start_clock = time.strftime("%H:%M:%S")
        self.go_btn.config(text="Stop")
        self.show_panel.set(True)
        self.toggle_panel()
        pcs, W, ev = list(self.pieces), self.width_mm, self.stop_ev
        self.nest_status = nest_status = {}

        def work():
            try:
                # ----------------------------------------------------------------
                # _step_cb: fires from nest()'s on_step during Pass 0.
                # Pushes a lightweight "step" message so the canvas fills in real
                # time as the constructive layout is built (< 1 s for 864 pcs).
                # ----------------------------------------------------------------
                last_ui = [0.0]
                def _step_cb(done_cnt, tot_cnt, cur_placements):
                    now = time.time()
                    if now - last_ui[0] >= 0.12 or done_cnt == tot_cnt:
                        last_ui[0] = now
                        from markernest.nesting import Result
                        tmp_r = Result(width=W, placements=list(cur_placements))
                        if tmp_r.placements:
                            tmp_r.length = max(p.poly.bounds[2] for p in tmp_r.placements)
                            used = sum(p.poly.area for p in tmp_r.placements)
                            tmp_r.efficiency = 100.0 * used / max(1e-6, tmp_r.length * (W - 2.0 * mg))
                        self.q.put(("step", done_cnt, tot_cnt, tmp_r, now - self.t0))

                import inspect
                _sig = inspect.signature(nest).parameters

                # ----------------------------------------------------------------
                # Pass 0 — instant constructive layout (seed=0, max_iters=0).
                # on_step streams pieces to canvas as they are placed.
                # ----------------------------------------------------------------
                if not ev.is_set():
                    _kw0 = {}
                    if "seed" in _sig:          _kw0["seed"]           = 0
                    if "should_stop" in _sig:   _kw0["should_stop"]    = ev.is_set
                    if "on_step" in _sig:       _kw0["on_step"]        = _step_cb
                    if "fixed_placements" in _sig and fixed_pls:
                        _kw0["fixed_placements"] = fixed_pls
                    if "search_trials" in _sig: _kw0["search_trials"]  = 0  # show a first layout quickly
                    if "status" in _sig:
                        _kw0["status"] = nest_status
                        _kw0["compact_seconds"] = 0
                    r0 = nest(pcs, W, sp, mg, **_kw0)
                    if r0 is not None:
                        self.q.put(("pass", 0, r0, time.time() - self.t0))

                # ----------------------------------------------------------------
                # Pass 1 … total-1 — SA refinement passes.
                # Each pass uses a different seed; on_pass() shows live movement.
                # ----------------------------------------------------------------
                for i in range(1, total):
                    if ev.is_set():
                        break
                    _kw = {}
                    if "seed" in _sig:          _kw["seed"]           = i
                    if "should_stop" in _sig:   _kw["should_stop"]    = ev.is_set
                    if "on_step" in _sig:       _kw["on_step"]        = _step_cb
                    if "fixed_placements" in _sig and fixed_pls:
                        _kw["fixed_placements"] = fixed_pls
                    if "search_trials" in _sig: _kw["search_trials"]  = None  # one trial per logical processor
                    if "status" in _sig:        _kw["status"]         = nest_status
                    r = nest(pcs, W, sp, mg, **_kw)
                    if r is None:
                        break
                    self.q.put(("pass", i, r, time.time() - self.t0))

                self.q.put(("done",))
            except Exception:
                self.q.put(("error", traceback.format_exc()))
        threading.Thread(target=work, daemon=True).start()
        self.poll()

    def stop(self):
        if self.running:
            self.stop_ev.set()

    def stop_run(self):
        if self.running:
            self.stop_ev.set()
        self.running = False
        while not self.q.empty():
            try:
                self.q.get_nowait()
            except queue.Empty:
                break
        self.go_btn.config(text="Start")

    def poll(self):
        try:
            while True:
                m = self.q.get_nowait()
                if m[0] == "step":
                    _, d_cnt, t_cnt, tmp_r, el = m
                    self.result = tmp_r  # show every live layout; the best one is restored at the end
                    self.draw_marker()
                    self.st["placed"].config(text=f"Placed {d_cnt}/{t_cnt}")
                    self.foot.config(text=f"Started at {self.start_clock}      Placing {d_cnt}/{t_cnt} ({el:.1f}s)")
                elif m[0] == "pass":
                    self.on_pass(m[1], m[2], m[3])
                elif m[0] == "done":
                    self.running = False
                    if getattr(self, "best_res", None) is not None:
                        self.result = self.best_res
                        self.refresh_all()
                    self.go_btn.config(text="Start")
                    self.update_panel()
                    self.show_panel.set(False)
                    self.toggle_panel()
                elif m[0] == "error":
                    self.running = False
                    self.go_btn.config(text="Start")
                    messagebox.showerror("Nesting error", m[1])
        except queue.Empty:
            pass
        self.show_workers()
        if self.running:
            self.update_panel()
            self.after(150, self.poll)

    def show_workers(self):
        s = getattr(self, "nest_status", None) or {}
        if not self.running or not s:
            self.workers_lbl.config(text="Active workers: 0 (idle)")
            return
        text = f"Active workers: {s.get('active', 0)} / {s.get('workers', 0)} threads   |   {s.get('phase', '')}"
        if s.get("phase") == "searching":
            text += f" {s.get('done', 0)}/{s.get('trials', 0)} trials"
        self.workers_lbl.config(text=text)

    def on_pass(self, i, r, elapsed):
        self.passes_done = i + 1
        if not r.placements:  # e.g. stopped before any layout: never replace the best one
            return
        key = (len(r.unplaced), round(r.length, 3))
        if self.first_res is None:
            self.first_res = r
            self.best_res = r
        if self.best_key is None or key < self.best_key:
            prev_best = getattr(self, "best_res", None) or self.result
            if self.best_key is not None and prev_best is not None:
                self.last_imp = (r.efficiency - prev_best.efficiency, r.length - prev_best.length, elapsed)
            self.best_key = key
            self.best_res = r
            self.result = r
            self.refresh_all()
        else:
            self.result = r
            self.refresh_all()
        best_now = getattr(self, "best_res", None) or self.result
        self.history.append(best_now.efficiency)
        self.update_panel()

    # ------------------------------------------------------------------ drawing

    def _draw_selected_part_measurements(self, pl):
        """Show total Area, WxH, and point-by-point edge lengths around the selected piece."""
        import math
        ox, oy = self.origin
        z, W_fab = self.zoom, self.width_mm
        def _pt_xy(wx, wy):
            return ox + wx * z, oy + (W_fab - wy) * z
        u = self.unit.get()
        k = self.umm()
        area_disp = pl.poly.area / (k * k)
        minx, miny, maxx, maxy = pl.poly.bounds
        w_disp = (maxx - minx) / k
        h_disp = (maxy - miny) / k
        self.st["sel"].config(
            text=f"{pl.label} | Area: {area_disp:.2f} {u}? | WxH: {w_disp:.2f}x{h_disp:.2f} {u}"
        )
        cx, cy = _pt_xy(pl.poly.centroid.x, pl.poly.centroid.y)
        self.canvas.create_rectangle(cx - 60, cy + 8, cx + 60, cy + 24, fill="#fffbe6", outline="#d48806", tags="meas")
        self.canvas.create_text(cx, cy + 16, text=f"Area: {area_disp:.1f} {u}?", fill="#874d00", font=("Segoe UI", 8, "bold"), tags="meas")

        coords = list(pl.poly.exterior.coords)
        if len(coords) < 3:
            return
        pts = coords[:-1]
        n = len(pts)
        corners = list()
        for i in range(n):
            ppx, ppy = pts[(i - 1) % n]
            pcx, pcy = pts[i]
            pnx, pny = pts[(i + 1) % n]
            v1x, v1y = pcx - ppx, pcy - ppy
            v2x, v2y = pnx - pcx, pny - pcy
            l1 = math.hypot(v1x, v1y)
            l2 = math.hypot(v2x, v2y)
            if l1 < 1e-6 or l2 < 1e-6:
                continue
            cos_a = max(-1.0, min(1.0, (v1x * v2x + v1y * v2y) / (l1 * l2)))
            if math.degrees(math.acos(cos_a)) > 14.0:
                corners.append(i)
        if len(corners) < 2:
            corners = list(range(0, n, max(1, n // 6)))

        for ci in range(len(corners)):
            i0 = corners[ci]
            i1 = corners[(ci + 1) % len(corners)]
            seg_len = 0.0
            mid_pt = pts[i0]
            steps = (i1 - i0) % n or n
            half_step = steps // 2
            for st in range(steps):
                a = pts[(i0 + st) % n]
                b = pts[(i0 + st + 1) % n]
                seg_len += math.dist(a, b)
                if st == half_step:
                    mid_pt = a
            if seg_len < 5.0:
                continue
            mx_w, my_w = mid_pt
            c0x_w, c0y_w = pts[i0]
            sx, sy = _pt_xy(mx_w, my_w)
            px_c, py_c = _pt_xy(c0x_w, c0y_w)
            self.canvas.create_oval(px_c - 3, py_c - 3, px_c + 3, py_c + 3, fill="#d01010", outline="white", tags="meas")
            lbl_s = f"{seg_len / k:.2f}"
            self.canvas.create_rectangle(sx - 18, sy - 7, sx + 18, sy + 7, fill="#e6f7ff", outline="#1890ff", tags="meas")
            self.canvas.create_text(sx, sy, text=lbl_s, fill="#003a8c", font=("Segoe UI", 7, "bold"), tags="meas")

    def refresh_all(self):
        self.refresh_tray()
        self.draw_marker()
        self.update_status()
        self.update_panel()

    def refresh_tray(self):
        t = self.tray
        t.delete("all")
        self._tray_piece_map = {}
        self._tray_size_map = {}
        placed = {}
        if self.result:
            for p in self.result.placements:
                placed[(p.size, p.base)] = placed.get((p.size, p.base), 0) + 1
        W, rowh = 122, 16
        for i, g in enumerate(self.groups):
            x0 = i * (W + 2) + 2
            self._tray_piece_map[i] = g
            p_tags = ("tray_piece", f"tp_{i}")
            t.create_rectangle(x0, 2, x0 + W, 92, fill="white", outline="#cccccc", tags=p_tags)
            poly = g["thumb"]
            minx, miny, maxx, maxy = poly.bounds
            k = min((W - 16) / max(maxx - minx, 1e-6), 74 / max(maxy - miny, 1e-6))
            pts = []
            for x, y in poly.exterior.coords:
                pts += [x0 + 8 + (x - minx) * k, 85 - (y - miny) * k]
            t.create_polygon(pts, fill="#ffb199", outline="black", tags=p_tags)
            t.create_rectangle(x0, 92, x0 + W, 114, fill=BLUE, outline=BLUE, tags=p_tags)
            t.create_text(x0 + 4, 103, text=g["base"][:19], anchor="w", fill="white", font=("Arial", 8), tags=p_tags)
            for j, s in enumerate(self.sizes):
                if s not in g["need"]:
                    continue
                y = 118 + j * rowh
                self._tray_size_map[(i, j)] = (g, s)
                s_tags = ("tray_size", f"ts_{i}_{j}")
                got = placed.get((s, g["base"]), 0)
                need = g["need"][s]
                done = got >= need
                t.create_rectangle(x0, y - 1, x0 + W, y + rowh - 1,
                                   fill="#f6ffed" if done else "#ffffff", outline="", tags=s_tags)
                t.create_rectangle(x0 + 3, y, x0 + 13, y + 11, fill=self.size_color.get(s, "#ccc"),
                                   outline="#555", tags=s_tags)
                t.create_text(x0 + 18, y + 6, anchor="w", font=("Arial", 8),
                              fill="#237804" if done else "#111111",
                              text=f"{s[:8]:<8} {got}/{need}", tags=s_tags)
        n = len(self.groups)
        h = min(120 + rowh * max(len(self.sizes), 1), 260)
        t.configure(scrollregion=(0, 0, n * (W + 2) + 4, h), height=h)

    def pt(self, x, y):
        ox, oy = self.origin
        return ox + x * self.zoom, oy + (self.width_mm - y) * self.zoom

    def draw_marker(self, *_):
        c = self.canvas
        c.delete("all")
        self.sel_item = None
        ch, cw = max(c.winfo_height(), 200), max(c.winfo_width(), 300)
        z, W = self.zoom, self.width_mm
        fab_h = W * z
        pady = max(30, (ch - fab_h) / 2)
        self.origin = (6, pady)
        r = self.result
        L = r.length if r else 0.0
        tw = max(cw, 6 + L * z + 80)
        th = max(ch, fab_h + 2 * pady)
        c.configure(scrollregion=(0, 0, tw, th))
        c.create_rectangle(0, pady, tw, pady + fab_h, fill="white", outline="")
        c.create_line(0, pady, tw, pady, fill="#202020")
        c.create_line(0, pady + fab_h, tw, pady + fab_h, fill=BLUE, width=3)
        if not r:
            self.sel = None
            return
        c.create_line(6 + L * z, pady, 6 + L * z, pady + fab_h, fill="red", width=2)
        try:
            nl, lh = float(self.v["notch"].get()), float(self.v["th"].get())
        except ValueError:
            nl, lh = 6.0, 12.0
        fs = int(lh * z)
        for i, p in enumerate(r.placements):
            item_tag = f"pc_item_{i}"
            is_locked = bool(getattr(p, "locked", False))
            pts = [v for x, y in p.poly.exterior.coords for v in self.pt(x, y)]
            c.create_polygon(pts, fill=self.size_color.get(p.size, "#cfe3ff"),
                             outline="#d48806" if is_locked else "#303030",
                             width=2 if is_locked else 1,
                             tags=("piece", f"pc{i}", item_tag))
            for key, col, flag in (("internal", "#2a5aa0", "internal"), ("seam", "#999999", "seam")):
                if self.show[flag].get():
                    for g in io._parts(p.aux.get(key)):
                        co = list(g.exterior.coords) if g.geom_type == "Polygon" else list(g.coords)
                        if len(co) >= 2:
                            c.create_line(*[v for q in co for v in self.pt(*q)], fill=col, tags=(item_tag,))
            if self.show["drill"].get():
                for g in io._parts(p.aux.get("drill")):
                    c.create_polygon(*[v for q in list(g.exterior.coords) for v in self.pt(*q)],
                                     fill="", outline="#a50", tags=(item_tag,))
            if self.show["grain"].get():
                g = p.aux.get("grain")
                if g is not None and not g.is_empty:
                    cc = list(g.coords)
                    c.create_line(*self.pt(*cc[0]), *self.pt(*cc[-1]), fill="black",
                                  arrow=tk.LAST if p.grain_mode == "oneway" else tk.BOTH, tags=(item_tag,))
            if self.show["notch"].get():
                for n in io._parts(p.aux.get("notch")):
                    try:
                        a, b = io.notch_segment(p.poly, n, nl)
                        c.create_line(*self.pt(*a), *self.pt(*b), fill="black", width=2, tags=(item_tag,))
                    except Exception:
                        pass
            if self.show["labels"].get() and fs >= 3:
                pos, ang = io.label_geometry(p, lh)
                lbl_txt = (f"[L] {p.label or p.name}" if is_locked else (p.label or p.name))
                c.create_text(*self.pt(*pos), text=lbl_txt,
                              font=("Arial", max(7, min(fs, 14))), angle=ang, tags=(item_tag,))
        if self.sel is not None and 0 <= self.sel < len(r.placements):
            found = c.find_withtag(f"pc{self.sel}")
            if found:
                self.sel_item = found[0]
                c.itemconfig(self.sel_item, outline="red", width=3)
                self._draw_selected_part_measurements(r.placements[self.sel])
        else:
            self.sel = None

    def update_status(self):
        r = self.result
        total = sum(p.qty for p in self.pieces)
        placed_n = len(r.placements) if r else 0
        eff_v = float(r.efficiency) if (r and r.efficiency > 0) else 0.0
        len_v = float(r.length) if (r and r.length > 0) else (max((p.poly.bounds.__getitem__(2) for p in r.placements), default=0.0) if (r and r.placements) else 0.0)
        if r and r.placements and eff_v <= 0.0 and len_v > 0.0 and self.width_mm > 0.0:
            eff_v = sum(p.poly.area for p in r.placements) / (len_v * self.width_mm) * 100.0
        self.st["placed"].config(text=f"Placed {placed_n}/{total}", fg="#111111", font=("Segoe UI", 8, "bold"))
        self.st["eff"].config(text=f"Eff {eff_v:.2f}%", fg="#003a8c", font=("Segoe UI", 8, "bold"))
        self.st["len"].config(text=f"Length {self.fmt(len_v)}", fg="#111111", font=("Segoe UI", 8, "bold"))
        self.st["wid"].config(text=f"Width: {self.fmt(self.width_mm)}", fg="#111111", font=("Segoe UI", 8, "bold"))
        if not self.st["h"].cget("text"):
            self.st["h"].config(text="H ruler: 0.00 cm")
            self.st["v"].config(text="V ruler: 0.00 cm")
        self.pbar["value"] = 100 * (placed_n / max(total, 1))

    def update_panel(self):
        r = self.result
        if r and r.placements:
            if self.running:
                self.last_time = time.time() - self.t0
            self.cells[(0, 0)].config(text=f"{r.efficiency:.2f} %")
            self.cells[(0, 1)].config(text=self.fmt(r.length))
            self.cells[(0, 2)].config(text=hms(self.last_time))
            if self.last_imp:
                de, dl, tt = self.last_imp
                self.cells[(1, 0)].config(text=f"{de:+.2f} %")
                self.cells[(1, 1)].config(text=f"{dl / self.umm():+.2f}")
                self.cells[(1, 2)].config(text=hms(tt))
            if self.first_res:
                self.cells[(2, 0)].config(text=f"{r.efficiency - self.first_res.efficiency:+.2f} %")
                self.cells[(2, 1)].config(text=f"{(r.length - self.first_res.length) / self.umm():+.2f}")
                self.cells[(2, 2)].config(text=hms(0))

        # Draw blue efficiency graph with white staircase step-line, end square marker & right % scale
        g = self.graph
        g.delete("all")
        gw, gh = 420, 78
        split_x = gw - 46
        g.create_line(split_x, 0, split_x, gh, fill="white", width=1)
        from markernest.dashboard_nest_anim import draw_dashboard_bird_nest
        _tot_p = max(1, getattr(self, "passes_total", 1))
        _done_p = getattr(self, "passes_done", 0)
        _prog = (_done_p / float(_tot_p)) if _done_p > 0 else (0.25 if self.running else 1.0)
        draw_dashboard_bird_nest(g, split_x, gh, _prog, r.efficiency if r else 0.0, running=self.running)

        hist = list(self.history) if getattr(self, "history", None) else list()
        if r and r.efficiency > 0 and (not hist or abs(hist[-1] - r.efficiency) > 1e-4):
            hist.append(r.efficiency)

        if hist:
            hi = max(hist)
            lo = min(hist)
            top_v = min(100.0, math.ceil(hi + 1.0))
            bot_v = max(0.0, math.floor(lo - 2.0))
            if top_v - bot_v < 4.0:
                bot_v = max(0.0, top_v - 4.0)
            g.create_text(gw - 6, 10, text=f"{int(round(top_v))}%", fill="#ffff66", anchor="e", font=("Segoe UI", 8, "bold"))
            g.create_text(gw - 6, gh - 10, text=f"{int(round(bot_v))}%", fill="#ffff66", anchor="e", font=("Segoe UI", 8, "bold"))

            span = max(1e-6, top_v - bot_v)
            def _to_y(val):
                frac = max(0.0, min(1.0, (val - bot_v) / span))
                return (gh - 12) - frac * (gh - 24)

            n_pts = len(hist)
            usable_w = split_x - 24
            step_w = usable_w / max(8, n_pts)
            pts_xy = list()
            for idx_h, val in enumerate(hist):
                px = 10 + idx_h * step_w
                py = _to_y(val)
                if pts_xy:
                    prev_x, prev_y = pts_xy[-1]
                    g.create_line(prev_x, prev_y, px, prev_y, fill="white", width=1.6)
                    g.create_line(px, prev_y, px, py, fill="white", width=1.6)
                pts_xy.append((px, py))
            lx, ly = pts_xy[-1]
            if n_pts == 1:
                g.create_line(10, ly, lx + 18, ly, fill="white", width=1.6)
                lx = lx + 18
            g.create_rectangle(lx - 3, ly - 3, lx + 3, ly + 3, fill="white", outline="white")

        pc = self.pc
        pc.delete("all")
        tot_p = max(1, getattr(self, "passes_total", 1))
        done_p = min(tot_p, getattr(self, "passes_done", 0))
        fill_w = int(300 * (done_p / float(tot_p)))
        if fill_w > 0:
            pc.create_rectangle(0, 0, fill_w, 18, fill="#1e64c8", outline="")
        pc.create_text(150, 9, text=f"{done_p}/{tot_p}", fill="#111" if fill_w < 140 else "white", font=("Segoe UI", 8, "bold"))

        if self.running and done_p > 0:
            el = max(0.01, time.time() - self.t0)
            rem = (el / done_p) * max(0, tot_p - done_p)
            eta_str = time.strftime("%H:%M:%S", time.localtime(time.time() + rem))
            self.foot.config(text=f"Started at {self.start_clock}      ETA {eta_str}")

    def on_resize(self, e):
        if self.auto_fit:
            self.fit_view()
        else:
            self.draw_marker()

    def fit_view(self):
        ch = max(self.canvas.winfo_height(), 200)
        self.zoom = max(0.01, (ch - 60) / self.width_mm)
        self.auto_fit = True
        self.draw_marker()

    def zoom_by(self, f):
        self.auto_fit = False
        x0 = self.canvas.xview()[0]
        self.zoom = min(max(self.zoom * f, 0.01), 5.0)
        self.draw_marker()
        self.canvas.xview_moveto(x0)

    def on_wheel(self, e, delta=None):
        d = delta if delta is not None else e.delta
        if e.state & 0x4:
            self.zoom_by(1.15 if d > 0 else 0.87)
        else:
            self.canvas.xview_scroll(-3 if d > 0 else 3, "units")

    def on_motion(self, e):
        c = self.canvas
        x = (c.canvasx(e.x) - self.origin[0]) / self.zoom
        y = self.width_mm - (c.canvasy(e.y) - self.origin[1]) / self.zoom
        self.st["h"].config(text=f"H ruler: {x / 10:.2f} cm")
        self.st["v"].config(text=f"V ruler: {y / 10:.2f} cm")

    # ------------------------------------------------------------------ manual nesting
    def _spacing_margin(self):
        try:
            sp = float(self.v["spacing"].get() or 0.0)
        except ValueError:
            sp = 0.0
        try:
            mg = float(self.v["margin"].get() or 0.0)
        except ValueError:
            mg = 0.0
        return max(0.0, sp), max(0.0, mg)

    def _ensure_result(self):
        if self.result is None:
            self.result = Result(width=self.width_mm)
        return self.result

    def _canvas_world_xy(self, e):
        c = self.canvas
        wx = (c.canvasx(e.x) - self.origin[0]) / max(self.zoom, 1e-6)
        wy = self.width_mm - (c.canvasy(e.y) - self.origin[1]) / max(self.zoom, 1e-6)
        return wx, wy

    def _hit_test_piece(self, wx, wy):
        if not self.result or not self.result.placements:
            return None
        pt = Point(wx, wy)
        tol = 3.0 / max(self.zoom, 0.05)
        for i in range(len(self.result.placements) - 1, -1, -1):
            poly = self.result.placements[i].poly
            if poly.contains(pt) or poly.distance(pt) <= tol:
                return i
        return None

    def select_piece(self, idx):
        if not self.result or idx is None or not (0 <= idx < len(self.result.placements)):
            self.sel = None
            self.sel_item = None
            self.canvas.delete("meas")
            return
        c = self.canvas
        if self.sel_item is not None and self.sel is not None and 0 <= self.sel < len(self.result.placements):
            prev_locked = bool(getattr(self.result.placements[self.sel], "locked", False))
            try:
                c.itemconfig(self.sel_item, outline="#d48806" if prev_locked else "#303030",
                             width=2 if prev_locked else 1)
            except tk.TclError:
                pass
        found = c.find_withtag(f"pc{idx}")
        self.sel = idx
        if found:
            self.sel_item = found[0]
            c.itemconfig(self.sel_item, outline="red", width=3)
        p = self.result.placements[idx]
        c.delete("meas")
        self._draw_selected_part_measurements(p)

    def on_tray_motion(self, e):
        tx, ty = self.tray.canvasx(e.x), self.tray.canvasy(e.y)
        items = self.tray.find_overlapping(tx - 1, ty - 1, tx + 1, ty + 1)
        over = any(
            any(t.startswith(("tp_", "ts_")) for t in self.tray.gettags(it))
            for it in items
        )
        self.tray.config(cursor="hand2" if over else "")

    def on_tray_click(self, e):
        if self.running:
            self.st["sel"].config(text="Stop auto-nesting before adding pieces manually.")
            return
        tx, ty = self.tray.canvasx(e.x), self.tray.canvasy(e.y)
        items = self.tray.find_overlapping(tx - 1, ty - 1, tx + 1, ty + 1)
        for it in reversed(items):
            tags = self.tray.gettags(it)
            for t in tags:
                if t.startswith("ts_"):
                    _, si, sj = t.split("_")
                    pair = self._tray_size_map.get((int(si), int(sj)))
                    if pair:
                        g, s = pair
                        self.place_tray_piece(g["base"], size=s)
                        return
                elif t.startswith("tp_"):
                    g = self._tray_piece_map.get(int(t[3:]))
                    if g:
                        self.place_tray_piece(g["base"], size=None)
                        return

    def place_tray_piece(self, base_name, size=None):
        """Place one copy of `(size, base_name)` from tray into the first safe empty spot."""
        if self.running:
            return None
        res = self._ensure_result()
        placed = {}
        for pl in res.placements:
            placed[(pl.size, pl.base)] = placed.get((pl.size, pl.base), 0) + 1

        group = next((g for g in self.groups if g["base"] == base_name), None)
        if group is None:
            return None

        target_size = size
        if target_size is None:
            for s in self.sizes:
                if s in group["need"] and placed.get((s, base_name), 0) < group["need"][s]:
                    target_size = s
                    break
            if target_size is None:
                self.st["sel"].config(text=f"All copies of {base_name} are already placed.")
                return None
        else:
            if placed.get((target_size, base_name), 0) >= group["need"].get(target_size, 0):
                self.st["sel"].config(text=f"All copies of {target_size} {base_name} are already placed.")
                return None

        piece = next(
            (p for p in self.pieces if (p.base_name or p.name) == base_name and p.size == target_size),
            None,
        )
        if piece is None:
            return None

        sp, mg = self._spacing_margin()
        new_pl = find_first_safe_spot(piece, res.placements, self.width_mm, spacing=sp, edge_margin=mg)
        if new_pl is None:
            messagebox.showwarning("Cannot place piece", f"{piece.label if hasattr(piece, 'label') else piece.name} does not fit inside fabric width.")
            return None

        res.placements.append(new_pl)
        refresh_piece_labels(res.placements, self.pieces)
        recompute_result(res, self.pieces, self.width_mm, edge_margin=mg)
        self.sel = len(res.placements) - 1
        self.refresh_all()
        return new_pl

    def on_piece_click(self, e):
        wx, wy = self._canvas_world_xy(e)
        idx = self._hit_test_piece(wx, wy)
        if idx is None:
            tags = self.canvas.gettags("current")
            idx = next((int(t[2:]) for t in tags if t.startswith("pc") and t[2:].isdigit()), None)
        if idx is None or not self.result:
            return
        self.select_piece(idx)

    def on_canvas_press(self, e):
        wx, wy = self._canvas_world_xy(e)
        idx = self._hit_test_piece(wx, wy)
        if idx is None:
            if self.sel is not None:
                self.sel = None
                self.sel_item = None
                self.draw_marker()
            self._drag = None
            return
        self.select_piece(idx)
        if self.running:
            self._drag = None
            return
        pl = self.result.placements[idx]
        self._drag = {
            "idx": idx,
            "start_wx": wx,
            "start_wy": wy,
            "cur_dx": 0.0,
            "cur_dy": 0.0,
            "moved": False,
            "locked": bool(getattr(pl, "locked", False)),
            "orig_poly": pl.poly,
            "orig_aux": dict(pl.aux),
        }

    def on_canvas_drag(self, e):
        drag = self._drag
        if not drag or not self.result:
            return
        idx = drag["idx"]
        if drag["locked"]:
            pl = self.result.placements[idx]
            self.st["sel"].config(text=f"{pl.label} | LOCKED (Right-click -> Lock/Unlock Piece to move)")
            return
        wx, wy = self._canvas_world_xy(e)
        dx = wx - drag["start_wx"]
        dy = wy - drag["start_wy"]
        if not drag["moved"]:
            if math.hypot(dx * self.zoom, dy * self.zoom) < 2.5:
                return
            drag["moved"] = True
            self.canvas.delete("meas")
        step_wx = dx - drag["cur_dx"]
        step_wy = dy - drag["cur_dy"]
        self.canvas.move(f"pc_item_{idx}", step_wx * self.zoom, -step_wy * self.zoom)
        drag["cur_dx"] = dx
        drag["cur_dy"] = dy

        sp, mg = self._spacing_margin()
        cand_poly = translate(drag["orig_poly"], dx, dy)
        placed_cols = _build_placed_cols(self.result.placements, exclude_idx=idx, spacing=sp)
        valid = _in_fabric_bounds(cand_poly, self.width_mm, mg) and not _overlaps_cols(
            _buffer_col(cand_poly, sp), placed_cols
        )
        if self.sel_item is not None:
            try:
                self.canvas.itemconfig(self.sel_item, outline="#1890ff" if valid else "#ff4d4f", width=3)
            except tk.TclError:
                pass

    def on_canvas_release(self, e):
        drag = self._drag
        self._drag = None
        if not drag or not drag["moved"] or drag["locked"] or not self.result:
            return
        idx = drag["idx"]
        sp, mg = self._spacing_margin()
        final_dx, final_dy = snap_placement_position(
            idx,
            drag["cur_dx"],
            drag["cur_dy"],
            self.result.placements,
            self.width_mm,
            spacing=sp,
            edge_margin=mg,
        )
        pl = self.result.placements[idx]
        pl.poly = translate(drag["orig_poly"], final_dx, final_dy)
        pl.aux = _map(drag["orig_aux"], lambda g: translate(g, final_dx, final_dy))
        recompute_result(self.result, self.pieces, self.width_mm, edge_margin=mg)
        self.sel = idx
        self.refresh_all()

    def _build_piece_context_menu(self, idx):
        pl = self.result.placements[idx]
        locked = bool(getattr(pl, "locked", False))
        st_edit = "disabled" if locked else "normal"

        menu = tk.Menu(self, tearoff=0)
        menu.add_command(label="Flip", state=st_edit, command=lambda: self._ctx_flip(idx))

        rot_menu = tk.Menu(menu, tearoff=0)
        rot_menu.add_command(label="Rotate 90° CW", command=lambda: self._ctx_rotate(idx, -90.0))
        rot_menu.add_command(label="Rotate 90° CCW", command=lambda: self._ctx_rotate(idx, 90.0))
        rot_menu.add_command(label="Rotate 180°", command=lambda: self._ctx_rotate(idx, 180.0))
        rot_menu.add_command(label="Rotate 45°", command=lambda: self._ctx_rotate(idx, 45.0))
        rot_menu.add_separator()
        rot_menu.add_command(label="Custom Angle...", command=lambda: self._ctx_rotate_custom(idx))
        menu.add_cascade(label="Rotate", state=st_edit, menu=rot_menu)

        menu.add_command(label="Align to Grain", state=st_edit, command=lambda: self._ctx_align_to_grain(idx))
        lock_var = tk.BooleanVar(value=locked)
        menu.add_checkbutton(label="Lock/Unlock Piece", variable=lock_var, command=lambda: self._ctx_toggle_lock(idx))
        menu.add_command(label="Replicate Group", command=lambda: self._ctx_replicate_group(idx))
        menu.add_command(label="Pack Left/Bottom", state=st_edit, command=lambda: self._ctx_pack_left_bottom(idx))
        menu.add_separator()
        menu.add_command(label="Delete", state=st_edit, command=lambda: self._ctx_delete(idx))
        return menu

    def on_canvas_right_click(self, e):
        if self.running or not self.result or not self.result.placements:
            return
        wx, wy = self._canvas_world_xy(e)
        idx = self._hit_test_piece(wx, wy)
        if idx is None:
            return
        self.select_piece(idx)
        menu = self._build_piece_context_menu(idx)
        try:
            menu.tk_popup(e.x_root, e.y_root)
        finally:
            menu.grab_release()

    def _ctx_flip(self, idx):
        if not self.result or not (0 <= idx < len(self.result.placements)):
            return
        if getattr(self.result.placements[idx], "locked", False):
            return
        sp, mg = self._spacing_margin()
        flip_placement(idx, self.result.placements, self.width_mm, spacing=sp, edge_margin=mg)
        recompute_result(self.result, self.pieces, self.width_mm, edge_margin=mg)
        self.sel = idx
        self.refresh_all()

    def _ctx_rotate(self, idx, angle):
        if not self.result or not (0 <= idx < len(self.result.placements)):
            return
        if getattr(self.result.placements[idx], "locked", False):
            return
        sp, mg = self._spacing_margin()
        ok, msg = rotate_placement(idx, angle, self.result.placements, self.width_mm, spacing=sp, edge_margin=mg)
        if not ok:
            messagebox.showwarning("Rotate Piece", msg)
            return
        recompute_result(self.result, self.pieces, self.width_mm, edge_margin=mg)
        self.sel = idx
        self.refresh_all()

    def _ctx_rotate_custom(self, idx):
        ang = simpledialog.askfloat("Rotate Piece", "Enter angle in degrees (CCW positive):", parent=self)
        if ang is not None:
            self._ctx_rotate(idx, ang)

    def _ctx_align_to_grain(self, idx):
        if not self.result or not (0 <= idx < len(self.result.placements)):
            return
        if getattr(self.result.placements[idx], "locked", False):
            return
        sp, mg = self._spacing_margin()
        ok, msg = align_placement_to_grain(idx, self.result.placements, self.width_mm, spacing=sp, edge_margin=mg)
        if not ok:
            messagebox.showwarning("Align to Grain", msg)
            return
        recompute_result(self.result, self.pieces, self.width_mm, edge_margin=mg)
        self.sel = idx
        self.refresh_all()
        if msg:
            self.st["sel"].config(text=f"{self.result.placements[idx].label} | {msg}")

    def _ctx_toggle_lock(self, idx):
        if not self.result or not (0 <= idx < len(self.result.placements)):
            return
        pl = self.result.placements[idx]
        pl.locked = not bool(getattr(pl, "locked", False))
        self.sel = idx
        self.refresh_all()
        state_lbl = "Locked" if pl.locked else "Unlocked"
        self.st["sel"].config(text=f"{pl.label} | {state_lbl}")

    def _ctx_replicate_group(self, idx):
        if not self.result or not (0 <= idx < len(self.result.placements)):
            return
        sp, mg = self._spacing_margin()
        added = replicate_group(idx, self.result.placements, self.pieces, self.groups,
                                self.width_mm, spacing=sp, edge_margin=mg)
        if not added:
            messagebox.showwarning("Replicate Group", "No safe space available in fabric width.")
            return
        recompute_result(self.result, self.pieces, self.width_mm, edge_margin=mg)
        self.sel = len(self.result.placements) - 1
        self.refresh_all()

    def _ctx_pack_left_bottom(self, idx):
        if not self.result or not (0 <= idx < len(self.result.placements)):
            return
        if getattr(self.result.placements[idx], "locked", False):
            return
        sp, mg = self._spacing_margin()
        pack_left_bottom(idx, self.result.placements, self.width_mm, spacing=sp, edge_margin=mg)
        recompute_result(self.result, self.pieces, self.width_mm, edge_margin=mg)
        self.sel = idx
        self.refresh_all()

    def _ctx_delete(self, idx):
        if not self.result or not (0 <= idx < len(self.result.placements)):
            return
        if getattr(self.result.placements[idx], "locked", False):
            return
        sp, mg = self._spacing_margin()
        delete_placement(idx, self.result.placements, self.pieces)
        recompute_result(self.result, self.pieces, self.width_mm, edge_margin=mg)
        self.sel = None
        self.sel_item = None
        self.refresh_all()

    # ------------------------------------------------------------------ export
    def save_smn(self, path=None):
        from markernest.smn_format import save_smn_marker
        path = path or filedialog.asksaveasfilename(
            title="Save Smart Marker Nesting (.smn)",
            defaultextension=".smn",
            filetypes=[("Smart Marker Nesting (*.smn)", "*.smn"), ("All files", "*.*")]
        )
        if not path:
            return
        try:
            saved = save_smn_marker(path, self)
            self.title(f"MarkerNest - {os.path.basename(saved)}")
            self.st["sel"].config(text=f"Saved SMN: {os.path.basename(saved)}")
        except Exception as exc:
            messagebox.showerror("Save SMN Error", str(exc))

    def open_smn(self, path=None):
        from markernest.smn_format import load_smn_marker
        path = path or filedialog.askopenfilename(
            title="Open Smart Marker Nesting (.smn)",
            filetypes=[("Smart Marker Nesting (*.smn)", "*.smn"), ("All files", "*.*")]
        )
        if not path:
            return
        try:
            data = load_smn_marker(path)
            self.stop_run()
            st = data["settings"]
            self.width_mm = float(st.get("width_mm", self.width_mm))
            if st.get("unit") in UNITS:
                self.unit.set(st["unit"])
            for k, val in (st.get("vars") or dict()).items():
                if k in self.v:
                    self.v[k].set(str(val))
            for k, val in (st.get("flags") or dict()).items():
                if k in self.b:
                    self.b[k].set(bool(val))
            for k, val in (st.get("show") or dict()).items():
                if k in self.show:
                    self.show[k].set(bool(val))
            self.rows = data["rows"]
            self.spd_colors = data["spd_colors"]
            self.pieces = data["pieces"]
            self.result = data["result"]
            self.best_key = None
            self.refresh_all()
            self.title(f"MarkerNest - {os.path.basename(path)}")
            self.st["sel"].config(text=f"Loaded SMN: {os.path.basename(path)}")
        except Exception as exc:
            messagebox.showerror("Open SMN Error", str(exc))

    def plotter_setup_dialog(self):
        from markernest.plt_exporter import open_plotter_setup_dialog
        open_plotter_setup_dialog(self)

    def export_plt_dialog(self):
        from markernest.plt_exporter import open_plt_preview_and_export
        nl = float(self.v["notch"].get() or 6.0)
        th = float(self.v["th"].get() or 12.0)
        open_plt_preview_and_export(self, self.result, notch_len=nl, text_height=th)

    def marker_report_dialog(self):
        from markernest.marker_report import open_marker_report_dialog
        open_marker_report_dialog(self)

    def export(self, kind):
        if not self.result:
            messagebox.showinfo("MarkerNest", "Nest first, then save.")
            return
        p = filedialog.asksaveasfilename(defaultextension="." + kind, filetypes=[(kind.upper(), "*." + kind)])
        if p:
            f = io.write_dxf if kind == "dxf" else io.write_svg
            f(self.result, p, float(self.v["notch"].get() or 6), float(self.v["th"].get() or 12))


def main():
    App().mainloop()
