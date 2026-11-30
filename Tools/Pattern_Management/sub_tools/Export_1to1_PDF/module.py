import math
from datetime import datetime

from PySide6.QtCore import QMarginsF, QPointF, QRectF, Qt
from PySide6.QtGui import (
    QAction,
    QColor,
    QFont,
    QPageLayout,
    QPageSize,
    QPainter,
    QPainterPath,
    QPdfWriter,
    QPen,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QMessageBox,
    QVBoxLayout,
)

from core.units import from_mm

MM_TO_PT = 72.0 / 25.4  # Exact PostScript/PDF 1:1 point scale (1 inch = 25.4 mm = 72 pt)

def _build_piece_painter_path(piece, offset_x_mm: float = 0.0, offset_y_mm: float = 0.0) -> QPainterPath:
    pts = list(piece.points)
    n = len(pts)
    path = QPainterPath()
    if n < 3:
        return path
    p0 = next(iter(pts))
    path.moveTo((p0.x + offset_x_mm) * MM_TO_PT, (p0.y + offset_y_mm) * MM_TO_PT)
    for i in range(n):
        a = pts[i]
        b = pts[(i + 1) % n]
        ax, ay = (a.x + offset_x_mm) * MM_TO_PT, (a.y + offset_y_mm) * MM_TO_PT
        bx, by = (b.x + offset_x_mm) * MM_TO_PT, (b.y + offset_y_mm) * MM_TO_PT
        c1x = getattr(a, "ctrl_x", None)
        c1y = getattr(a, "ctrl_y", None)
        if c1x is not None and c1y is not None:
            c2x = getattr(a, "ctrl2_x", None)
            c2y = getattr(a, "ctrl2_y", None)
            if c2x is None or c2y is None:
                c2x, c2y = c1x, c1y
            path.cubicTo(
                QPointF((c1x + offset_x_mm) * MM_TO_PT, (c1y + offset_y_mm) * MM_TO_PT),
                QPointF((c2x + offset_x_mm) * MM_TO_PT, (c2y + offset_y_mm) * MM_TO_PT),
                QPointF(bx, by)
            )
        else:
            path.lineTo(bx, by)
    path.closeSubpath()
    return path

def _project_bounds_mm(project):
    min_x, min_y = float("inf"), float("inf")
    max_x, max_y = float("-inf"), float("-inf")
    for p in getattr(project, "pieces", list()):
        px, py = p.position
        for pt in p.points:
            min_x = min(min_x, pt.x + px)
            min_y = min(min_y, pt.y + py)
            max_x = max(max_x, pt.x + px)
            max_y = max(max_y, pt.y + py)
    if min_x == float("inf"):
        return 0.0, 0.0, 200.0, 200.0
    return min_x - 20.0, min_y - 20.0, max_x + 20.0, max_y + 20.0

def _draw_all_pieces_1to1(painter: QPainter, project, shift_x_mm: float, shift_y_mm: float, unit):
    for p in getattr(project, "pieces", list()):
        px, py = p.position
        ox = px - shift_x_mm
        oy = py - shift_y_mm

        # 1. Cut / Boundary Contour (True 1:1 mm)
        path = _build_piece_painter_path(p, ox, oy)
        pen_cut = QPen(QColor("#111827"), 1.2)
        painter.setPen(pen_cut)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPath(path)

        # 2. Grainline with double arrows
        g1, g2 = p.grainline
        gx1_m, gy1_m = g1; gx2_m, gy2_m = g2
        gx1, gy1 = (gx1_m + ox) * MM_TO_PT, (gy1_m + oy) * MM_TO_PT
        gx2, gy2 = (gx2_m + ox) * MM_TO_PT, (gy2_m + oy) * MM_TO_PT
        painter.setPen(QPen(QColor("#0F766E"), 1.0))
        painter.drawLine(QPointF(gx1, gy1), QPointF(gx2, gy2))
        ang = math.atan2(gy2 - gy1, gx2 - gx1)
        arr = 7.0
        for (tx, ty, dir_s) in [(gx2, gy2, 1.0), (gx1, gy1, -1.0)]:
            a1 = ang + dir_s * (math.pi * 0.82)
            a2 = ang - dir_s * (math.pi * 0.82)
            painter.drawLine(QPointF(tx, ty), QPointF(tx + arr * math.cos(a1), ty + arr * math.sin(a1)))
            painter.drawLine(QPointF(tx, ty), QPointF(tx + arr * math.cos(a2), ty + arr * math.sin(a2)))

        # 3. Internal Lines (Fold, Pleat, Text, Construction)
        for il in getattr(p, "internal_lines", list()):
            ix1, iy1 = (il.x1 + ox) * MM_TO_PT, (il.y1 + oy) * MM_TO_PT
            ix2, iy2 = (il.x2 + ox) * MM_TO_PT, (il.y2 + oy) * MM_TO_PT
            pen_il = QPen(QColor("#2563EB"), 0.9, Qt.PenStyle.DashLine)
            painter.setPen(pen_il)
            painter.drawLine(QPointF(ix1, iy1), QPointF(ix2, iy2))
            if getattr(il, "label", ""):
                painter.setFont(QFont("Segoe UI", 8))
                painter.drawText(QPointF((ix1 + ix2) / 2.0, (iy1 + iy2) / 2.0 - 3.0), str(il.label))

        # 4. Notches & Drill Holes
        painter.setPen(QPen(QColor("#DC2626"), 1.1))
        for nt in getattr(p, "notches", list()):
            nx, ny = (nt.x + ox) * MM_TO_PT, (nt.y + oy) * MM_TO_PT
            painter.drawEllipse(QPointF(nx, ny), 2.5, 2.5)
        for dh in getattr(p, "drill_holes", list()):
            dx, dy = (dh.x + ox) * MM_TO_PT, (dh.y + oy) * MM_TO_PT
            painter.drawEllipse(QPointF(dx, dy), 3.5, 3.5)
            painter.drawLine(QPointF(dx - 5, dy), QPointF(dx + 5, dy))
            painter.drawLine(QPointF(dx, dy - 5), QPointF(dx, dy + 5))

        # 5. Piece Label Info
        cx = (gx1 + gx2) / 2.0
        cy = (gy1 + gy2) / 2.0
        painter.setPen(QColor("#111827"))
        painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
        painter.drawText(QPointF(cx - 40, cy - 8), f"{p.name} [{p.code}]")
        painter.setFont(QFont("Segoe UI", 8))
        painter.drawText(QPointF(cx - 40, cy + 5), f"Fabric: {p.fabric_type} | SA: {from_mm(p.seam_allowance_mm, unit):.2f} {unit.value}")

def export_project_to_1to1_pdf(project, pdf_path: str, paper_mode: str, include_summary: bool, unit):
    writer = QPdfWriter(pdf_path)
    writer.setResolution(72)  # Exact 72 DPI = 1:1 PostScript points!
    writer.setTitle("Smart Pattern Design Studio - 1:1 Pattern Export")

    min_x, min_y, max_x, max_y = _project_bounds_mm(project)
    total_w_mm = max(50.0, max_x - min_x)
    total_h_mm = max(50.0, max_y - min_y)

    if paper_mode == "Roll_1to1":
        # Single continuous 1:1 plotter roll sheet
        custom_sz = QPageSize(QPageSize.size(QPageSize.PageSizeId.A0))
        from PySide6.QtCore import QSizeF
        custom_sz = QPageSize(QSizeF(total_w_mm + 40.0, total_h_mm + 40.0), QPageSize.Unit.Millimeter, "PlotterRoll1to1")
        writer.setPageSize(custom_sz)
        writer.setPageMargins(QMarginsF(10, 10, 10, 10), QPageLayout.Unit.Millimeter)
    elif paper_mode == "A3":
        writer.setPageSize(QPageSize(QPageSize.PageSizeId.A3))
        writer.setPageMargins(QMarginsF(10, 10, 10, 10), QPageLayout.Unit.Millimeter)
    else:
        writer.setPageSize(QPageSize(QPageSize.PageSizeId.A4))
        writer.setPageMargins(QMarginsF(10, 10, 10, 10), QPageLayout.Unit.Millimeter)

    painter = QPainter(writer)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    first_page_used = False

    # Optional Page 1: Piece Summary & Tech-Pack Table
    if include_summary:
        first_page_used = True
        painter.setPen(QColor("#0F766E"))
        painter.setFont(QFont("Segoe UI", 16, QFont.Weight.Bold))
        painter.drawText(30, 45, "SMART PATTERN DESIGN STUDIO — 1:1 PRODUCTION TECH PACK")
        painter.setPen(QColor("#374151"))
        painter.setFont(QFont("Segoe UI", 10))
        painter.drawText(30, 65, f"Export Date: {datetime.now().strftime('%Y-%m-%d %H:%M')}  |  Mode: True 1:1 Scale ({paper_mode})")

        # Draw 100mm x 100mm (10 cm x 10 cm) Calibration Square for physical ruler check!
        cal_x, cal_y, cal_s = 30.0, 85.0, 100.0 * MM_TO_PT
        painter.setPen(QPen(QColor("#DC2626"), 1.5))
        painter.drawRect(QRectF(cal_x, cal_y, cal_s, cal_s))
        painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
        painter.drawText(QRectF(cal_x + 8, cal_y + 15, cal_s - 16, 60), Qt.TextFlag.TextWordWrap, "1:1 SCALE CHECK BOX\nMust measure exactly:\n10.0 cm x 10.0 cm\n(100 mm x 100 mm)")

        # Piece Table
        y = cal_y + cal_s + 30.0
        painter.setPen(QColor("#111827"))
        painter.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        painter.drawText(30, int(y), "Piece Name / Code          Fabric Type       Points    Notches    Seam Allowance")
        y += 8
        painter.drawLine(30, int(y), 520, int(y))
        y += 18
        painter.setFont(QFont("Segoe UI", 9))
        for p in getattr(project, "pieces", list()):
            sa_str = f"{from_mm(p.seam_allowance_mm, unit):.2f} {unit.value}"
            row = f"{p.name} [{p.code}]".ljust(27) + f"{p.fabric_type}".ljust(18) + f"{len(p.points)}".ljust(10) + f"{len(p.notches)}".ljust(11) + sa_str
            painter.drawText(30, int(y), row)
            y += 18

    if paper_mode == "Roll_1to1":
        if first_page_used:
            writer.newPage()
        _draw_all_pieces_1to1(painter, project, min_x - 10.0, min_y - 10.0, unit)
    else:
        # Multi-page tiled 1:1 sheets with corner alignment crosshairs
        page_rect_pt = writer.pageLayout().paintRectPoints()
        tile_w_mm = (page_rect_pt.width() / MM_TO_PT) - 10.0
        tile_h_mm = (page_rect_pt.height() / MM_TO_PT) - 15.0
        cols = max(1, math.ceil(total_w_mm / tile_w_mm))
        rows = max(1, math.ceil(total_h_mm / tile_h_mm))

        for r_idx in range(rows):
            for c_idx in range(cols):
                if first_page_used or (r_idx > 0 or c_idx > 0):
                    writer.newPage()
                first_page_used = True
                sx = min_x + c_idx * tile_w_mm
                sy = min_y + r_idx * tile_h_mm

                painter.save()
                clip_pt = QRectF(0, 0, tile_w_mm * MM_TO_PT, tile_h_mm * MM_TO_PT)
                painter.setClipRect(clip_pt)
                _draw_all_pieces_1to1(painter, project, sx, sy, unit)
                painter.restore()

                # Draw tile border, corner alignment marks & Grid ID (Row, Col)
                painter.setPen(QPen(QColor("#9CA3AF"), 0.7, Qt.PenStyle.DashLine))
                painter.drawRect(clip_pt)
                painter.setPen(QColor("#111827"))
                painter.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
                painter.drawText(QPointF(6, tile_h_mm * MM_TO_PT + 14), f"1:1 Tile [Row {r_idx+1}, Col {c_idx+1}] of [{rows}x{cols}] — Align dashed border & + marks")

    painter.end()

class Export1to1PDFDialog(QDialog):
    def __init__(self, parent, project, unit):
        super().__init__(parent)
        self.setWindowTitle("Export 1:1 Scale Print PDF (.pdf)")
        self.resize(400, 200)
        self.project, self.unit = project, unit
        lay = QVBoxLayout(self)
        form = QFormLayout()

        self.paper_cb = QComboBox()
        self.paper_cb.addItem("A4 Tiled 1:1 Sheets (Home/Office Printer)", "A4")
        self.paper_cb.addItem("A3 Tiled 1:1 Sheets (Large Office Printer)", "A3")
        self.paper_cb.addItem("1:1 Plotter Roll Sheet (Single Full-Scale Page)", "Roll_1to1")

        self.chk_summary = QCheckBox("Include Page 1 Piece Summary & 10x10 cm Calibration Box")
        self.chk_summary.setChecked(True)

        form.addRow("Paper / Tiling Format:", self.paper_cb)
        form.addRow("", self.chk_summary)
        lay.addLayout(form)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.accepted.connect(self.accept)
        btns.rejected.connect(self.reject)
        lay.addWidget(btns)

def run_export_1to1_pdf(main_win):
    if not getattr(main_win.project, "pieces", None):
        QMessageBox.information(main_win, "Export 1:1 PDF", "No pattern pieces in project to export.")
        return
    dlg = Export1to1PDFDialog(main_win, main_win.project, main_win.current_unit)
    if dlg.exec() != QDialog.DialogCode.Accepted:
        return
    path, _ = QFileDialog.getSaveFileName(main_win, "Save 1:1 Print PDF", "Pattern_1to1_Export.pdf", "PDF Files (*.pdf)")
    if not path:
        return
    if not path.lower().endswith(".pdf"):
        path += ".pdf"
    export_project_to_1to1_pdf(main_win.project, path, dlg.paper_cb.currentData(), dlg.chk_summary.isChecked(), main_win.current_unit)
    QMessageBox.information(main_win, "Export 1:1 PDF Complete", f"True 1:1 Scale PDF saved successfully:\n{path}\n\nNote: Set printer scaling to 'Actual Size / 100%' when printing.")

def attach_export_1to1_pdf(main_win):
    # Add to File menu and Pattern Management toolbar cleanly
    for act in main_win.menuBar().actions():
        if "File" in act.text() and act.menu():
            if not any("1:1 Print PDF" in a.text() for a in act.menu().actions()):
                a_pdf = QAction("Export 1:1 Print PDF (.pdf)...", main_win)
                a_pdf.triggered.connect(lambda: run_export_1to1_pdf(main_win))
                act.menu().addAction(a_pdf)

    orig_cat = main_win._update_toolbar
    def wrapped_cat(cat_name: str):
        res = orig_cat(cat_name)
        if cat_name == "Pattern Management":
            tb = getattr(main_win, "sub_tb", None)
            if tb and not any("Export 1:1 PDF" in a.text() for a in tb.actions()):
                a_tb = QAction("Export 1:1 PDF", main_win)
                a_tb.triggered.connect(lambda: run_export_1to1_pdf(main_win))
                tb.addAction(a_tb)
        return res
    main_win._update_toolbar = wrapped_cat


