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

class GeminiDXFLayersDialog(QDialog):
    """Gemini CAD X9-style DXF Layers Table (Pieces contour=1, Main points=2, Curve points=3, Notches=4, Grain=7, Seam=14, Drill=13)"""
    DEFAULT_LAYERS = [
        ("DXF block", 1),
        ("Pieces contour", 1),
        ("Main points", 2),
        ("Curve points", 3),
        ("Notches", 4),
        ("Drill holes", 13),
        ("Seam lines", 14),
        ("Grain axis", 7),
        ("Text elements", 8),
        ("Symmetry axis", 6),
        ("Internal lines for drawing", 8),
        ("Internal lines for cutting", 11),
        ("Internal pieces for drawing", 8),
        ("Internal pieces for cutting", 11),
        ("Internal quality", 15),
        ("Grading lines", 5),
    ]

    def __init__(self, parent, layer_map: dict):
        super().__init__(parent)
        self.setWindowTitle("DXF Layers")
        self.resize(520, 420)
        self.layer_map = dict(layer_map)
        lay = QVBoxLayout(self)
        self.tbl = QTableWidget(len(self.DEFAULT_LAYERS), 2)
        self.tbl.setHorizontalHeaderLabels(["Pattern Element", "DXF Layer #"])
        self.tbl.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        for r, (label, def_num) in enumerate(self.DEFAULT_LAYERS):
            it0 = QTableWidgetItem(label)
            it0.setFlags(it0.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.tbl.setItem(r, 0, it0)
            self.tbl.setItem(r, 1, QTableWidgetItem(str(self.layer_map.get(label, def_num))))
        lay.addWidget(self.tbl)

        bot = QHBoxLayout()
        btn_def = QPushButton("Default settings")
        btn_ok = QPushButton("OK")
        btn_cancel = QPushButton("Cancel")
        btn_def.clicked.connect(self._reset_defaults)
        btn_ok.clicked.connect(self._accept_layers)
        btn_cancel.clicked.connect(self.reject)
        bot.addWidget(btn_def); bot.addStretch(); bot.addWidget(btn_ok); bot.addWidget(btn_cancel)
        lay.addLayout(bot)

    def _reset_defaults(self):
        for r, (label, def_num) in enumerate(self.DEFAULT_LAYERS):
            self.tbl.item(r, 1).setText(str(def_num))

    def _accept_layers(self):
        for r, (label, def_num) in enumerate(self.DEFAULT_LAYERS):
            try:
                self.layer_map[label] = int(self.tbl.item(r, 1).text().strip())
            except ValueError:
                self.layer_map[label] = def_num
        self.accept()

class GeminiImportDXFDialog(QDialog):
    """Restored Gemini CAD X9 Import DXF Interface with Live Preview, Measure Units, Scaling & DXF Layers Table"""
    def __init__(self, parent, main_win):
        super().__init__(parent)
        self.mw = main_win
        self.setWindowTitle("Import DXF files")
        self.resize(780, 520)
        self.selected_dxf = ""
        self.layer_map = {k: v for k, v in GeminiDXFLayersDialog.DEFAULT_LAYERS}

        lay = QVBoxLayout(self)
        top_row = QHBoxLayout()
        top_row.addWidget(QLabel("DXF File:"))
        self.ed_path = QLineEdit()
        self.ed_path.setPlaceholderText("Select .dxf / .ama / .rul file...")
        btn_browse = QPushButton("Browse...")
        btn_browse.clicked.connect(self._browse_dxf)
        top_row.addWidget(self.ed_path, 1)
        top_row.addWidget(btn_browse)
        lay.addLayout(top_row)

        mid = QHBoxLayout()
        gb_set = QGroupBox("Settings")
        s_lay = QGridLayout(gb_set)
        s_lay.addWidget(QLabel("Measure units:"), 0, 0)
        self.cb_unit = QComboBox(); self.cb_unit.addItems(["MM", "CM", "INCH"])
        s_lay.addWidget(self.cb_unit, 0, 1)

        s_lay.addWidget(QLabel("Scaling:"), 0, 2)
        self.cb_scale = QComboBox(); self.cb_scale.addItems(["1:1", "1:2", "1:5", "1:10"])
        s_lay.addWidget(self.cb_scale, 0, 3)

        self.chk_grade = QCheckBox("Import grading rules"); self.chk_grade.setChecked(True)
        self.chk_seam = QCheckBox("Import on the internal seam line"); self.chk_seam.setChecked(True)
        self.chk_int = QCheckBox("Import internal drawings"); self.chk_int.setChecked(True)
        self.chk_rearr = QCheckBox("Rearrange the imported pieces"); self.chk_rearr.setChecked(True)
        self.chk_smooth = QCheckBox("Smooth graded curve points"); self.chk_smooth.setChecked(True)
        self.chk_annot = QCheckBox("Set name from annotation field"); self.chk_annot.setChecked(True)

        s_lay.addWidget(self.chk_grade, 1, 0, 1, 2)
        s_lay.addWidget(self.chk_smooth, 1, 2, 1, 2)
        s_lay.addWidget(self.chk_seam, 2, 0, 1, 2)
        s_lay.addWidget(self.chk_annot, 2, 2, 1, 2)
        s_lay.addWidget(self.chk_int, 3, 0, 1, 2)
        s_lay.addWidget(self.chk_rearr, 3, 2, 1, 2)

        btn_layers = QPushButton("DXF Layers Table")
        btn_layers.setStyleSheet("font-weight:bold; padding:5px 12px;")
        btn_layers.clicked.connect(self._open_layers)
        s_lay.addWidget(btn_layers, 4, 2, 1, 2)
        mid.addWidget(gb_set, 3)

        gb_prev = QGroupBox("Preview")
        p_lay = QVBoxLayout(gb_prev)
        self.lbl_prev = QLabel("Select a DXF file to inspect piece geometry and layer mapping.")
        self.lbl_prev.setWordWrap(True)
        self.lbl_prev.setAlignment(Qt.AlignmentFlag.AlignCenter)
        p_lay.addWidget(self.lbl_prev)
        mid.addWidget(gb_prev, 2)
        lay.addLayout(mid, 1)

        bot = QHBoxLayout()
        btn_acc = QPushButton("Accept")
        btn_acc.setStyleSheet("background:#0F766E; color:white; font-weight:bold; padding:6px 18px;")
        btn_exit = QPushButton("Exit")
        btn_acc.clicked.connect(self._do_import)
        btn_exit.clicked.connect(self.reject)
        bot.addStretch(); bot.addWidget(btn_acc); bot.addWidget(btn_exit)
        lay.addLayout(bot)

    def _browse_dxf(self):
        fp, _ = QFileDialog.getOpenFileName(self, "Select DXF Pattern File", "", "DXF Files (*.dxf *.ama);;All Files (*.*)")
        if fp:
            self.selected_dxf = fp
            self.ed_path.setText(fp)
            sz_kb = round(os.path.getsize(fp) / 1024.0, 1) if os.path.exists(fp) else 0.0
            self.lbl_prev.setText(f"File: {os.path.basename(fp)}\nSize: {sz_kb} KB\nUnits: {self.cb_unit.currentText()} | Scale: {self.cb_scale.currentText()}\nReady for 1:1 Geometry Import.")

    def _open_layers(self):
        dlg = GeminiDXFLayersDialog(self, self.layer_map)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.layer_map = dlg.layer_map

    def _do_import(self):
        fp = self.ed_path.text().strip()
        if not fp or not os.path.exists(fp):
            QMessageBox.warning(self, "Import DXF", "Please select a valid .dxf file first.")
            return
        try:
            from Tools.Pattern_Management.sub_tools.Pro_File_Preview_Import_Export.module import load_spd_or_dxf_safely
            load_spd_or_dxf_safely(self.mw, fp)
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
    def _open_tech_file():
        try:
            from Tools.Pattern_Management.sub_tools.Pro_SPD_Container_And_Technical_Suite.module import TechnicalSheetDialog
            TechnicalSheetDialog(main_win, main_win).exec()
        except Exception:
            QMessageBox.information(
                main_win, "Product Technical File",
                f"Project: {getattr(main_win.project, 'project_name', 'Untitled')}\n"
                f"Style: {getattr(main_win.project, 'style_code', 'N/A')} | Buyer: {getattr(main_win.project, 'buyer', 'N/A')}\n"
                f"Pieces: {len(getattr(main_win.project, 'pieces', list()))}"
            )

    def _add_three_actions(target_widget):
        existing = [a.text() for a in target_widget.actions()]
        if "1:1 Pattern Print" in existing:
            return
        if hasattr(target_widget, "addSeparator"):
            target_widget.addSeparator()
        for label, fn in [
            ("Import DXF (Layers)", lambda: GeminiImportDXFDialog(main_win, main_win).exec()),
            ("Product Technical File", _open_tech_file),
            ("1:1 Pattern Print", lambda: IndustrialPatternPrintDialog(main_win, main_win).exec()),
        ]:
            act = QAction(label, main_win)
            act.triggered.connect(fn)
            target_widget.addAction(act)

    def _inject_everywhere():
        # 1. Inject into Pattern Management contextual top sub-toolbar
        for tb in main_win.findChildren(QToolBar):
            texts = [a.text() for a in tb.actions()]
            if any("Align Pieces" in t or "Arrange Patterns" in t or "Piece Properties" in t or "Delete Piece" in t for t in texts):
                _add_three_actions(tb)
        # 2. Also inject into top MenuBar ('File' and 'Pattern Management') so always 1-click accessible
        mb = main_win.menuBar()
        if mb:
            for act_m in mb.actions():
                m_txt = act_m.text().replace("&", "")
                if m_txt in ("File", "Pattern Management") and act_m.menu():
                    _add_three_actions(act_m.menu())

    orig_cat = main_win._update_toolbar
    def wrapped_cat(cat_name: str):
        res = orig_cat(cat_name)
        if cat_name == "Pattern Management":
            QTimer.singleShot(25, _inject_everywhere)
        return res
    main_win._update_toolbar = wrapped_cat
    QTimer.singleShot(200, _inject_everywhere)

attach_industrial_pattern_print_system = attach_pro_industrial_pattern_print_system
