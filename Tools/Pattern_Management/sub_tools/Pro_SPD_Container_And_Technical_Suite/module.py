import json
import os
import zipfile
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)


def ensure_project_tech_meta(project) -> dict:
    meta = getattr(project, "spd_tech_header", None)
    if not isinstance(meta, dict):
        meta = {
            "PRODUCT": getattr(project, "name", "Garment Style"),
            "CLIENT": "",
            "ORDER": "",
            "PRODUCT_TYPE": "Apparel",
            "DESIGNER": "Smart Pattern Design Studio",
            "FABRIC_WIDTH_CM": 150.0,
        }
        project.spd_tech_header = meta
    return meta

def ensure_piece_marker_rules(piece) -> dict:
    rules = getattr(piece, "spd_marker_rules", None)
    if not isinstance(rules, dict):
        rules = {
            "FABRIC": getattr(piece, "fabric_type", "Self Fabric"),
            "SIMPLE": 1,
            "FLIP_X": 0,
            "FLIP_Y": 0,
            "FLIP_XY": 0,
            "ROTATION_FREEDOM": "180",
            "FLIP_FREEDOM": "X",
            "SHADE_FREEDOM": "NO",
            "SHRINKAGE_X": 0.0,
            "SHRINKAGE_Y": 0.0,
        }
        piece.spd_marker_rules = rules
    return rules

def _polygon_area_mm2(piece) -> float:
    pts = list(piece.points)
    n = len(pts)
    if n < 3:
        return 0.0
    acc = 0.0
    for i in range(n):
        a = pts[i]
        b = pts[(i + 1) % n]
        acc += (a.x * b.y - b.x * a.y)
    return abs(acc) * 0.5

def generate_gemini_style_txt_metadata(project) -> str:
    meta = ensure_project_tech_meta(project)
    ss = getattr(project, "x9_size_set", {"sizes": ["S", "M", "L", "XL"], "base_size": "M"})
    sizes = ss.get("sizes", ["M"])
    base_sz = ss.get("base_size", "M")
    base_idx = sizes.index(base_sz) if base_sz in sizes else 0

    lines = [
        ";Smart Pattern Design Studio Technical Metadata (.txt)",
        "[VERSION] : 1",
        "HEADER BEGIN",
        f'[PRODUCT] : "{meta.get("PRODUCT", "")}"',
        f'[CLIENT] : "{meta.get("CLIENT", "")}"',
        f'[ORDER] : "{meta.get("ORDER", "")}"',
        f'[PRODUCT_TYPE] : "{meta.get("PRODUCT_TYPE", "")}"',
        f'[DESIGNER] : "{meta.get("DESIGNER", "")}"',
        f'[SAVED_AT] : "{datetime.now().isoformat()}"',
        "HEADER END",
        "SIZE_SET BEGIN",
        "[SIZE_GROUP_NUMBER] : 1",
        f"[SIZE_NUMBER] : {len(sizes)}",
        f"[BASE_SIZE] : {base_idx}",
        f'[SIZES] : "{", ".join(sizes)}"',
        "SIZE_SET END",
    ]
    for idx, p in enumerate(getattr(project, "pieces", list()), 1):
        r = ensure_piece_marker_rules(p)
        lines.extend([
            f"PIECE_{idx} BEGIN",
            f'[NAME] : "{p.name}"',
            f'[CODE] : "{p.code}"',
            f'[FABRIC] : "{r["FABRIC"]}"',
            f'[INSTANCE_NUMBER] : {r["SIMPLE"]} {r["FLIP_X"]} {r["FLIP_Y"]} {r["FLIP_XY"]}',
            f'[ROTATION_FREEDOM] : [{r["ROTATION_FREEDOM"]}]',
            f'[FLIP_FREEDOM] : [{r["FLIP_FREEDOM"]}]',
            f'[SHADE_FREEDOM] : [{r["SHADE_FREEDOM"]}]',
            f'[SHRINKAGE_XY] : {r["SHRINKAGE_X"]} {r["SHRINKAGE_Y"]}',
            f'[SEAM_ALLOWANCE_MM] : {getattr(p, "seam_allowance_mm", 10.0)}',
            f"PIECE_{idx} END",
        ])
    return "\r\n".join(lines) + "\r\n"

def serialize_project_geometry_dict(project) -> dict:
    meta = ensure_project_tech_meta(project)
    ss = getattr(project, "x9_size_set", {"sizes": ["S", "M", "L", "XL"], "base_size": "M"})
    pieces_out = list()
    for p in getattr(project, "pieces", list()):
        pts_out = list()
        for idx, pt in enumerate(p.points):
            pts_out.append({
                "point_id": idx + 1,
                "x": pt.x,
                "y": pt.y,
                "point_type": pt.point_type,
                "is_grade_point": pt.is_grade_point,
                "ctrl_x": getattr(pt, "ctrl_x", None),
                "ctrl_y": getattr(pt, "ctrl_y", None),
                "ctrl2_x": getattr(pt, "ctrl2_x", None),
                "ctrl2_y": getattr(pt, "ctrl2_y", None),
                "x9_grade": getattr(pt, "x9_grade", dict()),
            })
        g1, g2 = p.grainline
        pieces_out.append({
            "id": p.id,
            "name": p.name,
            "code": p.code,
            "material": p.fabric_type,
            "position": list(p.position),
            "grainline": [list(g1), list(g2)],
            "seam_allowance_mm": getattr(p, "seam_allowance_mm", 10.0),
            "marker_rules": ensure_piece_marker_rules(p),
            "points": pts_out,
            "internal_lines": [{"x1": il.x1, "y1": il.y1, "x2": il.x2, "y2": il.y2, "line_type": il.line_type, "label": getattr(il, "label", "")} for il in getattr(p, "internal_lines", list())],
            "notches": [{"x": nt.x, "y": nt.y, "notch_type": getattr(nt, "notch_type", "slit")} for nt in getattr(p, "notches", list())],
            "drill_holes": [{"x": dh.x, "y": dh.y} for dh in getattr(p, "drill_holes", list())],
        })
    return {
        "format": "SPD_DUAL_CONTAINER_V2",
        "saved_at": datetime.now().isoformat(),
        "project": {
            "project_name": meta.get("PRODUCT", "Project"),
            "tech_header": meta,
            "x9_size_set": ss,
            "pieces": pieces_out,
        },
    }

def save_dual_spd_container(project, file_path: str):
    base_name = os.path.splitext(os.path.basename(file_path)).__getitem__(0)
    txt_content = generate_gemini_style_txt_metadata(project)
    geo_dict = serialize_project_geometry_dict(project)
    with zipfile.ZipFile(file_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(f"{base_name}.txt", txt_content.encode("utf-8"))
        zf.writestr(f"{base_name}.json", json.dumps(geo_dict, indent=2).encode("utf-8"))

def read_any_spd_to_dict(file_path: str) -> dict:
    if zipfile.is_zipfile(file_path):
        with zipfile.ZipFile(file_path, "r") as zf:
            j_files = [n for n in zf.namelist() if n.lower().endswith(".json")]
            if j_files:
                return json.loads(zf.read(next(iter(j_files))).decode("utf-8"))
    with open(file_path, "r", encoding="utf-8") as f:
        return json.load(f)

class TechnicalSheetAndMarkerDialog(QDialog):
    def __init__(self, parent, main_win):
        super().__init__(parent)
        self.mw = main_win
        self.project = main_win.project
        self.meta = ensure_project_tech_meta(self.project)
        self.setWindowTitle("Product Technical Sheet, Marker Rules & Fabric Shrinkage")
        self.resize(860, 520)

        lay = QVBoxLayout(self)

        # 1. Model Header Group (Matches .txt HEADER section)
        gb_hdr = QGroupBox("Product Technical Header (.txt Metadata)")
        f_lay = QHBoxLayout(gb_hdr)
        left_f = QFormLayout()
        right_f = QFormLayout()

        self.ed_prod = QLineEdit(str(self.meta.get("PRODUCT", "")))
        self.ed_client = QLineEdit(str(self.meta.get("CLIENT", "")))
        self.ed_order = QLineEdit(str(self.meta.get("ORDER", "")))
        self.ed_ptype = QLineEdit(str(self.meta.get("PRODUCT_TYPE", "")))
        self.ed_des = QLineEdit(str(self.meta.get("DESIGNER", "")))
        self.sp_width = QDoubleSpinBox()
        self.sp_width.setRange(30.0, 350.0); self.sp_width.setValue(float(self.meta.get("FABRIC_WIDTH_CM", 150.0)))

        left_f.addRow("Product Name:", self.ed_prod)
        left_f.addRow("Client / Buyer:", self.ed_client)
        left_f.addRow("Order No:", self.ed_order)
        right_f.addRow("Product Type:", self.ed_ptype)
        right_f.addRow("Designer:", self.ed_des)
        right_f.addRow("Fabric Width (cm):", self.sp_width)
        f_lay.addLayout(left_f); f_lay.addLayout(right_f)
        lay.addWidget(gb_hdr)

        # 2. Piece Marker Rules & X%/Y% Shrinkage Table
        self.table = QTableWidget(0, 10)
        self.table.setHorizontalHeaderLabels([
            "Piece Name", "Fabric", "Simple", "Flip X", "Flip Y", "Flip XY",
            "Rotation", "Flip Mode", "Shrink X %", "Shrink Y %"
        ])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        lay.addWidget(self.table, 1)
        self._load_pieces_table()

        # 3. Live Consumption & Action Buttons
        bot = QHBoxLayout()
        self.lbl_cons = QLabel("")
        self.lbl_cons.setStyleSheet("font-weight:bold; color:#0F766E;")
        self._update_consumption_label()

        btn_apply_shrink = QPushButton("Apply Shrinkage % to Geometry")
        btn_apply_shrink.clicked.connect(self._apply_shrinkage_to_pieces)
        btn_save_spd = QPushButton("Save Dual .SPD Container (.txt + .json)")
        btn_save_spd.setStyleSheet("background:#1D4ED8; color:white; font-weight:bold; padding:6px 14px;")
        btn_save_spd.clicked.connect(self._save_container_dialog)
        btn_ok = QPushButton("Accept")
        btn_ok.setStyleSheet("background:#0F766E; color:white; font-weight:bold; padding:6px 16px;")
        btn_ok.clicked.connect(self._on_accept)

        bot.addWidget(self.lbl_cons)
        bot.addStretch()
        bot.addWidget(btn_apply_shrink)
        bot.addWidget(btn_save_spd)
        bot.addWidget(btn_ok)
        lay.addLayout(bot)

    def _load_pieces_table(self):
        pieces = list(getattr(self.project, "pieces", list()))
        self.table.setRowCount(len(pieces))
        for r, p in enumerate(pieces):
            mr = ensure_piece_marker_rules(p)
            it_n = QTableWidgetItem(p.name)
            it_n.setFlags(it_n.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(r, 0, it_n)
            self.table.setItem(r, 1, QTableWidgetItem(str(mr["FABRIC"])))
            for c_i, key in enumerate(("SIMPLE", "FLIP_X", "FLIP_Y", "FLIP_XY"), 2):
                sp = QSpinBox(); sp.setRange(0, 20); sp.setValue(int(mr[key]))
                self.table.setCellWidget(r, c_i, sp)

            cb_rot = QComboBox(); cb_rot.addItems(["NO", "180", "90", "45", "ALL"])
            cb_rot.setCurrentText(str(mr["ROTATION_FREEDOM"]))
            self.table.setCellWidget(r, 6, cb_rot)

            cb_flp = QComboBox(); cb_flp.addItems(["NO", "X", "Y", "BOTH"])
            cb_flp.setCurrentText(str(mr["FLIP_FREEDOM"]))
            self.table.setCellWidget(r, 7, cb_flp)

            sp_sx = QDoubleSpinBox(); sp_sx.setRange(-25.0, 25.0); sp_sx.setDecimals(2); sp_sx.setValue(float(mr["SHRINKAGE_X"]))
            sp_sy = QDoubleSpinBox(); sp_sy.setRange(-25.0, 25.0); sp_sy.setDecimals(2); sp_sy.setValue(float(mr["SHRINKAGE_Y"]))
            self.table.setCellWidget(r, 8, sp_sx)
            self.table.setCellWidget(r, 9, sp_sy)

    def _sync_ui_to_models(self):
        self.meta["PRODUCT"] = self.ed_prod.text().strip()
        self.meta["CLIENT"] = self.ed_client.text().strip()
        self.meta["ORDER"] = self.ed_order.text().strip()
        self.meta["PRODUCT_TYPE"] = self.ed_ptype.text().strip()
        self.meta["DESIGNER"] = self.ed_des.text().strip()
        self.meta["FABRIC_WIDTH_CM"] = self.sp_width.value()

        pieces = list(getattr(self.project, "pieces", list()))
        for r, p in enumerate(pieces):
            mr = ensure_piece_marker_rules(p)
            mr["FABRIC"] = self.table.item(r, 1).text().strip() or "Self Fabric"
            p.fabric_type = mr["FABRIC"]
            mr["SIMPLE"] = self.table.cellWidget(r, 2).value()
            mr["FLIP_X"] = self.table.cellWidget(r, 3).value()
            mr["FLIP_Y"] = self.table.cellWidget(r, 4).value()
            mr["FLIP_XY"] = self.table.cellWidget(r, 5).value()
            mr["ROTATION_FREEDOM"] = self.table.cellWidget(r, 6).currentText()
            mr["FLIP_FREEDOM"] = self.table.cellWidget(r, 7).currentText()
            mr["SHRINKAGE_X"] = self.table.cellWidget(r, 8).value()
            mr["SHRINKAGE_Y"] = self.table.cellWidget(r, 9).value()
        self._update_consumption_label()

    def _update_consumption_label(self):
        total_mm2 = 0.0
        for p in getattr(self.project, "pieces", list()):
            mr = ensure_piece_marker_rules(p)
            mult = max(1, mr["SIMPLE"] + mr["FLIP_X"] + mr["FLIP_Y"] + mr["FLIP_XY"])
            total_mm2 += _polygon_area_mm2(p) * mult
        sqm = total_mm2 / 1_000_000.0
        w_m = max(0.3, self.sp_width.value() / 100.0)
        # Standard 82% marker efficiency estimate per dozen (12 pcs)
        yds_per_doz = ((sqm / 0.82) / w_m) * 1.09361 * 12.0
        self.lbl_cons.setText(f"Net Area: {sqm:.3f} m² | Est. Marker Consumption (82% Eff.): {yds_per_doz:.2f} yds / doz")

    def _apply_shrinkage_to_pieces(self):
        self._sync_ui_to_models()
        self.mw.undo_stack.push_state("Apply Fabric Shrinkage %", self.project)
        for p in getattr(self.project, "pieces", list()):
            mr = ensure_piece_marker_rules(p)
            sx = 1.0 + (mr["SHRINKAGE_X"] / 100.0)
            sy = 1.0 + (mr["SHRINKAGE_Y"] / 100.0)
            if abs(sx - 1.0) < 1e-6 and abs(sy - 1.0) < 1e-6:
                continue
            for pt in p.points:
                pt.x = round(pt.x * sx, 2)
                pt.y = round(pt.y * sy, 2)
                if getattr(pt, "ctrl_x", None) is not None:
                    pt.ctrl_x = round(pt.ctrl_x * sx, 2)
                    pt.ctrl_y = round(pt.ctrl_y * sy, 2)
                if getattr(pt, "ctrl2_x", None) is not None:
                    pt.ctrl2_x = round(pt.ctrl2_x * sx, 2)
                    pt.ctrl2_y = round(pt.ctrl2_y * sy, 2)
        self.mw.canvas.render_project(self.project)
        self._update_consumption_label()
        QMessageBox.information(self, "Shrinkage Applied", "Applied X% / Y% shrinkage compensation to pattern geometry.")

    def _save_container_dialog(self):
        self._sync_ui_to_models()
        path, _ = QFileDialog.getSaveFileName(self, "Save Dual-Layer .SPD Project Container", "Style_Technical.spd", "SPD Project Files (*.spd)")
        if not path:
            return
        if not path.lower().endswith(".spd"):
            path += ".spd"
        save_dual_spd_container(self.project, path)
        QMessageBox.information(self, "Saved Dual .SPD Container", f"Saved dual-layer .SPD archive (.txt metadata + .json vector/grading):\n{path}")

    def _on_accept(self):
        self._sync_ui_to_models()
        self.accept()

def open_technical_sheet_dialog(main_win):
    TechnicalSheetAndMarkerDialog(main_win, main_win).exec()

def attach_spd_tech_container_suite(main_win):
    # 1. Wrap Pro_File_Preview_Import_Export so both legacy JSON .spd and new ZIP-container .spd preview & load seamlessly!
    try:
        import Tools.Pattern_Management.sub_tools.Pro_File_Preview_Import_Export.module as pmod
        orig_load = pmod.load_spd_or_dxf_safely
        def wrapped_load(mw, file_path: str):
            if file_path and file_path.lower().endswith(".spd") and zipfile.is_zipfile(file_path):
                data = read_any_spd_to_dict(file_path)
                proj = pmod._safe_load_spd_dict(data, type(mw.project))
                proj_data = data.get("project", dict())
                if "tech_header" in proj_data:
                    proj.spd_tech_header = proj_data["tech_header"]
                for idx, p_d in enumerate(proj_data.get("pieces", list())):
                    if idx < len(proj.pieces) and "marker_rules" in p_d:
                        proj.pieces[idx].spd_marker_rules = p_d["marker_rules"]
                mw.selected_piece = None
                mw.canvas.selected_piece_id = None
                mw.canvas.selected_pts = set()
                mw.canvas._x9_nest_items = list()
                mw.project = proj
                mw.current_file_path = file_path
                if proj.pieces:
                    mw.selected_piece = next(iter(proj.pieces))
                    mw.canvas.selected_piece_id = mw.selected_piece.id
                mw.canvas.render_project(mw.project)
                mw.setWindowTitle(f"Smart Pattern Design Studio — {os.path.basename(file_path)}")
                return True
            return orig_load(mw, file_path)
        pmod.load_spd_or_dxf_safely = wrapped_load
    except Exception:
        pass

    # 2. Add "Technical Sheet & Marker Rules" to Pattern Management toolbar & File menu
    for act in main_win.menuBar().actions():
        if "File" in act.text() and act.menu():
            if not any("Technical Sheet" in a.text() for a in act.menu().actions()):
                a_tech = QAction("Product Technical Sheet & Marker Rules...", main_win)
                a_tech.triggered.connect(lambda: open_technical_sheet_dialog(main_win))
                act.menu().addAction(a_tech)

    orig_cat = main_win._update_toolbar
    def wrapped_cat(cat_name: str):
        res = orig_cat(cat_name)
        if cat_name == "Pattern Management":
            tb = getattr(main_win, "sub_tb", None)
            if tb and not any("Technical Sheet" in a.text() for a in tb.actions()):
                a_tb = QAction("Technical Sheet & Marker", main_win)
                a_tb.triggered.connect(lambda: open_technical_sheet_dialog(main_win))
                tb.addAction(a_tb)
        return res
    main_win._update_toolbar = wrapped_cat
