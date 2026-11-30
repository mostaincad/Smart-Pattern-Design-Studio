import math
import os
import re
import struct
import uuid
import zipfile

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPen, QPixmap

from models.project import PatternPiece, PatternPoint


def parse_gem_archive(gem_path: str):
    piece_names = list()
    polygons = list()

    with zipfile.ZipFile(gem_path, "r") as z:
        names = z.namelist()
        txt_files = [n for n in names if n.lower().endswith(".txt")]
        gem_files = [n for n in names if n.lower().endswith(".gem")]

        if txt_files:
            txt_raw = z.read(next(iter(txt_files))).decode("latin1", errors="replace")
            piece_names = re.findall(r'\[PIECE_NAME\]\s*:\s*"([^"]+)"', txt_raw)
            if not piece_names:
                piece_names = re.findall(r'\[NAME\]\s*:\s*"([^"]+)"', txt_raw)

        if gem_files:
            bin_data = z.read(next(iter(gem_files)))
            anchors = list()
            for pname in piece_names:
                pos = bin_data.find(pname.encode("latin1", errors="ignore"))
                if pos >= 0:
                    anchors.append((pos, pname))
            anchors.sort(key=lambda t: t.__getitem__(0))

            if anchors:
                extracted_names = list()
                for idx, (start_pos, pname) in enumerate(anchors):
                    end_pos = anchors.__getitem__(idx + 1).__getitem__(0) if idx + 1 < len(anchors) else len(bin_data)
                    chunk = bin_data[start_pos:end_pos]
                    pts = list()
                    pos = 0
                    while True:
                        m = chunk.find(b"\x02\x00", pos)
                        if m < 0 or m + 22 > len(chunk):
                            break
                        x, y = struct.unpack_from("<dd", chunk, m + 6)
                        if x == x and y == y and 1.0 <= abs(x) <= 4500.0 and 1.0 <= abs(y) <= 4500.0:
                            px, py = round(float(x), 2), round(float(-y), 2)
                            if not pts:
                                pts.append((px, py))
                            else:
                                lx, ly = pts[-1]
                                d = math.hypot(px - lx, py - ly)
                                # Stop cleanly when outer contour loop closes back to start point
                                if len(pts) >= 4 and math.hypot(px - pts.__getitem__(0).__getitem__(0), py - pts.__getitem__(0).__getitem__(1)) < 2.0:
                                    break
                                if 0.5 <= d <= 1200.0:
                                    pts.append((px, py))
                        pos = m + 1

                    if len(pts) >= 4:
                        polygons.append(pts)
                        extracted_names.append(pname)
                if polygons:
                    piece_names = extracted_names

    if not polygons and piece_names:
        for idx, _ in enumerate(piece_names):
            ox = (idx % 3) * 220.0
            oy = (idx // 3) * 160.0
            polygons.append([(ox, oy), (ox + 180.0, oy), (ox + 180.0, oy + 120.0), (ox, oy + 120.0)])

    labels = list()
    for idx in range(len(polygons)):
        labels.append(piece_names.__getitem__(idx) if idx < len(piece_names) else f"GEM Piece {idx+1}")
    return labels, polygons

def render_gem_preview_pixmap(gem_path: str, w: int = 340, h: int = 340) -> QPixmap:
    pm = QPixmap(w, h)
    pm.fill(QColor("#F8FAFC"))
    painter = QPainter(pm)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setPen(QPen(QColor("#CBD5E1"), 1))
    painter.drawRect(0, 0, w - 1, h - 1)

    try:
        labels, polygons = parse_gem_archive(gem_path)
    except Exception as ex:
        painter.setPen(QColor("#DC2626"))
        painter.drawText(QRectF(10, 10, w - 20, h - 20), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, f"GEM Read Error:\n{ex}")
        painter.end()
        return pm

    if not polygons:
        painter.setPen(QColor("#64748B"))
        painter.drawText(QRectF(0, 0, w, h), Qt.AlignmentFlag.AlignCenter, "Gemini .GEM Archive\n(No extractable contours)")
        painter.end()
        return pm

    norm_polys = list()
    cur_x, cur_y, row_h = 0.0, 0.0, 0.0
    for idx, poly in enumerate(polygons):
        min_x = min(x for x, _ in poly); max_x = max(x for x, _ in poly)
        min_y = min(y for _, y in poly); max_y = max(y for _, y in poly)
        pw, ph = max(10.0, max_x - min_x), max(10.0, max_y - min_y)
        if idx > 0 and idx % 3 == 0:
            cur_x = 0.0
            cur_y += row_h + 40.0
            row_h = 0.0
        shifted = [(x - min_x + cur_x, y - min_y + cur_y) for x, y in poly]
        norm_polys.append(shifted)
        cur_x += pw + 40.0
        row_h = max(row_h, ph)

    all_x = [x for poly in norm_polys for x, _ in poly]
    all_y = [y for poly in norm_polys for _, y in poly]
    min_x, max_x = min(all_x), max(all_x)
    min_y, max_y = min(all_y), max(all_y)
    bw = max(1.0, max_x - min_x)
    bh = max(1.0, max_y - min_y)
    scale = min((w - 40.0) / bw, (h - 50.0) / bh)
    ox = (w - bw * scale) / 2.0
    oy = (h - bh * scale) / 2.0 + 10.0

    painter.setPen(QPen(QColor("#111827"), 1.2))
    painter.setBrush(QBrush(QColor("#FDE68A")))
    for poly in norm_polys:
        path = QPainterPath()
        x0, y0 = next(iter(poly))
        path.moveTo((x0 - min_x) * scale + ox, (y0 - min_y) * scale + oy)
        for x, y in poly[1:]:
            path.lineTo((x - min_x) * scale + ox, (y - min_y) * scale + oy)
        path.closeSubpath()
        painter.drawPath(path)

    painter.setPen(QColor("#0F766E"))
    painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
    painter.drawText(10, 18, f"GEM Pieces ({len(norm_polys)}): {', '.join(labels[:3])}")
    painter.end()
    return pm

def load_gem_into_project(main_win, gem_path: str) -> bool:
    labels, polygons = parse_gem_archive(gem_path)
    if not polygons:
        return False
    main_win.undo_stack.push_state("Open Gemini .GEM", main_win.project)
    cur_x, cur_y, row_h = 40.0, 40.0, 0.0
    for idx, poly in enumerate(polygons):
        min_x = min(x for x, _ in poly); max_x = max(x for x, _ in poly)
        min_y = min(y for _, y in poly); max_y = max(y for _, y in poly)
        pw, ph = max(20.0, max_x - min_x), max(20.0, max_y - min_y)
        if idx > 0 and idx % 3 == 0:
            cur_x = 40.0
            cur_y += row_h + 60.0
            row_h = 0.0

        pts = [PatternPoint(round(x - min_x, 2), round(y - min_y, 2), "corner", True) for x, y in poly]
        xs = [pt.x for pt in pts]
        ys = [pt.y for pt in pts]
        pname = labels.__getitem__(idx) if idx < len(labels) else f"GEM Piece {idx+1}"
        pc = PatternPiece(
            id=f"gem_{uuid.uuid4().hex[:6]}",
            name=pname,
            code=f"GEM-{idx+1:02d}",
            points=pts,
            position=(round(cur_x, 2), round(cur_y, 2)),
            grainline=((round(min(xs) + 20.0, 2), round((min(ys) + max(ys)) / 2.0, 2)), (round(max(xs) - 20.0, 2), round((min(ys) + max(ys)) / 2.0, 2))),
            seam_allowance_mm=10.0,
        )
        main_win.project.pieces.append(pc)
        cur_x += pw + 60.0
        row_h = max(row_h, ph)

    main_win.canvas.render_project(main_win.project)
    main_win.statusBar().showMessage(f"Loaded {len(polygons)} piece(s) from {os.path.basename(gem_path)}", 6000)
    return True

def attach_gem_support(main_win):
    import Tools.Pattern_Management.sub_tools.Pro_File_Preview_Import_Export.module as base_mod

    orig_preview = base_mod.render_file_preview_pixmap
    def wrapped_preview(file_path: str, w: int = 340, h: int = 340) -> QPixmap:
        if file_path and file_path.lower().endswith(".gem") and os.path.isfile(file_path):
            return render_gem_preview_pixmap(file_path, w, h)
        return orig_preview(file_path, w, h)
    base_mod.render_file_preview_pixmap = wrapped_preview

    orig_load = base_mod.load_spd_or_dxf_safely
    def wrapped_load(mw, file_path: str):
        if file_path and file_path.lower().endswith(".gem") and os.path.isfile(file_path):
            return load_gem_into_project(mw, file_path)
        return orig_load(mw, file_path)
    base_mod.load_spd_or_dxf_safely = wrapped_load
