import os
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPen, QPolygonF
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QGraphicsScene,
    QGraphicsView,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from Tools.Pattern_Management.sub_tools.Save_Project.module import (
    load_gemini_or_spd_file,
)

MODULE_ID = "pattern_management.import_preview_dialog"
MODULE_NAME = "Gemini-Style Import Preview Dialog"
VERSION = "1.0.0"

class GeminiImportPreviewDialog(QDialog):
    def __init__(self, win, initial_dir: str = r"C:\Users\Mostain\Desktop"):
        super().__init__(win)
        self.win = win
        self.current_dir = Path(initial_dir) if os.path.exists(initial_dir) else Path.home()
        self.loaded_project = None
        self.selected_file_path = None
        self.setWindowTitle("Import Pattern & DXF Files (Gemini X9 Style)")
        self.resize(880, 560)

        root_lay = QVBoxLayout(self)
        top_split = QHBoxLayout()

        # Left Pane: Folder & File List
        left_box = QVBoxLayout()
        nav_row = QHBoxLayout()
        self.path_edit = QLineEdit(str(self.current_dir))
        self.path_edit.setReadOnly(True)
        btn_browse = QPushButton("Browse Folder...")
        btn_browse.clicked.connect(self._browse_folder)
        nav_row.addWidget(self.path_edit)
        nav_row.addWidget(btn_browse)
        left_box.addLayout(nav_row)

        self.file_list = QListWidget()
        self.file_list.itemSelectionChanged.connect(self._on_file_selected)
        self.file_list.itemDoubleClicked.connect(self._on_item_double_clicked)
        left_box.addWidget(self.file_list)

        type_row = QHBoxLayout()
        type_row.addWidget(QLabel("Type:"))
        self.type_combo = QComboBox()
        self.type_combo.addItems([
            "All Supported (*.dxf *.gem *.gsp *.mdl *.spd)",
            "Files DXF/AAMA (*.dxf)",
            "Gemini Pattern (*.gem *.gsp)",
            "Lectra Modaris (*.mdl)",
            "Smart Pattern (*.spd)"
        ])
        self.type_combo.currentIndexChanged.connect(self._refresh_files)
        type_row.addWidget(self.type_combo)
        left_box.addLayout(type_row)
        top_split.addLayout(left_box, 5)

        # Right Pane: Live Pattern Preview + File Info
        right_box = QVBoxLayout()
        prev_grp = QGroupBox("Preview")
        p_lay = QVBoxLayout(prev_grp)
        self.prev_scene = QGraphicsScene(self)
        self.prev_view = QGraphicsView(self.prev_scene)
        self.prev_view.setBackgroundBrush(QBrush(QColor("#FFFFFF")))
        self.prev_view.setMinimumHeight(230)
        p_lay.addWidget(self.prev_view)

        self.chk_preview = QCheckBox("Preview piece")
        self.chk_preview.setChecked(True)
        self.chk_preview.toggled.connect(self._redraw_preview)
        p_lay.addWidget(self.chk_preview)

        info_grp = QGroupBox("File / DXF Information")
        i_grid = QGridLayout(info_grp)
        self.lbl_author = QLabel("GEMINI / SPD CAD SYSTEMS")
        self.lbl_date = QLabel("-")
        self.lbl_units = QLabel("METRIC (MM)")
        self.lbl_pieces = QLabel("0 pieces")
        i_grid.addWidget(QLabel("Author:"), 0, 0); i_grid.addWidget(self.lbl_author, 0, 1)
        i_grid.addWidget(QLabel("Date:"), 1, 0); i_grid.addWidget(self.lbl_date, 1, 1)
        i_grid.addWidget(QLabel("Units:"), 2, 0); i_grid.addWidget(self.lbl_units, 2, 1)
        i_grid.addWidget(QLabel("Detected:"), 3, 0); i_grid.addWidget(self.lbl_pieces, 3, 1)
        p_lay.addWidget(info_grp)

        right_box.addWidget(prev_grp)
        top_split.addLayout(right_box, 4)
        root_lay.addLayout(top_split)

        # Bottom Settings Group (Matching Gemini X9 Layout)
        set_grp = QGroupBox("Settings")
        s_grid = QGridLayout(set_grp)
        s_grid.addWidget(QLabel("Measure units:"), 0, 0)
        self.unit_combo = QComboBox()
        self.unit_combo.addItems(["MM", "CM", "INCH"])
        s_grid.addWidget(self.unit_combo, 0, 1)

        s_grid.addWidget(QLabel("Scaling:"), 0, 2)
        self.scale_combo = QComboBox()
        self.scale_combo.addItems(["1/1", "1/10", "2.54 (Inch->Cm)"])
        s_grid.addWidget(self.scale_combo, 0, 3)

        self.chk_grade = QCheckBox("Import grading rules"); self.chk_grade.setChecked(True)
        self.chk_seam = QCheckBox("Import on the internal seam line"); self.chk_seam.setChecked(True)
        self.chk_int = QCheckBox("Import internal drawings"); self.chk_int.setChecked(True)
        self.chk_curve = QCheckBox("Smooth graded curve points"); self.chk_curve.setChecked(True)
        self.chk_annot = QCheckBox("Set name from annotation text"); self.chk_annot.setChecked(True)
        self.chk_rearr = QCheckBox("Rearrange the imported pieces"); self.chk_rearr.setChecked(True)

        s_grid.addWidget(self.chk_grade, 1, 0, 1, 2)
        s_grid.addWidget(self.chk_curve, 1, 2, 1, 2)
        s_grid.addWidget(self.chk_seam, 2, 0, 1, 2)
        s_grid.addWidget(self.chk_annot, 2, 2, 1, 2)
        s_grid.addWidget(self.chk_int, 3, 0, 1, 2)
        s_grid.addWidget(self.chk_rearr, 3, 2, 1, 2)
        root_lay.addWidget(set_grp)

        # Bottom Action Buttons: Accept & Quit
        btn_row = QHBoxLayout()
        btn_row.addStretch()
        self.btn_accept = QPushButton("Accept")
        self.btn_accept.setStyleSheet("background:#0F766E;color:white;font-weight:bold;padding:6px 22px;")
        self.btn_accept.clicked.connect(self._on_accept)
        self.btn_quit = QPushButton("Quit")
        self.btn_quit.setStyleSheet("padding:6px 22px;")
        self.btn_quit.clicked.connect(self.reject)
        btn_row.addWidget(self.btn_accept)
        btn_row.addWidget(self.btn_quit)
        root_lay.addLayout(btn_row)

        self._refresh_files()

    def _browse_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Select Pattern Folder", str(self.current_dir))
        if d:
            self.current_dir = Path(d)
            self.path_edit.setText(str(self.current_dir))
            self._refresh_files()

    def _allowed_exts(self) -> tuple:
        idx = self.type_combo.currentIndex()
        if idx == 1: return (".dxf",)
        if idx == 2: return (".gem", ".gsp")
        if idx == 3: return (".mdl",)
        if idx == 4: return (".spd",)
        return (".dxf", ".gem", ".gsp", ".mdl", ".spd")

    def _refresh_files(self):
        self.file_list.clear()
        if self.current_dir.parent != self.current_dir:
            up_it = QListWidgetItem(".. [Parent Folder]")
            up_it.setData(Qt.ItemDataRole.UserRole, str(self.current_dir.parent))
            self.file_list.addItem(up_it)
        exts = self._allowed_exts()
        try:
            entries = sorted(self.current_dir.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
            for ent in entries:
                if ent.is_dir():
                    it = QListWidgetItem(f"[DIR]  {ent.name}")
                    it.setData(Qt.ItemDataRole.UserRole, str(ent))
                    self.file_list.addItem(it)
                elif ent.suffix.lower() in exts:
                    sz_kb = max(1, ent.stat().st_size // 1024)
                    it = QListWidgetItem(f"{ent.name}   ({sz_kb} KB)")
                    it.setData(Qt.ItemDataRole.UserRole, str(ent))
                    self.file_list.addItem(it)
        except Exception:
            pass

    def _on_item_double_clicked(self, item: QListWidgetItem):
        p = Path(item.data(Qt.ItemDataRole.UserRole))
        if p.is_dir():
            self.current_dir = p
            self.path_edit.setText(str(self.current_dir))
            self._refresh_files()
        else:
            self._on_accept()

    def _on_file_selected(self):
        items = self.file_list.selectedItems()
        if not items:
            return
        p = Path(next(iter(items)).data(Qt.ItemDataRole.UserRole))
        if p.is_dir() or not p.exists():
            self.loaded_project = None
            self.selected_file_path = None
            self.prev_scene.clear()
            return
        self.selected_file_path = str(p)
        dt = datetime.fromtimestamp(p.stat().st_mtime).strftime("%d-%m-%Y")
        self.lbl_date.setText(dt)
        try:
            proj = load_gemini_or_spd_file(str(p))
            self.loaded_project = proj
            self.lbl_pieces.setText(f"{len(proj.pieces)} piece(s)")
            self._redraw_preview()
        except Exception as exc:
            self.loaded_project = None
            self.lbl_pieces.setText(f"Read error: {exc}")
            self.prev_scene.clear()

    def _redraw_preview(self):
        self.prev_scene.clear()
        if not self.chk_preview.isChecked() or not self.loaded_project or not self.loaded_project.pieces:
            return
        pen = QPen(QColor("#111827"), 1.2)
        pen.setCosmetic(True)
        brush = QBrush(QColor("#FDE68A"))
        for idx, pc in enumerate(self.loaded_project.pieces):
            px, py = pc.position
            qpoly = QPolygonF()
            for pt in pc.points:
                qpoly.append(QPointF(pt.x + px, pt.y + py))
            self.prev_scene.addPolygon(qpoly, pen, brush)
            lbl = self.prev_scene.addSimpleText(pc.name, QFont("Segoe UI", 8, QFont.Weight.Bold))
            lbl.setPos(px + 10.0, py + 10.0)
        self.prev_view.fitInView(self.prev_scene.itemsBoundingRect().adjusted(-20, -20, 20, 20), Qt.AspectRatioMode.KeepAspectRatio)

    def _on_accept(self):
        if not self.loaded_project or not self.loaded_project.pieces:
            QMessageBox.warning(self, "Import", "Please select a valid pattern file (.dxf, .gem, .mdl, .spd) with previewable pieces first.")
            return
        scale_mul = 10.0 if self.unit_combo.currentText() == "CM" else (25.4 if self.unit_combo.currentText() == "INCH" else 1.0)
        if abs(scale_mul - 1.0) > 1e-4:
            for pc in self.loaded_project.pieces:
                for pt in pc.points:
                    pt.x = round(pt.x * scale_mul, 2)
                    pt.y = round(pt.y * scale_mul, 2)
        if self.chk_rearr.isChecked():
            for i, pc in enumerate(self.loaded_project.pieces):
                pc.position = (round(80.0 + (i % 3) * 380.0, 2), round(80.0 + (i // 3) * 340.0, 2))
        self.win.undo_stack.push_state("Import Pattern File", self.win.project)
        self.win.project = self.loaded_project
        self.win.selected_piece = next(iter(self.win.project.pieces))
        self.win.canvas.selected_piece_id = self.win.selected_piece.id
        self.win.right_panel.set_piece(self.win.selected_piece)
        self.win.canvas.render_project(self.win.project)
        self.win.statusBar().showMessage(f"Imported {len(self.win.project.pieces)} piece(s) from {Path(self.selected_file_path).name}", 6000)
        self.accept()

def open_gemini_import_preview(win):
    GeminiImportPreviewDialog(win).exec()
