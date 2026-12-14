import copy
import math
import re

from PySide6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QAction, QBrush, QColor, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QColorDialog,
    QDialog,
    QDockWidget,
    QDoubleSpinBox,
    QGraphicsPathItem,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QToolBar,
    QVBoxLayout,
    QWidget,
)

from core.units import from_mm, to_mm

GEMINI_X9_COLORS = {
    "68": "#808000", "74": "#1D4ED8", "80": "#7C3AED", "80X": "#7C3AED",
    "86": "#DB2777", "92": "#EA580C", "98": "#16A34A",
}
FALLBACK_PALETTE = [
    "#808000",  # 1st size: Olive / Dark Yellow (Gemini CAD)
    "#1D4ED8",  # 2nd size: Royal Blue (Gemini CAD)
    "#7C3AED",  # 3rd size: Purple (Gemini CAD)
    "#DB2777",  # 4th size: Magenta (Gemini CAD)
    "#EA580C",  # 5th size: Orange (Gemini CAD)
    "#16A34A",  # 6th size: Emerald Green (Gemini CAD)
]

def _generate_distinct_hex_color(index: int, used_hex: set) -> str:
    """Generate a guaranteed unique, high-contrast hex colour for ANY size count N (6, 12, 24, 50+)."""
    if index < len(FALLBACK_PALETTE):
        cand = FALLBACK_PALETTE[index]
        if cand.lower() not in used_hex:
            return cand
    step = index
    while True:
        hue = int((step * 137.508 + 25.0) % 360)
        sat = 215 if (step % 2 == 0) else 185
        val = 195 if (step % 3 != 1) else 155
        qc = QColor.fromHsv(hue, sat, val)
        hx = qc.name()
        if hx.lower() not in used_hex:
            return hx
        step += 1

def get_unique_default_size_colors(sizes: list) -> dict:
    """Assign a strictly unique default colour to EVERY size regardless of how many sizes exist."""
    used = set()
    result = dict()
    for idx, sz in enumerate(sizes):
        hx = _generate_distinct_hex_color(idx, used)
        used.add(hx.lower())
        result[sz] = hx
    return result

def zero_pair():
    return list((0.0, 0.0))

def ensure_size_set(project) -> dict:
    ss = getattr(project, "x9_size_set", None)
    if not isinstance(ss, dict) or not ss.get("sizes"):
        ss = {
            "sizes": ["S", "M", "L", "XL", "2XL", "3XL"],
            "base_size": "L",
            "colors": get_unique_default_size_colors(["S", "M", "L", "XL", "2XL", "3XL"]),
            "visible_sizes": {"S": True, "M": True, "L": True, "XL": True, "2XL": True, "3XL": True},
            "visible": True,
        }
        project.x9_size_set = ss
    if "visible_sizes" not in ss or not isinstance(ss["visible_sizes"], dict):
        ss["visible_sizes"] = {sz: True for sz in ss["sizes"]}
    for sz in ss["sizes"]:
        ss["visible_sizes"].setdefault(sz, True)
    # Guarantee every size has a distinct colour (never share one colour across multiple sizes)
    cur_cols = [ss["colors"].get(sz, "").lower() for sz in ss["sizes"]]
    if len(set(cur_cols)) < len(ss["sizes"]):
        unique_defaults = get_unique_default_size_colors(ss["sizes"])
        used_c = set()
        for sz in ss["sizes"]:
            c_val = ss["colors"].get(sz, "")
            if not c_val or c_val.lower() in used_c:
                c_val = unique_defaults[sz]
            ss["colors"][sz] = c_val
            used_c.add(c_val.lower())
    return ss

def ensure_point_grading(pt, size_set: dict) -> dict:
    gd = getattr(pt, "x9_grade", None)
    if not isinstance(gd, dict):
        gd = dict()
        pt.x9_grade = gd
    assigned = getattr(pt, "_x9_assigned_sizes", None)
    if not isinstance(assigned, set):
        assigned = {k for k, v in gd.items() if isinstance(v, list) and len(v) >= 2 and (abs(float(v.__getitem__(0))) > 1e-6 or abs(float(v.__getitem__(1))) > 1e-6)}
        pt._x9_assigned_sizes = assigned
    for sz in size_set["sizes"]:
        if sz not in gd or not isinstance(gd[sz], list) or len(gd[sz]) < 2:
            gd[sz] = zero_pair()
    base = size_set["base_size"]
    if base in gd:
        gd[base] = zero_pair()
    return gd

def classify_pattern_point(pt) -> str:
    """Classify point into: 'grading', 'curve_anchor', 'curve_handle', or 'construction'."""
    ptype = str(getattr(pt, "point_type", "corner")).strip().lower()
    if ptype in ("curve_handle", "handle", "control", "bezier_handle"):
        return "curve_handle"
    if ptype in ("construction", "guide", "reference", "internal_ref"):
        return "construction"
    if ptype in ("curve", "curve_anchor", "smooth"):
        return "curve_anchor"
    return "grading"

def is_valid_grading_point(pt) -> bool:
    """Only Grading Points and explicitly enabled Curve Anchor Points can receive dX/dY grading."""
    cls = classify_pattern_point(pt)
    if cls in ("curve_handle", "construction"):
        return False
    if cls == "curve_anchor":
        return bool(getattr(pt, "is_grade_point", True))
    return bool(getattr(pt, "is_grade_point", True))

def _spd_point_distance(a, b):
    return math.hypot(
        float(getattr(b, "x", 0.0)) - float(getattr(a, "x", 0.0)),
        float(getattr(b, "y", 0.0)) - float(getattr(a, "y", 0.0))
    )



def _sync_symmetric_point_grading(piece, pt_idx: int, ss: dict) -> None:
    if not piece or pt_idx < 0 or pt_idx >= len(getattr(piece, "points", [])):
        return
    try:
        from Tools.Garment_Construction.symmetry_fold_engine import get_symmetry_axis_points, _reflect_point, _copy_and_reflect_grading
        has_ax = any(any(k in str(getattr(il, "line_type", "")).lower() for k in ("sym", "fold")) for il in getattr(piece, "internal_lines", []))
        if not has_ax and not getattr(piece, "symmetry_axis_pts", None) and int(getattr(piece, "fold_edge_idx", -1) or -1) < 0:
            return
        _, (ax, ay), (bx, by) = get_symmetry_axis_points(piece)
        dx, dy = bx - ax, by - ay
        if math.hypot(dx, dy) < 1e-5:
            return
        src_pt = piece.points[pt_idx]
        rx, ry = _reflect_point(src_pt.x, src_pt.y, ax, ay, bx, by)
        if math.hypot(rx - src_pt.x, ry - src_pt.y) < 1.0:
            return
        best_i, best_d = -1, 2.5
        for j, cand in enumerate(piece.points):
            if j == pt_idx: continue
            d = math.hypot(cand.x - rx, cand.y - ry)
            if d < best_d:
                best_d, best_i = d, j
        if best_i >= 0:
            _copy_and_reflect_grading(src_pt, piece.points[best_i], ax, ay, bx, by, is_on_axis=False)
    except Exception:
        pass

def compute_effective_point_delta(piece, idx: int, sz: str, ss: dict) -> tuple:
    """Return anchor grading or interpolate Curve Anchor displacement with Local-Frame Curve Preservation."""
    pts = list(getattr(piece, "points", []))
    n = len(pts)

    if idx < 0 or idx >= n or n == 0:
        return 0.0, 0.0

    pt = pts[idx]

    # A Grade Point owns its explicitly stored grading.
    if is_valid_grading_point(pt):
        gd = ensure_point_grading(pt, ss)
        pair = gd.get(sz)
        if isinstance(pair, (list, tuple)) and len(pair) >= 2:
            return float(pair[0]), float(pair[1])
        return 0.0, 0.0

    # Handles and construction points do not receive interpolated grading.
    if classify_pattern_point(pt) != "curve_anchor":
        return 0.0, 0.0

    # Find the nearest preceding and following Grade Points.
    prev_idx = None
    next_idx = None

    for step in range(1, n):
        candidate = (idx - step) % n
        if is_valid_grading_point(pts[candidate]):
            prev_idx = candidate
            break

    for step in range(1, n):
        candidate = (idx + step) % n
        if is_valid_grading_point(pts[candidate]):
            next_idx = candidate
            break

    if prev_idx is None and next_idx is None:
        return 0.0, 0.0

    def anchor_delta(anchor_index):
        gd = ensure_point_grading(pts[anchor_index], ss)
        pair = gd.get(sz)
        if isinstance(pair, (list, tuple)) and len(pair) >= 2:
            return float(pair[0]), float(pair[1])
        return 0.0, 0.0

    if prev_idx is None:
        return anchor_delta(next_idx)
    if next_idx is None:
        return anchor_delta(prev_idx)

    prev_delta = anchor_delta(prev_idx)
    next_delta = anchor_delta(next_idx)

    # Local-Frame Chord & Normal Preservation so curve grading lines never break or flatten
    p0_x, p0_y = float(pts[prev_idx].x), float(pts[prev_idx].y)
    p1_x, p1_y = float(pts[next_idx].x), float(pts[next_idx].y)
    vx, vy = p1_x - p0_x, p1_y - p0_y
    base_chord = math.hypot(vx, vy)

    np0_x, np0_y = p0_x + prev_delta[0], p0_y + prev_delta[1]
    np1_x, np1_y = p1_x + next_delta[0], p1_y + next_delta[1]
    nvx, nvy = np1_x - np0_x, np1_y - np0_y
    new_chord = math.hypot(nvx, nvy)

    if base_chord > 1e-6 and new_chord > 1e-6:
        ux, uy = vx / base_chord, vy / base_chord
        nx, ny = -uy, ux
        nux, nuy = nvx / new_chord, nvy / new_chord
        nnx, nny = -nuy, nux
        scale_ratio = new_chord / base_chord

        mx, my = float(pt.x), float(pt.y)
        rel_x, rel_y = mx - p0_x, my - p0_y
        t_chord = (rel_x * ux + rel_y * uy) / base_chord
        h_norm = (rel_x * nx + rel_y * ny)

        new_mx = np0_x + (t_chord * new_chord) * nux + (h_norm * scale_ratio) * nnx
        new_my = np0_y + (t_chord * new_chord) * nuy + (h_norm * scale_ratio) * nny
        return (new_mx - mx, new_my - my)

    # Degenerate zero-chord fallback
    total = 0.0
    partial = 0.0
    cursor = prev_idx
    reached_target = False
    for _ in range(n):
        following = (cursor + 1) % n
        segment = _spd_point_distance(pts[cursor], pts[following])
        total += segment
        if following == idx:
            partial = total
            reached_target = True
        if following == next_idx:
            break
        cursor = following

    if not reached_target or total <= 1e-12:
        span = (next_idx - prev_idx) % n
        offset = (idx - prev_idx) % n
        ratio = (offset / span) if span else 0.0
    else:
        ratio = max(0.0, min(1.0, partial / total))

    return (
        prev_delta[0] + (next_delta[0] - prev_delta[0]) * ratio,
        prev_delta[1] + (next_delta[1] - prev_delta[1]) * ratio
    )


def _contour_delta_at(piece, local_xy, sz, ss):
    """Grading delta at the contour position nearest to local_xy: linear interpolation of the
    two end-point deltas of the nearest contour edge (ENGINEERING INTERPRETATION)."""
    pts = list(getattr(piece, "points", []))
    n = len(pts)
    if n < 2:
        return 0.0, 0.0, 1e18
    best = None
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        dx, dy = b.x - a.x, b.y - a.y
        l2 = dx * dx + dy * dy
        t = 0.0 if l2 < 1e-12 else max(0.0, min(1.0, ((local_xy[0] - a.x) * dx + (local_xy[1] - a.y) * dy) / l2))
        d = math.hypot(local_xy[0] - (a.x + t * dx), local_xy[1] - (a.y + t * dy))
        if best is None or d < best[0]:
            best = (d, i, t)
    d, i, t = best
    da = compute_effective_point_delta(piece, i, sz, ss)
    db = compute_effective_point_delta(piece, (i + 1) % n, sz, ss)
    return da[0] + (db[0] - da[0]) * t, da[1] + (db[1] - da[1]) * t, d


def graded_internal_geometry(piece, sz: str, ss: dict) -> dict:
    """Notches and internal lines of one size. Notches move with the interpolated delta of
    their edge position; internal-line end points move with the delta of the nearest contour
    position. Used by "Grade Notches & Internals" (ENGINEERING INTERPRETATION)."""
    out = {"notches": [], "lines": []}
    for nt in getattr(piece, "notches", []) or []:
        dx, dy, _ = _contour_delta_at(piece, (nt.x, nt.y), sz, ss)
        out["notches"].append((nt.x + dx, nt.y + dy, float(getattr(nt, "angle_deg", 0.0) or 0.0), float(getattr(nt, "depth_mm", 6.0) or 6.0)))
    for il in getattr(piece, "internal_lines", []) or []:
        d1x, d1y, _ = _contour_delta_at(piece, (il.x1, il.y1), sz, ss)
        d2x, d2y, _ = _contour_delta_at(piece, (il.x2, il.y2), sz, ss)
        out["lines"].append((il.x1 + d1x, il.y1 + d1y, il.x2 + d2x, il.y2 + d2y))
    return out


def ensure_unique_piece_ids(project):
    """Ensure every PatternPiece in project has a strictly unique ID so Original & Duplicate/Copy pieces never collide."""
    seen = set()
    for idx, pc in enumerate(getattr(project, "pieces", list())):
        pid = getattr(pc, "id", None)
        if not pid or pid in seen:
            base = pid or f"piece_{idx}"
            suffix = 1
            new_pid = f"{base}_dup{suffix}"
            while new_pid in seen:
                suffix += 1
                new_pid = f"{base}_dup{suffix}"
            pc.id = new_pid
        seen.add(pc.id)

def render_nested_graded_outlines(canvas, project):
    ensure_unique_piece_ids(project)
    from canvas.cad_canvas import PieceGraphicsItem

    for it in list(getattr(canvas, "_x9_nest_items", list())):
        try:
            if it.scene():
                it.scene().removeItem(it)
        except Exception:
            pass
    canvas._x9_nest_items = list()

    piece_gfx_map = dict()
    for it in canvas.scene.items():
        if isinstance(it, PieceGraphicsItem):
            piece_gfx_map[it.piece.id] = it

    ss = ensure_size_set(project)
    sizes, base_sz, colors = ss["sizes"], ss["base_size"], ss["colors"]
    vis_map = ss.get("visible_sizes", dict())

    # Draw Grading Grid overlay if toggled ON
    if ss.get("show_grid", False):
        grid_pen = QPen(QColor("#94A3B8"), 0.6, Qt.PenStyle.DotLine)
        grid_pen.setCosmetic(True)
        for gx in range(-1000, 3000, 50):
            gl1 = canvas.scene.addLine(gx, -1000, gx, 2500, grid_pen)
            gl1.setZValue(5)
            canvas._x9_nest_items.append(gl1)
        for gy in range(-1000, 2500, 50):
            gl2 = canvas.scene.addLine(-1000, gy, 3000, gy, grid_pen)
            gl2.setZValue(5)
            canvas._x9_nest_items.append(gl2)

    # Multi-piece selection map: piece.id -> set of selected point indices
    multi_sel = getattr(canvas, "_x9_multi_sel", None)
    if not isinstance(multi_sel, dict):
        multi_sel = dict()
        cur_pid = getattr(canvas, "selected_piece_id", None)
        if cur_pid and getattr(canvas, "selected_pts", None):
            multi_sel[cur_pid] = set(canvas.selected_pts)

    for piece in getattr(project, "pieces", list()):
        parent_it = piece_gfx_map.get(piece.id)
        if not parent_it:
            continue
        # Visually distinguish Grading Points (Square) vs Curve Points (Circle)
        for vi_m, pt_m in enumerate(piece.points):
            m_path = QPainterPath()
            if is_valid_grading_point(pt_m):
                # Removed unselected green square box: '*' star alone represents Grade Point
                m_pen = QPen(QColor("#0F766E"), 1.3)
            else:
                # Outer ring removed: inner '.' Curve Point dot & '*' Grade Point star handle rendering
                m_pen = QPen(QColor("#2563EB"), 1.3)
            m_pen.setCosmetic(True)
            m_it = QGraphicsPathItem(m_path, parent_it)
            m_it.setPen(m_pen)
            m_it.setPos(pt_m.x, pt_m.y)
            m_it.setZValue(9990)
            canvas._x9_nest_items.append(m_it)

        p_sel = multi_sel.get(piece.id, set())
        for idx in p_sel:
            if 0 <= idx < len(piece.points):
                pt = piece.points[idx]
                cpath = QPainterPath()
                cpath.moveTo(-6.0, 0.0); cpath.lineTo(6.0, 0.0)
                cpath.moveTo(0.0, -6.0); cpath.lineTo(0.0, 6.0)
                cpen = QPen(QColor("#16A34A"), 2.2)
                cpen.setCosmetic(True)
                cr = QGraphicsPathItem(cpath, parent_it)
                cr.setPen(cpen)
                cr.setPos(pt.x, pt.y)
                cr.setZValue(9996)
                canvas._x9_nest_items.append(cr)

    if not ss.get("visible", True):
        return

    for piece in getattr(project, "pieces", list()):
        parent_it = piece_gfx_map.get(piece.id)
        if not parent_it:
            continue
        pts = list(piece.points)
        n = len(pts)
        if n < 3:
            continue

        temp_shift = getattr(piece, "_x9_temp_align_shift", None) or dict()
        for sz in sizes:
            if sz == base_sz or not vis_map.get(sz, True):
                continue
            has_delta = False
            g_pts = list()
            # 2026-12 stage 2: Temporary Alignment shift is applied to the displayed nest only
            # (it was stored on the piece but never drawn).
            sh_x, sh_y = temp_shift.get(sz, (0.0, 0.0)) if isinstance(temp_shift, dict) else (0.0, 0.0)
            for vi_pt, pt in enumerate(pts):
                dx, dy = compute_effective_point_delta(piece, vi_pt, sz, ss)
                if abs(dx) > 1e-4 or abs(dy) > 1e-4:
                    has_delta = True
                g_pts.append((pt, dx + sh_x, dy + sh_y))
            if not has_delta:
                continue

            path = QPainterPath()
            p0, dx0, dy0 = next(iter(g_pts))
            path.moveTo(p0.x + dx0, p0.y + dy0)
            for i in range(n):
                a, dxa, dya = g_pts[i]
                b, dxb, dyb = g_pts[(i + 1) % n]
                c1x, c1y = getattr(a, "ctrl_x", None), getattr(a, "ctrl_y", None)
                if c1x is not None and c1y is not None:
                    raw_c2x, raw_c2y = getattr(a, "ctrl2_x", None), getattr(a, "ctrl2_y", None)
                    if raw_c2x is not None and raw_c2y is not None:
                        c2x, c2y = float(raw_c2x), float(raw_c2y)
                    else:
                        qx, qy = float(c1x), float(c1y)
                        c2x = b.x + (2.0 / 3.0) * (qx - b.x)
                        c2y = b.y + (2.0 / 3.0) * (qy - b.y)
                        c1x = a.x + (2.0 / 3.0) * (qx - a.x)
                        c1y = a.y + (2.0 / 3.0) * (qy - a.y)
                    path.cubicTo(
                        QPointF(float(c1x) + ((2.0 / 3.0) * dxa + (1.0 / 3.0) * dxb), float(c1y) + ((2.0 / 3.0) * dya + (1.0 / 3.0) * dyb)),
                        QPointF(c2x + ((1.0 / 3.0) * dxa + (2.0 / 3.0) * dxb), c2y + ((1.0 / 3.0) * dya + (2.0 / 3.0) * dyb)),
                        QPointF(b.x + dxb, b.y + dyb)
                    )
                else:
                    path.lineTo(b.x + dxb, b.y + dyb)
            path.closeSubpath()

            pen = QPen(QColor(colors.get(sz, "#1D4ED8")), 1.35)
            pen.setCosmetic(True)
            nest_item = QGraphicsPathItem(path, parent_it)
            nest_item.setPen(pen)
            nest_item.setZValue(60)
            canvas._x9_nest_items.append(nest_item)

            # 2026-12 stage 2: "Grade Notches & Internals" - draw notches and internal lines
            # of this size when the piece has the option switched on.
            if getattr(piece, "_x9_grade_internals", False):
                g_int = graded_internal_geometry(piece, sz, ss)
                ipath = QPainterPath()
                for (nx, ny, ang, depth) in g_int["notches"]:
                    nx += sh_x; ny += sh_y
                    rad = math.radians(ang)
                    ipath.moveTo(nx, ny)
                    ipath.lineTo(nx + math.cos(rad) * depth, ny + math.sin(rad) * depth)
                    ipath.addEllipse(QPointF(nx, ny), 1.2, 1.2)
                for (x1, y1, x2, y2) in g_int["lines"]:
                    ipath.moveTo(x1 + sh_x, y1 + sh_y)
                    ipath.lineTo(x2 + sh_x, y2 + sh_y)
                if not ipath.isEmpty():
                    ipen = QPen(QColor(colors.get(sz, "#1D4ED8")), 1.1, Qt.PenStyle.DashLine)
                    ipen.setCosmetic(True)
                    int_item = QGraphicsPathItem(ipath, parent_it)
                    int_item.setPen(ipen)
                    int_item.setZValue(61)
                    canvas._x9_nest_items.append(int_item)

class EditSizeSetDialog(QDialog):
    def __init__(self, parent, project):
        super().__init__(parent)
        self.setWindowTitle("Create Style Size")
        self.resize(480, 400)
        self.project = project
        self.ss = copy.deepcopy(ensure_size_set(project))
        lay = QVBoxLayout(self)

        gen_row = QHBoxLayout()
        gen_row.addWidget(QLabel("Size list:"))
        self.gen_edit = QLineEdit(" ".join(self.ss["sizes"]))
        self.gen_edit.setPlaceholderText("e.g. 2+3 3+4 4+5 5+6 6+7")
        btn_gen = QPushButton("Generate")
        btn_gen.clicked.connect(self._on_generate)
        gen_row.addWidget(self.gen_edit, 1)
        gen_row.addWidget(btn_gen)
        lay.addLayout(gen_row)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Size name", "Color", "Base size"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.cellDoubleClicked.connect(lambda r, c: self._set_base() if c == 2 else (self._pick_color() if c == 1 else None))
        lay.addWidget(self.table)

        act_row = QHBoxLayout()
        for txt, fn in [("Add size", self._add_size), ("Delete size", self._del_size), ("Set Base Size", self._set_base), ("Change Color", self._pick_color)]:
            b = QPushButton(txt); b.clicked.connect(fn); act_row.addWidget(b)
        lay.addLayout(act_row)

        bot = QHBoxLayout()
        btn_ok = QPushButton("Accept")
        btn_cancel = QPushButton("Cancel")
        btn_ok.clicked.connect(self._on_accept)
        btn_cancel.clicked.connect(self.reject)
        bot.addStretch(); bot.addWidget(btn_ok); bot.addWidget(btn_cancel)
        lay.addLayout(bot)
        self._refresh_table()

    def _refresh_table(self):
        sizes, base, colors = self.ss["sizes"], self.ss["base_size"], self.ss["colors"]
        self.table.setRowCount(len(sizes))
        for r, sz in enumerate(sizes):
            self.table.setItem(r, 0, QTableWidgetItem(sz))
            c_hex = colors.get(sz, GEMINI_X9_COLORS.get(sz.strip().upper(), FALLBACK_PALETTE[r % len(FALLBACK_PALETTE)]))
            it_col = QTableWidgetItem("")
            it_col.setBackground(QBrush(QColor(c_hex)))
            it_col.setFlags(it_col.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(r, 1, it_col)
            it_base = QTableWidgetItem("*" if sz == base else "")
            it_base.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            it_base.setFlags(it_base.flags() & ~Qt.ItemFlag.ItemIsEditable)
            self.table.setItem(r, 2, it_base)

    def _on_generate(self):
        raw_txt = self.gen_edit.text().strip()
        if not raw_txt:
            QMessageBox.warning(self, "Invalid Size List", "Please enter at least 2 size labels (e.g. 2+3 3+4 4+5 5+6 6+7).")
            return
        tokens = [t.strip() for t in re.split(r'[\s,;]+', raw_txt) if t.strip()]
        seen = set()
        unique_sizes = list()
        for tok in tokens:
            if not re.match(r'^[A-Za-z0-9.+_-]+$', tok):
                QMessageBox.warning(self, "Invalid Size Label", f"Invalid characters in size label: '{tok}'")
                return
            if tok not in seen:
                seen.add(tok)
                unique_sizes.append(tok)
        if len(unique_sizes) < 2:
            QMessageBox.warning(self, "Invalid Size List", "Enter at least 2 unique sizes separated by spaces or commas.")
            return
        self.ss["sizes"] = unique_sizes
        if self.ss["base_size"] not in unique_sizes:
            self.ss["base_size"] = unique_sizes[len(unique_sizes) // 2]
        defaults_map = get_unique_default_size_colors(unique_sizes)
        for sz in unique_sizes:
            if sz not in self.ss["colors"]:
                self.ss["colors"][sz] = defaults_map[sz]
        self._refresh_table()

    def _add_size(self):
        ns = f"SZ{len(self.ss['sizes'])+1}"
        self.ss["sizes"].append(ns)
        used = {c.lower() for c in self.ss["colors"].values()}
        self.ss["colors"][ns] = _generate_distinct_hex_color(len(self.ss["sizes"]) - 1, used)
        self._refresh_table()

    def _del_size(self):
        row = self.table.currentRow()
        if row >= 0 and len(self.ss["sizes"]) > 1:
            sz = self.ss["sizes"].pop(row)
            if self.ss["base_size"] == sz:
                self.ss["base_size"] = next(iter(self.ss["sizes"]))
            self._refresh_table()

    def _set_base(self):
        row = self.table.currentRow()
        if 0 <= row < len(self.ss["sizes"]):
            self.ss["base_size"] = self.ss["sizes"][row]
            self._refresh_table()

    def _pick_color(self):
        row = self.table.currentRow()
        if 0 <= row < len(self.ss["sizes"]):
            sz = self.ss["sizes"][row]
            col = QColorDialog.getColor(QColor(self.ss["colors"].get(sz, "#1D4ED8")), self)
            if col.isValid():
                self.ss["colors"][sz] = col.name()
                self._refresh_table()

    def _on_accept(self):
        new_sizes, new_colors = list(), dict()
        old_base, new_base = self.ss["base_size"], self.ss["base_size"]
        for r in range(self.table.rowCount()):
            txt = self.table.item(r, 0).text().strip() or f"SZ{r+1}"
            old_sz = self.ss["sizes"][r]
            new_sizes.append(txt)
            new_colors[txt] = self.ss["colors"].get(old_sz, FALLBACK_PALETTE[r % len(FALLBACK_PALETTE)])
            if old_sz == old_base:
                new_base = txt
        if new_base not in new_sizes:
            new_base = next(iter(new_sizes))
        self.project.x9_size_set = {
            "sizes": new_sizes,
            "base_size": new_base,
            "colors": new_colors,
            "visible_sizes": {sz: True for sz in new_sizes},
            "visible": True,
        }
        for p in getattr(self.project, "pieces", list()):
            for pt in p.points:
                ensure_point_grading(pt, self.project.x9_size_set)
        self.accept()

class GeminiX9GradingPropertiesDock(QDockWidget):
    def __init__(self, main_win, on_changed_cb, on_toggle_table_cb):
        super().__init__("Grading", main_win)
        self.mw = main_win
        self.on_changed_cb = on_changed_cb
        self.on_toggle_table_cb = on_toggle_table_cb
        self._syncing = False
        self.setFeatures(QDockWidget.DockWidgetFeature.NoDockWidgetFeatures)
        self.setMinimumWidth(260)

        root = QWidget()
        lay = QVBoxLayout(root)
        lay.setContentsMargins(8, 8, 8, 8)
        lay.setSpacing(6)

        gb_pt = QGroupBox("Point name")
        v_pt = QVBoxLayout(gb_pt)
        h_pt = QHBoxLayout()
        self.pt_name_edit = QLineEdit("None")
        btn_set_pt = QPushButton("Set")
        btn_set_pt.clicked.connect(self._rename_point)
        h_pt.addWidget(self.pt_name_edit)
        h_pt.addWidget(btn_set_pt)
        v_pt.addLayout(h_pt)
        lay.addWidget(gb_pt)

        gb_xy = QGroupBox("XY grading")
        v_xy = QVBoxLayout(gb_xy)
        v_xy.addWidget(QLabel("Horizontal:"))
        self.rb_hx_tbl = QRadioButton("by table"); self.rb_hx_tbl.setChecked(True)
        self.rb_hx_drv = QRadioButton("derived by formula")
        v_xy.addWidget(self.rb_hx_tbl); v_xy.addWidget(self.rb_hx_drv)
        v_xy.addSpacing(2)
        v_xy.addWidget(QLabel("Vertical:"))
        self.rb_vy_tbl = QRadioButton("by table"); self.rb_vy_tbl.setChecked(True)
        self.rb_vy_drv = QRadioButton("derived by formula")
        v_xy.addWidget(self.rb_vy_tbl); v_xy.addWidget(self.rb_vy_drv)
        lay.addWidget(gb_xy)

        gb_sz = QGroupBox("Grade — Sizes, Color & Base Size")
        v_sz = QVBoxLayout(gb_sz)
        self.size_list = QListWidget()
        self.size_list.itemClicked.connect(self._on_size_single_clicked)
        self.size_list.itemChanged.connect(self._on_size_item_changed)
        self.size_list.itemDoubleClicked.connect(self._on_size_dbl_click)
        v_sz.addWidget(self.size_list)

        btn_row1 = QHBoxLayout()
        btn_all = QPushButton('Show All')
        btn_only = QPushButton('Show Selected Only')
        btn_only.clicked.connect(self._show_selected_size_only)
        btn_base = QPushButton("Set Base Size")
        btn_color = QPushButton("Set Color")
        btn_all.clicked.connect(self._show_all_sizes)
        btn_base.clicked.connect(self._set_selected_as_base)
        btn_color.clicked.connect(self._set_selected_size_color)
        btn_row1.addWidget(btn_all)
        btn_row1.addWidget(btn_only)
        btn_row1.addWidget(btn_base)
        btn_row1.addWidget(btn_color)
        btn_def_col = QPushButton("Default Colors")
        btn_def_col.setToolTip("Restore unique default colours for all sizes")
        btn_def_col.clicked.connect(self._restore_default_size_colors)
        btn_row1.addWidget(btn_def_col)
        v_sz.addLayout(btn_row1)

        btn_row2 = QHBoxLayout()
        btn_edit_ss = QPushButton("Create Style Size")
        btn_tbl_toggle = QPushButton("Show / Hide Table")
        btn_edit_ss.clicked.connect(self._open_size_set_dlg)
        btn_tbl_toggle.clicked.connect(self.on_toggle_table_cb)
        btn_ext = QPushButton("Extract Size Pattern")
        btn_ext.clicked.connect(self._extract_sz_pc)
        btn_row2.addWidget(btn_edit_ss); btn_row2.addWidget(btn_ext); btn_row2.addWidget(btn_tbl_toggle)
        v_sz.addLayout(btn_row2)
        from PySide6.QtWidgets import QCheckBox
        self.chk_1sz = QCheckBox("Modify One Size Only (Lock Others)")
        self.chk_1sz.toggled.connect(lambda c: setattr(self.mw, "_x9_modify_one_size", (self.size_list.currentItem().data(Qt.ItemDataRole.UserRole) if (c and self.size_list.currentItem()) else None)))
        v_sz.addWidget(self.chk_1sz)

        lay.addWidget(gb_sz, 1)
        self.setWidget(root)

    def refresh_panel(self):
        if hasattr(self, "mw") and getattr(self.mw, "project", None) is not None:
            self.project = self.mw.project
        self._syncing = True
        ss = ensure_size_set(self.mw.project)
        sizes, base_sz, colors = ss["sizes"], ss["base_size"], ss["colors"]
        vis_map = ss.get("visible_sizes", dict())

        p = getattr(self.mw, "selected_piece", None)
        multi = getattr(self.mw.canvas, "_x9_multi_sel", dict())
        if p and isinstance(multi, dict) and p.id in multi and multi[p.id]:
            sel = sorted(list(multi[p.id]))
        else:
            sel = sorted(list(getattr(self.mw.canvas, "selected_pts", set())))
        if p and sel:
            pi = next(iter(sel))
            if 0 <= pi < len(p.points):
                custom_lbl = getattr(p.points[pi], "grade_name", "") or f"{p.code}-P{pi+1}"
                self.pt_name_edit.setText(custom_lbl)
        else:
            self.pt_name_edit.setText("None")

        self.size_list.clear()
        for sz in sizes:
            is_base = (sz == base_sz)
            label = f"{sz}   [BASE]" if is_base else sz
            it = QListWidgetItem(label)
            it.setData(Qt.ItemDataRole.UserRole, sz)
            it.setFlags(it.flags() | Qt.ItemFlag.ItemIsUserCheckable | Qt.ItemFlag.ItemIsSelectable | Qt.ItemFlag.ItemIsEnabled)
            it.setCheckState(Qt.CheckState.Checked if vis_map.get(sz, True) else Qt.CheckState.Unchecked)
            c_hex = colors.get(sz, "#1D4ED8")
            it.setForeground(QBrush(QColor(c_hex)))
            f = it.font(); f.setBold(is_base); it.setFont(f)
            if is_base:
                it.setBackground(QBrush(QColor("#FEF08A")))
            self.size_list.addItem(it)
        self._syncing = False

    def _rename_point(self):
        p = getattr(self.mw, "selected_piece", None)
        multi = getattr(self.mw.canvas, "_x9_multi_sel", dict())
        if p and isinstance(multi, dict) and p.id in multi and multi[p.id]:
            sel = sorted(list(multi[p.id]))
        else:
            sel = sorted(list(getattr(self.mw.canvas, "selected_pts", set())))
        if p and sel:
            pi = next(iter(sel))
            if 0 <= pi < len(p.points):
                p.points[pi].grade_name = self.pt_name_edit.text().strip()
                self.on_changed_cb()

    def _on_size_item_changed(self, item: QListWidgetItem):
        if self._syncing:
            return
        ss = ensure_size_set(self.mw.project)
        sz = item.data(Qt.ItemDataRole.UserRole)
        ss["visible_sizes"][sz] = (item.checkState() == Qt.CheckState.Checked)
        if item.checkState() == Qt.CheckState.Checked:
            ss["visible"] = True
        self.mw.canvas.render_project(self.mw.project)

    def _show_selected_size_only(self):
        it = self.size_list.currentItem()
        if not it: return
        t = it.data(Qt.ItemDataRole.UserRole)
        ss = ensure_size_set(self.mw.project)
        ss['visible'] = True
        for sz in ss['sizes']: ss['visible_sizes'][sz] = (sz == t or sz == ss['base_size'])
        self.refresh_panel(); self.mw.canvas.render_project(self.mw.project)

    def _extract_sz_pc(self):
        import copy, uuid
        from models.project import PatternPiece, PatternPoint
        it = self.size_list.currentItem()
        ss = ensure_size_set(self.mw.project)
        tsz = it.data(Qt.ItemDataRole.UserRole) if it else ss["base_size"]
        p = getattr(self.mw, "selected_piece", None) or next(iter(getattr(self.mw.project, "pieces", list())), None)
        if not p or len(p.points) < 3: return
        n = len(p.points)
        deltas = [compute_effective_point_delta(p, i, tsz, ss) for i in range(n)]
        npts = []
        for idx, pt in enumerate(p.points):
            dx1, dy1 = deltas[idx]
            dx2, dy2 = deltas[(idx + 1) % n]
            np = PatternPoint(round(pt.x + dx1, 4), round(pt.y + dy1, 4), pt.point_type, pt.is_grade_point)
            c1x, c1y = getattr(pt, "ctrl_x", None), getattr(pt, "ctrl_y", None)
            c2x, c2y = getattr(pt, "ctrl2_x", None), getattr(pt, "ctrl2_y", None)
            if c1x is not None and c1y is not None:
                w2 = (1.0 / 3.0) if (c2x is not None and c2y is not None) else 0.5
                w1 = 1.0 - w2
                np.ctrl_x = round(float(c1x) + w1 * dx1 + w2 * dx2, 4)
                np.ctrl_y = round(float(c1y) + w1 * dy1 + w2 * dy2, 4)
            if c2x is not None and c2y is not None and hasattr(np, "ctrl2_x"):
                np.ctrl2_x = round(float(c2x) + (1.0 / 3.0) * dx1 + (2.0 / 3.0) * dx2, 4)
                np.ctrl2_y = round(float(c2y) + (1.0 / 3.0) * dy1 + (2.0 / 3.0) * dy2, 4)
            npts.append(np)
        xs = [pt.x for pt in npts]; ys = [pt.y for pt in npts]
        px0, py0 = p.position if isinstance(p.position, (tuple, list)) else (0.0, 0.0)
        self.mw.undo_stack.push_state(f"Extract Size {tsz}", self.mw.project)
        new_pc = PatternPiece(
            id=f"sz_{uuid.uuid4().hex[:6]}",
            name=f"{p.name} [{tsz}]",
            code=f"{p.code}-{tsz}",
            points=npts,
            position=(round(float(px0) + (max(xs) - min(xs)) + 80.0, 2), round(float(py0), 2)),
            grainline=copy.deepcopy(getattr(p, "grainline", ((min(xs)+20.0, (min(ys)+max(ys))/2.0), (max(xs)-20.0, (min(ys)+max(ys))/2.0)))),
            notches=copy.deepcopy(getattr(p, "notches", [])),
            drill_holes=copy.deepcopy(getattr(p, "drill_holes", [])),
            internal_lines=copy.deepcopy(getattr(p, "internal_lines", [])),
            seam_allowance_mm=float(getattr(p, "seam_allowance_mm", 0.0)),
        )
        self.mw.project.pieces.append(new_pc)
        self.mw.canvas.render_project(self.mw.project)

    def _on_size_single_clicked(self, it):
        if self._syncing or not it: return
        t = it.data(Qt.ItemDataRole.UserRole)
        ss = ensure_size_set(self.mw.project)
        ss['visible'] = True
        for sz in ss['sizes']: ss['visible_sizes'][sz] = (sz == t or sz == ss['base_size'])
        self.refresh_panel()
        for idx in range(self.size_list.count()):
            x = self.size_list.item(idx)
            if x and x.data(Qt.ItemDataRole.UserRole) == t: self.size_list.setCurrentItem(x); break
        self.mw.canvas.render_project(self.mw.project)

    def _show_all_sizes(self):
        ss = ensure_size_set(self.mw.project)
        ss["visible"] = True
        for sz in ss["sizes"]:
            ss["visible_sizes"][sz] = True
        self.refresh_panel()
        self.mw.canvas.render_project(self.mw.project)

    def _set_selected_as_base(self):
        it = self.size_list.currentItem()
        if not it:
            return
        sz = it.data(Qt.ItemDataRole.UserRole)
        ss = ensure_size_set(self.mw.project)
        ss["base_size"] = sz
        for p in getattr(self.mw.project, "pieces", list()):
            for pt in p.points:
                ensure_point_grading(pt, ss)
        self.refresh_panel()
        self.on_changed_cb()
        self.mw.canvas.render_project(self.mw.project)

    def _restore_default_size_colors(self):
        ss = ensure_size_set(self.mw.project)
        ss["colors"] = get_unique_default_size_colors(ss["sizes"])
        self.refresh_panel()
        self.on_changed_cb()
        self.mw.canvas.render_project(self.mw.project)

    def _set_selected_size_color(self):
        it = self.size_list.currentItem()
        if not it:
            QMessageBox.information(self.mw, "Set Color", "Select a size in the list first.")
            return
        sz = it.data(Qt.ItemDataRole.UserRole)
        ss = ensure_size_set(self.mw.project)
        col = QColorDialog.getColor(QColor(ss["colors"].get(sz, "#1D4ED8")), self.mw, f"Select Color for {sz}")
        if col.isValid():
            ss["colors"][sz] = col.name()
            self.refresh_panel()
            self.on_changed_cb()
            self.mw.canvas.render_project(self.mw.project)

    def _on_size_dbl_click(self, item: QListWidgetItem):
        self._set_selected_as_base()

    def _open_size_set_dlg(self):
        if EditSizeSetDialog(self.mw, self.mw.project).exec() == QDialog.DialogCode.Accepted:
            self.refresh_panel()
            self.on_changed_cb()
            self.mw.canvas.render_project(self.mw.project)

class GeminiX9GradingTableDock(QDockWidget):
    """Docked Gemini CAD X9 Grading Table positioned ABOVE Right-Side Grading Properties Panel"""
    def __init__(self, main_win, on_table_updated_cb):
        super().__init__("Edit grading table", main_win)
        self.mw = main_win
        self.on_table_updated_cb = on_table_updated_cb
        self.clipboard_grade = None
        self._updating_ui = False
        self._dirty_x = False
        self._dirty_y = False
        self.setFeatures(QDockWidget.DockWidgetFeature.DockWidgetClosable | QDockWidget.DockWidgetFeature.DockWidgetFloatable); self.setAllowedAreas(Qt.DockWidgetArea.NoDockWidgetArea); self.setFloating(True); self.setFixedSize(365, 255)
        self.setMaximumSize(375, 265)

        root = QWidget()
        lay = QVBoxLayout(root)
        lay.setContentsMargins(6, 4, 6, 4)
        lay.setSpacing(4)

        icon_bar = QHBoxLayout()
        icon_bar.setSpacing(2)
        tools = [
            ("Copy", "Copy point grading", self._copy_point),
            ("Paste", "Paste point grading", self._paste_point),
            ("Copy X", "Copy X grading only", lambda: self._paste_axis(0)),
            ("Copy Y", "Copy Y grading only", lambda: self._paste_axis(1)),
            ("Sym X", "Symmetrize X grading (-dX)", lambda: self._symmetrize(-1.0, 1.0)),
            ("Sym Y", "Symmetrize Y grading (-dY)", lambda: self._symmetrize(1.0, -1.0)),
            ("Sym XY", "Symmetrize XY grading (-dX, -dY)", lambda: self._symmetrize(-1.0, -1.0)),
            ("Linear", "Linearize grading across sizes", self._linearize),
            ("Cancel Pt", "Cancel grading on selected point(s)", self._cancel_selected_pts),
        ]
        for label, tip, fn in tools:
            b = QPushButton(label)
            b.setToolTip(tip)
            b.setStyleSheet("padding: 2px 4px; font-size: 10px;")
            b.clicked.connect(fn)
            icon_bar.addWidget(b)
        lay.addLayout(icon_bar)

        mode_row = QHBoxLayout()
        self.rb_normal = QRadioButton("Normal")
        self.rb_rotate = QRadioButton("Rotate")
        self.rb_normal.setChecked(True)
        mode_row.addWidget(self.rb_normal)
        mode_row.addWidget(self.rb_rotate)
        mode_row.addSpacing(8)
        mode_row.addWidget(QLabel("Angle:"))
        self.angle_spin = QDoubleSpinBox()
        self.angle_spin.setRange(-360.0, 360.0); self.angle_spin.setDecimals(1); self.angle_spin.setValue(0.0)
        mode_row.addWidget(self.angle_spin)
        mode_row.addStretch()
        lay.addLayout(mode_row)

        self.table = QTableWidget(0, 7)
        self.table.setHorizontalHeaderLabels(["Size", "dX", "dY", "dl", "X step", "Y step", "dist"])
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(20)
        hdr = self.table.horizontalHeader()
        hdr.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        hdr.sectionClicked.connect(self._on_header_clicked)
        self.table.setStyleSheet("QTableWidget { font-family: 'Segoe UI'; font-size: 10px; gridline-color: #6B7280; }")
        self.table.itemChanged.connect(self._on_cell_edited)
        lay.addWidget(self.table)

        bot_row = QHBoxLayout()
        self.lbl_pt = QLabel("Point: None")
        self.lbl_pt.setStyleSheet("font-weight: bold; color: #111827; font-size: 10px;")
        btn_prev = QPushButton("<<")
        btn_next = QPushButton(">>")
        btn_prev.setFixedWidth(26); btn_next.setFixedWidth(26)
        btn_prev.clicked.connect(lambda: self._step_point(-1))
        btn_next.clicked.connect(lambda: self._step_point(1))
        btn_hide = QPushButton("Hide")
        btn_hide.setStyleSheet("padding: 3px 10px;")
        btn_hide.clicked.connect(self.hide)
        bot_row.addWidget(self.lbl_pt)
        bot_row.addStretch()
        bot_row.addWidget(btn_prev)
        b_u = QPushButton("Undo"); b_r = QPushButton("Redo")
        b_u.clicked.connect(self._trigger_undo)
        b_r.clicked.connect(self._trigger_redo)
        bot_row.addWidget(btn_next); bot_row.addWidget(b_u); bot_row.addWidget(b_r); bot_row.addWidget(btn_hide)
        lay.addLayout(bot_row)

        self.setWidget(root)
        self.refresh_from_selection()

    def _snapshot_grading_only(self) -> dict:
        snap = dict()
        for pc in getattr(self.mw.project, "pieces", list()):
            snap[pc.id] = [
                (copy.deepcopy(getattr(pt, "x9_grade", dict())), copy.deepcopy(getattr(pt, "_x9_assigned_sizes", set())))
                for pt in pc.points
            ]
        return snap

    def _restore_grading_only(self, snap: dict):
        if not isinstance(snap, dict):
            return
        for pc in getattr(self.mw.project, "pieces", list()):
            if pc.id in snap:
                saved_pts = snap[pc.id]
                for idx, pt in enumerate(pc.points):
                    if idx < len(saved_pts):
                        gd_copy, asg_copy = saved_pts.__getitem__(idx)
                        pt.x9_grade = copy.deepcopy(gd_copy)
                        pt._x9_assigned_sizes = copy.deepcopy(asg_copy)

    # 2026-12 stage 2: one history. Table edits used a private grading-only stack while the
    # toolbar / canvas grading actions (Cancel model grading, Rotate, Align, Modify One Size,
    # Auto-Grade, Update Size Indexes) pushed the document undo stack - so Ctrl+Z inside
    # Pattern Grading could not undo those actions and the two histories ran out of order.
    # Every grading change now goes on the document undo stack; Ctrl+Z / Ctrl+Y in grading
    # mode use it. Piece positions cannot change in grading mode and the view is untouched.
    def _push_grading_undo(self, label: str = "Edit Grading"):
        self.mw.undo_stack.push_state(label, self.mw.project)

    def _after_history(self, msg):
        if hasattr(self.mw, "_x9_refresh_all_grading_ui"):
            self.mw._x9_refresh_all_grading_ui()
        else:
            self.mw.canvas.render_project(self.mw.project)
            self.refresh_from_selection()
            self.on_table_updated_cb()
        self.mw.statusBar().showMessage(msg, 3000)

    def _trigger_undo(self):
        if not self.mw.undo_stack.can_undo():
            self.mw.statusBar().showMessage("Nothing to Undo.", 3000)
            return
        self.mw._undo()
        self._after_history("Grading Undo applied (piece position & zoom preserved).")

    def _trigger_redo(self):
        if not self.mw.undo_stack.can_redo():
            self.mw.statusBar().showMessage("Nothing to Redo.", 3000)
            return
        self.mw._redo()
        self._after_history("Grading Redo applied (piece position & zoom preserved).")


    def _step_point(self, delta: int):
        p = getattr(self.mw, "selected_piece", None)
        if not p or not p.points:
            return
        sel = sorted(list(getattr(self.mw.canvas, "selected_pts", set())))
        cur = next(iter(sel)) if sel else 0
        nxt = (cur + delta) % len(p.points)
        self.mw.canvas.selected_pts = {nxt}
        self.mw.canvas.render_project(self.mw.project)
        self.refresh_from_selection()
        self.on_table_updated_cb()

    def _on_header_clicked(self, col: int):
        # Previous clean behavior: clicking X step / Y step / dX / dY header selects all sizes and prompts for value!
        if col not in (1, 2, 4, 5):
            return
        self.table.selectColumn(col)
        col_name = self.table.horizontalHeaderItem(col).text()
        val, ok = QInputDialog.getDouble(
            self.mw,
            f"All Sizes — {col_name}",
            f"Enter {col_name} value ({self.mw.current_unit.value}) for ALL sizes:",
            1.0, -500.0, 500.0, 2
        )
        if not ok:
            return

        if col in (1, 4):
            self._dirty_x = True
        if col in (2, 5):
            self._dirty_y = True

        ss = ensure_size_set(self.mw.project)
        sizes, base_sz = ss["sizes"], ss["base_size"]
        base_idx = sizes.index(base_sz) if base_sz in sizes else 0

        self._updating_ui = True
        for r in range(len(sizes)):
            if r == base_idx:
                continue
            it = self.table.item(r, col)
            if not it:
                continue
            if col in (1, 2):
                sign = -1.0 if r < base_idx else 1.0
                it.setText(f"{sign * abs(val) if val > 0 else val:g}")
            else:
                it.setText(f"{val:g}")

        if col in (4, 5):
            target_d_col = 1 if col == 4 else 2
            # Determine outward normal sign of selected edge relative to pattern bounding box center
            # so Positive (+) step ALWAYS expands larger sizes OUTWARD and contracts smaller sizes INWARD!
            p_cur, s_pts = self._get_target_piece_and_points()
            out_sign = 1.0
            if p_cur and s_pts and p_cur.points:
                if col == 4:
                    xs = [pt.x for pt in p_cur.points]
                    mid_x = 0.5 * (min(xs) + max(xs))
                    sel_x = sum(p_cur.points[i].x for i in s_pts) / len(s_pts)
                    if abs(sel_x - mid_x) > 1.0:
                        out_sign = -1.0 if sel_x < mid_x else 1.0
                else:
                    ys = [pt.y for pt in p_cur.points]
                    mid_y = 0.5 * (min(ys) + max(ys))
                    sel_y = sum(p_cur.points[i].y for i in s_pts) / len(s_pts)
                    if abs(sel_y - mid_y) > 1.0:
                        out_sign = -1.0 if sel_y < mid_y else 1.0

            eff_step = val * out_sign
            for k in range(base_idx + 1, len(sizes)):
                step_offset = k - base_idx
                self.table.item(k, col).setText(f"{eff_step:g}")
                self.table.item(k, target_d_col).setText(f"{step_offset * eff_step:g}")
            for k in range(base_idx - 1, -1, -1):
                step_offset = k - base_idx
                self.table.item(k, col).setText(f"{eff_step:g}")
                self.table.item(k, target_d_col).setText(f"{step_offset * eff_step:g}")

        self._recompute_derived_columns()
        self._updating_ui = False
        self._apply_to_selected_points()

    def _recompute_derived_columns(self):
        ss = ensure_size_set(self.mw.project)
        sizes, base_sz = ss["sizes"], ss["base_size"]
        base_idx = sizes.index(base_sz) if base_sz in sizes else 0
        for k in range(len(sizes)):
            if k == base_idx:
                continue
            dx = float((self.table.item(k, 1).text() or "0").replace("?", "0").replace("?", "0"))
            dy = float((self.table.item(k, 2).text() or "0").replace("?", "0").replace("?", "0"))
            dl = math.hypot(dx, dy)
            if k < base_idx:
                xs = float((self.table.item(k + 1, 1).text() or "0").replace("?", "0").replace("?", "0")) - dx
                ys = float((self.table.item(k + 1, 2).text() or "0").replace("?", "0").replace("?", "0")) - dy
            else:
                xs = dx - float((self.table.item(k - 1, 1).text() or "0").replace("?", "0").replace("?", "0"))
                ys = dy - float((self.table.item(k - 1, 2).text() or "0").replace("?", "0").replace("?", "0"))
            dist = math.hypot(xs, ys)
            self.table.item(k, 3).setText(f"{dl:.2f}".rstrip("0").rstrip(".") or "0")
            self.table.item(k, 4).setText(f"{xs:g}")
            self.table.item(k, 5).setText(f"{ys:g}")
            self.table.item(k, 6).setText(f"{dist:.2f}".rstrip("0").rstrip(".") or "0")

    def _get_target_piece_and_points(self):
        ensure_unique_piece_ids(self.mw.project)
        p = getattr(self.mw, "selected_piece", None)
        if not p or not getattr(p, "points", None):
            return None, list()
        valid_idxs = [i for i, pt in enumerate(p.points) if is_valid_grading_point(pt)]
        multi = getattr(self.mw.canvas, "_x9_multi_sel", dict())
        if isinstance(multi, dict) and p.id in multi and multi[p.id]:
            sel = sorted([i for i in multi[p.id] if i in valid_idxs])
        else:
            sel = sorted([i for i in getattr(self.mw.canvas, "selected_pts", set()) if i in valid_idxs])
        return p, sel


    def refresh_from_selection(self):
        self._updating_ui = True
        self._dirty_x = False
        self._dirty_y = False
        unit = self.mw.current_unit
        self.setWindowTitle(f"Edit grading table - {unit.value}")
        ss = ensure_size_set(self.mw.project)
        sizes, base_sz, colors = ss["sizes"], ss["base_size"], ss["colors"]
        base_idx = sizes.index(base_sz) if base_sz in sizes else 0

        p, sel_pts = self._get_target_piece_and_points()
        if not p or not sel_pts:
            self.lbl_pt.setText("Point: None")
            self._updating_ui = False
            return

        if len(sel_pts) == 1:
            pi = next(iter(sel_pts))
            custom_lbl = getattr(p.points[pi], "grade_name", "") or f"{p.code}-P{pi+1}"
            self.lbl_pt.setText(f"Point: {custom_lbl}")
        else:
            self.lbl_pt.setText(f"Selected: {len(sel_pts)} pts")

        ref_pt = p.points[next(iter(sel_pts))]
        gd = ensure_point_grading(ref_pt, ss)

        self.table.setRowCount(len(sizes))
        self.table.verticalHeader().setDefaultSectionSize(20)
        dx_vals = [from_mm(gd[sz].__getitem__(0), unit) for sz in sizes]
        dy_vals = [from_mm(gd[sz].__getitem__(1), unit) for sz in sizes]

        for r, sz in enumerate(sizes):
            is_base = (sz == base_sz)
            dx, dy = dx_vals[r], dy_vals[r]
            dl = math.hypot(dx, dy)
            if is_base:
                xs, ys = 0.0, 0.0
            elif r < base_idx:
                xs = dx_vals[r + 1] - dx
                ys = dy_vals[r + 1] - dy
            else:
                xs = dx - dx_vals[r - 1]
                ys = dy - dy_vals[r - 1]
            dist = math.hypot(xs, ys)

            assigned_set = getattr(ref_pt, "_x9_assigned_sizes", set())
            is_assigned = is_base or (sz in assigned_set) or abs(dx) > 1e-6 or abs(dy) > 1e-6
            row_vals = [
                f"{sz}({r+1})",
                "0" if is_base else (f"{dx:g}" if is_assigned else ""),
                "0" if is_base else (f"{dy:g}" if is_assigned else ""),
                "0" if is_base else (f"{dl:.2f}".rstrip("0").rstrip(".") or "0" if is_assigned else ""),
                "0" if is_base else (f"{xs:g}" if is_assigned else ""),
                "0" if is_base else (f"{ys:g}" if is_assigned else ""),
                "0" if is_base else (f"{dist:.2f}".rstrip("0").rstrip(".") or "0" if is_assigned else ""),
            ]
            sz_col = QColor(colors.get(sz, "#1D4ED8"))
            for c, txt in enumerate(row_vals):
                it = QTableWidgetItem(txt)
                it.setTextAlignment(Qt.AlignmentFlag.AlignCenter if c == 0 else (Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter))
                if c == 0:
                    it.setForeground(QBrush(sz_col))
                    f = it.font(); f.setBold(True); it.setFont(f)
                    it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                elif is_base:
                    it.setBackground(QBrush(QColor("#1F2937")))
                    it.setForeground(QBrush(QColor("#FACC15")))
                    it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                elif c in (3, 6):
                    it.setBackground(QBrush(QColor("#E5E7EB")))
                    it.setForeground(QBrush(sz_col))
                    it.setFlags(it.flags() & ~Qt.ItemFlag.ItemIsEditable)
                elif c in (4, 5):
                    it.setBackground(QBrush(QColor("#CCFBF1")))
                    it.setForeground(QBrush(sz_col))
                else:
                    it.setForeground(QBrush(sz_col))
                self.table.setItem(r, c, it)

        self._updating_ui = False

    def _on_cell_edited(self, item: QTableWidgetItem):
        if self._updating_ui:
            return
        r, c = item.row(), item.column()
        ss = ensure_size_set(self.mw.project)
        sizes, base_sz = ss["sizes"], ss["base_size"]
        base_idx = sizes.index(base_sz) if base_sz in sizes else 0
        if r == base_idx:
            return

        if c in (1, 4):
            self._dirty_x = True
        if c in (2, 5):
            self._dirty_y = True

        self._updating_ui = True
        try:
            val = float(item.text())
        except ValueError:
            val = 0.0

        if c in (4, 5):
            target_d_col = 1 if c == 4 else 2
            if r > base_idx:
                for k in range(r, len(sizes)):
                    if k == r:
                        self.table.item(k, c).setText(f"{val:g}")
                    prev_d = float(self.table.item(k - 1, target_d_col).text() or 0.0)
                    cur_step = float(self.table.item(k, c).text() or 0.0)
                    self.table.item(k, target_d_col).setText(f"{prev_d + cur_step:g}")
            elif r < base_idx:
                for k in range(r, -1, -1):
                    if k == r:
                        self.table.item(k, c).setText(f"{val:g}")
                    next_d = float(self.table.item(k + 1, target_d_col).text() or 0.0)
                    cur_step = float(self.table.item(k, c).text() or 0.0)
                    self.table.item(k, target_d_col).setText(f"{next_d - cur_step:g}")

        self._recompute_derived_columns()
        self._updating_ui = False

    def _apply_to_selected_points(self):
        p, sel_pts = self._get_target_piece_and_points()
        unit = self.mw.current_unit
        ss = ensure_size_set(self.mw.project)
        sizes, base_sz = ss["sizes"], ss["base_size"]
        ang_rad = math.radians(self.angle_spin.value()) if self.rb_rotate.isChecked() else 0.0
        cos_a, sin_a = math.cos(ang_rad), math.sin(ang_rad)

        multi = getattr(self.mw.canvas, "_x9_multi_sel", dict())
        piece_targets = list()
        if isinstance(multi, dict) and any(len(v) > 0 for v in multi.values()):
            for pc in getattr(self.mw.project, "pieces", list()):
                idxs = sorted([i for i in multi.get(pc.id, set()) if 0 <= i < len(pc.points) and is_valid_grading_point(pc.points[i])])
                if idxs:
                    piece_targets.append((pc, idxs))
        elif p and sel_pts:
            piece_targets = [(p, sel_pts)]
        if not piece_targets:
            return

        total_sel_count = sum(len(idxs) for _, idxs in piece_targets)
        apply_x = True if total_sel_count == 1 else (self._dirty_x or not self._dirty_y)
        apply_y = True if total_sel_count == 1 else (self._dirty_y or not self._dirty_x)

        self._push_grading_undo()
        for pc, idxs in piece_targets:
            for pi in idxs:
                gd = ensure_point_grading(pc.points[pi], ss)
                for r, sz in enumerate(sizes):
                    if sz == base_sz:
                        gd[sz] = zero_pair()
                    else:
                        old_dx_mm, old_dy_mm = gd[sz].__getitem__(0), gd[sz].__getitem__(1)
                        dx_u = float((self.table.item(r, 1).text() or "0").replace("?", "0").replace("?", "0"))
                        dy_u = float((self.table.item(r, 2).text() or "0").replace("?", "0").replace("?", "0"))
                        if ang_rad != 0.0:
                            rx = dx_u * cos_a - dy_u * sin_a
                            ry = dx_u * sin_a + dy_u * cos_a
                            dx_u, dy_u = rx, ry
                        new_dx_mm = round(to_mm(dx_u, unit), 3) if apply_x else old_dx_mm
                        new_dy_mm = round(to_mm(dy_u, unit), 3) if apply_y else old_dy_mm
                        gd[sz] = list((new_dx_mm, new_dy_mm))
                        pc.points[pi]._x9_assigned_sizes.add(sz)

        self._dirty_x = False
        self._dirty_y = False
        for _vi_m in sel_pts:
            _sync_symmetric_point_grading(p, _vi_m, ss)
        self.mw.canvas.render_project(self.mw.project)
        self.on_table_updated_cb()


    def _copy_point(self):
        p, sel_pts = self._get_target_piece_and_points()
        if not p or not sel_pts:
            return
        ss = ensure_size_set(self.mw.project)
        self.clipboard_grade = copy.deepcopy(ensure_point_grading(p.points[next(iter(sel_pts))], ss))

    def _paste_point(self):
        if not self.clipboard_grade:
            return
        p, sel_pts = self._get_target_piece_and_points()
        if not p or not sel_pts:
            return
        self._push_grading_undo()
        for pi in sel_pts:
            p.points[pi].x9_grade = copy.deepcopy(self.clipboard_grade)
        self.refresh_from_selection()
        self.mw.canvas.render_project(self.mw.project)

    def _paste_axis(self, axis: int):
        if not self.clipboard_grade:
            return
        p, sel_pts = self._get_target_piece_and_points()
        if not p or not sel_pts:
            return
        ss = ensure_size_set(self.mw.project)
        self._push_grading_undo()
        for pi in sel_pts:
            gd = ensure_point_grading(p.points[pi], ss)
            for sz, pair in self.clipboard_grade.items():
                if sz in gd:
                    gd[sz].__setitem__(axis, pair.__getitem__(axis))
        self.refresh_from_selection()
        self.mw.canvas.render_project(self.mw.project)

    def _symmetrize(self, sx: float, sy: float):
        p, sel_pts = self._get_target_piece_and_points()
        if not p or not sel_pts:
            return
        ss = ensure_size_set(self.mw.project)
        self._push_grading_undo()
        for pi in sel_pts:
            gd = ensure_point_grading(p.points[pi], ss)
            for sz in ss["sizes"]:
                ox, oy = gd[sz].__getitem__(0), gd[sz].__getitem__(1)
                gd[sz] = list((round(ox * sx, 3), round(oy * sy, 3)))
        self.refresh_from_selection()
        self.mw.canvas.render_project(self.mw.project)

    def _linearize(self):
        nr = self.table.rowCount()
        if nr < 3:
            return
        self._updating_ui = True
        for col in (1, 2):
            v0 = float(self.table.item(0, col).text() or 0.0)
            v1 = float(self.table.item(nr - 1, col).text() or 0.0)
            for r in range(1, nr - 1):
                it = self.table.item(r, col)
                if it and (it.flags() & Qt.ItemFlag.ItemIsEditable):
                    it.setText(f"{v0 + (v1 - v0) * (r / float(nr - 1)):g}")
        self._recompute_derived_columns()
        self._updating_ui = False
        self._apply_to_selected_points()

    def _cancel_selected_pts(self):
        p, sel_pts = self._get_target_piece_and_points()
        if not p or not sel_pts:
            return
        ss = ensure_size_set(self.mw.project)
        self._push_grading_undo()
        for pi in sel_pts:
            p.points[pi].x9_grade = {sz: zero_pair() for sz in ss["sizes"]}; p.points[pi]._x9_assigned_sizes = set()
        self.refresh_from_selection()
        self.mw.canvas.render_project(self.mw.project)

class GradingCanvasSelectionSync(QObject):
    def __init__(self, mw, table_dock: GeminiX9GradingTableDock, props_dock: GeminiX9GradingPropertiesDock):
        super().__init__(mw)
        self.mw = mw
        self.canvas = mw.canvas
        self.table_dock = table_dock
        self.props_dock = props_dock
        self.active = False
        self.drag_start = None
        self.rb_rect = None
        self.one_size_drag_pt = None
        QApplication.instance().installEventFilter(self)

    def _get_all_selected_targets(self):
        multi = getattr(self.canvas, "_x9_multi_sel", dict())
        out = list()
        for piece in getattr(self.mw.project, "pieces", list()):
            idxs = sorted(list(multi.get(piece.id, set())))
            for vi in idxs:
                if 0 <= vi < len(piece.points):
                    out.append((piece, vi))
        if not out:
            p = getattr(self.mw, "selected_piece", None)
            if p:
                for vi in sorted(list(getattr(self.canvas, "selected_pts", set()))):
                    if 0 <= vi < len(p.points):
                        out.append((p, vi))
        return out

    def eventFilter(self, obj, event):
        if not self.active:
            return False

        if event.type() == QEvent.Type.KeyPress and (event.modifiers() & Qt.KeyboardModifier.ControlModifier):
            if event.key() == Qt.Key.Key_Z:
                self.table_dock._trigger_undo()
                return True
            if event.key() == Qt.Key.Key_Y:
                self.table_dock._trigger_redo()
                return True

        # Keyboard Arrow Key nudging in Modify One Size mode or active point grading
        if event.type() == QEvent.Type.KeyPress and event.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right, Qt.Key.Key_Up, Qt.Key.Key_Down):
            one_sz = getattr(self.mw, "_x9_modify_one_size", None)
            targets = self._get_all_selected_targets()
            if one_sz and targets:
                step_mm = 5.0 if (event.modifiers() & Qt.KeyboardModifier.ShiftModifier) else 1.0
                dx = -step_mm if event.key() == Qt.Key.Key_Left else (step_mm if event.key() == Qt.Key.Key_Right else 0.0)
                dy = -step_mm if event.key() == Qt.Key.Key_Up else (step_mm if event.key() == Qt.Key.Key_Down else 0.0)
                ss = ensure_size_set(self.mw.project)
                if one_sz != ss["base_size"]:
                    self.mw.undo_stack.push_state(f"Modify One Size ({one_sz})", self.mw.project)
                    for pc, vi in targets:
                        gd = ensure_point_grading(pc.points[vi], ss)
                        ox, oy = gd[one_sz].__getitem__(0), gd[one_sz].__getitem__(1)
                        gd[one_sz] = list((round(ox + dx, 3), round(oy + dy, 3)))
                    self.canvas.render_project(self.mw.project)
                    self.table_dock.refresh_from_selection()
                    return True

        vp = self.canvas.viewport()
        if obj is not vp and obj is not self.canvas:
            return False

        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.RightButton:
            menu = QMenu(self.mw)
            act_t = menu.addAction("Hide Grading Table" if self.table_dock.isVisible() else "Show Grading Table")
            ss_c = ensure_size_set(self.mw.project)
            act_g = menu.addAction("Hide Grading" if ss_c.get("visible", True) else "Show Grading")
            act_e = menu.addAction("Extract Selected Size as Pattern Piece")
            menu.addSeparator()
            act_sa = menu.addAction("Select All Points of Active Piece")
            act_cs = menu.addAction("Clear Point Selection")
            menu.addSeparator()
            act_cp = menu.addAction("Copy Point / Chain Grading")
            act_ps = menu.addAction("Paste Point / Chain Grading")
            act_ta = menu.addAction("Temporary Align (Stack on Point)")
            act_pa = menu.addAction("Permanent Align (Stack on Point)")
            act_ra = menu.addAction("Reset Temporary Alignment")
            ch = menu.exec(event.globalPosition().toPoint())
            if ch is act_t:
                self.table_dock.hide() if self.table_dock.isVisible() else (self.table_dock.refresh_from_selection(), self.table_dock.show())
            elif ch is act_g:
                ss_c["visible"] = not ss_c.get("visible", True); self.canvas.render_project(self.mw.project)
            elif ch is act_e:
                self.props_dock._extract_sz_pc()
            elif ch is act_sa:
                pa = getattr(self.mw, "selected_piece", None)
                if pa and pa.points:
                    idxs = {i for i, pt in enumerate(pa.points) if is_valid_grading_point(pt)}
                    self.canvas.selected_pts = set(idxs); self.canvas._x9_multi_sel = {pa.id: set(idxs)}
                    self.canvas.render_project(self.mw.project); self.table_dock.refresh_from_selection()
            elif ch is act_cs:
                self.canvas.selected_pts = set(); self.canvas._x9_multi_sel = {}; self.canvas.render_project(self.mw.project)
            elif ch is act_cp:
                self.table_dock._copy_point()
            elif ch is act_ps:
                self.table_dock._paste_point()
            elif ch is act_ta:
                pa, sp = self.table_dock._get_target_piece_and_points()
                if pa and sp:
                    rg = copy.deepcopy(ensure_point_grading(pa.points[next(iter(sp))], ss_c))
                    # (was -rg[sz] on a [dx, dy] list -> TypeError)
                    pa._x9_temp_align_shift = {sz: (0.0, 0.0) if sz == ss_c["base_size"] else (-float(rg[sz][0]), -float(rg[sz][1])) for sz in ss_c["sizes"]}
                    self.canvas.render_project(self.mw.project)
            elif ch is act_pa:
                pa, sp = self.table_dock._get_target_piece_and_points()
                if pa and sp:
                    rg = copy.deepcopy(ensure_point_grading(pa.points[next(iter(sp))], ss_c))
                    self.mw.undo_stack.push_state("Permanent Stack Align", self.mw.project)
                    for pt in pa.points:
                        gd = ensure_point_grading(pt, ss_c)
                        for sz in ss_c["sizes"]:
                            if sz != ss_c["base_size"]:
                                gd[sz] = [round(gd[sz][0] - rg[sz][0], 3), round(gd[sz][1] - rg[sz][1], 3)]
                    pa._x9_temp_align_shift = {}; self.canvas.render_project(self.mw.project); self.table_dock.refresh_from_selection()
            elif ch is act_ra:
                for pc in getattr(self.mw.project, "pieces", list()): pc._x9_temp_align_shift = dict()
                self.canvas.render_project(self.mw.project)
            return True

        if event.type() == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            ensure_unique_piece_ids(self.mw.project)
            sc_pt = self.canvas.mapToScene(event.position().toPoint())
            from canvas.cad_canvas import PieceGraphicsItem
            one_sz = getattr(self.mw, "_x9_modify_one_size", None)
            ss = ensure_size_set(self.mw.project)

            # In "Modify One Size" mode, allow grabbing and dragging the active size's displaced vertex directly!
            if one_sz and one_sz != ss["base_size"]:
                for it in self.canvas.scene.items():
                    if isinstance(it, PieceGraphicsItem):
                        px, py = it.piece.position
                        for vi, v in enumerate(it.piece.points):
                            gd = ensure_point_grading(v, ss)
                            gx = px + v.x + gd[one_sz].__getitem__(0)
                            gy = py + v.y + gd[one_sz].__getitem__(1)
                            if math.hypot(sc_pt.x() - gx, sc_pt.y() - gy) <= 14.0:
                                self.mw.undo_stack.push_state(f"Drag One Size ({one_sz})", self.mw.project)
                                self.one_size_drag_pt = (it.piece, vi, one_sz)
                                self.mw.selected_piece = it.piece
                                self.canvas.selected_piece_id = it.piece.id
                                self.canvas.selected_pts = {vi}
                                self.canvas._x9_multi_sel = {it.piece.id: {vi}}
                                self.canvas.render_project(self.mw.project)
                                return True

            best_hit = None
            best_dist = 26.0
            for it in self.canvas.scene.items():
                if isinstance(it, PieceGraphicsItem):
                    for vi, v in enumerate(it.piece.points):
                        if not is_valid_grading_point(v):
                            continue
                        v_sc = it.mapToScene(QPointF(v.x, v.y))
                        dist_px = math.hypot(sc_pt.x() - v_sc.x(), sc_pt.y() - v_sc.y())
                        if dist_px <= best_dist:
                            best_dist = dist_px
                            best_hit = (it, vi, v)
            if best_hit is not None:
                it, vi, v = best_hit
                if True:
                            self.mw.selected_piece = it.piece
                            self.canvas.selected_piece_id = it.piece.id
                            if not (event.modifiers() & Qt.KeyboardModifier.ShiftModifier):
                                self.canvas.selected_pts = {vi}
                                self.canvas._x9_multi_sel = {it.piece.id: {vi}}
                            else:
                                self.canvas.selected_pts.add(vi)
                                self.canvas._x9_multi_sel.setdefault(it.piece.id, set()).add(vi)
                            self.canvas.render_project(self.mw.project)
                            self.table_dock.refresh_from_selection()
                            self.table_dock.show()
                            self.props_dock.refresh_panel()
                            return True
            self.drag_start = sc_pt
            return True

        if self.one_size_drag_pt is not None and event.type() == QEvent.Type.MouseMove:
            pc, vi, one_sz = self.one_size_drag_pt
            sc_pt = self.canvas.mapToScene(event.position().toPoint())
            px, py = pc.position
            v = pc.points[vi]
            ss = ensure_size_set(self.mw.project)
            gd = ensure_point_grading(v, ss)
            gd[one_sz] = list((round(sc_pt.x() - (px + v.x), 3), round(sc_pt.y() - (py + v.y), 3)))
            self.canvas.render_project(self.mw.project)
            self.table_dock.refresh_from_selection()
            return True

        if self.one_size_drag_pt is not None and event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            self.one_size_drag_pt = None
            return True

        if self.drag_start is not None and event.type() == QEvent.Type.MouseMove:
            sc_pt = self.canvas.mapToScene(event.position().toPoint())
            if self.rb_rect:
                try:
                    self.canvas.scene.removeItem(self.rb_rect)
                except Exception:
                    pass
            pen = QPen(QColor("#1D4ED8"), 1.2, Qt.PenStyle.DashLine); pen.setCosmetic(True)
            self.rb_rect = self.canvas.scene.addRect(QRectF(self.drag_start, sc_pt).normalized(), pen)
            self.rb_rect.setZValue(9998)
            return True

        if self.drag_start is not None and event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            sc_pt = self.canvas.mapToScene(event.position().toPoint())
            rect = QRectF(self.drag_start, sc_pt).normalized()
            self.drag_start = None
            if self.rb_rect:
                try:
                    self.canvas.scene.removeItem(self.rb_rect)
                except Exception:
                    pass
                self.rb_rect = None
            if rect.width() > 4.0 or rect.height() > 4.0:
                from canvas.cad_canvas import PieceGraphicsItem
                shift_held = bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                if not shift_held:
                    self.canvas._x9_multi_sel = dict()
                    self.canvas.selected_pts = set()
                total_cnt = 0
                for it in self.canvas.scene.items():
                    if isinstance(it, PieceGraphicsItem):
                        inside = {vi for vi, v in enumerate(it.piece.points) if is_valid_grading_point(v) and rect.contains(it.mapToScene(QPointF(v.x, v.y)))}
                        if inside:
                            self.mw.selected_piece = it.piece
                            self.canvas.selected_piece_id = it.piece.id
                            self.canvas.selected_pts = set(inside) if not shift_held else (self.canvas.selected_pts | inside)
                            self.canvas._x9_multi_sel.setdefault(it.piece.id, set()).update(inside)
                            total_cnt += len(inside)
                if total_cnt == 0 and not shift_held:
                    self.canvas.selected_pts = set()
                    self.canvas._x9_multi_sel = dict()
                    self.canvas.render_project(self.mw.project)
                    self.table_dock.refresh_from_selection()
                    self.props_dock.refresh_panel()
                if total_cnt > 0:
                    self.canvas.render_project(self.mw.project)
                    self.table_dock.refresh_from_selection()
                    self.table_dock.show()
                    self.props_dock.refresh_panel()
                    self.mw.statusBar().showMessage(f"Selected {total_cnt} grading point(s) across pieces.", 4000)
            return True
        return False


def attach_gemini_x9_exact_grading(main_win):
    table_dock = GeminiX9GradingTableDock(main_win, lambda: props_dock.refresh_panel())
    props_dock = GeminiX9GradingPropertiesDock(
        main_win,
        lambda: table_dock.refresh_from_selection(),
        lambda: table_dock.hide() if table_dock.isVisible() else (table_dock.refresh_from_selection(), table_dock.show())
    )

    # Stack Grading Table ABOVE Grading Properties on the Right Dock Area!
    main_win.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, table_dock)
    main_win.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, props_dock)
    # Compact 1.75-inch (168px) width + 4-row button grid for Grading Properties
    try:
        from PySide6.QtWidgets import QGridLayout, QPushButton
        props_dock.setMinimumWidth(168)
        props_dock.setMaximumWidth(174)
        w_in = props_dock.widget()
        if w_in is not None:
            w_in.setMinimumWidth(164)
            w_in.setMaximumWidth(170)
            btns = [b for b in w_in.findChildren(QPushButton) if b.text().strip() != "Set"]
            if len(btns) >= 6 and w_in.layout() is not None:
                for b in btns:
                    b.setStyleSheet("padding: 2px 3px; font-size: 10px;")
                    if b.parentWidget() and b.parentWidget().layout():
                        b.parentWidget().layout().removeWidget(b)
                g4 = QGridLayout()
                g4.setSpacing(3)
                g4.setContentsMargins(0, 2, 0, 2)
                for idx, b in enumerate(btns):
                    g4.addWidget(b, idx // 2, idx % 2)
                w_in.layout().addLayout(g4)
    except Exception:
        pass
    table_dock.setFloating(True)
    table_dock.hide()
    props_dock.hide()

    sync_filter = GradingCanvasSelectionSync(main_win, table_dock, props_dock)
    main_win._x9_grading_table_dlg = table_dock
    main_win._x9_grading_props_dock = props_dock
    main_win._x9_grading_sync_filter = sync_filter

    orig_render = main_win.canvas.render_project
    def wrapped_render(project):
        res = orig_render(project)
        render_nested_graded_outlines(main_win.canvas, project)
        return res
    main_win.canvas.render_project = wrapped_render

    def open_size_set():
        if EditSizeSetDialog(main_win, main_win.project).exec() == QDialog.DialogCode.Accepted:
            table_dock.refresh_from_selection()
            props_dock.refresh_panel()
            main_win.canvas.render_project(main_win.project)

    def toggle_nest():
        ss = ensure_size_set(main_win.project)
        ss["visible"] = not ss.get("visible", True)
        # keep the global "Show/Hide Grading" toggle in step (stage 2)
        for tb_g in main_win.findChildren(QToolBar):
            for act_g in tb_g.actions():
                if act_g.text() == "Show/Hide Grading" and act_g.isCheckable():
                    act_g.blockSignals(True); act_g.setChecked(bool(ss["visible"])); act_g.blockSignals(False)
        main_win.canvas.render_project(main_win.project)

    def cancel_piece_grade():
        p = getattr(main_win, "selected_piece", None)
        if not p:
            return
        ss = ensure_size_set(main_win.project)
        main_win.undo_stack.push_state("Cancel Piece Grading", main_win.project)
        for pt in p.points:
            pt.x9_grade = {sz: zero_pair() for sz in ss["sizes"]}; pt._x9_assigned_sizes = set()
        for _p_sel, _vi_sel in sync_filter._get_all_selected_targets(): _sync_symmetric_point_grading(_p_sel, _vi_sel, ensure_size_set(main_win.project))
        table_dock.refresh_from_selection()
        props_dock.refresh_panel()
        main_win.canvas.render_project(main_win.project)

    def sync_tb():
        for tb in main_win.findChildren(QToolBar):
            texts = [a.text() for a in tb.actions()]
            if any("Edit Grade" in t or "Copy Grading" in t or "Edit size set" in t or "Edit Size Set" in t or "Create Style Size" in t for t in texts):
                tb.clear()
                # Edit grading table removed from top toolbar (now docked above Right Properties & toggled via Right-Click!)
                for label, fn in [
                    ("Create Style Size", open_size_set),
                    ("Display / Hide graded sizes", toggle_nest),
                    ("Cancel model grading", cancel_piece_grade),
                ]:
                    act = QAction(label, main_win)
                    act.triggered.connect(fn)
                    tb.addAction(act)

    # Add Global "Show/Hide Grading" button to the General Top Toolbar (alongside Undo, Redo, Measurements, Ghost)
    def _ensure_global_grading_toggle():
        for tb in main_win.findChildren(QToolBar):
            texts = [a.text() for a in tb.actions()]
            if any("Measurements" in t or "Curve Handles" in t or "Ghost" in t for t in texts):
                if "Show/Hide Grading" not in texts:
                    tb.addSeparator()
                    act_g_all = QAction("Show/Hide Grading", main_win)
                    act_g_all.setCheckable(True)
                    act_g_all.setChecked(True)
                    act_g_all.setToolTip("Toggle Graded Nest Outlines across ALL Main Tools")
                    def _on_global_g_toggle(chk: bool):
                        ss = ensure_size_set(main_win.project)
                        ss["visible"] = bool(chk)
                        main_win.canvas.render_project(main_win.project)
                    act_g_all.toggled.connect(_on_global_g_toggle)
                    tb.addAction(act_g_all)
    def _x9_refresh_all_grading_ui():
        from PySide6.QtWidgets import QDockWidget
        for dw in main_win.findChildren(QDockWidget):
            inner = dw.widget()
            if inner is not None and hasattr(inner, "refresh_panel"):
                try:
                    inner.project = main_win.project
                    inner.refresh_panel()
                except Exception:
                    pass
        for attr_nm in ("_x9_grading_table_dlg", "_x9_table_dlg"):
            dlg = getattr(main_win, attr_nm, None)
            if dlg is not None and hasattr(dlg, "refresh_from_selection"):
                try:
                    dlg.project = main_win.project
                    dlg.refresh_from_selection()
                except Exception:
                    pass
        main_win.canvas.render_project(main_win.project)
    main_win._x9_refresh_all_grading_ui = _x9_refresh_all_grading_ui

    QTimer.singleShot(300, _ensure_global_grading_toggle)

    def _toggle_right_panels(is_grading: bool):
        from PySide6.QtWidgets import QGraphicsItem

        from canvas.cad_canvas import PieceGraphicsItem
        for it in main_win.canvas.scene.items():
            if isinstance(it, PieceGraphicsItem): it.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIsMovable, not is_grading)
        cw = main_win.centralWidget()
        if cw and cw.layout() and cw.layout().count() >= 2:
            rw = cw.layout().itemAt(cw.layout().count() - 1).widget()
            if rw and rw is not props_dock and rw is not table_dock:
                rw.setVisible(not is_grading)
        props_dock.setVisible(is_grading)
        table_dock.setVisible(is_grading)
        if is_grading:
            table_dock.setFloating(True)
            g_pos = main_win.mapToGlobal(main_win.rect().topRight())
            table_dock.move(g_pos.x() - 645, g_pos.y() + 95)

    orig_cat = main_win._update_toolbar
    def wrapped_cat(cat_name: str):
        is_grading = (cat_name == "Pattern Grading")
        sync_filter.active = is_grading
        res = orig_cat(cat_name)
        _toggle_right_panels(is_grading)
        if is_grading:
            table_dock.refresh_from_selection()
            props_dock.refresh_panel()
            QTimer.singleShot(15, sync_tb)
        return res
    _orig_upd = main_win._update_toolbar
    def _x9_upd(cat):
        r = _orig_upd(cat)
        if cat == 'Pattern Grading':
            if hasattr(main_win, "right_panel"): main_win.right_panel.hide()
            sync_filter.active = True
            _ss = ensure_size_set(main_win.project)
            _ss['visible'] = True
            if not any(_ss['visible_sizes'].get(s, False) and s != _ss['base_size'] for s in _ss['sizes']):
                for s in _ss['sizes']: _ss['visible_sizes'][s] = True
            sync_tb()
            if hasattr(main_win, "sym_axis_card"): main_win.sym_axis_card.setParent(main_win); main_win.sym_axis_card.setFloating(True) if hasattr(main_win.sym_axis_card, "setFloating") else None
            props_dock.refresh_panel()
            props_dock.show()
            table_dock.refresh_from_selection()
            table_dock.show()
        else:
            sync_filter.active = False
            props_dock.hide()
            table_dock.hide()
            if hasattr(main_win, "right_panel"): main_win.right_panel.show()
        return r
    main_win._update_toolbar = _x9_upd








