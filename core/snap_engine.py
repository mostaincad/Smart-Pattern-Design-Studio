from __future__ import annotations

import math
from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class SnapResult:
    """Represents a resolved exact snap target on the CAD canvas."""
    x: float
    y: float
    snap_type: str  # "point" | "midpoint" | "center" | "grid" | "none"
    source_id: str | None = None


class SnapEngine:
    """
    Pure geometric snap resolver for Draw Line, Draw Polygon, and Draw Rectangle.
    Priority order:
      1. Existing PatternPoint / vertex (exact corner/grade point)
      2. Segment midpoint (exact center of any edge or internal line)
      3. Piece / bounding-box geometric center
      4. Raw cursor coordinates (fallback)
    """

    def __init__(self, tolerance_scene: float = 8.0) -> None:
        self.tolerance_scene = float(tolerance_scene)

    def resolve(
        self,
        cursor_x: float,
        cursor_y: float,
        points: Iterable[tuple[float, float, str | None]] = (),
        segments: Iterable[tuple[tuple[float, float], tuple[float, float], str | None]] = (),
        centers: Iterable[tuple[float, float, str | None]] = (),
    ) -> SnapResult:
        tol = self.tolerance_scene

        # 1. Exact vertex / grade point snap (highest priority)
        best_pt: SnapResult | None = None
        best_pt_dist = tol
        for px, py, pid in points:
            d = math.hypot(cursor_x - px, cursor_y - py)
            if d <= best_pt_dist:
                best_pt_dist = d
                best_pt = SnapResult(px, py, "point", pid)
        if best_pt is not None:
            return best_pt

        # 2. Exact segment midpoint snap (center-snap on lines/edges)
        best_mid: SnapResult | None = None
        best_mid_dist = tol
        for (x1, y1), (x2, y2), sid in segments:
            mx = (x1 + x2) * 0.5
            my = (y1 + y2) * 0.5
            d = math.hypot(cursor_x - mx, cursor_y - my)
            if d <= best_mid_dist:
                best_mid_dist = d
                best_mid = SnapResult(mx, my, "midpoint", sid)
        if best_mid is not None:
            return best_mid

        # 3. Piece / closed-shape center snap
        best_ctr: SnapResult | None = None
        best_ctr_dist = tol
        for cx, cy, cid in centers:
            d = math.hypot(cursor_x - cx, cursor_y - cy)
            if d <= best_ctr_dist:
                best_ctr_dist = d
                best_ctr = SnapResult(cx, cy, "center", cid)
        if best_ctr is not None:
            return best_ctr

        # 4. Unsnapped cursor
        return SnapResult(cursor_x, cursor_y, "none", None)


def build_rectangle_vertices(
    x1: float,
    y1: float,
    x2: float,
    y2: float,
    min_size: float = 0.5,
) -> list[tuple[float, float]] | None:
    """
    Returns 4 clockwise corner vertices (top-left -> top-right -> bottom-right -> bottom-left)
    in consistent winding order, or None if the drag box is below min_size (prevents zero-area clicks).
    """
    left, right = min(x1, x2), max(x1, x2)
    top, bottom = min(y1, y2), max(y1, y2)

    if (right - left) < min_size or (bottom - top) < min_size:
        return None

    return [
        (left, top),
        (right, top),
        (right, bottom),
        (left, bottom),
    ]
