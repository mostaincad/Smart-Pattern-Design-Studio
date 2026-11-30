"""
Smart Pattern Design Studio — precision and regression guard.

Purpose:
- Preserve Python float values without decimal rounding.
- Reject NaN/Infinity in geometry coordinates.
- Capture deterministic geometry snapshots using float.hex().
- Compare before/after snapshots and report unintended geometry changes.

This module is intentionally standalone. It does not modify CAD geometry,
perform transforms, or integrate itself into application startup.
"""

from __future__ import annotations

import hashlib
import json
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any


class PrecisionViolation(ValueError):
    """Raised when a geometry number is not a finite numeric value."""


class RegressionDetected(AssertionError):
    """Raised when a protected geometry snapshot changes unexpectedly."""


def require_finite(value: Any, *, path: str = "value") -> float:
    """Validate and return a finite float without rounding."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise PrecisionViolation(f"{path}: expected int/float, got {type(value).__name__}")
    result = float(value)
    if not math.isfinite(result):
        raise PrecisionViolation(f"{path}: NaN and Infinity are not allowed")
    return result


def preserve_float(value: Any, *, path: str = "value") -> float:
    """
    Convert a numeric input to Python float without decimal rounding.
    Note: Python float is IEEE-754 binary64; conversion from an integer may
    be inexact when the integer exceeds binary64's exact-integer range.
    """
    return require_finite(value, path=path)


def float_token(value: Any, *, path: str = "value") -> str:
    """Return an exact, deterministic representation of the stored binary64 value."""
    return preserve_float(value, path=path).hex()


def _canonical(value: Any, path: str = "$") -> Any:
    """Canonicalize common geometry structures without rounding float values."""
    if value is None or isinstance(value, (str, bool)):
        return value
    if isinstance(value, int) and not isinstance(value, bool):
        return {"__int__": str(value)}
    if isinstance(value, float):
        return {"__float64__": float_token(value, path=path)}
    if isinstance(value, Mapping):
        return {
            str(key): _canonical(value[key], f"{path}.{key}")
            for key in sorted(value, key=lambda k: str(k))
        }
    if isinstance(value, (list, tuple)):
        return [_canonical(item, f"{path}[{index}]") for index, item in enumerate(value)]
    # Dataclasses and model objects should be converted explicitly by the caller.
    raise TypeError(f"{path}: unsupported snapshot type {type(value).__name__}; "
                    "convert model objects to dict/list primitives first")


@dataclass(frozen=True)
class GeometrySnapshot:
    canonical_json: str
    sha256: str

    @classmethod
    def capture(cls, geometry_data: Any) -> GeometrySnapshot:
        canonical = _canonical(geometry_data)
        payload = json.dumps(canonical, ensure_ascii=False, sort_keys=True,
                             separators=(",", ":"))
        digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
        return cls(payload, digest)


def assert_no_regression(
    before: GeometrySnapshot,
    after: GeometrySnapshot,
    *,
    context: str = "geometry operation",
) -> None:
    """Fail if a protected snapshot changes; intended for regression tests."""
    if before.sha256 != after.sha256 or before.canonical_json != after.canonical_json:
        raise RegressionDetected(
            f"{context}: protected geometry changed.\n"
            f"before_sha256={before.sha256}\n"
            f"after_sha256 ={after.sha256}"
        )


def assert_expected_change(
    before: GeometrySnapshot,
    after: GeometrySnapshot,
    *,
    context: str = "geometry operation",
) -> None:
    """Use for operations that must change geometry (e.g. mirror/translate)."""
    if before.sha256 == after.sha256 and before.canonical_json == after.canonical_json:
        raise RegressionDetected(f"{context}: expected geometry change, but snapshot is identical")


def validate_coordinate_pairs(
    points: Iterable[Sequence[Any]],
    *,
    context: str = "points",
) -> list[tuple[float, float]]:
    """Validate x/y pairs and preserve their full stored float precision."""
    result: list[tuple[float, float]] = []
    for index, point in enumerate(points):
        if len(point) < 2:
            raise PrecisionViolation(f"{context}[{index}]: expected at least x and y")
        x = preserve_float(point[0], path=f"{context}[{index}].x")
        y = preserve_float(point[1], path=f"{context}[{index}].y")
        result.append((x, y))
    return result


def assert_round_trip_exact(original: Any, reopened: Any, *, context: str = "save/open") -> None:
    """Assert exact binary64 preservation across serialization/reopen."""
    assert_no_regression(
        GeometrySnapshot.capture(original),
        GeometrySnapshot.capture(reopened),
        context=context,
    )
