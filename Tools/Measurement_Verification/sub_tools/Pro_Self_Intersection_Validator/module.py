import math
from PySide6.QtCore import Qt, QPointF, QTimer
from PySide6.QtGui import QAction, QPen, QColor, QPainterPath
from PySide6.QtWidgets import QMessageBox, QToolBar, QGraphicsPathItem

def _seg_intersect(ax, ay, bx, by, cx, cy, dx, dy):
    def _ccw(p1x, p1y, p2x, p2y, p3x, p3y):
        return (p3y - p1y) * (p2x - p1x) - (p2y - p1y) * (p3x - p1x)
    d1 = _ccw(ax, ay, bx, by, cx, cy)
    d2 = _ccw(ax, ay, bx, by, dx, dy)
    d3 = _ccw(cx, cy, dx, dy, ax, ay)
    d4 = _ccw(cx, cy, dx, dy, bx, by)
    if ((d1 > 1e-5 and d2 < -1e-5) or (d1 < -1e-5 and d2 > 1e-5)) and ((d3 > 1e-5 and d4 < -1e-5) or (d3 < -1e-5 and d4 > 1e-5)):
        t = d3 / (d3 - d4)
        return (ax + t * (bx - ax), ay + t * (by - ay))
    return None

def validate_project_self_intersections(project) -> list:
    """Check every piece (base contour + all graded sizes) for self-intersecting / crossing edges."""
    issues = list()
    ss = getattr(project, "x9_size_set", None)
    sizes = ss["sizes"] if isinstance(ss, dict) and ss.get("sizes") else ["BASE"]
    base_sz = ss.get("base_size", "BASE") if isinstance(ss, dict) else "BASE"

    for pc in getattr(project, "pieces", list()):
        px, py = getattr(pc, "position", (0.0, 0.0))
        pts = list(getattr(pc, "points", list()))
        n = len(pts)
        if n < 4:
            continue
        for sz in sizes:
            poly = list()
            for pt in pts:
                dx, dy = 0.0, 0.0
                if sz != base_sz and isinstance(getattr(pt, "x9_grade", None), dict) and sz in pt.x9_grade:
                    dx, dy = float(pt.x9_grade[sz].__getitem__(0)), float(pt.x9_grade[sz].__getitem__(1))
                poly.append((px + pt.x + dx, py + pt.y + dy))
            for i in range(n):
                ax, ay = poly[i]
                bx, by = poly[(i + 1) % n]
                for j in range(i + 2, n):
                    if i == 0 and j == n - 1:
                        continue
                    cx, cy = poly[j]
                    dx_p, dy_p = poly[(j + 1) % n]
                    hit = _seg_intersect(ax, ay, bx, by, cx, cy, dx_p, dy_p)
                    if hit:
                        issues.append({"piece": pc.name, "size": sz, "point": hit, "edges": (i + 1, j + 1)})
    return issues

def attach_pro_self_intersection_validator(main_win):
    def _run_validator():
        if hasattr(main_win.canvas, "_x9_si_markers"):
            for m in main_win.canvas._x9_si_markers:
                try:
                    if m.scene() is main_win.canvas.scene:
                        main_win.canvas.scene.removeItem(m)
                except Exception:
                    pass
        main_win.canvas._x9_si_markers = list()

        issues = validate_project_self_intersections(main_win.project)
        if not issues:
            QMessageBox.information(main_win, "Self-Intersection Validator", "PASS: 0 Self-Intersections across all pieces and graded sizes!")
            return

        path = QPainterPath()
        for iss in issues:
            ix, iy = iss["point"]
            path.addEllipse(QPointF(ix, iy), 8.0, 8.0)
            path.moveTo(ix - 6.0, iy - 6.0); path.lineTo(ix + 6.0, iy + 6.0)
            path.moveTo(ix - 6.0, iy + 6.0); path.lineTo(ix + 6.0, iy - 6.0)
        pen = QPen(QColor("#DC2626"), 2.2); pen.setCosmetic(True)
        marker = QGraphicsPathItem(path); marker.setPen(pen); marker.setZValue(9999)
        main_win.canvas.scene.addItem(marker)
        main_win.canvas._x9_si_markers.append(marker)

        summary = "\n".join([f"- {x['piece']} [Size {x['size']}]: Edge {x['edges'].__getitem__(0)} crosses Edge {x['edges'].__getitem__(1)}" for x in issues[:10]])
        QMessageBox.warning(main_win, "Self-Intersection Detected", f"Found {len(issues)} crossing contour(s) (highlighted in red on canvas):\n\n{summary}")

    def _inject_btn():
        for tb in main_win.findChildren(QToolBar):
            texts = [a.text() for a in tb.actions()]
            if any("Measure" in t or "Perimeter" in t or "Area" in t or "Check" in t for t in texts):
                if "Self-Intersection Check" not in texts:
                    tb.addSeparator()
                    act = QAction("Self-Intersection Check", main_win)
                    act.triggered.connect(_run_validator)
                    tb.addAction(act)

    orig_cat = main_win._update_toolbar
    def wrapped_cat(cat_name: str):
        res = orig_cat(cat_name)
        if cat_name == "Measurement Verification":
            QTimer.singleShot(25, _inject_btn)
        return res
    main_win._update_toolbar = wrapped_cat
    QTimer.singleShot(250, _inject_btn)
