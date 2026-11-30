from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPen, QPixmap, QPolygonF


def make_cad_icon(tool_name: str, active: bool = False, size: int = 20) -> QIcon:
    pix = QPixmap(size, size)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    col = QColor("#16A34A") if active else QColor("#D97706")
    pen = QPen(col, 1.55, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    t = tool_name.lower()
    s = float(size)

    if t == "pattern management":
        # Dressform Mannequin icon (Chart #1)
        p.drawPolygon(QPolygonF([QPointF(s*0.32, s*0.18), QPointF(s*0.68, s*0.18), QPointF(s*0.60, s*0.45), QPointF(s*0.72, s*0.82), QPointF(s*0.28, s*0.82), QPointF(s*0.40, s*0.45)]))
        p.drawLine(QPointF(s*0.50, s*0.10), QPointF(s*0.50, s*0.88))
    elif t == "geometry editing":
        # 3-Node Curve icon (Chart #2)
        p.drawArc(QRectF(s*0.16, s*0.28, s*0.68, s*0.60), 15*16, 150*16)
        p.setBrush(col)
        for pt in [QPointF(s*0.18, s*0.55), QPointF(s*0.50, s*0.28), QPointF(s*0.82, s*0.55)]:
            p.drawEllipse(pt, 2.0, 2.0)
    elif t == "drafting tools":
        # Pencil icon (Chart #3)
        p.drawPolygon(QPolygonF([QPointF(s*0.72, s*0.16), QPointF(s*0.84, s*0.28), QPointF(s*0.32, s*0.80), QPointF(s*0.16, s*0.84), QPointF(s*0.20, s*0.68)]))
    elif t == "garment construction":
        # Garment Bodice/Vest outline (Chart #4)
        p.drawPolygon(QPolygonF([QPointF(s*0.30, s*0.16), QPointF(s*0.42, s*0.26), QPointF(s*0.58, s*0.26), QPointF(s*0.70, s*0.16), QPointF(s*0.80, s*0.38), QPointF(s*0.72, s*0.46), QPointF(s*0.72, s*0.84), QPointF(s*0.28, s*0.84), QPointF(s*0.28, s*0.46), QPointF(s*0.20, s*0.38)]))
    elif t == "pattern grading":
        # Stacked Grade Diamonds (Chart #5)
        for off in [0.0, 0.20, 0.40]:
            y = s * (0.16 + off)
            p.drawPolygon(QPolygonF([QPointF(s*0.50, y), QPointF(s*0.82, y+s*0.16), QPointF(s*0.50, y+s*0.32), QPointF(s*0.18, y+s*0.16)]))
    elif "measurement" in t and "verification" in t:
        # Diagonal Ruler (Chart #6)
        p.drawPolygon(QPolygonF([QPointF(s*0.24, s*0.14), QPointF(s*0.86, s*0.76), QPointF(s*0.74, s*0.88), QPointF(s*0.12, s*0.26)]))
        p.drawLine(QPointF(s*0.34, s*0.24), QPointF(s*0.28, s*0.30))
        p.drawLine(QPointF(s*0.50, s*0.40), QPointF(s*0.44, s*0.46))
        p.drawLine(QPointF(s*0.66, s*0.56), QPointF(s*0.60, s*0.62))
    elif "generator" in t:
        # Geometric Compass / Parametric Star
        p.drawEllipse(QRectF(s*0.20, s*0.20, s*0.60, s*0.60))
        p.drawPolygon(QPolygonF([QPointF(s*0.50, s*0.12), QPointF(s*0.84, s*0.72), QPointF(s*0.16, s*0.72)]))
    elif "select pattern" in t:
        p.drawPolygon(QPolygonF([QPointF(s*0.26, s*0.16), QPointF(s*0.26, s*0.82), QPointF(s*0.44, s*0.64), QPointF(s*0.74, s*0.64)]))
    elif "duplicate" in t or "copy" in t:
        p.drawRect(QRectF(s*0.18, s*0.32, s*0.46, s*0.48))
        p.drawRect(QRectF(s*0.36, s*0.18, s*0.46, s*0.48))
    elif "rotate" in t:
        p.drawArc(QRectF(s*0.20, s*0.20, s*0.60, s*0.60), 30*16, 285*16)
        p.drawLine(QPointF(s*0.72, s*0.22), QPointF(s*0.82, s*0.34))
        p.drawLine(QPointF(s*0.72, s*0.22), QPointF(s*0.60, s*0.30))
    elif "flip" in t:
        p.drawLine(QPointF(s*0.50, s*0.15), QPointF(s*0.50, s*0.85))
        p.drawPolygon(QPolygonF([QPointF(s*0.16, s*0.30), QPointF(s*0.42, s*0.50), QPointF(s*0.16, s*0.70)]))
        p.drawPolygon(QPolygonF([QPointF(s*0.84, s*0.30), QPointF(s*0.58, s*0.50), QPointF(s*0.84, s*0.70)]))
    elif "symmetric" in t:
        p.drawPolygon(QPolygonF([QPointF(s*0.50, s*0.16), QPointF(s*0.84, s*0.80), QPointF(s*0.16, s*0.80)]))
        p.drawLine(QPointF(s*0.50, s*0.16), QPointF(s*0.50, s*0.84))
    elif "shrinkage" in t or "scale" in t:
        p.drawRect(QRectF(s*0.24, s*0.24, s*0.52, s*0.52))
        p.drawLine(QPointF(s*0.14, s*0.50), QPointF(s*0.32, s*0.50)); p.drawLine(QPointF(s*0.86, s*0.50), QPointF(s*0.68, s*0.50))
    elif "extract" in t or "seam" in t:
        p.drawRect(QRectF(s*0.18, s*0.18, s*0.64, s*0.64))
        p.setPen(QPen(col, 1.2, Qt.PenStyle.DashLine))
        p.drawRect(QRectF(s*0.32, s*0.32, s*0.36, s*0.36))
    elif "align" in t or "arrange" in t:
        p.drawLine(QPointF(s*0.15, s*0.22), QPointF(s*0.85, s*0.22))
        p.drawRect(QRectF(s*0.22, s*0.30, s*0.22, s*0.48)); p.drawRect(QRectF(s*0.56, s*0.30, s*0.22, s*0.34))
    elif "table" in t:
        p.drawRect(QRectF(s*0.16, s*0.20, s*0.68, s*0.60))
        p.drawLine(QPointF(s*0.16, s*0.42), QPointF(s*0.84, s*0.42)); p.drawLine(QPointF(s*0.16, s*0.62), QPointF(s*0.84, s*0.62))
        p.drawLine(QPointF(s*0.44, s*0.20), QPointF(s*0.44, s*0.80))
    elif "delete" in t:
        p.drawLine(QPointF(s*0.24, s*0.24), QPointF(s*0.76, s*0.76)); p.drawLine(QPointF(s*0.76, s*0.24), QPointF(s*0.24, s*0.76))
    elif "add point" in t:
        p.drawLine(QPointF(s*0.50, s*0.20), QPointF(s*0.50, s*0.80)); p.drawLine(QPointF(s*0.20, s*0.50), QPointF(s*0.80, s*0.50))
    elif "divide" in t:
        p.drawLine(QPointF(s*0.16, s*0.50), QPointF(s*0.84, s*0.50))
        p.drawLine(QPointF(s*0.38, s*0.32), QPointF(s*0.38, s*0.68)); p.drawLine(QPointF(s*0.62, s*0.32), QPointF(s*0.62, s*0.68))
    elif "tangent" in t or "angle" in t:
        p.drawLine(QPointF(s*0.24, s*0.20), QPointF(s*0.24, s*0.76)); p.drawLine(QPointF(s*0.24, s*0.76), QPointF(s*0.82, s*0.76))
        p.drawRect(QRectF(s*0.24, s*0.54, s*0.22, s*0.22))
    elif "convert line to curve" in t or "smooth" in t or "offset" in t:
        p.drawArc(QRectF(s*0.18, s*0.24, s*0.64, s*0.64), 0, 180*16)
        p.setBrush(col); p.drawEllipse(QPointF(s*0.20, s*0.56), 1.8, 1.8); p.drawEllipse(QPointF(s*0.80, s*0.56), 1.8, 1.8)
    elif "convert curve to line" in t or "segment length" in t or "distance" in t:
        p.drawLine(QPointF(s*0.20, s*0.76), QPointF(s*0.80, s*0.24))
        p.setBrush(col); p.drawEllipse(QPointF(s*0.20, s*0.76), 1.8, 1.8); p.drawEllipse(QPointF(s*0.80, s*0.24), 1.8, 1.8)
    elif "round" in t or "arc" in t:
        p.drawArc(QRectF(s*0.22, s*0.22, s*0.95, s*0.95), 90*16, 90*16)
    elif "origin" in t:
        p.drawPolygon(QPolygonF([QPointF(s*0.50, s*0.16), QPointF(s*0.76, s*0.64), QPointF(s*0.24, s*0.64)]))
        p.drawLine(QPointF(s*0.50, s*0.16), QPointF(s*0.50, s*0.86))
    elif "notch" in t:
        p.drawLine(QPointF(s*0.16, s*0.30), QPointF(s*0.38, s*0.30)); p.drawLine(QPointF(s*0.38, s*0.30), QPointF(s*0.50, s*0.68))
        p.drawLine(QPointF(s*0.50, s*0.68), QPointF(s*0.62, s*0.30)); p.drawLine(QPointF(s*0.62, s*0.30), QPointF(s*0.84, s*0.30))
    elif "grainline" in t:
        p.drawLine(QPointF(s*0.50, s*0.16), QPointF(s*0.50, s*0.84))
        p.drawLine(QPointF(s*0.36, s*0.30), QPointF(s*0.50, s*0.16)); p.drawLine(QPointF(s*0.64, s*0.30), QPointF(s*0.50, s*0.16))
        p.drawLine(QPointF(s*0.36, s*0.70), QPointF(s*0.50, s*0.84)); p.drawLine(QPointF(s*0.64, s*0.70), QPointF(s*0.50, s*0.84))
    else:
        p.drawRect(QRectF(s*0.22, s*0.22, s*0.56, s*0.56))
        p.setBrush(col); p.drawEllipse(QPointF(s*0.50, s*0.50), 1.8, 1.8)
    p.end()
    return QIcon(pix)
