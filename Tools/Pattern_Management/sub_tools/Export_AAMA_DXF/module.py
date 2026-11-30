import re
from datetime import datetime

import ezdxf
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QFileDialog, QMessageBox


def _tessellate_piece_outline_mm(piece, steps_per_curve: int = 16) -> list:
    pts = list(piece.points)
    n = len(pts)
    if n < 3:
        return list()
    out = list()
    for i in range(n):
        a = pts[i]
        b = pts[(i + 1) % n]
        c1x = getattr(a, "ctrl_x", None)
        c1y = getattr(a, "ctrl_y", None)
        if c1x is not None and c1y is not None:
            c2x = getattr(a, "ctrl2_x", None) or c1x
            c2y = getattr(a, "ctrl2_y", None) or c1y
            for s in range(steps_per_curve):
                t = s / float(steps_per_curve)
                mt = 1.0 - t
                qx = (mt**3)*a.x + 3*(mt**2)*t*c1x + 3*mt*(t**2)*c2x + (t**3)*b.x
                qy = (mt**3)*a.y + 3*(mt**2)*t*c1y + 3*mt*(t**2)*c2y + (t**3)*b.y
                out.append((round(qx, 3), round(-qy, 3), 0.0))
        else:
            out.append((round(a.x, 3), round(-a.y, 3), 0.0))
    return out

def _sanitize_block_name(raw: str, idx: int) -> str:
    clean = re.sub(r'[^A-Za-z0-9_-]', '_', (raw or f"PIECE_{idx}").strip()).upper()
    return (clean or f"PIECE_{idx}")[:24]

def export_project_to_aama_dxf(project, dxf_path: str) -> int:
    doc = ezdxf.new("R12")
    doc.header["$INSUNITS"] = 4
    for lname, col in [("1", 7), ("2", 3), ("3", 4), ("4", 1), ("6", 6), ("7", 3), ("8", 5), ("11", 1), ("13", 6), ("14", 2)]:
        if lname not in doc.layers:
            doc.layers.add(lname, color=col)

    msp = doc.modelspace()
    msp.add_text("Author: Smart Pattern Design Studio", dxfattribs={"layer": "8", "height": 5.0, "insert": (0.0, 40.0)})
    msp.add_text(f"Creation Date: {datetime.now().strftime('%Y-%m-%d')}", dxfattribs={"layer": "8", "height": 5.0, "insert": (0.0, 28.0)})
    msp.add_text("Units: METRIC", dxfattribs={"layer": "8", "height": 5.0, "insert": (0.0, 16.0)})

    pieces = list(getattr(project, "pieces", list()))
    for idx, p in enumerate(pieces, 1):
        bname = _sanitize_block_name(f"{p.name}_{idx}", idx)
        blk = doc.blocks.new(name=bname)
        poly_pts = _tessellate_piece_outline_mm(p, 16)
        if len(poly_pts) >= 3:
            blk.add_polyline2d(poly_pts, close=True, dxfattribs={"layer": "1"})
        g1, g2 = p.grainline
        gx1, gy1 = g1; gx2, gy2 = g2
        blk.add_line((round(gx1, 3), round(-gy1, 3)), (round(gx2, 3), round(-gy2, 3)), dxfattribs={"layer": "7"})
        for nt in getattr(p, "notches", list()):
            d = float(getattr(nt, "depth_mm", 5.0) or 5.0)
            blk.add_line((round(nt.x, 3), round(-nt.y, 3)), (round(nt.x, 3), round(-(nt.y + d), 3)), dxfattribs={"layer": "4"})
        for dh in getattr(p, "drill_holes", list()):
            blk.add_point((round(dh.x, 3), round(-dh.y, 3)), dxfattribs={"layer": "13"})
        for il in getattr(p, "internal_lines", list()):
            l_num = "6" if getattr(il, "line_type", "") == "symmetry_fold" else "8"
            blk.add_line((round(il.x1, 3), round(-il.y1, 3)), (round(il.x2, 3), round(-il.y2, 3)), dxfattribs={"layer": l_num})
        cx, cy = round((gx1 + gx2) / 2.0, 3), round(-(gy1 + gy2) / 2.0, 3)
        blk.add_text(f"Piece Name: {p.name}", dxfattribs={"layer": "8", "height": 8.0, "insert": (cx, cy)})
        px, py = p.position
        msp.add_blockref(bname, (round(px, 3), round(-py, 3)), dxfattribs={"layer": "1"})

    doc.saveas(dxf_path)
    return len(pieces)

def run_export_aama_dxf(main_win):
    if not getattr(main_win.project, "pieces", None):
        QMessageBox.information(main_win, "Export AAMA DXF", "No pattern pieces in project to export.")
        return
    path, _ = QFileDialog.getSaveFileName(main_win, "Export DXF / AAMA File", "Pattern_AAMA.dxf", "DXF / AAMA Files (*.dxf)")
    if not path:
        return
    if not path.lower().endswith(".dxf"):
        path += ".dxf"
    cnt = export_project_to_aama_dxf(main_win.project, path)
    QMessageBox.information(main_win, "Export DXF / AAMA", f"Exported {cnt} piece(s) successfully:\n{path}")

def attach_export_aama_dxf(main_win):
    orig_cat = main_win._update_toolbar
    def wrapped_cat(cat_name: str):
        res = orig_cat(cat_name)
        if cat_name == "Pattern Management":
            tb = getattr(main_win, "sub_tb", None)
            if tb and not any("Export AAMA DXF" in a.text() for a in tb.actions()):
                a_tb = QAction("Export AAMA DXF", main_win)
                a_tb.triggered.connect(lambda: run_export_aama_dxf(main_win))
                tb.addAction(a_tb)
        return res
    main_win._update_toolbar = wrapped_cat
