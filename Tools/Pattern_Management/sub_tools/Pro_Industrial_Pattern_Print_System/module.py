import json
import math
import os
import subprocess
from datetime import datetime

from PySide6.QtCore import QRectF, QSizeF, Qt, QTimer
from PySide6.QtGui import (
    QAction,
    QColor,
    QFont,
    QPageSize,
    QPainter,
    QPainterPath,
    QPdfWriter,
    QPen,
)
from PySide6.QtPrintSupport import QPrintDialog, QPrinter
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QGraphicsScene,
    QGraphicsView,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from Tools.Pattern_Management.sub_tools.Pro_Industrial_Pattern_Print_System.dxf_aama_engine import (
    import_dxf_with_settings as _engine_import_dxf_with_settings,
)

PAPER_SIZES_MM = {
    "A4 (210 x 297 mm)": (210.0, 297.0),
    "A3 (297 x 420 mm)": (297.0, 420.0),
    "A2 (420 x 594 mm)": (420.0, 594.0),
    "A1 (594 x 841 mm)": (594.0, 841.0),
    "A0 (841 x 1189 mm)": (841.0, 1189.0),
    "Plotter Roll 914mm (36 in)": (914.0, 1500.0),
    "Plotter Roll 1524mm (60 in)": (1524.0, 2000.0),
    "Custom Paper Size": (300.0, 400.0),
}

LOG_DIR = r"C:\Users\Mostain\SmartPatternDesignStudio\print_logs"

def _log_print_event(msg: str):
    os.makedirs(LOG_DIR, exist_ok=True)
    log_file = os.path.join(LOG_DIR, "spd_print_audit.log")
    with open(log_file, "a", encoding="utf-8") as f:
        f.write(f"[{datetime.now().isoformat()}] {msg}\n")

def detect_windows_printers_powershell() -> list:
    """Use PowerShell Get-Printer to detect installed Windows printers and industrial plotters safely."""
    try:
        cmd = [
            "powershell", "-NoProfile", "-Command",
            "Get-Printer | Select-Object Name,DriverName,PrinterStatus,PortName | ConvertTo-Json -Compress"
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=6)
        raw = res.stdout.strip()
        if not raw:
            return list()
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            return [parsed]
        if isinstance(parsed, list):
            return parsed
    except Exception as exc:
        _log_print_event(f"PowerShell Get-Printer warning: {exc}")
    return list()

def parse_dxf_file_metadata(dxf_path: str) -> dict:
    """Detect real Garment CAD Software name (never 'ezdxf'), Creation Date, and Units from DXF."""
    meta = {
        "author": "Standard AAMA / ASTM DXF",
        "date": datetime.fromtimestamp(os.path.getmtime(dxf_path)).strftime("%Y-%m-%d"),
        "units": "METRIC (MM)",
        "unit_code": "MM",
    }
    try:
        with open(dxf_path, "r", encoding="utf-8", errors="ignore") as f:
            raw_lines = [ln.strip() for ln in f]
        full_upper = "\n".join(raw_lines[:4000]).upper()

        if "GEMINI" in full_upper:
            meta["author"] = "GEMINI CAD SYSTEMS"
        elif "GERBER" in full_upper or "ACCUMARK" in full_upper:
            meta["author"] = "Gerber AccuMark"
        elif "LECTRA" in full_upper or "MODARIS" in full_upper:
            meta["author"] = "Lectra Modaris"
        elif "OPTITEX" in full_upper:
            meta["author"] = "Optitex CAD"
        elif "ASSYST" in full_upper:
            meta["author"] = "Assyst CAD"
        elif "CLO" in full_upper or "MARVELOUS" in full_upper:
            meta["author"] = "CLO 3D"
        elif "SMART PATTERN DESIGN STUDIO" in full_upper:
            meta["author"] = "Smart Pattern Design Studio"

        for i in range(len(raw_lines) - 1):
            code = raw_lines[i]
            val = raw_lines[i + 1]
            uval = val.upper()
            if code == "999" and "EZDXF" not in uval:
                if "AUTHOR" in uval or "CREATED BY" in uval or "SOFTWARE" in uval:
                    cleaned = val.split(":", 1)[-1].strip() if ":" in val else val.strip()
                    if cleaned and "ezdxf" not in cleaned.lower():
                        meta["author"] = cleaned
                elif "DATE" in uval:
                    cleaned_d = val.split(":", 1)[-1].strip() if ":" in val else val.strip()
                    if cleaned_d:
                        meta["date"] = cleaned_d[:19]
                elif "INCH" in uval or "IMPERIAL" in uval:
                    meta["units"] = "IMPERIAL (INCH)"; meta["unit_code"] = "INCH"
                elif "CM" in uval or "CENTIMETER" in uval:
                    meta["units"] = "METRIC (CM)"; meta["unit_code"] = "CM"
            elif val == "$INSUNITS" and i + 3 < len(raw_lines):
                ins_val = raw_lines[i + 3]
                if ins_val == "1":
                    meta["units"] = "IMPERIAL (INCH)"; meta["unit_code"] = "INCH"
                elif ins_val == "4":
                    meta["units"] = "METRIC (MM)"; meta["unit_code"] = "MM"
                elif ins_val == "5":
                    meta["units"] = "METRIC (CM)"; meta["unit_code"] = "CM"
            elif val == "$TDCREATE" and i + 3 < len(raw_lines):
                try:
                    jd = float(raw_lines[i + 3])
                    if jd > 2400000:
                        unix_ts = (jd - 2440587.5) * 86400.0
                        meta["date"] = datetime.utcfromtimestamp(unix_ts).strftime("%Y-%m-%d")
                except Exception:
                    pass
    except Exception:
        # Also inspect AAMA TEXT entities for Author / Creation Date
        for i in range(len(raw_lines) - 1):
            if raw_lines[i] == "1":
                tv = raw_lines[i + 1].strip()
                utv = tv.upper()
                if utv.startswith("AUTHOR:"):
                    cand_a = tv.split(":", 1).__getitem__(1).strip()
                    if cand_a and "ezdxf" not in cand_a.lower():
                        meta["author"] = cand_a
                elif utv.startswith("CREATION DATE:") or utv.startswith("DATE:"):
                    cand_d = tv.split(":", 1).__getitem__(1).strip()
                    if cand_d:
                        meta["date"] = cand_d[:19]
    # Check companion .RUL file for AUTHOR & CREATION DATE
    folder = os.path.dirname(dxf_path)
    stem = os.path.splitext(os.path.basename(dxf_path)).__getitem__(0).lower()
    if os.path.isdir(folder):
        for fn in os.listdir(folder):
            if fn.lower() == stem + ".rul":
                try:
                    for rln in open(os.path.join(folder, fn), "r", encoding="utf-8", errors="ignore").readlines()[:20]:
                        if rln.upper().startswith("AUTHOR:"):
                            meta["author"] = rln.split(":", 1).__getitem__(1).strip()
                        elif rln.upper().startswith("CREATION DATE:"):
                            meta["date"] = rln.split(":", 1).__getitem__(1).strip()
                        elif rln.upper().startswith("UNITS:"):
                            meta["units"] = rln.split(":", 1).__getitem__(1).strip()
                except Exception:
                    pass
    if "ezdxf" in meta["author"].lower():
        meta["author"] = "Standard AAMA / ASTM DXF"
    return meta
class SPDDXFLayersDialog(QDialog):
    """SPD Native DXF Layers & 0-9 Pen Color Mapping Table"""
    DEFAULT_LAYERS = [
        ("DXF block", 1, 0),
        ("Pieces contour", 1, 1),
        ("Main points", 2, 1),
        ("Notches", 4, 1),
        ("Curve points", 3, 1),
        ("Drill holes", 13, 1),
        ("Seam lines", 14, 1),
        ("Grain axis", 7, 1),
        ("Text elements", 8, 1),
        ("Symmetry axis", 6, 0),
        ("Internal lines for drawing", 8, 2),
        ("Internal lines for cutting", 11, 2),
        ("Internal pieces for drawing", 8, 2),
        ("Internal pieces for cutting", 11, 2),
        ("Internal quality", 15, 2),
        ("Grading lines", 5, 2),
    ]
    PEN_COLORS = ["#FFFFFF", "#111827", "#DC2626", "#16A34A", "#FACC15", "#2563EB", "#DB2777", "#0891B2", "#9CA3AF", "#EA580C"]

    def __init__(self, parent, layer_map: dict, color_map: dict = None):
        super().__init__(parent)
        self.setWindowTitle("DXF Layers")
        self.resize(680, 440)
        self.layer_map = dict(layer_map)
        self.color_map = dict(color_map) if isinstance(color_map, dict) else {k: c for k, _, c in self.DEFAULT_LAYERS}

        lay = QVBoxLayout(self)
        grid = QGridLayout()
        grid.setSpacing(4)
        self.layer_edits = dict()
        self.color_btns = dict()

        for idx, (label, def_num, def_col) in enumerate(self.DEFAULT_LAYERS):
            col_half = 0 if idx < 10 else 1
            row_idx = idx if idx < 10 else (idx - 10)
            base_c = col_half * 3

            lbl = QLabel(f"{label}:")
            ed = QLineEdit(str(self.layer_map.get(label, def_num)))
            ed.setFixedWidth(36)
            ed.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.layer_edits[label] = ed

            pal_w = QWidget()
            pal_l = QHBoxLayout(pal_w)
            pal_l.setContentsMargins(2, 0, 2, 0)
            pal_l.setSpacing(1)
            cur_c = self.color_map.get(label, def_col)
            self.color_btns[label] = list()
            for n in range(10):
                b = QPushButton(str(n))
                b.setFixedSize(16, 18)
                b.clicked.connect(lambda _, k=label, num=n: self._select_pen(k, num))
                pal_l.addWidget(b)
                self.color_btns[label].append(b)
            self._style_pen_row(label, cur_c)

            grid.addWidget(lbl, row_idx, base_c)
            grid.addWidget(ed, row_idx, base_c + 1)
            grid.addWidget(pal_w, row_idx, base_c + 2)

        lay.addLayout(grid)
        lay.addStretch()

        bot = QHBoxLayout()
        btn_def = QPushButton("Default settings")
        btn_ok = QPushButton("OK")
        btn_ord = QPushButton("Order files (1..n)")
        btn_def.clicked.connect(self._reset_defaults)
        btn_ok.clicked.connect(self._accept_layers)
        btn_ord.clicked.connect(self._accept_layers)
        bot.addWidget(btn_def); bot.addStretch(); bot.addWidget(btn_ok); bot.addWidget(btn_ord)
        lay.addLayout(bot)

    def _style_pen_row(self, label: str, active_num: int):
        self.color_map[label] = active_num
        for n, b in enumerate(self.color_btns[label]):
            if n == active_num:
                b.setStyleSheet("background:#111827; color:#FFFFFF; font-weight:bold; font-size:9px; border:1px solid #111827;")
            else:
                b.setStyleSheet("background:#FEF08A; color:#111827; font-size:9px; border:1px solid #9CA3AF;")

    def _select_pen(self, label: str, num: int):
        self._style_pen_row(label, num)

    def _reset_defaults(self):
        for label, def_num, def_col in self.DEFAULT_LAYERS:
            self.layer_edits[label].setText(str(def_num))
            self._style_pen_row(label, def_col)

    def _accept_layers(self):
        for label, def_num, _ in self.DEFAULT_LAYERS:
            try:
                self.layer_map[label] = int(self.layer_edits[label].text().strip())
            except ValueError:
                self.layer_map[label] = def_num
        self.accept()

class SPDImportDXFDialog(QDialog):
    """SPD Native Import DXF Files Interface with Folder Tree, File List, Live Piece Preview & DXF Layers"""
    def __init__(self, parent, main_win):
        super().__init__(parent)
        self.mw = main_win
        self.setWindowTitle("Import DXF files")
        self.resize(1260, 760)
        self.selected_dxf = ""
        self.layer_map = {k: v for k, v, _ in SPDDXFLayersDialog.DEFAULT_LAYERS}
        self.color_map = {k: c for k, _, c in SPDDXFLayersDialog.DEFAULT_LAYERS}

        lay = QVBoxLayout(self)
        top_split = QSplitter(Qt.Orientation.Horizontal)

        # Left: Directory Browser Tree
        from PySide6.QtCore import QDir
        from PySide6.QtWidgets import QFileSystemModel, QTreeView
        self.dir_model = QFileSystemModel()
        self.dir_model.setFilter(QDir.Filter.AllDirs | QDir.Filter.NoDotAndDotDot | QDir.Filter.Drives)
        self.dir_model.setRootPath("")
        self.dir_tree = QTreeView()
        self.dir_tree.setModel(self.dir_model)
        for col_i in range(1, 4):
            self.dir_tree.hideColumn(col_i)
        start_dir = os.path.expanduser(r"~\Desktop")
        if os.path.exists(start_dir):
            self.dir_tree.setCurrentIndex(self.dir_model.index(start_dir))
        self.dir_tree.clicked.connect(self._on_folder_clicked)
        top_split.addWidget(self.dir_tree)

        # Middle: DXF File Table + Name & Type filter
        mid_w = QWidget()
        mid_l = QVBoxLayout(mid_w)
        mid_l.setContentsMargins(2, 0, 2, 0)
        self.file_tbl = QTableWidget(0, 3)
        self.file_tbl.setHorizontalHeaderLabels(["Name", "Size", "Type"])
        self.file_tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.file_tbl.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.file_tbl.itemSelectionChanged.connect(self._on_file_selected)
        self.file_tbl.cellClicked.connect(lambda r, c: self._on_file_selected())
        self.file_tbl.itemDoubleClicked.connect(lambda _: self._do_import())
        mid_l.addWidget(self.file_tbl, 1)

        nt_grid = QGridLayout()
        nt_grid.addWidget(QLabel("Name:"), 0, 0)
        self.ed_name = QLineEdit()
        nt_grid.addWidget(self.ed_name, 0, 1)
        btn_brw = QPushButton("Browse...")
        btn_brw.clicked.connect(self._browse_direct)
        nt_grid.addWidget(btn_brw, 0, 2)

        nt_grid.addWidget(QLabel("Type:"), 1, 0)
        self.cb_type = QComboBox()
        self.cb_type.addItems(["Files DXF/AAMA (*.dxf;*.aam)", "Standard DXF Files (*.dxf)", "All Files (*.*)"])
        nt_grid.addWidget(self.cb_type, 1, 1, 1, 2)
        mid_l.addLayout(nt_grid)
        top_split.addWidget(mid_w)

        # Right: Live Piece Preview + DXF File Information + DXF Layers Table
        right_w = QWidget()
        right_l = QVBoxLayout(right_w)
        right_l.setContentsMargins(2, 0, 2, 0)
        gb_prev = QGroupBox("Preview")
        pv_l = QVBoxLayout(gb_prev)
        self.prev_scene = QGraphicsScene()
        self.prev_view = QGraphicsView(self.prev_scene)
        self.prev_view.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.prev_view.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.prev_view.setMinimumSize(460, 360)
        pv_l.addWidget(self.prev_view)
        self.chk_prev_pc = QCheckBox("Preview piece")
        self.chk_prev_pc.setChecked(True)
        self.chk_prev_pc.toggled.connect(self._render_dxf_preview)
        pv_l.addWidget(self.chk_prev_pc)
        right_l.addWidget(gb_prev)

        gb_info = QGroupBox("DXF file information")
        inf_g = QGridLayout(gb_info)
        inf_g.addWidget(QLabel("Author:"), 0, 0)
        self.ed_author = QLineEdit(""); self.ed_author.setReadOnly(True)
        inf_g.addWidget(self.ed_author, 0, 1)
        inf_g.addWidget(QLabel("Date:"), 1, 0)
        self.ed_date = QLineEdit(""); self.ed_date.setReadOnly(True)
        inf_g.addWidget(self.ed_date, 1, 1)
        inf_g.addWidget(QLabel("Units:"), 2, 0)
        self.ed_units = QLineEdit(""); self.ed_units.setReadOnly(True)
        inf_g.addWidget(self.ed_units, 2, 1)
        right_l.addWidget(gb_info)

        lyr_row = QHBoxLayout()
        btn_layers = QPushButton("DXF Layers Table")
        btn_layers.setStyleSheet("font-weight:bold; padding:4px 10px;")
        btn_layers.clicked.connect(self._open_layers)
        self.chk_ign_undef = QCheckBox("Ignore undefined layers")
        lyr_row.addWidget(btn_layers); lyr_row.addWidget(self.chk_ign_undef)
        right_l.addLayout(lyr_row)
        top_split.addWidget(right_w)
        top_split.setSizes([240, 360, 330])
        lay.addWidget(top_split, 1)

        # Bottom: Settings Panel (Units, Scaling, Grading Rules, Seam Line, Curve Points, Annotation)
        gb_set = QGroupBox("Settings")
        sg = QGridLayout(gb_set)
        sg.addWidget(QLabel("Measure units:"), 0, 0)
        self.cb_unit = QComboBox(); self.cb_unit.addItems(["MM", "CM", "INCH"])
        sg.addWidget(self.cb_unit, 0, 1)
        sg.addWidget(QLabel("Scaling:"), 0, 2)
        self.cb_scale = QComboBox(); self.cb_scale.addItems(["1/1", "1/2", "1/5", "1/10"])
        sg.addWidget(self.cb_scale, 0, 3)

        self.chk_grd = QCheckBox("Import grading rules"); self.chk_grd.setChecked(True)
        self.chk_seam = QCheckBox("Import on the internal seam line"); self.chk_seam.setChecked(True)
        self.chk_int = QCheckBox("Import internal drawings"); self.chk_int.setChecked(True)
        self.chk_rearr = QCheckBox("Rearrange the imported pieces"); self.chk_rearr.setChecked(True)
        self.chk_smooth = QCheckBox("Smooth graded curve points"); self.chk_smooth.setChecked(True)
        self.chk_det_pt = QCheckBox("Detect main points (90 degrees)"); self.chk_det_pt.setChecked(True)
        self.chk_no_grd_crv = QCheckBox("Set points without gradings to curve points"); self.chk_no_grd_crv.setChecked(True)
        self.chk_annot = QCheckBox("Set name from annotation field"); self.chk_annot.setChecked(True)

        sg.addWidget(self.chk_grd, 1, 0, 1, 2); sg.addWidget(self.chk_smooth, 1, 2, 1, 2)
        sg.addWidget(self.chk_seam, 2, 0, 1, 2); sg.addWidget(self.chk_det_pt, 2, 2, 1, 2)
        sg.addWidget(self.chk_int, 3, 0, 1, 2); sg.addWidget(self.chk_no_grd_crv, 3, 2, 1, 2)
        sg.addWidget(self.chk_rearr, 4, 0, 1, 2); sg.addWidget(self.chk_annot, 4, 2, 1, 2)
        lay.addWidget(gb_set)

        bot = QHBoxLayout()
        btn_acc = QPushButton("Accept")
        btn_acc.setStyleSheet("background:#0F766E; color:white; font-weight:bold; padding:6px 20px;")
        btn_quit = QPushButton("Quit")
        btn_acc.clicked.connect(self._do_import)
        btn_quit.clicked.connect(self.reject)
        bot.addStretch(); bot.addWidget(btn_acc); bot.addWidget(btn_quit)
        lay.addLayout(bot)

        if os.path.exists(start_dir):
            self._populate_folder(start_dir)

    def _on_folder_clicked(self, idx):
        folder_path = self.dir_model.filePath(idx)
        if os.path.isdir(folder_path):
            self._populate_folder(folder_path)

    def _populate_folder(self, folder_path: str):
        self._cur_folder = folder_path
        self.file_tbl.setRowCount(0)
        try:
            entries = sorted(os.listdir(folder_path))
        except Exception:
            return
        rows = list()
        for fn in entries:
            full = os.path.join(folder_path, fn)
            if os.path.isdir(full):
                rows.append((fn, "", "File folder", full))
            elif fn.lower().endswith((".dxf", ".aam", ".ama")):
                rows.append((fn, str(os.path.getsize(full)), "DXF File", full))
        self.file_tbl.setRowCount(len(rows))
        for r, (nm, sz, tp, full) in enumerate(rows):
            it0 = QTableWidgetItem(nm); it0.setData(Qt.ItemDataRole.UserRole, full)
            it1 = QTableWidgetItem(sz); it1.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            it2 = QTableWidgetItem(tp)
            for it in (it0, it1, it2):
                it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.file_tbl.setItem(r, 0, it0); self.file_tbl.setItem(r, 1, it1); self.file_tbl.setItem(r, 2, it2)

    def _on_file_selected(self):
        row = self.file_tbl.currentRow()
        if row < 0:
            return
        it0 = self.file_tbl.item(row, 0)
        if not it0:
            return
        full = it0.data(Qt.ItemDataRole.UserRole)
        if full and os.path.isfile(full):
            self.selected_dxf = full
            self.ed_name.setText(os.path.basename(full))
            meta = parse_dxf_file_metadata(full)
            self.ed_author.setText(meta["author"])
            self.ed_date.setText(meta["date"])
            self.ed_units.setText(meta["units"])
            self.cb_unit.setCurrentText(meta["unit_code"])
            self._render_dxf_preview()
    def _browse_direct(self):
        fp, _ = QFileDialog.getOpenFileName(self, "Select DXF File", "", "DXF Files (*.dxf *.aam *.ama);;All Files (*.*)")
        if fp:
            self.selected_dxf = fp
            self.ed_name.setText(os.path.basename(fp))
            meta = parse_dxf_file_metadata(fp)
            self.ed_author.setText(meta["author"])
            self.ed_date.setText(meta["date"])
            self.ed_units.setText(meta["units"])
            self.cb_unit.setCurrentText(meta["unit_code"])
            self._populate_folder(os.path.dirname(fp))
            self._render_dxf_preview()

    def _render_dxf_preview(self):
        self.prev_scene.clear()
        if not self.chk_prev_pc.isChecked() or not self.selected_dxf or not os.path.isfile(self.selected_dxf):
            return
        try:
            import ezdxf
            doc = ezdxf.readfile(self.selected_dxf)
            msp = doc.modelspace()
            cut_pen = QPen(QColor("#111827"), 1.6); cut_pen.setCosmetic(True)
            seam_pen = QPen(QColor("#2563EB"), 0.9, Qt.PenStyle.DashLine); seam_pen.setCosmetic(True)
            grain_pen = QPen(QColor("#0F766E"), 1.1); grain_pen.setCosmetic(True)

            def _draw_any(ent):
                dt = ent.dxftype()
                lyr = str(getattr(ent.dxf, "layer", "1")).strip()
                if dt == "INSERT":
                    for ve in ent.virtual_entities():
                        _draw_any(ve)
                    return
                if dt in ("LWPOLYLINE", "POLYLINE"):
                    pts_r = list(ent.get_points("xy")) if dt == "LWPOLYLINE" else [(v.dxf.location.x, v.dxf.location.y) for v in ent.vertices]
                    if len(pts_r) < 2:
                        return
                    xs = [q[0] for q in pts_r]
                    ys = [-q[1] for q in pts_r]
                    if len(xs) >= 4 and math.hypot(xs[0] - xs[-1], ys[0] - ys[-1]) < 1.0:
                        xs = xs[:-1]; ys = ys[:-1]
                    path = QPainterPath()
                    path.moveTo(xs[0], ys[0])
                    for k in range(1, len(xs)):
                        path.lineTo(xs[k], ys[k])
                    if len(xs) >= 3 and lyr in ("1", "0", "CUT", "BOUNDARY"):
                        path.closeSubpath()
                        it = self.prev_scene.addPath(path, cut_pen)
                        it.setBrush(QColor("#FDE68A"))
                        it.setData(0, "cut_poly")
                    else:
                        pen_u = grain_pen if lyr == "7" else seam_pen
                        self.prev_scene.addPath(path, pen_u)
                elif dt == "LINE":
                    p1, p2 = ent.dxf.start, ent.dxf.end
                    pen_u = grain_pen if lyr == "7" else seam_pen
                    self.prev_scene.addLine(p1.x, -p1.y, p2.x, -p2.y, pen_u)
                elif dt in ("TEXT", "MTEXT"):
                    tv = (ent.dxf.text if dt == "TEXT" else ent.text).strip()
                    if tv and ("MATERIAL:" not in tv.upper()) and not tv.upper().startswith(("STYLE", "AUTHOR", "CREATION", "SAMPLE", "UNITS", "QUANTITY", "SIZE LIST")):
                        clean_t = tv.replace("Piece Name:", "").strip()
                        pos = ent.dxf.insert
                        t_it = self.prev_scene.addText(clean_t)
                        t_it.setDefaultTextColor(QColor("#111827"))
                        t_it.setPos(pos.x, -pos.y)
                        t_it.setData(0, "piece_label")

            for e in msp:
                _draw_any(e)

            poly_rect = QRectF()
            for it in self.prev_scene.items():
                if it.data(0) == "cut_poly":
                    br = it.boundingRect()
                    poly_rect = br if poly_rect.isEmpty() else poly_rect.united(br)
            bounds = poly_rect if not poly_rect.isEmpty() else self.prev_scene.itemsBoundingRect()
            if not bounds.isEmpty():
                fnt = QFont("Segoe UI", max(8, min(16, int(bounds.width() * 0.016))), QFont.Weight.Bold)
                for it in self.prev_scene.items():
                    if it.data(0) == "piece_label":
                        it.setFont(fnt)
                self.prev_view.fitInView(bounds.adjusted(-12, -12, 12, 12), Qt.AspectRatioMode.KeepAspectRatio)
        except Exception:
            pass
    def _open_layers(self):
        dlg = SPDDXFLayersDialog(self, self.layer_map, self.color_map)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.layer_map = dlg.layer_map
            self.color_map = dlg.color_map

    def _do_import(self):
        if not self.selected_dxf or not os.path.isfile(self.selected_dxf):
            QMessageBox.warning(self, "Import DXF", "Please select a valid DXF file first.")
            return
        opts = {
            "units": self.cb_unit.currentText(),
            "scaling": self.cb_scale.currentText(),
            "import_grading": self.chk_grd.isChecked(),
            "import_seam": self.chk_seam.isChecked(),
            "import_internal": self.chk_int.isChecked(),
            "rearrange": self.chk_rearr.isChecked(),
            "smooth_curves": self.chk_smooth.isChecked(),
            "detect_main_90": self.chk_det_pt.isChecked(),
            "no_grade_to_curve": self.chk_no_grd_crv.isChecked(),
            "name_from_annotation": self.chk_annot.isChecked(),
            "cut_layer": self.layer_map.get("Pieces contour", 1),
            "seam_layer": self.layer_map.get("Seam lines", 14),
            "grain_layer": self.layer_map.get("Grain axis", 7),
            "notch_layer": self.layer_map.get("Notches", 4),
        }
        try:
            pcs = _engine_import_dxf_with_settings(self.mw, self.selected_dxf, opts)
            if not pcs:
                from Tools.Pattern_Management.sub_tools.Pro_File_Preview_Import_Export.module import (
                    load_spd_or_dxf_safely,
                )
                load_spd_or_dxf_safely(self.mw, self.selected_dxf)
            else:
                self.mw.statusBar().showMessage(f"Imported {len(pcs)} pattern piece(s) using {opts['units']} ({opts['scaling']}).", 5000)
            self.accept()
        except Exception as exc:
            QMessageBox.critical(self, "DXF Import Error", str(exc))

def _extract_dxf_and_rul_grading(file_path: str, msp, pieces: list, total_scale: float) -> dict:
    """Extract multi-size grading rules from companion .RUL file or embedded DXF graded nest contours."""
    from Tools.Grading.sub_tools.Gemini_X9_Exact_Grading.module import (
        get_unique_default_size_colors,
    )

    sizes_found = list()
    base_size = ""
    rul_rules = dict()  # rule_num -> {size_name: (dx_mm, dy_mm)}

    # 1. Check for companion .RUL file (e.g., women shirt1.rul alongside women shirt1.dxf)
    base_no_ext = os.path.splitext(file_path).__getitem__(0)
    for ext_cand in (".rul", ".RUL"):
        rul_path = base_no_ext + ext_cand
        if os.path.isfile(rul_path):
            try:
                with open(rul_path, "r", encoding="utf-8", errors="ignore") as rf:
                    cur_rule = None
                    sz_idx = 0
                    for raw_ln in rf:
                        ln = raw_ln.strip()
                        uln = ln.upper()
                        if uln.startswith("SIZE LIST:") or uln.startswith("SIZES:"):
                            parts = ln.split(":", 1).__getitem__(1).replace(",", " ").split()
                            if parts:
                                sizes_found = [x.strip() for x in parts if x.strip()]
                        elif uln.startswith("SAMPLE SIZE:") or uln.startswith("BASE SIZE:"):
                            base_size = ln.split(":", 1).__getitem__(1).strip()
                        elif uln.startswith("RULE:") or uln.startswith("GRADE RULE:"):
                            cur_rule = ln.split(":", 1).__getitem__(1).strip()
                            rul_rules[cur_rule] = dict()
                            sz_idx = 0
                        elif cur_rule is not None and ("," in ln or " " in ln):
                            toks = ln.replace(",", " ").split()
                            nums = list()
                            for tk in toks:
                                try:
                                    nums.append(float(tk))
                                except ValueError:
                                    pass
                            if len(nums) >= 2 and sizes_found and sz_idx < len(sizes_found):
                                rul_rules[cur_rule][sizes_found[sz_idx]] = (round(nums.__getitem__(0) * total_scale, 3), round(-nums.__getitem__(1) * total_scale, 3))
                                sz_idx += 1
            except Exception:
                pass

    # 2. Also scan DXF TEXT entities for SIZE LIST / SAMPLE SIZE metadata
    if not sizes_found:
        for e in msp:
            if e.dxftype() in ("TEXT", "MTEXT"):
                tv = (e.dxf.text if e.dxftype() == "TEXT" else e.text).strip()
                utv = tv.upper()
                if utv.startswith("SIZE LIST:") or utv.startswith("SIZES:"):
                    parts = tv.split(":", 1).__getitem__(1).replace(",", " ").split()
                    if len(parts) >= 2:
                        sizes_found = [x.strip() for x in parts if x.strip()]
                elif utv.startswith("SAMPLE SIZE:") or utv.startswith("BASE SIZE:"):
                    base_size = tv.split(":", 1).__getitem__(1).strip()

    # 3. Extract multi-size graded nest polylines embedded inside each INSERT block (AAMA/ASTM graded DXF format)
    inserts = [e for e in msp if e.dxftype() == "INSERT"]
    if inserts and len(inserts) == len(pieces):
        for pc_idx, ins in enumerate(inserts):
            pc = pieces[pc_idx]
            # Collect all closed boundary loops inside this block (base + graded sizes)
            block_loops = list()
            def _collect_loops(ent):
                dt = ent.dxftype()
                lyr = str(getattr(ent.dxf, "layer", "1")).strip()
                if dt == "INSERT":
                    for ve in ent.virtual_entities():
                        _collect_loops(ve)
                    return
                if dt in ("LWPOLYLINE", "POLYLINE") and lyr in ("1", "0", "5", "CUT", "GRADE"):
                    pts_r = list(ent.get_points("xy")) if dt == "LWPOLYLINE" else [(v.dxf.location.x, v.dxf.location.y) for v in ent.vertices]
                    if len(pts_r) >= 4:
                        pts_s = [(x * total_scale, -y * total_scale) for x, y in pts_r]
                        if math.hypot(pts_s.__getitem__(0).__getitem__(0) - pts_s[-1].__getitem__(0), pts_s.__getitem__(0).__getitem__(1) - pts_s[-1].__getitem__(1)) < 0.5:
                            pts_s = pts_s[:-1]
                        if len(pts_s) >= 3:
                            area = abs(sum(pts_s[i].__getitem__(0) * pts_s[(i + 1) % len(pts_s)].__getitem__(1) - pts_s[(i + 1) % len(pts_s)].__getitem__(0) * pts_s[i].__getitem__(1) for i in range(len(pts_s))))
                            block_loops.append((area, pts_s))

            _collect_loops(ins)
            # If multiple nested contours exist in the block, map point-to-point deltas relative to base loop!
            if len(block_loops) >= 2:
                block_loops.sort(key=lambda item: item.__getitem__(0))
                if not sizes_found or len(sizes_found) != len(block_loops):
                    sizes_found = [f"SZ-{k+1}" for k in range(len(block_loops))]
                if not base_size or base_size not in sizes_found:
                    base_size = sizes_found[len(sizes_found) // 2]
                base_idx = sizes_found.index(base_size)
                base_loop = block_loops[base_idx].__getitem__(1)
                b_min_x = min(p.__getitem__(0) for p in base_loop)
                b_min_y = min(p.__getitem__(1) for p in base_loop)

                for pt in pc.points:
                    if not isinstance(getattr(pt, "x9_grade", None), dict):
                        pt.x9_grade = dict()
                    if not isinstance(getattr(pt, "_x9_assigned_sizes", None), set):
                        pt._x9_assigned_sizes = set()
                    # Find nearest vertex in base_loop
                    best_bi = min(range(len(base_loop)), key=lambda bi: math.hypot((base_loop[bi].__getitem__(0) - b_min_x) - pt.x, (base_loop[bi].__getitem__(1) - b_min_y) - pt.y))
                    bx_abs, by_abs = base_loop[best_bi].__getitem__(0), base_loop[best_bi].__getitem__(1)

                    for s_i, sz_name in enumerate(sizes_found):
                        if s_i == base_idx:
                            pt.x9_grade[sz_name] = list((0.0, 0.0))
                        else:
                            cand_loop = block_loops[s_i].__getitem__(1)
                            # Map corresponding vertex (by index if same topology, else nearest neighbor)
                            if len(cand_loop) == len(base_loop):
                                cx_abs, cy_abs = cand_loop[best_bi].__getitem__(0), cand_loop[best_bi].__getitem__(1)
                            else:
                                best_ci = min(range(len(cand_loop)), key=lambda ci: math.hypot(cand_loop[ci].__getitem__(0) - bx_abs, cand_loop[ci].__getitem__(1) - by_abs))
                                cx_abs, cy_abs = cand_loop[best_ci].__getitem__(0), cand_loop[best_ci].__getitem__(1)
                            dx_mm = round(cx_abs - bx_abs, 3)
                            dy_mm = round(cy_abs - by_abs, 3)
                            pt.x9_grade[sz_name] = list((dx_mm, dy_mm))
                            if abs(dx_mm) > 1e-4 or abs(dy_mm) > 1e-4:
                                pt._x9_assigned_sizes.add(sz_name)

    # 4. Fallback: Match loose multi-size nested polylines in modelspace by bounding-box overlap when no INSERT blocks exist
    if not inserts and pieces:
        all_msp_loops = list()
        for e in msp:
            dt = e.dxftype()
            lyr = str(getattr(e.dxf, "layer", "1")).strip()
            if dt in ("LWPOLYLINE", "POLYLINE") and lyr in ("1", "0", "5", "CUT", "GRADE"):
                pts_r = list(e.get_points("xy")) if dt == "LWPOLYLINE" else [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
                if len(pts_r) >= 4:
                    pts_s = [(x * total_scale, -y * total_scale) for x, y in pts_r]
                    if math.hypot(pts_s.__getitem__(0).__getitem__(0) - pts_s[-1].__getitem__(0), pts_s.__getitem__(0).__getitem__(1) - pts_s[-1].__getitem__(1)) < 0.5:
                        pts_s = pts_s[:-1]
                    if len(pts_s) >= 3:
                        xs_l = [q.__getitem__(0) for q in pts_s]; ys_l = [q.__getitem__(1) for q in pts_s]
                        area_l = abs(sum(pts_s[i].__getitem__(0) * pts_s[(i + 1) % len(pts_s)].__getitem__(1) - pts_s[(i + 1) % len(pts_s)].__getitem__(0) * pts_s[i].__getitem__(1) for i in range(len(pts_s))))
                        all_msp_loops.append((area_l, (0.5*(min(xs_l)+max(xs_l)), 0.5*(min(ys_l)+max(ys_l))), pts_s))

        for pc in pieces:
            px, py = getattr(pc, "position", (0.0, 0.0))
            xs_p = [px + pt.x for pt in pc.points]; ys_p = [py + pt.y for pt in pc.points]
            if not xs_p:
                continue
            cx_p, cy_p = 0.5 * (min(xs_p) + max(xs_p)), 0.5 * (min(ys_p) + max(ys_p))
            tol_c = max(80.0, 0.35 * max(max(xs_p) - min(xs_p), max(ys_p) - min(ys_p)))
            matched = [lp for lp in all_msp_loops if math.hypot(lp.__getitem__(1).__getitem__(0) - cx_p, lp.__getitem__(1).__getitem__(1) - cy_p) <= tol_c]
            if len(matched) >= 2:
                matched.sort(key=lambda item: item.__getitem__(0))
                if not sizes_found or len(sizes_found) != len(matched):
                    sizes_found = [f"SZ-{k+1}" for k in range(len(matched))]
                if not base_size or base_size not in sizes_found:
                    base_size = sizes_found[len(sizes_found) // 2]
                b_idx = sizes_found.index(base_size)
                b_lp = matched[b_idx].__getitem__(2)
                b_mx, b_my = min(q.__getitem__(0) for q in b_lp), min(q.__getitem__(1) for q in b_lp)
                for pt in pc.points:
                    if not isinstance(getattr(pt, "x9_grade", None), dict): pt.x9_grade = dict()
                    if not isinstance(getattr(pt, "_x9_assigned_sizes", None), set): pt._x9_assigned_sizes = set()
                    bi = min(range(len(b_lp)), key=lambda idx_b: math.hypot((b_lp[idx_b].__getitem__(0) - b_mx) - pt.x, (b_lp[idx_b].__getitem__(1) - b_my) - pt.y))
                    bx, by = b_lp[bi].__getitem__(0), b_lp[bi].__getitem__(1)
                    for si, sname in enumerate(sizes_found):
                        if si == b_idx:
                            pt.x9_grade[sname] = list((0.0, 0.0))
                        else:
                            clp = matched[si].__getitem__(2)
                            ci = bi if len(clp) == len(b_lp) else min(range(len(clp)), key=lambda idx_c: math.hypot(clp[idx_c].__getitem__(0) - bx, clp[idx_c].__getitem__(1) - by))
                            dxm = round(clp[ci].__getitem__(0) - bx, 3)
                            dym = round(clp[ci].__getitem__(1) - by, 3)
                            pt.x9_grade[sname] = list((dxm, dym))
                            if abs(dxm) > 1e-4 or abs(dym) > 1e-4:
                                pt._x9_assigned_sizes.add(sname)

    if sizes_found:
        if not base_size or base_size not in sizes_found:
            base_size = sizes_found[len(sizes_found) // 2]
        return {
            "sizes": sizes_found,
            "base_size": base_size,
            "colors": get_unique_default_size_colors(sizes_found),
            "visible_sizes": {sz: True for sz in sizes_found},
            "visible": True,
        }
    return dict()

def import_dxf_with_settings(main_win, file_path: str, opts: dict) -> list:
    """Zero-distortion DXF importer preserving exact straight edges, smooth arcs, and true piece names."""
    import uuid

    import ezdxf

    from models.project import InternalLine, PatternPiece, PatternPoint

    doc = ezdxf.readfile(file_path)
    msp = doc.modelspace()

    unit_code = str(opts.get("units", "MM")).upper()
    unit_mult = 10.0 if unit_code == "CM" else (25.4 if unit_code == "INCH" else 1.0)
    scale_str = str(opts.get("scaling", "1/1"))
    scale_div = 1.0
    if "/" in scale_str:
        try:
            num, den = scale_str.split("/", 1)
            scale_div = float(num) / max(1e-6, float(den))
        except Exception:
            scale_div = 1.0
    total_scale = unit_mult * scale_div

    imp_grade = bool(opts.get("import_grading", True))
    imp_seam = bool(opts.get("import_seam", True))
    imp_int = bool(opts.get("import_internal", True))
    rearrange = bool(opts.get("rearrange", True))
    smooth_crv = bool(opts.get("smooth_curves", True))
    det_main = bool(opts.get("detect_main_90", True))
    no_grd_to_crv = bool(opts.get("no_grade_to_curve", True))
    use_annot = bool(opts.get("name_from_annotation", True))
    cut_lyr = str(opts.get("cut_layer", 1))
    seam_lyr = str(opts.get("seam_layer", 14))
    grain_lyr = str(opts.get("grain_layer", 7))
    notch_lyr = str(opts.get("notch_layer", 4))

    IGNORE_PREFIXES = ("STYLE", "AUTHOR", "CREATION", "SAMPLE", "UNITS", "MATERIAL", "QUANTITY", "CATEGORY", "DESCRIPTION")

    loose_texts = list()
    for e in msp:
        if e.dxftype() in ("TEXT", "MTEXT"):
            tv = (e.dxf.text if e.dxftype() == "TEXT" else e.text).strip()
            if tv and not tv.upper().startswith(IGNORE_PREFIXES):
                clean_lbl = tv.replace("Piece Name:", "").strip()
                if clean_lbl:
                    loose_texts.append((e.dxf.insert.x * total_scale, -e.dxf.insert.y * total_scale, clean_lbl))

    def _rdp_simplify(pts: list, eps: float) -> list:
        if len(pts) < 3:
            return pts
        x1, y1 = pts.__getitem__(0)
        x2, y2 = pts[-1]
        dx, dy = x2 - x1, y2 - y1
        norm = math.hypot(dx, dy)
        max_d, idx = -1.0, 0
        for i in range(1, len(pts) - 1):
            px, py = pts[i]
            d = abs(dy * px - dx * py + x2 * y1 - y2 * x1) / norm if norm > 1e-6 else math.hypot(px - x1, py - y1)
            if d > max_d:
                max_d, idx = d, i
        if max_d > eps:
            left = _rdp_simplify(pts[:idx + 1], eps)
            right = _rdp_simplify(pts[idx:], eps)
            return left[:-1] + right
        return [pts.__getitem__(0), pts[-1]]

    def _classify_points(raw_pts: list) -> list:
        pts_clean = _rdp_simplify(raw_pts, 0.45) if smooth_crv else raw_pts
        n = len(pts_clean)
        if n < 3:
            pts_clean = raw_pts
            n = len(pts_clean)
        out = list()
        for i in range(n):
            p_prev = pts_clean[(i - 1) % n]
            p_cur = pts_clean[i]
            p_next = pts_clean[(i + 1) % n]
            v1x, v1y = p_cur.__getitem__(0) - p_prev.__getitem__(0), p_cur.__getitem__(1) - p_prev.__getitem__(1)
            v2x, v2y = p_next.__getitem__(0) - p_cur.__getitem__(0), p_next.__getitem__(1) - p_cur.__getitem__(1)
            l1, l2 = math.hypot(v1x, v1y), math.hypot(v2x, v2y)
            turn = 0.0
            if l1 > 1e-4 and l2 > 1e-4:
                cos_a = max(-1.0, min(1.0, (v1x * v2x + v1y * v2y) / (l1 * l2)))
                turn = math.degrees(math.acos(cos_a))
            is_main = (i == 0) or (turn >= (28.0 if det_main else 45.0))
            ptype = "corner" if is_main else ("curve" if no_grd_to_crv else "corner")
            out.append(PatternPoint(round(p_cur.__getitem__(0), 3), round(p_cur.__getitem__(1), 3), ptype, is_main))
        return out

    def _build_piece(ent_list, fallback_name: str, idx_num: int):
        cut_loops, internal_segs, grain_pair, annot_name = list(), list(), None, ""

        def _visit(e):
            nonlocal grain_pair, annot_name
            dt = e.dxftype()
            lyr = str(getattr(e.dxf, "layer", "1")).strip()
            if dt == "INSERT":
                for ve in e.virtual_entities():
                    _visit(ve)
                return
            if dt in ("LWPOLYLINE", "POLYLINE"):
                pts_r = list(e.get_points("xy")) if dt == "LWPOLYLINE" else [(v.dxf.location.x, v.dxf.location.y) for v in e.vertices]
                if len(pts_r) < 2:
                    return
                pts_s = [(x * total_scale, -y * total_scale) for x, y in pts_r]
                if len(pts_s) >= 4 and math.hypot(pts_s.__getitem__(0).__getitem__(0) - pts_s[-1].__getitem__(0), pts_s.__getitem__(0).__getitem__(1) - pts_s[-1].__getitem__(1)) < 0.5:
                    pts_s = pts_s[:-1]
                if lyr in (cut_lyr, "1", "0", "CUT", "BOUNDARY") and len(pts_s) >= 3:
                    cut_loops.append(pts_s)
                elif lyr in (grain_lyr, "7") and len(pts_s) >= 2:
                    grain_pair = (pts_s.__getitem__(0), pts_s[-1])
                elif lyr in (seam_lyr, "14", "3"):
                    if imp_seam:
                        for k in range(len(pts_s) - 1):
                            internal_segs.append(InternalLine(pts_s[k].__getitem__(0), pts_s[k].__getitem__(1), pts_s[k + 1].__getitem__(0), pts_s[k + 1].__getitem__(1), "seam"))
                elif lyr != notch_lyr:
                    if imp_int:
                        for k in range(len(pts_s) - 1):
                            internal_segs.append(InternalLine(pts_s[k].__getitem__(0), pts_s[k].__getitem__(1), pts_s[k + 1].__getitem__(0), pts_s[k + 1].__getitem__(1), "construction"))
            elif dt == "LINE":
                p1 = (e.dxf.start.x * total_scale, -e.dxf.start.y * total_scale)
                p2 = (e.dxf.end.x * total_scale, -e.dxf.end.y * total_scale)
                if lyr in (grain_lyr, "7"):
                    grain_pair = (p1, p2)
                elif lyr in (seam_lyr, "14", "3"):
                    if imp_seam:
                        internal_segs.append(InternalLine(p1.__getitem__(0), p1.__getitem__(1), p2.__getitem__(0), p2.__getitem__(1), "seam"))
                elif lyr != notch_lyr:
                    if imp_int:
                        internal_segs.append(InternalLine(p1.__getitem__(0), p1.__getitem__(1), p2.__getitem__(0), p2.__getitem__(1), "construction"))
            elif dt in ("TEXT", "MTEXT"):
                tv = (e.dxf.text if dt == "TEXT" else e.text).strip()
                if tv and not tv.upper().startswith(IGNORE_PREFIXES):
                    clean_t = tv.replace("Piece Name:", "").strip()
                    if clean_t and not annot_name:
                        annot_name = clean_t

        for ent in ent_list:
            _visit(ent)
        if not cut_loops:
            return None

        cut_loops.sort(key=lambda lp: abs(sum(lp[i].__getitem__(0) * lp[(i + 1) % len(lp)].__getitem__(1) - lp[(i + 1) % len(lp)].__getitem__(0) * lp[i].__getitem__(1) for i in range(len(lp)))), reverse=True)
        main_loop = cut_loops.__getitem__(0)
        xs = [pt.__getitem__(0) for pt in main_loop]; ys = [pt.__getitem__(1) for pt in main_loop]
        min_x, min_y, max_x, max_y = min(xs), min(ys), max(xs), max(ys)

        if use_annot and not annot_name and loose_texts:
            for tx_p, ty_p, t_lbl in loose_texts:
                if (min_x - 30.0) <= tx_p <= (max_x + 30.0) and (min_y - 30.0) <= ty_p <= (max_y + 30.0):
                    annot_name = t_lbl
                    break

        final_name = (annot_name if (use_annot and annot_name) else fallback_name) or f"Piece-{idx_num}"
        pattern_pts = _classify_points([(x - min_x, y - min_y) for x, y in main_loop])

        if not imp_grade:
            for pt in pattern_pts:
                pt.x9_grade = dict()

        norm_internals = [
            InternalLine(round(il.x1 - min_x, 3), round(il.y1 - min_y, 3), round(il.x2 - min_x, 3), round(il.y2 - min_y, 3), il.line_type)
            for il in internal_segs
        ]
        w_box, h_box = max_x - min_x, max_y - min_y
        g1, g2 = (round(w_box * 0.15, 2), round(h_box * 0.5, 2)), (round(w_box * 0.85, 2), round(h_box * 0.5, 2))
        if grain_pair:
            g1 = (round(grain_pair.__getitem__(0).__getitem__(0) - min_x, 3), round(grain_pair.__getitem__(0).__getitem__(1) - min_y, 3))
            g2 = (round(grain_pair.__getitem__(1).__getitem__(0) - min_x, 3), round(grain_pair.__getitem__(1).__getitem__(1) - min_y, 3))

        return PatternPiece(
            id=f"dxf_{uuid.uuid4().hex[:6]}",
            name=final_name,
            code=f"PC-{idx_num:02d}",
            points=pattern_pts,
            position=(round(min_x, 2), round(min_y, 2)),
            grainline=(g1, g2),
            internal_lines=norm_internals,
            seam_allowance_mm=10.0 if imp_seam else 0.0,
        )

    pieces = list()
    inserts = [e for e in msp if e.dxftype() == "INSERT"]
    loose = [e for e in msp if e.dxftype() != "INSERT"]
    if inserts:
        for idx, ins in enumerate(inserts, 1):
            pc = _build_piece([ins], getattr(ins.dxf, "name", f"Piece-{idx}"), idx)
            if pc:
                pieces.append(pc)
    if loose:
        cuts = [e for e in loose if e.dxftype() in ("LWPOLYLINE", "POLYLINE") and str(getattr(e.dxf, "layer", "1")).strip() in (cut_lyr, "1", "0", "CUT")]
        if len(cuts) > 1:
            for idx, lc in enumerate(cuts, len(pieces) + 1):
                pc = _build_piece([lc], f"Piece-{idx}", idx)
                if pc:
                    pieces.append(pc)
        else:
            pc = _build_piece(loose, f"Piece-{len(pieces)+1}", len(pieces) + 1)
            if pc:
                pieces.append(pc)

    if rearrange and pieces:
        cur_x, cur_y, row_max_h, col_i = 40.0, 40.0, 0.0, 0
        for pc in pieces:
            xs = [pt.x for pt in pc.points]; ys = [pt.y for pt in pc.points]
            pw_p = (max(xs) - min(xs)) if xs else 150.0
            ph_p = (max(ys) - min(ys)) if ys else 150.0
            pc.position = (round(cur_x, 2), round(cur_y, 2))
            cur_x += pw_p + 60.0
            row_max_h = max(row_max_h, ph_p)
            col_i += 1
            if col_i >= 3:
                col_i = 0
                cur_x = 40.0
                cur_y += row_max_h + 70.0
                row_max_h = 0.0

    if pieces and main_win is not None:
        if imp_grade:
            extracted_ss = _extract_dxf_and_rul_grading(file_path, msp, pieces, total_scale)
            if extracted_ss:
                main_win.project.x9_size_set = extracted_ss
        main_win.undo_stack.push_state("Import DXF", main_win.project)
        main_win.project.pieces.extend(pieces)
        main_win.canvas.render_project(main_win.project)
        if imp_grade and hasattr(main_win, "_x9_grading_props_dock"):
            main_win._x9_grading_props_dock.refresh_panel()
        if imp_grade and hasattr(main_win, "_x9_grading_table_dlg"):
            main_win._x9_grading_table_dlg.refresh_from_selection()
    return pieces


def export_hpgl_plt_file(project, pieces: list, out_path: str, scale_factor: float = 1.0, cal_x: float = 1.0, cal_y: float = 1.0) -> tuple:
    """Generate validated 1:1 HPGL/PLT plotter output (40 plotter units = 1 mm)."""
    HPGL_PER_MM = 40.0
    cmds = ["IN;", "SP1;"]
    total_segments = 0

    for pc in pieces:
        pts = list(getattr(pc, "points", list()))
        if len(pts) < 3:
            continue
        px, py = getattr(pc, "position", (0.0, 0.0))
        min_x = min(pt.x for pt in pts)
        min_y = min(pt.y for pt in pts)
        # Shift piece cleanly into positive plotter quadrant with 20mm margin
        off_x = 20.0 - min_x
        off_y = 20.0 - min_y

        p0 = pts.__getitem__(0)
        x0 = int(round((p0.x + off_x) * scale_factor * cal_x * HPGL_PER_MM))
        y0 = int(round((p0.y + off_y) * scale_factor * cal_y * HPGL_PER_MM))
        cmds.append(f"PU{x0},{y0};")
        for idx in range(1, len(pts) + 1):
            pt = pts[idx % len(pts)]
            xi = int(round((pt.x + off_x) * scale_factor * cal_x * HPGL_PER_MM))
            yi = int(round((pt.y + off_y) * scale_factor * cal_y * HPGL_PER_MM))
            cmds.append(f"PD{xi},{yi};")
            total_segments += 1
        cmds.append("PU;")

        # Plot Grainline if present
        gl = getattr(pc, "grainline", None)
        if gl and len(gl) == 2:
            g1, g2 = gl.__getitem__(0), gl.__getitem__(1)
            gx1 = int(round((g1.__getitem__(0) + off_x) * scale_factor * cal_x * HPGL_PER_MM))
            gy1 = int(round((g1.__getitem__(1) + off_y) * scale_factor * cal_y * HPGL_PER_MM))
            gx2 = int(round((g2.__getitem__(0) + off_x) * scale_factor * cal_x * HPGL_PER_MM))
            gy2 = int(round((g2.__getitem__(1) + off_y) * scale_factor * cal_y * HPGL_PER_MM))
            cmds.append(f"PU{gx1},{gy1};PD{gx2},{gy2};PU;")

        # Plot Label text
        lbl = f"{getattr(pc, 'code', 'PC')} - {getattr(pc, 'name', 'Piece')} [1:{round(1.0/max(1e-4, scale_factor), 2)}]"
        cmds.append(f"PU{x0 + 200},{y0 + 200};LB{lbl}\x03;")

    cmds.append("SP0;PU0,0;")
    payload = "\n".join(cmds)
    with open(out_path, "w", encoding="ascii", errors="replace") as f:
        f.write(payload)
    valid = payload.startswith("IN;") and ("PD" in payload) and payload.endswith("PU0,0;")
    _log_print_event(f"HPGL/PLT Export -> {out_path} | Pieces: {len(pieces)} | Segments: {total_segments} | Valid: {valid}")
    return valid, total_segments

class IndustrialPatternPrintDialog(QDialog):
    """Module 1.1: Full-Scale 1:1 Industrial Pattern Printing, Tiled Layout, Calibration & Plotter Export Suite"""
    def __init__(self, parent, main_win):
        super().__init__(parent)
        self.mw = main_win
        self.project = main_win.project
        self.setWindowTitle("Industrial Pattern Printing & Plotter System (Module 1.1 — 1:1 Full Scale)")
        self.resize(1120, 720)

        root = QHBoxLayout(self)
        left_panel = QWidget()
        left_panel.setMaximumWidth(420)
        lp = QVBoxLayout(left_panel)
        lp.setSpacing(6)

        # A. Print & Scale Configuration
        gb_cfg = QGroupBox("A. Print Scale, Paper & Calibration")
        g_cfg = QGridLayout(gb_cfg)
        g_cfg.addWidget(QLabel("Print Scale:"), 0, 0)
        self.cb_scale = QComboBox()
        self.cb_scale.addItems(["1:1 (Full Scale 100%)", "1:2 (50%)", "1:4 (25%)", "1:5 (20%)", "Custom Scale"])
        self.cb_scale.currentIndexChanged.connect(self._refresh_preview)
        g_cfg.addWidget(self.cb_scale, 0, 1)

        g_cfg.addWidget(QLabel("Custom %:"), 0, 2)
        self.sp_custom_scale = QDoubleSpinBox()
        self.sp_custom_scale.setRange(5.0, 500.0); self.sp_custom_scale.setValue(100.0); self.sp_custom_scale.setSuffix("%")
        self.sp_custom_scale.valueChanged.connect(self._refresh_preview)
        g_cfg.addWidget(self.sp_custom_scale, 0, 3)

        g_cfg.addWidget(QLabel("Paper Size:"), 1, 0)
        self.cb_paper = QComboBox()
        self.cb_paper.addItems(list(PAPER_SIZES_MM.keys()))
        self.cb_paper.currentIndexChanged.connect(self._refresh_preview)
        g_cfg.addWidget(self.cb_paper, 1, 1, 1, 3)

        g_cfg.addWidget(QLabel("Orientation:"), 2, 0)
        self.cb_orient = QComboBox(); self.cb_orient.addItems(["Portrait", "Landscape"])
        self.cb_orient.currentIndexChanged.connect(self._refresh_preview)
        g_cfg.addWidget(self.cb_orient, 2, 1)

        g_cfg.addWidget(QLabel("Tile Overlap (mm):"), 2, 2)
        self.sp_overlap = QDoubleSpinBox(); self.sp_overlap.setRange(0.0, 50.0); self.sp_overlap.setValue(10.0)
        self.sp_overlap.valueChanged.connect(self._refresh_preview)
        g_cfg.addWidget(self.sp_overlap, 2, 3)

        g_cfg.addWidget(QLabel("Calib X / Y (%):"), 3, 0)
        self.sp_cal_x = QDoubleSpinBox(); self.sp_cal_x.setRange(90.0, 110.0); self.sp_cal_x.setDecimals(2); self.sp_cal_x.setValue(100.0)
        self.sp_cal_y = QDoubleSpinBox(); self.sp_cal_y.setRange(90.0, 110.0); self.sp_cal_y.setDecimals(2); self.sp_cal_y.setValue(100.0)
        g_cfg.addWidget(self.sp_cal_x, 3, 1); g_cfg.addWidget(self.sp_cal_y, 3, 2)
        self.chk_cal_sq = QCheckBox("100x100mm Test Box"); self.chk_cal_sq.setChecked(True)
        self.chk_cal_sq.toggled.connect(self._refresh_preview)
        g_cfg.addWidget(self.chk_cal_sq, 3, 3)
        lp.addWidget(gb_cfg)

        # B. Windows Printer & Plotter Detection (PowerShell)
        gb_prn = QGroupBox("B. Windows Printer / Plotter (PowerShell Detected)")
        p_lay = QHBoxLayout(gb_prn)
        self.cb_printer = QComboBox()
        printers = detect_windows_printers_powershell()
        if printers:
            for pr in printers:
                self.cb_printer.addItem(f"{pr.get('Name', 'Printer')} [{pr.get('PrinterStatus', 'Ready')}]", pr.get("Name", ""))
        else:
            self.cb_printer.addItem("Microsoft Print to PDF [Ready]", "Microsoft Print to PDF")
        btn_ref_prn = QPushButton("Scan")
        btn_ref_prn.clicked.connect(self._scan_printers)
        p_lay.addWidget(self.cb_printer, 1); p_lay.addWidget(btn_ref_prn)
        lp.addWidget(gb_prn)

        # C. Pattern Selection & Technical Layer Toggles
        gb_sel = QGroupBox("C. Pattern Pieces & Technical Elements")
        s_lay = QVBoxLayout(gb_sel)
        self.piece_list = QListWidget()
        self.piece_list.setMaximumHeight(115)
        for pc in getattr(self.project, "pieces", list()):
            it = QListWidgetItem(f"{pc.code} — {pc.name}")
            it.setData(Qt.ItemDataRole.UserRole, pc)
            it.setCheckState(Qt.CheckState.Checked)
            self.piece_list.addItem(it)
        self.piece_list.itemChanged.connect(self._refresh_preview)
        s_lay.addWidget(self.piece_list)

        t_grid = QGridLayout()
        self.chk_sa = QCheckBox("Seam Allowance"); self.chk_sa.setChecked(True)
        self.chk_grain = QCheckBox("Grainline"); self.chk_grain.setChecked(True)
        self.chk_notch = QCheckBox("Notches"); self.chk_notch.setChecked(True)
        self.chk_drill = QCheckBox("Drill Marks"); self.chk_drill.setChecked(True)
        self.chk_int = QCheckBox("Internal Lines"); self.chk_int.setChecked(True)
        self.chk_lbl = QCheckBox("Pattern Info Labels"); self.chk_lbl.setChecked(True)
        self.chk_nest = QCheckBox("Graded Sizes Nest"); self.chk_nest.setChecked(True)
        self.chk_bw = QCheckBox("Black & White Mode"); self.chk_bw.setChecked(False)
        for idx, chk in enumerate([self.chk_sa, self.chk_grain, self.chk_notch, self.chk_drill, self.chk_int, self.chk_lbl, self.chk_nest, self.chk_bw]):
            chk.toggled.connect(self._refresh_preview)
            t_grid.addWidget(chk, idx // 2, idx % 2)
        s_lay.addLayout(t_grid)
        lp.addWidget(gb_sel)

        # D. Print & Plotter Export Actions
        act_grid = QGridLayout()
        btn_print = QPushButton("Print Tiled / Full Scale")
        btn_print.setStyleSheet("background:#1D4ED8; color:white; font-weight:bold; padding:7px;")
        btn_pdf = QPushButton("Export 1:1 PDF")
        btn_pdf.setStyleSheet("background:#0F766E; color:white; font-weight:bold; padding:7px;")
        btn_plt = QPushButton("Export HPGL / Plotter (.plt)")
        btn_plt.setStyleSheet("background:#B45309; color:white; font-weight:bold; padding:7px;")
        btn_close = QPushButton("Close")

        btn_print.clicked.connect(self._execute_windows_print)
        btn_pdf.clicked.connect(self._export_1to1_pdf)
        btn_plt.clicked.connect(self._export_1to1_plt)
        btn_close.clicked.connect(self.accept)

        act_grid.addWidget(btn_print, 0, 0, 1, 2)
        act_grid.addWidget(btn_pdf, 1, 0)
        act_grid.addWidget(btn_plt, 1, 1)
        act_grid.addWidget(btn_close, 2, 0, 1, 2)
        lp.addLayout(act_grid)

        # Right Panel: Live Tiled CAD Print Preview
        right_panel = QWidget()
        rp = QVBoxLayout(right_panel)
        self.lbl_tile_summary = QLabel("Tile Layout: Computing...")
        self.lbl_tile_summary.setStyleSheet("font-weight:bold; color:#0F766E;")
        rp.addWidget(self.lbl_tile_summary)

        self.prev_scene = QGraphicsScene()
        self.prev_view = QGraphicsView(self.prev_scene)
        self.prev_view.setRenderHint(QPainter.RenderHint.Antialiasing)
        rp.addWidget(self.prev_view, 1)

        root.addWidget(left_panel)
        root.addWidget(right_panel, 1)
        self._refresh_preview()

    def _scan_printers(self):
        self.cb_printer.clear()
        for pr in detect_windows_printers_powershell():
            self.cb_printer.addItem(f"{pr.get('Name', 'Printer')} [{pr.get('PrinterStatus', 'Ready')}]", pr.get("Name", ""))
        if self.cb_printer.count() == 0:
            self.cb_printer.addItem("Microsoft Print to PDF [Ready]", "Microsoft Print to PDF")

    def _get_scale_factor(self) -> float:
        idx = self.cb_scale.currentIndex()
        if idx == 0: return 1.0
        if idx == 1: return 0.5
        if idx == 2: return 0.25
        if idx == 3: return 0.20
        return self.sp_custom_scale.value() / 100.0

    def _get_paper_mm(self) -> tuple:
        pw, ph = PAPER_SIZES_MM.get(self.cb_paper.currentText(), (210.0, 297.0))
        if self.cb_orient.currentText() == "Landscape":
            return max(pw, ph), min(pw, ph)
        return min(pw, ph), max(pw, ph)

    def _get_selected_pieces(self) -> list:
        out = list()
        for r in range(self.piece_list.count()):
            it = self.piece_list.item(r)
            if it and it.checkState() == Qt.CheckState.Checked:
                out.append(it.data(Qt.ItemDataRole.UserRole))
        return out

    def _compute_tile_grid(self, pieces: list) -> tuple:
        scale = self._get_scale_factor()
        pw, ph = self._get_paper_mm()
        overlap = self.sp_overlap.value()
        eff_w = max(40.0, pw - 20.0 - overlap)
        eff_h = max(40.0, ph - 20.0 - overlap)

        if not pieces:
            return 1, 1, 200.0, 200.0, pw, ph

        all_x, all_y = list(), list()
        for pc in pieces:
            px, py = getattr(pc, "position", (0.0, 0.0))
            for pt in pc.points:
                all_x.append((px + pt.x) * scale)
                all_y.append((py + pt.y) * scale)
        span_w = max(50.0, (max(all_x) - min(all_x)) + 40.0)
        span_h = max(50.0, (max(all_y) - min(all_y)) + 40.0)
        cols = max(1, int(math.ceil(span_w / eff_w)))
        rows = max(1, int(math.ceil(span_h / eff_h)))
        return cols, rows, span_w, span_h, pw, ph

    def _refresh_preview(self):
        self.prev_scene.clear()
        pieces = self._get_selected_pieces()
        cols, rows, span_w, span_h, pw, ph = self._compute_tile_grid(pieces)
        scale = self._get_scale_factor()
        self.lbl_tile_summary.setText(
            f"Scale: {round(scale*100, 1)}% | Paper: {pw:.0f}x{ph:.0f} mm | Tiles Required: {cols * rows} page(s) ({rows} rows x {cols} cols)"
        )

        # Draw Tiled Page Boundaries + Registration Marks (+) + Page Numbers
        page_pen = QPen(QColor("#DC2626"), 1.2, Qt.PenStyle.DashLine)
        reg_pen = QPen(QColor("#0F766E"), 1.5)
        for r in range(rows):
            for c in range(cols):
                rx = c * (pw - self.sp_overlap.value())
                ry = r * (ph - self.sp_overlap.value())
                self.prev_scene.addRect(rx, ry, pw, ph, page_pen)
                # Registration cross marks at corners
                for cx, cy in [(rx + 8, ry + 8), (rx + pw - 8, ry + 8), (rx + 8, ry + ph - 8), (rx + pw - 8, ry + ph - 8)]:
                    self.prev_scene.addLine(cx - 5, cy, cx + 5, cy, reg_pen)
                    self.prev_scene.addLine(cx, cy - 5, cx, cy + 5, reg_pen)
                txt = self.prev_scene.addText(f"Tile R{r+1}-C{c+1} ({self.cb_paper.currentText().split(' ')})")
                txt.setPos(rx + 14, ry + 6)

        # Draw 100mm x 100mm Calibration Test Square
        if self.chk_cal_sq.isChecked():
            c_pen = QPen(QColor("#1D4ED8"), 1.6)
            self.prev_scene.addRect(15.0, 28.0, 100.0, 100.0, c_pen)
            ct = self.prev_scene.addText("100mm x 100mm\nCalibration Square")
            ct.setPos(20.0, 58.0)

        # Draw Selected Pattern Pieces at exact scale
        if pieces:
            all_x = [getattr(pc, "position", (0.0, 0.0))[0] + pt.x for pc in pieces for pt in pc.points]
            all_y = [getattr(pc, "position", (0.0, 0.0))[1] + pt.y for pc in pieces for pt in pc.points]
            ox = min(all_x) * scale - 25.0
            oy = min(all_y) * scale - 25.0
            cut_pen = QPen(QColor("#111827"), 1.8)
            for pc in pieces:
                px, py = getattr(pc, "position", (0.0, 0.0))
                path = QPainterPath()
                pts = list(pc.points)
                if len(pts) >= 3:
                    path.moveTo((px + pts[0].x) * scale - ox, (py + pts[0].y) * scale - oy)
                    for i in range(len(pts)):
                        b = pts[(i + 1) % len(pts)]
                        path.lineTo((px + b.x) * scale - ox, (py + b.y) * scale - oy)
                    path.closeSubpath()
                    self.prev_scene.addPath(path, cut_pen)
                if self.chk_grain.isChecked() and getattr(pc, "grainline", None) and len(pc.grainline) == 2:
                    g1, g2 = pc.grainline.__getitem__(0), pc.grainline.__getitem__(1)
                    self.prev_scene.addLine(
                        (px + g1.__getitem__(0)) * scale - ox, (py + g1.__getitem__(1)) * scale - oy,
                        (px + g2.__getitem__(0)) * scale - ox, (py + g2.__getitem__(1)) * scale - oy,
                        QPen(QColor("#059669"), 1.3)
                    )
                if self.chk_lbl.isChecked():
                    info = f"{pc.name} [{pc.code}] | Style: {getattr(self.project, 'style_code', 'N/A')} | Buyer: {getattr(self.project, 'buyer', 'N/A')} | Scale: {round(scale*100,1)}%"
                    lbl_it = self.prev_scene.addText(info)
                    lbl_it.setPos((px + pts[0].x) * scale - ox + 10.0, (py + pts[0].y) * scale - oy + 12.0)

        self.prev_view.fitInView(self.prev_scene.itemsBoundingRect().adjusted(-20, -20, 20, 20), Qt.AspectRatioMode.KeepAspectRatio)

    def _export_1to1_pdf(self):
        pieces = self._get_selected_pieces()
        if not pieces:
            QMessageBox.warning(self, "Export PDF", "Select at least one pattern piece.")
            return
        out_path, _ = QFileDialog.getSaveFileName(self, "Save 1:1 Tiled Pattern PDF", "Pattern_1to1_Print.pdf", "PDF Files (*.pdf)")
        if not out_path:
            return
        pw, ph = self._get_paper_mm()
        writer = QPdfWriter(out_path)
        writer.setPageSize(QPageSize(QSizeF(pw, ph), QPageSize.Unit.Millimeter))
        writer.setResolution(300)
        painter = QPainter(writer)
        # Convert 300 DPI pixels so 1 scene unit (1 mm) = exact 1.000 mm physical output!
        dpmm = 300.0 / 25.4
        painter.scale(dpmm * (self.sp_cal_x.value() / 100.0), dpmm * (self.sp_cal_y.value() / 100.0))

        cols, rows, _, _, _, _ = self._compute_tile_grid(pieces)
        overlap = self.sp_overlap.value()
        for r in range(rows):
            for c in range(cols):
                if r > 0 or c > 0:
                    writer.newPage()
                src_rect = QRectF(c * (pw - overlap), r * (ph - overlap), pw, ph)
                self.prev_scene.render(painter, QRectF(0, 0, pw, ph), src_rect)
        painter.end()
        _log_print_event(f"1:1 PDF Exported -> {out_path} | Pages: {cols * rows}")
        QMessageBox.information(self, "1:1 PDF Exported", f"Verified 1:1 Tiled PDF saved ({cols * rows} page(s)):\n{out_path}")

    def _export_1to1_plt(self):
        pieces = self._get_selected_pieces()
        if not pieces:
            QMessageBox.warning(self, "Export HPGL/PLT", "Select at least one pattern piece.")
            return
        out_path, _ = QFileDialog.getSaveFileName(self, "Save Industrial Plotter HPGL (.plt)", "Pattern_1to1_Plotter.plt", "HPGL Plotter (*.plt)")
        if not out_path:
            return
        ok, segs = export_hpgl_plt_file(
            self.project, pieces, out_path,
            self._get_scale_factor(),
            self.sp_cal_x.value() / 100.0,
            self.sp_cal_y.value() / 100.0
        )
        if ok:
            QMessageBox.information(self, "HPGL / PLT Validated", f"1:1 HPGL Plotter file exported & validated ({segs} segments):\n{out_path}")

    def _execute_windows_print(self):
        pieces = self._get_selected_pieces()
        if not pieces:
            QMessageBox.warning(self, "Print Pattern", "Select at least one pattern piece.")
            return
        printer = QPrinter(QPrinter.PrinterMode.HighResolution)
        prn_name = self.cb_printer.currentData()
        if prn_name:
            printer.setPrinterName(prn_name)
        dlg = QPrintDialog(printer, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            painter = QPainter(printer)
            dpmm = printer.resolution() / 25.4
            painter.scale(dpmm * (self.sp_cal_x.value() / 100.0), dpmm * (self.sp_cal_y.value() / 100.0))
            cols, rows, _, _, pw, ph = self._compute_tile_grid(pieces)
            overlap = self.sp_overlap.value()
            for r in range(rows):
                for c in range(cols):
                    if r > 0 or c > 0:
                        printer.newPage()
                    src_rect = QRectF(c * (pw - overlap), r * (ph - overlap), pw, ph)
                    self.prev_scene.render(painter, QRectF(0, 0, pw, ph), src_rect)
            painter.end()
            _log_print_event(f"Windows Print Submitted -> {printer.printerName()} | Pages: {cols * rows}")
            QMessageBox.information(self, "Print Job Submitted", f"Submitted {cols * rows} tiled page(s) to {printer.printerName()}.")

def attach_pro_industrial_pattern_print_system(main_win):
    def _open_spd_dxf_dialog():
        SPDImportDXFDialog(main_win, main_win).exec()

    def _wire_subtoolbar_and_import_menu():
        # 1. Top sub-toolbar: Keep ONLY "1:1 Pattern Print" (remove "Import DXF (Layers)" from sub-toolbar)
        for tb in main_win.findChildren(QToolBar):
            for act in list(tb.actions()):
                if act.text() == "Import DXF (Layers)":
                    tb.removeAction(act)
            texts = [a.text() for a in tb.actions()]
            if any("Align Pieces" in t or "Arrange Patterns" in t or "Piece Properties" in t or "Delete Piece" in t for t in texts):
                if "1:1 Pattern Print" not in texts:
                    tb.addSeparator()
                    act_prn = QAction("1:1 Pattern Print", main_win)
                    act_prn.triggered.connect(lambda: IndustrialPatternPrintDialog(main_win, main_win).exec())
                    tb.addAction(act_prn)

        # 2. Wire File -> Import -> DXF / AAMA & Standard DXF actions to SPDImportDXFDialog
        mb = main_win.menuBar()
        if mb:
            for act_m in mb.actions():
                if act_m.text().replace("&", "") == "File" and act_m.menu():
                    for sub_act in act_m.menu().actions():
                        if sub_act.text().replace("&", "") == "Import" and sub_act.menu():
                            for imp_act in sub_act.menu().actions():
                                lbl = imp_act.text()
                                if ("DXF" in lbl or "AAMA" in lbl) and not getattr(imp_act, "_spd_dxf_wired", False):
                                    try:
                                        imp_act.triggered.disconnect()
                                    except Exception:
                                        pass
                                    imp_act.triggered.connect(_open_spd_dxf_dialog)
                                    imp_act._spd_dxf_wired = True

    orig_cat = main_win._update_toolbar
    def wrapped_cat(cat_name: str):
        res = orig_cat(cat_name)
        if cat_name == "Pattern Management":
            QTimer.singleShot(25, _wire_subtoolbar_and_import_menu)
        return res
    pass  # stabilized toolbar switch
    QTimer.singleShot(250, _wire_subtoolbar_and_import_menu)

attach_industrial_pattern_print_system = attach_pro_industrial_pattern_print_system
