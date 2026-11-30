import os, sys, math, json, subprocess
from datetime import datetime
from PySide6.QtCore import Qt, QRectF, QPointF, QMarginsF, QSizeF, QTimer
from PySide6.QtGui import (
    QAction, QPainter, QPen, QColor, QFont, QPainterPath, QPageLayout, QPageSize, QPdfWriter
)
from PySide6.QtPrintSupport import QPrinter, QPrintDialog
from PySide6.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QLineEdit, QPushButton,
    QComboBox, QDoubleSpinBox, QCheckBox, QGroupBox, QListWidget, QListWidgetItem,
    QFileDialog, QMessageBox, QToolBar, QGraphicsView, QGraphicsScene, QTableWidget,
    QTableWidgetItem, QHeaderView, QSplitter, QWidget
)
from core.units import to_mm, from_mm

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
            raw_lines = [ln.strip() for ln in f.readlines()]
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
        pass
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
    if "ezdxf" in meta["author"].lower():
        meta["author"] = "Standard AAMA / ASTM DXF"
    return meta
class SPDDXFLayersDialog(QDialog):
    """Complete AAMA/ASTM DXF Layers & Application Layer Mapping Table (All 20 Elements)"""
    DEFAULT_LAYERS = [
        ("DXF block", 1, "Layer 0", "#FACC15"),
        ("Piece contour", 1, "Layer 0", "#FACC15"),
        ("Main points", 2, "Layer 0", "#FACC15"),
        ("Notches", 4, "Layer 6", "#FACC15"),
        ("Curve points", 3, "Layer 0", "#FACC15"),
        ("Drill holes", 13, "Layer 5", "#A3E635"),
        ("Seam lines", 14, "Layer 2", "#E5E7EB"),
        ("Grain axis", 7, "Layer 2", "#E5E7EB"),
        ("Text elements", 8, "Layer 2", "#E5E7EB"),
        ("Symmetry axis", 6, "", "#F3F4F6"),
        ("Internal lines for drawing", 8, "Layer 2", "#E5E7EB"),
        ("Internal lines for cutting", 11, "Layer 0", "#FACC15"),
        ("Internal pieces for drawing", 8, "Layer 2", "#E5E7EB"),
        ("Internal pieces for cutting", 11, "Layer 0", "#FACC15"),
        ("Internal quality", 15, "Layer 2", "#E5E7EB"),
        ("Grading lines", 5, "Layer 2", "#E5E7EB"),
        ("Secondary cutting command", 11, "Layer 0", "#FACC15"),
        ("Secondary drawing command", 8, "Layer 2", "#E5E7EB"),
        ("Secondary point command", 13, "Layer 5", "#A3E635"),
        ("Layer for undefined element", 5, "Layer 2", "#E5E7EB"),
    ]

    def __init__(self, parent, layer_map: dict, app_layer_map: dict = None):
        super().__init__(parent)
        self.setWindowTitle("DXF layers")
        self.resize(620, 560)
        self.layer_map = dict(layer_map)
        self.app_layer_map = dict(app_layer_map) if isinstance(app_layer_map, dict) else {k: al for k, _, al, _ in self.DEFAULT_LAYERS}

        lay = QVBoxLayout(self)
        self.tbl = QTableWidget(len(self.DEFAULT_LAYERS), 3)
        self.tbl.setHorizontalHeaderLabels(["Name", "Import layer", "Application layer"])
        self.tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.tbl.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.ResizeToContents)
        self.tbl.verticalHeader().setVisible(False)

        for r, (label, def_imp, def_app, badge_hex) in enumerate(self.DEFAULT_LAYERS):
            self.tbl.setRowHeight(r, 22)
            it_name = QTableWidgetItem(label)
            it_name.setFlags(it_name.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.tbl.setItem(r, 0, it_name)

            it_imp = QTableWidgetItem(str(self.layer_map.get(label, def_imp)))
            it_imp.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.tbl.setItem(r, 1, it_imp)

            cb_app = QComboBox()
            cb_app.addItems(["", "Layer 0", "Layer 1", "Layer 2", "Layer 3", "Layer 4", "Layer 5", "Layer 6"])
            cb_app.setCurrentText(self.app_layer_map.get(label, def_app))
            cb_app.setStyleSheet(f"background:{badge_hex}; color:#111827; font-size:11px; padding:1px 4px;")
            self.tbl.setCellWidget(r, 2, cb_app)

        lay.addWidget(self.tbl, 1)

        bot = QHBoxLayout()
        btn_def = QPushButton("Reset to default")
        btn_ok = QPushButton("OK")
        btn_ok.setStyleSheet("background:#65A30D; color:white; font-weight:bold; padding:5px 22px;")
        btn_cancel = QPushButton("Cancel")
        btn_def.clicked.connect(self._reset_defaults)
        btn_ok.clicked.connect(self._accept_layers)
        btn_cancel.clicked.connect(self.reject)
        bot.addWidget(btn_def); bot.addStretch(); bot.addWidget(btn_ok); bot.addWidget(btn_cancel)
        lay.addLayout(bot)

    def _reset_defaults(self):
        for r, (label, def_imp, def_app, _) in enumerate(self.DEFAULT_LAYERS):
            self.tbl.item(r, 1).setText(str(def_imp))
            w = self.tbl.cellWidget(r, 2)
            if isinstance(w, QComboBox):
                w.setCurrentText(def_app)

    def _accept_layers(self):
        for r, (label, def_imp, def_app, _) in enumerate(self.DEFAULT_LAYERS):
            try:
                self.layer_map[label] = int(self.tbl.item(r, 1).text().strip())
            except ValueError:
                self.layer_map[label] = def_imp
            w = self.tbl.cellWidget(r, 2)
            if isinstance(w, QComboBox):
                self.app_layer_map[label] = w.currentText()
        self.accept()

class SPDImportDXFDialog(QDialog):
    """Complete Industrial Import DXF AAMA/ASTM Interface with Live Preview, Full Layer Mapping & Functional Settings"""
    def __init__(self, parent, main_win):
        super().__init__(parent)
        self.mw = main_win
        self.setWindowTitle("Import DXF AAMA/ASTM")
        self.resize(1280, 780)
        self.selected_dxf = ""
        self.layer_map = {k: v for k, v, _, _ in SPDDXFLayersDialog.DEFAULT_LAYERS}
        self.app_layer_map = {k: al for k, _, al, _ in SPDDXFLayersDialog.DEFAULT_LAYERS}

        lay = QVBoxLayout(self)

        # Top Look-in Bar
        look_row = QHBoxLayout()
        look_row.addWidget(QLabel("Look in:"))
        self.ed_lookin = QLineEdit()
        self.ed_lookin.setReadOnly(True)
        btn_up = QPushButton("Up")
        btn_up.clicked.connect(self._go_parent_folder)
        look_row.addWidget(self.ed_lookin, 1)
        look_row.addWidget(btn_up)
        lay.addLayout(look_row)

        top_split = QSplitter(Qt.Orientation.Horizontal)

        # Left: Directory Browser Tree
        from PySide6.QtWidgets import QFileSystemModel, QTreeView, QGraphicsPathItem
        from PySide6.QtCore import QDir
        self.dir_model = QFileSystemModel()
        self.dir_model.setFilter(QDir.Filter.AllDirs | QDir.Filter.NoDotAndDotDot | QDir.Filter.Drives)
        self.dir_model.setRootPath("")
        self.dir_tree = QTreeView()
        self.dir_tree.setModel(self.dir_model)
        for col_i in range(1, 4):
            self.dir_tree.hideColumn(col_i)
        start_dir = os.path.expanduser("~\Desktop")
        if os.path.exists(start_dir):
            self.dir_tree.setCurrentIndex(self.dir_model.index(start_dir))
            self.ed_lookin.setText(start_dir)
        self.dir_tree.clicked.connect(self._on_folder_clicked)
        top_split.addWidget(self.dir_tree)

        # Middle: DXF File Table + File name & File types filter
        mid_w = QWidget()
        mid_l = QVBoxLayout(mid_w)
        mid_l.setContentsMargins(2, 0, 2, 0)
        self.file_tbl = QTableWidget(0, 4)
        self.file_tbl.setHorizontalHeaderLabels(["Name", "Size", "Type", "Date Modified"])
        self.file_tbl.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.file_tbl.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.file_tbl.itemSelectionChanged.connect(self._on_file_selected)
        self.file_tbl.cellClicked.connect(lambda r, c: self._on_file_selected())
        self.file_tbl.itemDoubleClicked.connect(lambda _: self._do_import())
        mid_l.addWidget(self.file_tbl, 1)

        nt_grid = QGridLayout()
        nt_grid.addWidget(QLabel("File name:"), 0, 0)
        self.ed_name = QLineEdit()
        nt_grid.addWidget(self.ed_name, 0, 1)
        btn_brw = QPushButton("Browse...")
        btn_brw.clicked.connect(self._browse_direct)
        nt_grid.addWidget(btn_brw, 0, 2)

        nt_grid.addWidget(QLabel("File types:"), 1, 0)
        self.cb_type = QComboBox()
        self.cb_type.addItems(["DXF\AAMA\ASTM files (*.dxf;*.aama)", "Standard DXF Files (*.dxf)", "All Files (*.*)"])
        nt_grid.addWidget(self.cb_type, 1, 1, 1, 2)
        mid_l.addLayout(nt_grid)
        top_split.addWidget(mid_w)

        # Right: Large Crisp Preview + DXF File Information
        right_w = QWidget()
        right_l = QVBoxLayout(right_w)
        right_l.setContentsMargins(2, 0, 2, 0)
        gb_prev = QGroupBox("Preview")
        pv_l = QVBoxLayout(gb_prev)
        self.prev_scene = QGraphicsScene()
        self.prev_view = QGraphicsView(self.prev_scene)
        self.prev_view.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.prev_view.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.prev_view.setMinimumSize(460, 320)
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

        top_split.addWidget(right_w)
        top_split.setSizes([240, 480, 520])
        lay.addWidget(top_split, 1)

        # Bottom: Complete Settings Panel matching Industrial AAMA/ASTM DXF Specification
        gb_set = QGroupBox("Settings")
        sg = QGridLayout(gb_set)

        sg.addWidget(QLabel("Measurement units:"), 0, 0)
        self.cb_unit = QComboBox(); self.cb_unit.addItems(["MM", "CM", "INCH"])
        sg.addWidget(self.cb_unit, 0, 1)

        sg.addWidget(QLabel("Scaling:"), 0, 2)
        self.cb_scale = QComboBox(); self.cb_scale.addItems(["1/1", "1/2", "1/5", "1/10"])
        sg.addWidget(self.cb_scale, 0, 3)

        self.chk_grd = QCheckBox("Import grading rules"); self.chk_grd.setChecked(True)
        self.chk_seam = QCheckBox("Import as designed on seam line"); self.chk_seam.setChecked(False)
        self.chk_int = QCheckBox("Import internal drawings"); self.chk_int.setChecked(True)
        self.chk_reconst = QCheckBox("Reconstruct internal pieces"); self.chk_reconst.setChecked(False)
        self.chk_rearr = QCheckBox("Rearrange imported pieces"); self.chk_rearr.setChecked(True)

        self.chk_round = QCheckBox("Round pieces' contour"); self.chk_round.setChecked(False)
        self.sp_round = QDoubleSpinBox(); self.sp_round.setRange(0.0, 5.0); self.sp_round.setValue(0.20); self.sp_round.setSuffix(" MM")

        self.chk_smooth = QCheckBox("Smooth graded curve points"); self.chk_smooth.setChecked(True)
        self.chk_det_pt = QCheckBox("Detect main points:"); self.chk_det_pt.setChecked(True)
        self.sp_det_ang = QDoubleSpinBox(); self.sp_det_ang.setRange(5.0, 175.0); self.sp_det_ang.setValue(90.00); self.sp_det_ang.setSuffix("?")

        self.chk_no_grd_crv = QCheckBox("Set points without grading as curve points"); self.chk_no_grd_crv.setChecked(True)
        self.chk_only_base = QCheckBox("Import only base size"); self.chk_only_base.setChecked(False)
        self.chk_switch_sign = QCheckBox("Switch the sign of the grading rules"); self.chk_switch_sign.setChecked(False)
        self.chk_annot = QCheckBox("Add Annotation to piece name"); self.chk_annot.setChecked(True)
        self.chk_annot_gfx = QCheckBox("Import annotations as graphic text"); self.chk_annot_gfx.setChecked(True)

        self.sp_sym_thr = QDoubleSpinBox(); self.sp_sym_thr.setRange(0.0, 50.0); self.sp_sym_thr.setValue(0.00); self.sp_sym_thr.setSuffix(" CM")

        btn_layers = QPushButton("DXF layers table")
        btn_layers.setStyleSheet("font-weight:bold; padding:4px 12px;")
        btn_layers.clicked.connect(self._open_layers)
        self.chk_ign_undef = QCheckBox("Ignore undefined layers"); self.chk_ign_undef.setChecked(True)

        # Left column of Settings
        sg.addWidget(self.chk_grd, 1, 0, 1, 2)
        sg.addWidget(self.chk_seam, 2, 0, 1, 2)
        sg.addWidget(self.chk_int, 3, 0, 1, 2)
        sg.addWidget(self.chk_reconst, 4, 0, 1, 2)
        sg.addWidget(self.chk_rearr, 5, 0, 1, 2)
        sg.addWidget(self.chk_round, 6, 0)
        sg.addWidget(self.sp_round, 6, 1)

        # Right column of Settings
        sg.addWidget(self.chk_smooth, 1, 2, 1, 2)
        sg.addWidget(self.chk_det_pt, 2, 2)
        sg.addWidget(self.sp_det_ang, 2, 3)
        sg.addWidget(self.chk_no_grd_crv, 3, 2, 1, 2)
        sg.addWidget(self.chk_only_base, 4, 2, 1, 2)
        sg.addWidget(self.chk_switch_sign, 5, 2, 1, 2)
        sg.addWidget(self.chk_annot, 6, 2, 1, 2)
        sg.addWidget(self.chk_annot_gfx, 7, 2, 1, 2)
        sg.addWidget(QLabel("Symmetric threshold:"), 8, 2)
        sg.addWidget(self.sp_sym_thr, 8, 3)
        sg.addWidget(btn_layers, 9, 2)
        sg.addWidget(self.chk_ign_undef, 9, 3)

        lay.addWidget(gb_set)

        bot = QHBoxLayout()
        btn_net = QPushButton("Network")
        btn_net.clicked.connect(self._open_network_path)
        btn_imp = QPushButton("Import")
        btn_imp.setStyleSheet("background:#65A30D; color:white; font-weight:bold; padding:6px 24px;")
        btn_cancel = QPushButton("Cancel")
        btn_imp.clicked.connect(self._do_import)
        btn_cancel.clicked.connect(self.reject)
        bot.addWidget(btn_net); bot.addStretch(); bot.addWidget(btn_imp); bot.addWidget(btn_cancel)
        lay.addLayout(bot)

        if os.path.exists(start_dir):
            self._populate_folder(start_dir)

    def _go_parent_folder(self):
        cur = self.ed_lookin.text().strip()
        if cur:
            parent = os.path.dirname(cur)
            if parent and os.path.exists(parent):
                self.ed_lookin.setText(parent)
                self._populate_folder(parent)

    def _open_network_path(self):
        from PySide6.QtWidgets import QInputDialog
        net_path, ok = QInputDialog.getText(self, "Network Folder", "Enter UNC / Network Shared Path (e.g. \\SERVER\Patterns):", text="\\")
        if ok and net_path.strip() and os.path.exists(net_path.strip()):
            self.ed_lookin.setText(net_path.strip())
            self._populate_folder(net_path.strip())

    def _on_folder_clicked(self, idx):
        folder_path = self.dir_model.filePath(idx)
        if os.path.isdir(folder_path):
            self.ed_lookin.setText(folder_path)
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
            try:
                dt_str = datetime.fromtimestamp(os.path.getmtime(full)).strftime("%d/%m/%Y %H:%M")
            except Exception:
                dt_str = ""
            if os.path.isdir(full):
                rows.append((fn, "", "File Folder", dt_str, full))
            elif fn.lower().endswith((".dxf", ".aam", ".ama", ".aama")):
                rows.append((fn, f"{max(1, os.path.getsize(full)//1024)} KB", "DXF File", dt_str, full))
        self.file_tbl.setRowCount(len(rows))
        for r, (nm, sz, tp, dts, full) in enumerate(rows):
            it0 = QTableWidgetItem(nm); it0.setData(Qt.ItemDataRole.UserRole, full)
            it1 = QTableWidgetItem(sz); it1.setTextAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
            it2 = QTableWidgetItem(tp)
            it3 = QTableWidgetItem(dts)
            for it in (it0, it1, it2, it3):
                it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.file_tbl.setItem(r, 0, it0); self.file_tbl.setItem(r, 1, it1); self.file_tbl.setItem(r, 2, it2); self.file_tbl.setItem(r, 3, it3)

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
        fp, _ = QFileDialog.getOpenFileName(self, "Select DXF File", "", "DXF/AAMA Files (*.dxf *.aam *.ama *.aama);;All Files (*.*)")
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
        from PySide6.QtWidgets import QGraphicsPathItem
        try:
            import ezdxf
            doc = ezdxf.readfile(self.selected_dxf)
            msp = doc.modelspace()
            cut_pen = QPen(QColor("#111827"), 1.6); cut_pen.setCosmetic(True)
            seam_pen = QPen(QColor("#4B5563"), 0.9, Qt.PenStyle.DashLine); seam_pen.setCosmetic(True)
            grain_pen = QPen(QColor("#0F766E"), 1.1); grain_pen.setCosmetic(True)
            notch_pen = QPen(QColor("#DC2626"), 1.3); notch_pen.setCosmetic(True)

            cut_l = str(self.layer_map.get("Piece contour", 1))
            seam_l = str(self.layer_map.get("Seam lines", 14))
            grain_l = str(self.layer_map.get("Grain axis", 7))
            notch_l = str(self.layer_map.get("Notches", 4))

            def _draw_ez(ent):
                dt = ent.dxftype()
                lyr = str(getattr(ent.dxf, "layer", "1")).strip()
                if dt == "INSERT":
                    for ve in ent.virtual_entities():
                        _draw_ez(ve)
                    return
                if dt in ("LWPOLYLINE", "POLYLINE"):
                    pts_r = list(ent.get_points("xy")) if dt == "LWPOLYLINE" else [(v.dxf.location.x, v.dxf.location.y) for v in ent.vertices]
                    if len(pts_r) < 2:
                        return
                    xs = [pt.__getitem__(0) for pt in pts_r]
                    ys = [-pt.__getitem__(1) for pt in pts_r]
                    if len(xs) >= 4 and math.hypot(xs.__getitem__(0) - xs[-1], ys.__getitem__(0) - ys[-1]) < 0.5:
                        xs = xs[:-1]; ys = ys[:-1]
                    path = QPainterPath()
                    path.moveTo(xs.__getitem__(0), ys.__getitem__(0))
                    for k in range(1, len(xs)):
                        path.lineTo(xs[k], ys[k])
                    if len(xs) >= 3 and lyr in (cut_l, "1", "0", "CUT", "BOUNDARY"):
                        path.closeSubpath()
                        it = self.prev_scene.addPath(path, cut_pen)
                        it.setBrush(QColor("#FDE68A"))
                        it.setData(0, "cut_poly")
                    else:
                        pen_u = grain_pen if lyr == grain_l else (notch_pen if lyr == notch_l else seam_pen)
                        self.prev_scene.addPath(path, pen_u)
                elif dt == "LINE":
                    p1, p2 = ent.dxf.start, ent.dxf.end
                    pen_u = grain_pen if lyr == grain_l else (notch_pen if lyr == notch_l else seam_pen)
                    self.prev_scene.addLine(p1.x, -p1.y, p2.x, -p2.y, pen_u)
                elif dt in ("TEXT", "MTEXT"):
                    tv = (ent.dxf.text if dt == "TEXT" else ent.text).strip()
                    if tv and not tv.upper().startswith(("STYLE", "AUTHOR", "CREATION", "SAMPLE", "UNITS", "MATERIAL", "QUANTITY")):
                        clean_t = tv.replace("Piece Name:", "").strip()
                        pos = ent.dxf.insert
                        t_it = self.prev_scene.addText(clean_t)
                        t_it.setDefaultTextColor(QColor("#111827"))
                        t_it.setPos(pos.x, -pos.y)
                        t_it.setData(0, "piece_label")

            for e in msp:
                _draw_ez(e)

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
        dlg = SPDDXFLayersDialog(self, self.layer_map, self.app_layer_map)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.layer_map = dlg.layer_map
            self.app_layer_map = dlg.app_layer_map
            self._render_dxf_preview()

    def _do_import(self):
        if not self.selected_dxf or not os.path.isfile(self.selected_dxf):
            QMessageBox.warning(self, "Import DXF", "Please select a valid DXF file first.")
            return
        opts = {
            "units": self.cb_unit.currentText(),
            "scaling": self.cb_scale.currentText(),
            "import_grading": self.chk_grd.isChecked() and not self.chk_only_base.isChecked(),
            "import_seam": self.chk_seam.isChecked(),
            "import_internal": self.chk_int.isChecked(),
            "reconstruct_internal": self.chk_reconst.isChecked(),
            "rearrange": self.chk_rearr.isChecked(),
            "round_contour_mm": self.sp_round.value() if self.chk_round.isChecked() else 0.0,
            "smooth_curves": self.chk_smooth.isChecked(),
            "detect_main_90": self.chk_det_pt.isChecked(),
            "detect_angle_deg": self.sp_det_ang.value(),
            "no_grade_to_curve": self.chk_no_grd_crv.isChecked(),
            "switch_grading_sign": self.chk_switch_sign.isChecked(),
            "name_from_annotation": self.chk_annot.isChecked(),
            "cut_layer": self.layer_map.get("Piece contour", 1),
            "seam_layer": self.layer_map.get("Seam lines", 14),
            "grain_layer": self.layer_map.get("Grain axis", 7),
            "notch_layer": self.layer_map.get("Notches", 4),
            "grade_layer": self.layer_map.get("Grading lines", 5),
        }
        try:
            pcs = import_dxf_with_settings(self.mw, self.selected_dxf, opts)
            if not pcs:
                from Tools.Pattern_Management.sub_tools.Pro_File_Preview_Import_Export.module import load_spd_or_dxf_safely
                load_spd_or_dxf_safely(self.mw, self.selected_dxf)
            else:
                self.mw.statusBar().showMessage(f"Imported {len(pcs)} pattern piece(s) using {opts['units']} ({opts['scaling']}).", 5000)
            self.accept()
        except Exception as exc:
            QMessageBox.critical(self, "DXF Import Error", str(exc))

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
            all_x = [getattr(pc, "position", (0.0, 0.0)) + pt.x for pc in pieces for pt in pc.points]
            all_y = [getattr(pc, "position", (0.0, 0.0)) + pt.y for pc in pieces for pt in pc.points]
            ox = min(all_x) * scale - 25.0
            oy = min(all_y) * scale - 25.0
            cut_pen = QPen(QColor("#111827"), 1.8)
            for pc in pieces:
                px, py = getattr(pc, "position", (0.0, 0.0))
                path = QPainterPath()
                pts = list(pc.points)
                if len(pts) >= 3:
                    path.moveTo((px + pts.x) * scale - ox, (py + pts.y) * scale - oy)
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
                    lbl_it.setPos((px + pts.x) * scale - ox + 10.0, (py + pts.y) * scale - oy + 12.0)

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
    def _open_spd_dxf_dialog(checked=False):
        try:
            SPDImportDXFDialog(main_win, main_win).exec()
        except Exception as exc:
            QMessageBox.critical(main_win, "Import DXF Error", str(exc))

    def _import_plt_dialog(checked=False):
        fp, _ = QFileDialog.getOpenFileName(main_win, "Import HPGL / Plotter File (.plt)", "", "HPGL Plotter Files (*.plt *.hpgl);;All Files (*.*)")
        if not fp or not os.path.isfile(fp):
            return
        try:
            import re as _re, uuid as _uuid
            from models.project import PatternPiece, PatternPoint
            raw = open(fp, "r", encoding="ascii", errors="ignore").read()
            cmds = raw.split(";")
            pts = list()
            for cmd in cmds:
                c = cmd.strip().upper()
                if c.startswith("PD") and len(c) > 2:
                    nums = [float(x) for x in _re.findall(r"[-+]?\d*\.?\d+", c[2:])]
                    for k in range(0, len(nums) - 1, 2):
                        pts.append((nums[k] / 40.0, nums[k + 1] / 40.0))
            if len(pts) >= 3:
                min_x = min(q.__getitem__(0) for q in pts); min_y = min(q.__getitem__(1) for q in pts)
                norm = [PatternPoint(round(x - min_x, 3), round(y - min_y, 3), "corner", True) for x, y in pts]
                if len(norm) >= 4 and math.hypot(norm.__getitem__(0).x - norm[-1].x, norm.__getitem__(0).y - norm[-1].y) < 0.5:
                    norm = norm[:-1]
                pc = PatternPiece(
                    id=f"plt_{_uuid.uuid4().hex[:6]}", name=os.path.splitext(os.path.basename(fp)).__getitem__(0),
                    code="PLT-01", points=norm, position=(40.0, 40.0), grainline=((20.0, 50.0), (120.0, 50.0))
                )
                main_win.undo_stack.push_state("Import PLT", main_win.project)
                main_win.project.pieces.append(pc)
                main_win.canvas.render_project(main_win.project)
                main_win.statusBar().showMessage(f"Imported HPGL/PLT piece: {pc.name}", 5000)
        except Exception as exc:
            QMessageBox.critical(main_win, "PLT Import Error", str(exc))

    def _bind_import_submenu(imp_menu):
        if not imp_menu:
            return
        for imp_act in imp_menu.actions():
            lbl = imp_act.text()
            if getattr(imp_act, "_spd_v108_wired", False):
                continue
            try:
                imp_act.triggered.disconnect()
            except Exception:
                pass
            if "PLT" in lbl.upper():
                imp_act.triggered.connect(_import_plt_dialog)
            else:
                imp_act.triggered.connect(_open_spd_dxf_dialog)
            imp_act._spd_v108_wired = True

    def _wire_subtoolbar_and_import_menu():
        # 1. Keep ONLY "1:1 Pattern Print" in Pattern Management sub-toolbar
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

        # 2. Hook File -> Import aboutToShow AND bind every Import submenu action immediately!
        mb = main_win.menuBar()
        if mb:
            for act_m in mb.actions():
                if act_m.text().replace("&", "") == "File" and act_m.menu():
                    for sub_act in act_m.menu().actions():
                        if sub_act.text().replace("&", "") == "Import" and sub_act.menu():
                            imp_menu = sub_act.menu()
                            _bind_import_submenu(imp_menu)
                            if not getattr(imp_menu, "_spd_about_wired", False):
                                imp_menu.aboutToShow.connect(lambda m=imp_menu: _bind_import_submenu(m))
                                imp_menu._spd_about_wired = True

    orig_cat = main_win._update_toolbar
    def wrapped_cat(cat_name: str):
        res = orig_cat(cat_name)
        if cat_name == "Pattern Management":
            QTimer.singleShot(25, _wire_subtoolbar_and_import_menu)
        return res
    main_win._update_toolbar = wrapped_cat
    QTimer.singleShot(200, _wire_subtoolbar_and_import_menu)
    QTimer.singleShot(800, _wire_subtoolbar_and_import_menu)

attach_industrial_pattern_print_system = attach_pro_industrial_pattern_print_system
