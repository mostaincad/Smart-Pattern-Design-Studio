# -*- coding: utf-8 -*-
"""
MarkerNest Industrial Dialogs:
- Bonding Group Properties (Alg 01, 08, 32)
- Replicate Group Dialog (Alg 09, 19, 20)
Gemini CAD exact industrial workflow.
"""
import tkinter as tk
from tkinter import ttk, messagebox
from shapely.affinity import translate, scale

class BondingGroupPropertiesDialog(tk.Toplevel):
    def __init__(self, parent, piece_data, callback_update):
        super().__init__(parent)
        self.title("Bonding group properties")
        self.geometry("450x420")
        self.resizable(False, False)
        self.piece_data = piece_data
        self.callback_update = callback_update

        self.shrink_type = tk.StringVar(value="Percentage")
        self.shrink_x = tk.DoubleVar(value=piece_data.get("shrink_x", 0.0))
        self.shrink_y = tk.DoubleVar(value=piece_data.get("shrink_y", 0.0))
        self.dist_edge = tk.DoubleVar(value=piece_data.get("dist_edge", 0.0))

        self.outline_type = tk.StringVar(value=piece_data.get("outline_type", "No bounding box"))
        self.outline_simplify = tk.DoubleVar(value=piece_data.get("simplify_val", 1.5))

        self._build_ui()
        self.transient(parent)
        self.grab_set()

    def _build_ui(self):
        f = ttk.Frame(self, padding=12)
        f.pack(fill=tk.BOTH, expand=True)

        grp_shrink = ttk.LabelFrame(f, text="Shrinkage", padding=10)
        grp_shrink.pack(fill=tk.X, pady=6)

        r_frame = ttk.Frame(grp_shrink)
        r_frame.pack(fill=tk.X, pady=2)
        ttk.Radiobutton(r_frame, text="Percentage (%)", variable=self.shrink_type, value="Percentage").pack(side=tk.LEFT, padx=10)
        ttk.Radiobutton(r_frame, text="Distance (mm)", variable=self.shrink_type, value="Distance").pack(side=tk.LEFT, padx=10)

        grid_s = ttk.Frame(grp_shrink)
        grid_s.pack(fill=tk.X, pady=4)
        ttk.Label(grid_s, text="Horizontal (Length %):").grid(row=0, column=0, sticky=tk.W, pady=2)
        ttk.Entry(grid_s, textvariable=self.shrink_x, width=8).grid(row=0, column=1, pady=2)
        ttk.Label(grid_s, text="Vertical (Width %):").grid(row=1, column=0, sticky=tk.W, pady=2)
        ttk.Entry(grid_s, textvariable=self.shrink_y, width=8).grid(row=1, column=1, pady=2)

        grp_out = ttk.LabelFrame(f, text="Outline type", padding=10)
        grp_out.pack(fill=tk.X, pady=6)

        ttk.Radiobutton(grp_out, text="No bounding box (Exact Contour contact)", variable=self.outline_type, value="No bounding box").pack(anchor=tk.W, pady=2)
        ttk.Radiobutton(grp_out, text="Bounding box (Strict Rectangular)", variable=self.outline_type, value="Bounding box").pack(anchor=tk.W, pady=2)
        ttk.Radiobutton(grp_out, text="Convex hull", variable=self.outline_type, value="Convex hull").pack(anchor=tk.W, pady=2)

        simp_frame = ttk.Frame(grp_out)
        simp_frame.pack(fill=tk.X, pady=4)
        ttk.Label(simp_frame, text="Outline simplify (Douglas-Peucker):").pack(side=tk.LEFT)
        ttk.Entry(simp_frame, textvariable=self.outline_simplify, width=6).pack(side=tk.LEFT, padx=6)
        ttk.Label(simp_frame, text="mm").pack(side=tk.LEFT)

        btn_f = ttk.Frame(f)
        btn_f.pack(side=tk.BOTTOM, fill=tk.X, pady=8)
        ttk.Button(btn_f, text="Apply & OK", command=self._apply_and_close).pack(side=tk.RIGHT, padx=6)
        ttk.Button(btn_f, text="Cancel", command=self.destroy).pack(side=tk.RIGHT)

    def _apply_and_close(self):
        self.piece_data["shrink_x"] = self.shrink_x.get()
        self.piece_data["shrink_y"] = self.shrink_y.get()
        self.piece_data["outline_type"] = self.outline_type.get()
        self.piece_data["simplify_val"] = self.outline_simplify.get()
        
        if self.shrink_x.get() > 0 or self.shrink_y.get() > 0:
            sx = 1.0 / (1.0 - (self.shrink_x.get() / 100.0)) if self.shrink_x.get() < 100.0 else 1.0
            sy = 1.0 / (1.0 - (self.shrink_y.get() / 100.0)) if self.shrink_y.get() < 100.0 else 1.0
            self.piece_data["poly"] = scale(self.piece_data["poly"], xfact=sx, yfact=sy, origin=(0.0, 0.0))

        if self.callback_update:
            self.callback_update()
        self.destroy()


class ReplicateGroupDialog(tk.Toplevel):
    def __init__(self, parent, selected_piece, all_pieces_list, callback_update):
        super().__init__(parent)
        self.title("Replicate group")
        self.geometry("460x440")
        self.resizable(False, False)
        self.selected_piece = selected_piece
        self.all_pieces_list = all_pieces_list
        self.callback_update = callback_update

        self.group_type = tk.StringVar(value="Group 1")
        self.flip_horizontal = tk.BooleanVar(value=True)
        self.flip_vertical = tk.BooleanVar(value=False)
        self.keep_horiz_dist = tk.BooleanVar(value=True)
        self.keep_vert_dist = tk.BooleanVar(value=False)
        self.copies_count = tk.IntVar(value=1)

        self._build_ui()
        self.transient(parent)
        self.grab_set()

    def _build_ui(self):
        f = ttk.Frame(self, padding=12)
        f.pack(fill=tk.BOTH, expand=True)

        grp_box = ttk.LabelFrame(f, text="Group properties", padding=10)
        grp_box.pack(fill=tk.X, pady=6)

        ttk.Label(grp_box, text="Group Type:").grid(row=0, column=0, sticky=tk.W, pady=2)
        ttk.Combobox(grp_box, textvariable=self.group_type, values=["Group 1", "Twin Block (0° + 180°)", "Sleeve Left/Right", "Collar Pair"], state="readonly", width=22).grid(row=0, column=1, pady=2)

        ttk.Label(grp_box, text="Number of Copies:").grid(row=1, column=0, sticky=tk.W, pady=4)
        ttk.Spinbox(grp_box, from_=1, to=10, textvariable=self.copies_count, width=5).grid(row=1, column=1, sticky=tk.W, pady=4)

        grp_trans = ttk.LabelFrame(f, text="Position & Interlocking options", padding=10)
        grp_trans.pack(fill=tk.X, pady=6)

        ttk.Checkbutton(grp_trans, text="Twin Horizontal Flip (180° Complementary Twin)", variable=self.flip_horizontal).pack(anchor=tk.W, pady=3)
        ttk.Checkbutton(grp_trans, text="Vertical Mirror Flip", variable=self.flip_vertical).pack(anchor=tk.W, pady=3)
        ttk.Checkbutton(grp_trans, text="Keep horizontal clearance distance", variable=self.keep_horiz_dist).pack(anchor=tk.W, pady=3)
        ttk.Checkbutton(grp_trans, text="Keep vertical clearance distance", variable=self.keep_vert_dist).pack(anchor=tk.W, pady=3)

        info_txt = "Creates complementary mirrored twin blocks for back-to-back zero-waste placement as seen in industrial cutting orders."
        lbl_info = ttk.Label(f, text=info_txt, wraplength=420, font=("Segoe UI", 8, "italic"), foreground="#555")
        lbl_info.pack(fill=tk.X, pady=6)

        btn_f = ttk.Frame(f)
        btn_f.pack(side=tk.BOTTOM, fill=tk.X, pady=8)
        ttk.Button(btn_f, text="Replicate", command=self._replicate_piece).pack(side=tk.RIGHT, padx=6)
        ttk.Button(btn_f, text="Exit", command=self.destroy).pack(side=tk.RIGHT)

    def _replicate_piece(self):
        if not self.selected_piece:
            self.destroy()
            return

        src_poly = self.selected_piece["poly"]
        minx, miny, maxx, maxy = src_poly.bounds
        w = maxx - minx

        for c in range(1, self.copies_count.get() + 1):
            new_poly = src_poly
            if self.flip_horizontal.get():
                new_poly = scale(new_poly, xfact=-1.0, yfact=1.0, origin='centroid')
            if self.flip_vertical.get():
                new_poly = scale(new_poly, xfact=1.0, yfact=-1.0, origin='centroid')

            offset_x = self.selected_piece["x"] + (w * c) + (c * 2.0)
            offset_y = self.selected_piece["y"]

            replica = {
                "id": f"{self.selected_piece['id']}_copy{c}",
                "poly": new_poly,
                "color": self.selected_piece.get("color", "#95A5A6"),
                "x": offset_x,
                "y": offset_y
            }
            self.all_pieces_list.append(replica)

        if self.callback_update:
            self.callback_update()
        self.destroy()
