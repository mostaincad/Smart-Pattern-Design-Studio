from pathlib import Path

from PySide6.QtCore import QPointF, Qt
from PySide6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QGuiApplication,
    QPainter,
    QPen,
    QPixmap,
    QPolygonF,
)


def generate_spd_ico(out_ico_path: str):
    app = QGuiApplication.instance() or QGuiApplication()
    pm = QPixmap(256, 256)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)

    # Rounded dark navy CAD badge background
    p.setBrush(QBrush(QColor("#0F172A")))
    p.setPen(QPen(QColor("#38BDF8"), 8))
    p.drawRoundedRect(12, 12, 232, 232, 36, 36)

    # Golden bodice pattern piece silhouette inside icon
    poly = QPolygonF([
        QPointF(68, 48), QPointF(108, 66), QPointF(148, 66), QPointF(188, 48),
        QPointF(204, 96), QPointF(182, 128), QPointF(182, 182), QPointF(74, 182),
        QPointF(74, 128), QPointF(52, 96)
    ])
    p.setBrush(QBrush(QColor("#FBBF24")))
    p.setPen(QPen(QColor("#FEF3C7"), 4))
    p.drawPolygon(poly)

    # Red CAD grade corner nodes
    p.setBrush(QBrush(QColor("#DC2626")))
    p.setPen(QPen(QColor("#FFFFFF"), 2))
    for pt in poly:
        p.drawEllipse(pt, 6, 6)

    # Bottom crisp "SPD" badge label
    p.setBrush(QBrush(QColor("#0284C7")))
    p.setPen(Qt.PenStyle.NoPen)
    p.drawRoundedRect(44, 188, 168, 44, 12, 12)
    p.setPen(QColor("#FFFFFF"))
    p.setFont(QFont("Segoe UI", 24, QFont.Weight.Bold))
    p.drawText(44, 188, 168, 44, Qt.AlignmentFlag.AlignCenter, "SPD")
    p.end()

    Path(out_ico_path).parent.mkdir(parents=True, exist_ok=True)
    pm.save(out_ico_path, "ICO")
    print("CUSTOM .SPD ICON CREATED AT:", out_ico_path)

if __name__ == "__main__":
    generate_spd_ico(r"C:\Users\Mostain\SmartPatternDesignStudio\assets\spd_file.ico")
