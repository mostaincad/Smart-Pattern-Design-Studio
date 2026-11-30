"""
SPD - Grade Point / Curve Point Engine

Grade Point:
    is_grade_point = True
    Visual symbol: *

Curve Point:
    is_grade_point = False
    point_type = "curve"
    Visual symbol: .

This module is deliberately independent of the GUI.
"""

from copy import deepcopy
from dataclasses import dataclass
from math import hypot
from typing import Any, Iterable


GRADE_POINT = "grade"
CURVE_POINT = "curve"

# Curve points are shown only in these modes.
CURVE_VISIBLE_MODES = {
    "geometry editing",
    "drafting tools",
    "shape generator",
    "point edit",
}

ALL_MODES = {
    "pattern management",
    "geometry editing",
    "drafting tools",
    "garment construction",
    "pattern grading",
    "measurement verification",
    "shape generator",
}


def _get(obj: Any, name: str, default=None):
    if isinstance(obj, dict):
        return obj.get(name, default)
    return getattr(obj, name, default)


def _set(obj: Any, name: str, value):
    if isinstance(obj, dict):
        obj[name] = value
    else:
        setattr(obj, name, value)


def _remove(obj: Any, name: str):
    if isinstance(obj, dict):
        obj.pop(name, None)
    elif hasattr(obj, name):
        delattr(obj, name)


def _snapshot(point: Any) -> dict:
    if isinstance(point, dict):
        return deepcopy(point)

    result = {}
    for name in (
        "is_grade_point",
        "point_type",
        "x9_grade",
        "_x9_assigned_sizes",
        "grade_rules",
        "grading_rules",
        "dx",
        "dy",
    ):
        if hasattr(point, name):
            result[name] = deepcopy(getattr(point, name))
    return result


def _restore(point: Any, state: dict):
    if isinstance(point, dict):
        point.clear()
        point.update(deepcopy(state))
        return

    for name in (
        "is_grade_point",
        "point_type",
        "x9_grade",
        "_x9_assigned_sizes",
        "grade_rules",
        "grading_rules",
        "dx",
        "dy",
    ):
        if hasattr(point, name):
            try:
                delattr(point, name)
            except (AttributeError, TypeError):
                pass

    for name, value in deepcopy(state).items():
        setattr(point, name, value)


def is_grade_point(point: Any) -> bool:
    """
    Explicit is_grade_point is authoritative.
    Legacy points without the flag are classified using point_type.
    """
    flag = _get(point, "is_grade_point", None)

    if flag is not None:
        return bool(flag)

    point_type = str(_get(point, "point_type", "")).lower()
    return point_type not in {"curve", "control", "bezier_control"}


def is_curve_point(point: Any) -> bool:
    return not is_grade_point(point)


def point_symbol(point: Any) -> str:
    return "*" if is_grade_point(point) else "."


def should_show_point(point: Any, mode: str) -> bool:
    """
    Grade points are visible in every mode.
    Curve points are visible only in editing modes.
    """
    normalized = str(mode).strip().lower()

    if is_grade_point(point):
        return True

    return normalized in CURVE_VISIBLE_MODES


def point_has_grading(point: Any) -> bool:
    return is_grade_point(point)


def validate_grading_ownership(points: Iterable[Any]) -> list:
    """
    Return curve points that still contain independent grading data.
    This function reports problems; it does not silently delete data.
    """
    problems = []

    grading_fields = (
        "x9_grade",
        "_x9_assigned_sizes",
        "grade_rules",
        "grading_rules",
        "dx",
        "dy",
    )

    for index, point in enumerate(points):
        if is_curve_point(point):
            for field in grading_fields:
                value = _get(point, field, None)
                if value not in (None, [], {}, 0):
                    problems.append({
                        "index": index,
                        "field": field,
                        "value": deepcopy(value),
                    })

    return problems


@dataclass
class PointConversionCommand:
    point: Any
    before: dict
    after: dict

    def undo(self):
        _restore(self.point, self.before)

    def redo(self):
        _restore(self.point, self.after)


def convert_to_grade_point(point: Any) -> PointConversionCommand:
    before = _snapshot(point)

    _set(point, "is_grade_point", True)
    _set(point, "point_type", "grade")

    # Do not invent grading deltas.
    # Existing valid grading data is preserved.

    after = _snapshot(point)
    return PointConversionCommand(point, before, after)


def convert_to_curve_point(point: Any) -> PointConversionCommand:
    before = _snapshot(point)

    _set(point, "is_grade_point", False)
    _set(point, "point_type", "curve")

    # Curve points cannot own independent grading rules.
    for field in (
        "x9_grade",
        "_x9_assigned_sizes",
        "grade_rules",
        "grading_rules",
        "dx",
        "dy",
    ):
        _remove(point, field)

    after = _snapshot(point)
    return PointConversionCommand(point, before, after)


def _xy(point: Any):
    return float(_get(point, "x", 0.0)), float(_get(point, "y", 0.0))


def _grade_delta(point: Any, size_key: Any):
    """
    Reads a size-specific delta from common project data shapes.
    Returns (0, 0) when no delta is defined.
    """
    rules = _get(point, "x9_grade", None)

    if isinstance(rules, dict):
        item = rules.get(size_key)
        if isinstance(item, dict):
            return (
                float(item.get("dx", item.get("dX", 0.0))),
                float(item.get("dy", item.get("dY", 0.0))),
            )
        if isinstance(item, (tuple, list)) and len(item) >= 2:
            return float(item[0]), float(item[1])

    assigned = _get(point, "_x9_assigned_sizes", None)
    if isinstance(assigned, dict):
        item = assigned.get(size_key)
        if isinstance(item, dict):
            return (
                float(item.get("dx", item.get("dX", 0.0))),
                float(item.get("dy", item.get("dY", 0.0))),
            )
        if isinstance(item, (tuple, list)) and len(item) >= 2:
            return float(item[0]), float(item[1])

    return 0.0, 0.0


def _polyline_lengths(points):
    lengths = [0.0]
    for i in range(1, len(points)):
        x1, y1 = _xy(points[i - 1])
        x2, y2 = _xy(points[i])
        lengths.append(lengths[-1] + hypot(x2 - x1, y2 - y1))
    return lengths


def interpolate_curve_span(points, size_key):
    """
    Apply arc-length-based displacement interpolation to a span.

    Input:
        Ordered points from one Grade Point to the next Grade Point.

    Output:
        New list of (x, y) coordinates.

    The first and last points use their own grading deltas.
    Intermediate curve points receive interpolated displacement.
    """
    points = list(points)

    if len(points) < 2:
        return [_xy(p) for p in points]

    if not is_grade_point(points[0]) or not is_grade_point(points[-1]):
        raise ValueError(
            "Curve span must begin and end with Grade Points."
        )

    lengths = _polyline_lengths(points)
    total = lengths[-1]

    start_dx, start_dy = _grade_delta(points[0], size_key)
    end_dx, end_dy = _grade_delta(points[-1], size_key)

    result = []

    for index, point in enumerate(points):
        x, y = _xy(point)

        ratio = (
            lengths[index] / total
            if total > 1e-12
            else index / (len(points) - 1)
        )

        dx = start_dx + (end_dx - start_dx) * ratio
        dy = start_dy + (end_dy - start_dy) * ratio

        result.append((x + dx, y + dy))

    return result


def measure_anchor_spans(ordered_points):
    """
    Return one total length per consecutive Grade Point pair.
    Curve points are included in the path but not emitted as labels.
    """
    points = list(ordered_points)
    anchors = [
        i for i, p in enumerate(points)
        if is_grade_point(p)
    ]

    measurements = []

    for a, b in zip(anchors, anchors[1:]):
        span = points[a:b + 1]
        lengths = _polyline_lengths(span)

        measurements.append({
            "start_index": a,
            "end_index": b,
            "length": lengths[-1],
        })

    return measurements


def validate_span_structure(ordered_points):
    points = list(ordered_points)

    if len(points) < 2:
        return False, "A span requires at least two points."

    if not is_grade_point(points[0]):
        return False, "Span start must be a Grade Point."

    if not is_grade_point(points[-1]):
        return False, "Span end must be a Grade Point."

    return True, "Valid Grade Point bounded span."
