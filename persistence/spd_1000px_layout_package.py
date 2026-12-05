import io, json, zipfile
from datetime import datetime
from pathlib import Path
from PySide6.QtCore import QBuffer, QIODevice, QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QImage, QPainter, QPen, QPolygonF

def render_project_1000x1000_png(project) -> bytes:
    size = 1000
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(QColor("#FFFFFF"))
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    p.setRenderHint(QPainter.RenderHint.TextAntialiasing, True)

    # Subtle CAD Grid & Border
    p.setPen(QPen(QColor("#F1F5F9"), 1))
    for g in range(50, size, 50):
        p.drawLine(g, 0, g, size)
        p.drawLine(0, g, size, g)
    p.setPen(QPen(QColor("#CBD5E1"), 2))
    p.drawRect(8, 8, size - 16, size - 16)

    pieces = list(getattr(project, "pieces", []))
    if pieces:
        all_x, all_y = [], []
        for pc in pieces:
            px, py = getattr(pc, "position", (0.0, 0.0)) or (0.0, 0.0)
            pts = pc.get_seam_coords() if hasattr(pc, "get_seam_coords") else [(pt.x, pt.y) for pt in pc.points]
            for x, y in pts:
                all_x.append(x + px); all_y.append(y + py)
        if all_x and all_y:
            min_x, max_x = min(all_x), max(all_x)
            min_y, max_y = min(all_y), max(all_y)
            bw = max(1.0, max_x - min_x)
            bh = max(1.0, max_y - min_y)
            pad = 85.0
            sc = min((size - 2 * pad) / bw, (size - 2 * pad - 40.0) / bh)
            ox = (size - bw * sc) * 0.5 - min_x * sc
            oy = (size - bh * sc) * 0.5 - min_y * sc + 18.0

            for pc in pieces:
                px, py = getattr(pc, "position", (0.0, 0.0)) or (0.0, 0.0)
                pts = pc.get_seam_coords() if hasattr(pc, "get_seam_coords") else [(pt.x, pt.y) for pt in pc.points]
                if len(pts) < 3:
                    continue
                qpoly = QPolygonF([QPointF((x + px) * sc + ox, (y + py) * sc + oy) for x, y in pts])
                p.setBrush(QBrush(QColor("#FDE68A")))
                p.setPen(QPen(QColor("#92400E"), 2.0))
                p.drawPolygon(qpoly)

                # Internal Lines
                p.setPen(QPen(QColor("#1D4ED8"), 1.4, Qt.PenStyle.DashLine))
                for il in getattr(pc, "internal_lines", []):
                    p.drawLine(
                        QPointF((il.x1 + px) * sc + ox, (il.y1 + py) * sc + oy),
                        QPointF((il.x2 + px) * sc + ox, (il.y2 + py) * sc + oy),
                    )

                # Grainline Axis
                gl = getattr(pc, "grainline", None)
                if gl and len(gl) == 2:
                    p.setPen(QPen(QColor("#0F766E"), 1.6))
                    p.drawLine(
                        QPointF((gl[0][0] + px) * sc + ox, (gl[0][1] + py) * sc + oy),
                        QPointF((gl[1][0] + px) * sc + ox, (gl[1][1] + py) * sc + oy),
                    )

                # Piece Label
                xs = [(x + px) * sc + ox for x, _ in pts]
                ys = [(y + py) * sc + oy for _, y in pts]
                p.setPen(QPen(QColor("#1E293B")))
                p.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
                p.drawText(QRectF(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys)), Qt.AlignmentFlag.AlignCenter, pc.name)

    # Header Stamp
    p.setPen(QPen(QColor("#0F172A")))
    p.setFont(QFont("Segoe UI", 11, QFont.Weight.Bold))
    p.drawText(24, 34, f"Smart Pattern Design Studio — {getattr(project, 'name', 'Sample')} ({len(pieces)} Pieces | 1000x1000 HD Layout)")
    p.end()

    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return bytes(buf.data())

def save_spd_with_1000px_layout(filepath: str, project, base_save_fn):
    base_save_fn(filepath, project)
    p = Path(filepath)
    if not p.exists():
        return
    raw_json = p.read_bytes()
    png_bytes = render_project_1000x1000_png(project)
    meta_xml = f'<?xml version="1.0" encoding="utf-8"?><spd_profile><name>{getattr(project, "name", p.stem)}</name><pieces>{len(getattr(project, "pieces", []))}</pieces><resolution>1000x1000</resolution><saved_at>{datetime.now().isoformat()}</saved_at></spd_profile>'.encode("utf-8")
    bio = io.BytesIO()
    with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("project.json", raw_json)
        zf.writestr("thumbnail.png", png_bytes)
        zf.writestr("info.xml", meta_xml)
    p.write_bytes(bio.getvalue())

def load_spd_1000px_package(filepath: str, base_load_fn):
    p = Path(filepath)
    raw = p.read_bytes()
    if zipfile.is_zipfile(io.BytesIO(raw)):
        with zipfile.ZipFile(io.BytesIO(raw), "r") as zf:
            jbytes = zf.read("project.json")
            tmp = p.parent / f"._tmp_{p.stem}.json"
            tmp.write_bytes(jbytes)
            try:
                return base_load_fn(str(tmp))
            finally:
                if tmp.exists():
                    tmp.unlink()
    return base_load_fn(filepath)

def extract_spd_1000px_preview(filepath: str) -> dict:
    p = Path(filepath)
    info = {"file_name": p.name, "pieces_count": 0, "piece_names": [], "thumbnail": None}
    if not p.exists():
        return info
    raw = p.read_bytes()
    if zipfile.is_zipfile(io.BytesIO(raw)):
        with zipfile.ZipFile(io.BytesIO(raw), "r") as zf:
            if "thumbnail.png" in zf.namelist():
                info["thumbnail"] = zf.read("thumbnail.png")
            if "project.json" in zf.namelist():
                data = json.loads(zf.read("project.json").decode("utf-8", errors="ignore"))
                pcs = data.get("pieces", [])
                info["pieces_count"] = len(pcs)
                info["piece_names"] = [pc.get("name", "Piece") for pc in pcs]
    else:
        try:
            data = json.loads(raw.decode("utf-8", errors="ignore"))
            pcs = data.get("pieces", [])
            info["pieces_count"] = len(pcs)
            info["piece_names"] = [pc.get("name", "Piece") for pc in pcs]
        except Exception:
            pass
    return info
