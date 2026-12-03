# -*- coding: utf-8 -*-
"""
MarkerNest Unified Industrial Settings Dialog
Combines 'User options' & 'Defaults / Marker settings' into one clean, 100% functional master settings page.
Default Zero-Overlap hard-locked as requested.
"""
import os
import json
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

CONFIG_PATH = os.path.join(os.path.dirname(__file__), "industrial_settings.json")

class UnifiedApplicationSettingsDialog(tk.Toplevel):
    def __init__(self, parent, callback_apply=None):
        super().__init__(parent)
        self.title("Application Settings — Industrial Unified Control Panel")
        self.geometry("980x680")
        self.minsize(920, 640)
        self.callback_apply = callback_apply

        self.settings = self._load_settings()
        self._init_vars()
        self._build_ui()
        self.transient(parent)
        self.grab_set()

    def _load_settings(self):
        default_cfg = {
            # Overlap Hard Guard (Default System)
            "check_overlap": True,
            "overlap_distance": 0.00,
            "auto_resolve_overlap": True,
            # Fabric Parameters
            "fabric_width_inch": 56.0,
            "spacing_cm": 0.4,
            "margin_cm": 1.0,
            # Stripe/Check Grid
            "pattern_type": "Plain",
            "repeat_x_cm": 0.0,
            "repeat_y_cm": 0.0,
            # Multi-core CPU
            "available_cores": 8,
            "active_cores": 8,
            # Excel Report
            "excel_template": "Marker_report_EN.xlsx",
            "include_minimarker": True,
            "allowance_pct": 5.0
        }
        if os.path.exists(CONFIG_PATH):
            try:
                with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                    default_cfg.update(json.load(f))
            except Exception:
                pass
        return default_cfg

    def _init_vars(self):
        self.check_overlap = tk.BooleanVar(value=True)  # LOCKED DEFAULT
        self.overlap_dist = tk.DoubleVar(value=self.settings.get("overlap_distance", 0.00))
        self.auto_resolve = tk.BooleanVar(value=self.settings.get("auto_resolve_overlap", True))
        
        self.fabric_width = tk.DoubleVar(value=self.settings.get("fabric_width_inch", 56.0))
        self.spacing = tk.DoubleVar(value=self.settings.get("spacing_cm", 0.4))
        self.margin = tk.DoubleVar(value=self.settings.get("margin_cm", 1.0))
        
        self.pattern_type = tk.StringVar(value=self.settings.get("pattern_type", "Plain"))
        self.repeat_x = tk.DoubleVar(value=self.settings.get("repeat_x_cm", 0.0))
        self.repeat_y = tk.DoubleVar(value=self.settings.get("repeat_y_cm", 0.0))

        self.cores = tk.IntVar(value=self.settings.get("active_cores", 8))
        self.excel_template = tk.StringVar(value=self.settings.get("excel_template", "Marker_report_EN.xlsx"))
        self.include_minimarker = tk.BooleanVar(value=self.settings.get("include_minimarker", True))

    def _build_ui(self):
        root_f = ttk.Frame(self, padding=12)
        root_f.pack(fill=tk.BOTH, expand=True)

        # Header Title Banner
        hdr = ttk.Frame(root_f)
        hdr.pack(fill=tk.X, pady=(0, 10))
        ttk.Label(hdr, text="⚙️ Master Industrial Settings & Defaults", font=("Segoe UI", 12, "bold")).pack(side=tk.LEFT)
        ttk.Label(hdr, text="(Single Consolidated Configuration)", font=("Segoe UI", 9, "italic"), foreground="#666").pack(side=tk.LEFT, padx=10)

        # Main Paned Body: Left Column + Right Column
        cols = ttk.Frame(root_f)
        cols.pack(fill=tk.BOTH, expand=True)

        col_left = ttk.Frame(cols, padding=(0, 0, 8, 0))
        col_left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        col_right = ttk.Frame(cols, padding=(8, 0, 0, 0))
        col_right.pack(side=tk.RIGHT, fill=tk.BOTH, expand=True)

        # -------------------------------------------------------------
        # 1. OVERLAP PREVENTION HARD SYSTEM (DEFAULT LOCKED)
        # -------------------------------------------------------------
        grp_overlap = ttk.LabelFrame(col_left, text="🛡️ Overlap & Collision Protection System (Strict Default)", padding=10)
        grp_overlap.pack(fill=tk.X, pady=4)

        cb_ol = ttk.Checkbutton(grp_overlap, text="Check for overlapped pieces before printing/cutting (LOCKED)", variable=self.check_overlap, state="disabled")
        cb_ol.pack(anchor=tk.W, pady=2)

        cb_res = ttk.Checkbutton(grp_overlap, text="Auto-Resolve & Push Away Overlapped Pieces (Zero Collision)", variable=self.auto_resolve)
        cb_res.pack(anchor=tk.W, pady=2)

        row_ol = ttk.Frame(grp_overlap)
        row_ol.pack(fill=tk.X, pady=4)
        ttk.Label(row_ol, text="Overlap Warning Tolerance:").pack(side=tk.LEFT)
        ttk.Entry(row_ol, textvariable=self.overlap_dist, width=6, state="readonly").pack(side=tk.LEFT, padx=6)
        ttk.Label(row_ol, text="cm (Absolute Zero)").pack(side=tk.LEFT)

        # -------------------------------------------------------------
        # 2. FABRIC & CLEARANCE PARAMETERS
        # -------------------------------------------------------------
        grp_fab = ttk.LabelFrame(col_left, text="🧵 Fabric Width & Physical Clearances", padding=10)
        grp_fab.pack(fill=tk.X, pady=6)

        g_grid = ttk.Frame(grp_fab)
        g_grid.pack(fill=tk.X, pady=2)
        ttk.Label(g_grid, text="Cuttable Fabric Width:").grid(row=0, column=0, sticky=tk.W, pady=3)
        ttk.Entry(g_grid, textvariable=self.fabric_width, width=8).grid(row=0, column=1, pady=3, sticky=tk.W)
        ttk.Label(g_grid, text="inch").grid(row=0, column=2, sticky=tk.W, padx=4)

        ttk.Label(g_grid, text="Piece-to-Piece Spacing:").grid(row=1, column=0, sticky=tk.W, pady=3)
        ttk.Entry(g_grid, textvariable=self.spacing, width=8).grid(row=1, column=1, pady=3, sticky=tk.W)
        ttk.Label(g_grid, text="cm").grid(row=1, column=2, sticky=tk.W, padx=4)

        ttk.Label(g_grid, text="Fabric Edge Margins:").grid(row=2, column=0, sticky=tk.W, pady=3)
        ttk.Entry(g_grid, textvariable=self.margin, width=8).grid(row=2, column=1, pady=3, sticky=tk.W)
        ttk.Label(g_grid, text="cm").grid(row=2, column=2, sticky=tk.W, padx=4)

        # -------------------------------------------------------------
        # 3. FABRIC PRINTS & REPEAT GRID (STRIPE / PLAID / CHECK)
        # -------------------------------------------------------------
        grp_grid = ttk.LabelFrame(col_left, text="📐 Stripe, Plaid & Check Matching Grid", padding=10)
        grp_grid.pack(fill=tk.X, pady=6)

        ttk.Radiobutton(grp_grid, text="Plain Fabric (No Repeat)", variable=self.pattern_type, value="Plain").pack(anchor=tk.W)
        ttk.Radiobutton(grp_grid, text="Weft Stripes / Checks Grid", variable=self.pattern_type, value="Checks").pack(anchor=tk.W)

        r_box = ttk.Frame(grp_grid)
        r_box.pack(fill=tk.X, pady=4)
        ttk.Label(r_box, text="Repeat Length (Rx):").grid(row=0, column=0, sticky=tk.W)
        ttk.Entry(r_box, textvariable=self.repeat_x, width=6).grid(row=0, column=1, padx=4)
        ttk.Label(r_box, text="Repeat Width (Ry):").grid(row=0, column=2, sticky=tk.W, padx=4)
        ttk.Entry(r_box, textvariable=self.repeat_y, width=6).grid(row=0, column=3, padx=4)

        # -------------------------------------------------------------
        # 4. MULTI-CORE HARDWARE THREAD ENGINE
        # -------------------------------------------------------------
        grp_cpu = ttk.LabelFrame(col_right, text="⚡ Multi-Core Hardware Parallelism", padding=10)
        grp_cpu.pack(fill=tk.X, pady=4)

        ttk.Label(grp_cpu, text=f"Detected logical processors: {__import__('os').cpu_count()}", font=("Segoe UI", 9, "bold")).pack(anchor=tk.W, pady=2)
        ttk.Label(grp_cpu, text="Active Solver Threads:").pack(side=tk.LEFT, pady=4)
        ttk.Spinbox(grp_cpu, from_=1, to=__import__('os').cpu_count() or 1, textvariable=self.cores, width=5).pack(side=tk.LEFT, padx=6)

        # -------------------------------------------------------------
        # 5. EXCEL REPORT & MINIMARKER EMBEDDING
        # -------------------------------------------------------------
        grp_rep = ttk.LabelFrame(col_right, text="📊 Excel Consumption Report & Image", padding=10)
        grp_rep.pack(fill=tk.X, pady=6)

        f_row = ttk.Frame(grp_rep)
        f_row.pack(fill=tk.X, pady=4)
        ttk.Label(f_row, text="Template:").pack(side=tk.LEFT)
        ttk.Entry(f_row, textvariable=self.excel_template, width=24).pack(side=tk.LEFT, padx=4)
        ttk.Button(f_row, text="Browse", command=self._browse_template).pack(side=tk.LEFT)

        ttk.Checkbutton(grp_rep, text="Auto-Embed High-Res Minimarker Picture into Excel Sheet", variable=self.include_minimarker).pack(anchor=tk.W, pady=4)
        ttk.Label(grp_rep, text="Includes 5% Industrial Cutting Allowance in Consumption", font=("Segoe UI", 8, "italic"), foreground="#444").pack(anchor=tk.W)

        # -------------------------------------------------------------
        # FOOTER ACTION BUTTONS
        # -------------------------------------------------------------
        btn_bar = ttk.Frame(root_f)
        btn_bar.pack(side=tk.BOTTOM, fill=tk.X, pady=8)

        ttk.Button(btn_bar, text="💾 Save as Default Settings", command=self._save_and_apply).pack(side=tk.RIGHT, padx=6)
        ttk.Button(btn_bar, text="Cancel", command=self.destroy).pack(side=tk.RIGHT)
        ttk.Button(btn_bar, text="Reset Defaults", command=self._reset_defaults).pack(side=tk.LEFT)

    def _browse_template(self):
        f = filedialog.askopenfilename(filetypes=[("Excel Files", "*.xlsx *.xls *.xlsm")])
        if f:
            self.excel_template.set(f)

    def _save_and_apply(self):
        data = {
            "check_overlap": True,
            "overlap_distance": 0.00,
            "auto_resolve_overlap": self.auto_resolve.get(),
            "fabric_width_inch": self.fabric_width.get(),
            "spacing_cm": self.spacing.get(),
            "margin_cm": self.margin.get(),
            "pattern_type": self.pattern_type.get(),
            "repeat_x_cm": self.repeat_x.get(),
            "repeat_y_cm": self.repeat_y.get(),
            "active_cores": self.cores.get(),
            "excel_template": self.excel_template.get(),
            "include_minimarker": self.include_minimarker.get()
        }
        with open(CONFIG_PATH, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)

        if self.callback_apply:
            self.callback_apply(data)

        messagebox.showinfo("Settings Applied", "✅ Settings successfully saved as default!\nZero-Overlap Hard Guard is ACTIVE.")
        self.destroy()

    def _reset_defaults(self):
        self.fabric_width.set(56.0)
        self.spacing.set(0.4)
        self.margin.set(1.0)
        self.pattern_type.set("Plain")
        self.auto_resolve.set(True)
        self.cores.set(8)
