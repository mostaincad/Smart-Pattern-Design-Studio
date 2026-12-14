import os
import uuid

from PySide6.QtCore import QRectF, QStandardPaths, Qt
from PySide6.QtGui import (
    QAction,
    QBrush,
    QColor,
    QFont,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
)
from PySide6.QtWidgets import (
    QDialog,
    QFileDialog,
    QFileSystemModel,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSplitter,
    QTreeView,
    QVBoxLayout,
    QWidget,
)

from models.project import DrillHole, InternalLine, Notch, PatternPiece, PatternPoint


def _safe_load_spd_dict(data: dict, project_cls):
    proj_data = data.get("project", data) if isinstance(data, dict) else dict()
    proj = project_cls()
    proj.project_name = proj_data.get("project_name", proj_data.get("name", "Loaded Project"))
    proj.name = proj.project_name
    proj.style_code = proj_data.get("style_code", getattr(proj, "style_code", ""))
    proj.buyer = proj_data.get("buyer", getattr(proj, "buyer", ""))
    proj.base_size = proj_data.get("base_size", getattr(proj, "base_size", "M"))
    proj.size_set = proj_data.get("size_set", getattr(proj, "size_set", []))
    proj.unit = proj_data.get("unit", getattr(proj, "unit", "cm"))
    for p_d in proj_data.get("pieces", list()):
        pts = list()
        raw_pts = p_d.get("points", p_d.get("contour", list()))
        for pt_d in raw_pts:
            if isinstance(pt_d, dict):
                pt = PatternPoint(
                    float(pt_d.get("x", 0.0)),
                    float(pt_d.get("y", 0.0)),
                    pt_d.get("point_type", "corner"),
                    bool(pt_d.get("is_grade_point", True)),
                )
                pt.ctrl_x = pt_d.get("ctrl_x", None)
                pt.ctrl_y = pt_d.get("ctrl_y", None)
                pt.ctrl2_x = pt_d.get("ctrl2_x", None)
                pt.ctrl2_y = pt_d.get("ctrl2_y", None)
                if "x9_grade" in pt_d:
                    pt.x9_grade = pt_d["x9_grade"]
                pt._x9_assigned_sizes = set(pt_d.get("_x9_assigned_sizes", []) or [])
                pts.append(pt)
            elif isinstance(pt_d, (list, tuple)) and len(pt_d) >= 2:
                pts.append(PatternPoint(float(pt_d.__getitem__(0)), float(pt_d.__getitem__(1)), "corner", True))

        pos_raw = p_d.get("position", (50.0, 50.0))
        pos = (float(pos_raw.__getitem__(0)), float(pos_raw.__getitem__(1)))
        g_raw = p_d.get("grainline", ((20.0, 40.0), (120.0, 40.0)))
        grain = (
            (float(g_raw.__getitem__(0).__getitem__(0)), float(g_raw.__getitem__(0).__getitem__(1))),
            (float(g_raw.__getitem__(1).__getitem__(0)), float(g_raw.__getitem__(1).__getitem__(1))),
        )
        piece = PatternPiece(
            id=p_d.get("id", str(uuid.uuid4())[:8]),
            name=p_d.get("name", "Piece"),
            code=p_d.get("code", "PC-01"),
            points=pts,
            position=pos,
            grainline=grain,
            material=p_d.get("material", p_d.get("fabric_type", "Self Fabric")),
            seam_allowance_mm=float(p_d.get("seam_allowance_mm", 10.0)),
        )
        for il_d in p_d.get("internal_lines", list()):
            il = InternalLine(
                float(il_d.get("x1", 0.0)), float(il_d.get("y1", 0.0)),
                float(il_d.get("x2", 0.0)), float(il_d.get("y2", 0.0)),
                il_d.get("line_type", "construction")
            )
            il.label = il_d.get("label", "")
            piece.internal_lines.append(il)
        for nt_d in p_d.get("notches", list()):
            piece.notches.append(Notch(float(nt_d.get("x", 0.0)), float(nt_d.get("y", 0.0)), notch_type=nt_d.get("notch_type", "slit")))
        for dh_d in p_d.get("drill_holes", list()):
            piece.drill_holes.append(DrillHole(float(dh_d.get("x", 0.0)), float(dh_d.get("y", 0.0))))
        proj.pieces.append(piece)

    if "x9_size_set" in proj_data:
        proj.x9_size_set = proj_data["x9_size_set"]
    return proj

def import_aama_dxf_into_project(main_win, dxf_path: str) -> bool:
    import ezdxf
    doc = ezdxf.readfile(dxf_path)
    msp = doc.modelspace()
    new_pieces = list()

    def _extract_poly_pts(ent):
        raw = list()
        if ent.dxftype() == "LWPOLYLINE":
            raw = [(float(p.__getitem__(0)), float(p.__getitem__(1))) for p in ent.get_points("xy")]
        elif ent.dxftype() == "POLYLINE":
            raw = [(float(v.dxf.location.x), float(v.dxf.location.y)) for v in ent.vertices]
        if len(raw) < 3:
            return None
        min_x = min(x for x, _ in raw)
        max_y = max(y for _, y in raw)
        pts = [PatternPoint(round(x - min_x, 2), round(max_y - y, 2), "corner", True) for x, y in raw]
        return pts, (round(min_x, 2), round(-max_y, 2))

    idx = 1
    for ent in msp:
        if ent.dxftype() == "INSERT":
            blk = doc.blocks.get(ent.dxf.name)
            if not blk:
                continue
            ins_x, ins_y = float(ent.dxf.insert.x), float(ent.dxf.insert.y)
            p_name = ent.dxf.name
            cut_pts = list()
            g_line = None
            ils = list()
            for bent in blk:
                lyr = str(getattr(bent.dxf, "layer", "1"))
                if bent.dxftype() in ("POLYLINE", "LWPOLYLINE") and lyr in ("1", "0", "CUT"):
                    res = _extract_poly_pts(bent)
                    if res:
                        cut_pts, _ = res
                elif bent.dxftype() == "LINE" and lyr == "7":
                    g_line = ((float(bent.dxf.start.x), -float(bent.dxf.start.y)), (float(bent.dxf.end.x), -float(bent.dxf.end.y)))
                elif bent.dxftype() == "LINE" and lyr in ("6", "8"):
                    ils.append(InternalLine(float(bent.dxf.start.x), -float(bent.dxf.start.y), float(bent.dxf.end.x), -float(bent.dxf.end.y), "symmetry_fold" if lyr == "6" else "construction"))
                elif bent.dxftype() == "TEXT":
                    txt = str(bent.dxf.text)
                    if "Piece Name:" in txt:
                        p_name = txt.split("Piece Name:")[-1].strip()
            if len(cut_pts) >= 3:
                xs = [pt.x for pt in cut_pts]; ys = [pt.y for pt in cut_pts]
                if not g_line:
                    g_line = ((min(xs) + 15.0, (min(ys) + max(ys)) / 2.0), (max(xs) - 15.0, (min(ys) + max(ys)) / 2.0))
                pc = PatternPiece(
                    id=f"dxf_{uuid.uuid4().hex[:6]}",
                    name=p_name,
                    code=f"DXF-{idx:02d}",
                    points=cut_pts,
                    position=(round(max(20.0, ins_x), 2), round(max(20.0, -ins_y), 2)),
                    grainline=g_line,
                )
                pc.internal_lines = ils
                new_pieces.append(pc)
                idx += 1
        elif ent.dxftype() in ("POLYLINE", "LWPOLYLINE"):
            res = _extract_poly_pts(ent)
            if res:
                cut_pts, pos = res
                xs = [pt.x for pt in cut_pts]; ys = [pt.y for pt in cut_pts]
                g_line = ((min(xs) + 15.0, (min(ys) + max(ys)) / 2.0), (max(xs) - 15.0, (min(ys) + max(ys)) / 2.0))
                pc = PatternPiece(
                    id=f"dxf_{uuid.uuid4().hex[:6]}",
                    name=f"DXF Piece {idx}",
                    code=f"DXF-{idx:02d}",
                    points=cut_pts,
                    position=(max(20.0, pos.__getitem__(0)), max(20.0, pos.__getitem__(1))),
                    grainline=g_line,
                )
                new_pieces.append(pc)
                idx += 1

    if not new_pieces:
        QMessageBox.warning(main_win, "Import DXF", "No valid closed pattern contours found in DXF file.")
        return False

    main_win.undo_stack.push_state("Import AAMA DXF", main_win.project)
    main_win.project.pieces.extend(new_pieces)
    main_win.selected_piece = next(iter(new_pieces))
    main_win.canvas.selected_piece_id = main_win.selected_piece.id
    main_win.canvas.render_project(main_win.project)
    main_win.statusBar().showMessage(f"Imported {len(new_pieces)} piece(s) from {os.path.basename(dxf_path)}", 6000)
    return True

def load_spd_or_dxf_safely(main_win, file_path: str):
    if not file_path or not os.path.exists(file_path):
        return False
    ext = os.path.splitext(file_path).__getitem__(1).lower()
    main_win.selected_piece = None
    main_win.canvas.selected_piece_id = None
    main_win.canvas.selected_pts = set()
    main_win.canvas._x9_nest_items = list()

    if ext == ".spd":
        from persistence.spd_format import load_spd_project
        proj, ok_spd, msg_spd = load_spd_project(file_path)
        if not ok_spd:
            raise RuntimeError(msg_spd)
        main_win.project = proj
        main_win.current_file_path = file_path
        if proj.pieces:
            main_win.selected_piece = next(iter(proj.pieces))
            main_win.canvas.selected_piece_id = main_win.selected_piece.id
        main_win.canvas.render_project(main_win.project)
        main_win.setWindowTitle(f"Smart Pattern Design Studio — {os.path.basename(file_path)}")
        main_win.statusBar().showMessage(f"Opened project: {file_path} ({len(proj.pieces)} pieces)", 6000)
        return True
    elif ext == ".dxf":
        return import_aama_dxf_into_project(main_win, file_path)
    return False

def render_file_preview_pixmap(file_path: str, w: int = 340, h: int = 340) -> QPixmap:
    pm = QPixmap(w, h)
    pm.fill(QColor("#F8FAFC"))
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(QPen(QColor("#CBD5E1"), 1))
    painter.drawRect(0, 0, w - 1, h - 1)

    if not file_path or not os.path.isfile(file_path):
        painter.setPen(QColor("#64748B"))
        painter.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, "Select a .spd, .dxf, or .gem file\nto see live preview")
        painter.end()
        return pm

    ext = os.path.splitext(file_path).__getitem__(1).lower()
    polygons = list()
    labels = list()

    try:
        if ext == ".spd":
            from persistence.spd_format import load_spd_project
            loaded_p, ok_p, msg_p = load_spd_project(file_path)
            if not ok_p:
                raise RuntimeError(msg_p)
            proj_data = loaded_p.to_dict()
            for p_d in proj_data.get("pieces", list()):
                pos_raw = p_d.get("position", (0.0, 0.0))
                px, py = float(pos_raw.__getitem__(0)), float(pos_raw.__getitem__(1))
                raw_pts = p_d.get("points", p_d.get("contour", list()))
                pts_obj = list()
                for pt in raw_pts:
                    if isinstance(pt, dict):
                        pts_obj.append((
                            float(pt.get("x", 0.0)) + px,
                            float(pt.get("y", 0.0)) + py,
                            (float(pt["ctrl_x"]) + px) if pt.get("ctrl_x") is not None else None,
                            (float(pt["ctrl_y"]) + py) if pt.get("ctrl_y") is not None else None,
                            (float(pt["ctrl2_x"]) + px) if pt.get("ctrl2_x") is not None else None,
                            (float(pt["ctrl2_y"]) + py) if pt.get("ctrl2_y") is not None else None,
                        ))
                    elif isinstance(pt, (list, tuple)) and len(pt) >= 2:
                        pts_obj.append((float(pt.__getitem__(0)) + px, float(pt.__getitem__(1)) + py, None, None, None, None))
                if len(pts_obj) >= 3:
                    # Tessellate Bezier curves so both bounding box & preview shape match 100% real geometry!
                    poly = list()
                    nn = len(pts_obj)
                    for i in range(nn):
                        ax, ay, c1x, c1y, c2x, c2y = pts_obj[i]
                        bx, by, _, _, _, _ = pts_obj[(i + 1) % nn]
                        if c1x is not None and c1y is not None:
                            if c2x is None or c2y is None:
                                c2x, c2y = c1x, c1y
                            for s in range(16):
                                t = s / 16.0; mt = 1.0 - t
                                qx = (mt**3)*ax + 3*(mt**2)*t*c1x + 3*mt*(t**2)*c2x + (t**3)*bx
                                qy = (mt**3)*ay + 3*(mt**2)*t*c1y + 3*mt*(t**2)*c2y + (t**3)*by
                                poly.append((qx, qy))
                        else:
                            poly.append((ax, ay))
                    polygons.append(poly)
                    labels.append(p_d.get("name", "Piece"))
        elif ext == ".dxf":
            import ezdxf
            doc = ezdxf.readfile(file_path)
            msp = doc.modelspace()
            for ent in msp:
                if ent.dxftype() == "INSERT":
                    blk = doc.blocks.get(ent.dxf.name)
                    if not blk:
                        continue
                    ix, iy = float(ent.dxf.insert.x), float(ent.dxf.insert.y)
                    for bent in blk:
                        if bent.dxftype() == "POLYLINE":
                            pts = [(float(v.dxf.location.x) + ix, -(float(v.dxf.location.y) + iy)) for v in bent.vertices]
                            if len(pts) >= 3:
                                polygons.append(pts)
                                labels.append(ent.dxf.name)
                elif ent.dxftype() in ("LWPOLYLINE", "POLYLINE"):
                    raw = [(float(p.__getitem__(0)), -float(p.__getitem__(1))) for p in ent.get_points("xy")] if ent.dxftype() == "LWPOLYLINE" else [(float(v.dxf.location.x), -float(v.dxf.location.y)) for v in ent.vertices]
                    if len(raw) >= 3:
                        polygons.append(raw)
                        labels.append("DXF Piece")
    except Exception as ex:
        painter.setPen(QColor("#DC2626"))
        painter.drawText(QRectF(10, 10, w - 20, h - 20), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, f"Preview Error:\n{ex}")
        painter.end()
        return pm

    if not polygons:
        painter.setPen(QColor("#64748B"))
        painter.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, "No pattern pieces found")
        painter.end()
        return pm

    all_x = [x for poly in polygons for x, _ in poly]
    all_y = [y for poly in polygons for _, y in poly]
    min_x, max_x = min(all_x), max(all_x)
    min_y, max_y = min(all_y), max(all_y)
    bw = max(1.0, max_x - min_x)
    bh = max(1.0, max_y - min_y)
    scale = min((w - 40.0) / bw, (h - 50.0) / bh)
    ox = (w - bw * scale) / 2.0
    oy = (h - bh * scale) / 2.0 + 8.0

    painter.setPen(QPen(QColor("#111827"), 1.2))
    painter.setBrush(QBrush(QColor("#FDE68A")))
    for poly in polygons:
        path = QPainterPath()
        x0, y0 = next(iter(poly))
        path.moveTo((x0 - min_x) * scale + ox, (y0 - min_y) * scale + oy)
        for x, y in poly[1:]:
            path.lineTo((x - min_x) * scale + ox, (y - min_y) * scale + oy)
        path.closeSubpath()
        painter.drawPath(path)

    painter.setPen(QColor("#0F766E"))
    painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
    painter.drawText(10, 18, f"Pieces ({len(polygons)}): {', '.join(labels[:3])}")
    painter.end()
    return pm

class OpenProjectWithPreviewDialog(QDialog):
    def __init__(self, parent, start_dir: str):
        super().__init__(parent)
        self.setWindowTitle("Open project (with Live Pattern Preview)")
        self.resize(840, 500)
        self.selected_file = ""

        lay = QVBoxLayout(self)
        top_bar = QHBoxLayout()
        top_bar.addWidget(QLabel("Folder:"))
        self.dir_edit = QLineEdit(start_dir)
        btn_browse = QPushButton("Browse Folder...")
        btn_browse.clicked.connect(self._browse_folder)
        top_bar.addWidget(self.dir_edit, 1)
        top_bar.addWidget(btn_browse)
        lay.addLayout(top_bar)

        split = QSplitter(Qt.Orientation.Horizontal)
        self.fs_model = QFileSystemModel(self)
        self.fs_model.setNameFilters(["*.spd", "*.dxf", "*.gem"])
        self.fs_model.setNameFilterDisables(False)
        self.fs_model.setRootPath("")

        self.tree = QTreeView()
        self.tree.setModel(self.fs_model)
        self.tree.setRootIndex(self.fs_model.index(start_dir))
        self.tree.setColumnWidth(0, 260)
        self.tree.selectionModel().currentChanged.connect(self._on_file_selected)
        self.tree.doubleClicked.connect(self._on_double_click)
        split.addWidget(self.tree)

        right_box = QWidget()
        r_lay = QVBoxLayout(right_box)
        r_lay.addWidget(QLabel("Preview:"))
        self.preview_lbl = QLabel()
        self.preview_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview_lbl.setPixmap(render_file_preview_pixmap("", 340, 340))
        r_lay.addWidget(self.preview_lbl, 1)
        split.addWidget(right_box)
        split.setSizes(list((460, 360)))
        lay.addWidget(split, 1)

        bot = QHBoxLayout()
        self.file_lbl = QLabel("File: None")
        btn_open = QPushButton("Accept / Open")
        btn_open.setStyleSheet("background:#0F766E; color:white; font-weight:bold; padding:6px 18px;")
        btn_cancel = QPushButton("Exit")
        btn_open.clicked.connect(self.accept)
        btn_cancel.clicked.connect(self.reject)
        bot.addWidget(self.file_lbl)
        bot.addStretch()
        bot.addWidget(btn_open)
        bot.addWidget(btn_cancel)
        lay.addLayout(bot)

    def _browse_folder(self):
        d = QFileDialog.getExistingDirectory(self, "Select Pattern Folder", self.dir_edit.text())
        if d:
            self.dir_edit.setText(d)
            self.tree.setRootIndex(self.fs_model.index(d))

    def _on_file_selected(self, current, previous):
        path = self.fs_model.filePath(current)
        if os.path.isfile(path):
            self.selected_file = path
            self.file_lbl.setText(f"File: {os.path.basename(path)}")
            self.preview_lbl.setPixmap(render_file_preview_pixmap(path, 340, 340))

    def _on_double_click(self, index):
        path = self.fs_model.filePath(index)
        if os.path.isfile(path):
            self.selected_file = path
            self.accept()

def open_project_with_preview(main_win):
    start_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DesktopLocation)
    if not os.path.isdir(start_dir):
        start_dir = r"C:\Users\Mostain\SmartPatternDesignStudio"
    dlg = OpenProjectWithPreviewDialog(main_win, start_dir)
    if dlg.exec() == QDialog.DialogCode.Accepted and dlg.selected_file:
        load_spd_or_dxf_safely(main_win, dlg.selected_file)

def _handle_import_action(main_win, title: str, filt: str):
    start_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DesktopLocation)
    path, _ = QFileDialog.getOpenFileName(main_win, title, start_dir, filt)
    if not path:
        return
    if path.lower().endswith(".dxf"):
        import_aama_dxf_into_project(main_win, path)
    else:
        QMessageBox.information(main_win, title, f"Selected CAD file:\n{path}\n\nPlease use DXF/AAMA (.dxf) format for direct contour import.")

def attach_pro_file_preview_and_menus(main_win):
    file_menu = None
    for act in main_win.menuBar().actions():
        if "File" in act.text() and act.menu():
            file_menu = act.menu()
            break
    if not file_menu:
        return

    for act in list(file_menu.actions()):
        if "Open" in act.text() and "Preview" not in act.text():
            try:
                act.triggered.disconnect()
            except Exception:
                pass
            act.setText("Open Project (Live Preview)...")
            act.triggered.connect(lambda: open_project_with_preview(main_win))
        elif act.text() in ("Import", "Export") or "1:1 Print PDF" in act.text():
            file_menu.removeAction(act)

    imp_menu = file_menu.addMenu("Import")
    for lbl, filt in [
        ("DXF / AAMA Files (*.dxf)...", "DXF / AAMA Files (*.dxf)"),
        ("Standard DXF Files (*.dxf)...", "Standard DXF Files (*.dxf)"),
        ("Gerber Files (*.tmp)...", "Gerber Files (*.tmp *.dxf)"),
        ("Lectra Files (*.vet, *.iba, *.mdl)...", "Lectra Files (*.vet *.iba *.mdl *.dxf)"),
        ("Assyst Files (*.zip)...", "Assyst Files (*.zip *.dxf)"),
        ("Investronica Files (*.exp)...", "Investronica Files (*.exp *.dxf)"),
        ("Import PLT Files (*.plt)...", "HPGL Plotter Files (*.plt)"),
    ]:
        a_i = QAction(lbl, main_win)
        a_i.triggered.connect(lambda checked=False, f=filt, t=lbl: _handle_import_action(main_win, t, f))
        imp_menu.addAction(a_i)

    exp_menu = file_menu.addMenu("Export")
    a_exp_dxf = QAction("Export DXF / AAMA Files (*.dxf)...", main_win)
    from Tools.Pattern_Management.sub_tools.Export_AAMA_DXF.module import (
        run_export_aama_dxf,
    )
    a_exp_dxf.triggered.connect(lambda: run_export_aama_dxf(main_win))
    exp_menu.addAction(a_exp_dxf)

    a_exp_pdf = QAction("Export 1:1 Print PDF (*.pdf)...", main_win)
    from Tools.Pattern_Management.sub_tools.Export_1to1_PDF.module import (
        run_export_1to1_pdf,
    )
    a_exp_pdf.triggered.connect(lambda: run_export_1to1_pdf(main_win))
    exp_menu.addAction(a_exp_pdf)




