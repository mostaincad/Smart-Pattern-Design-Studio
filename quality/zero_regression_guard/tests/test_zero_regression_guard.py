import math

import pytest
from spd_quality.zero_regression_guard import (
    GeometrySnapshot,
    PrecisionViolation,
    RegressionDetected,
    assert_expected_change,
    assert_no_regression,
    assert_round_trip_exact,
    validate_coordinate_pairs,
)


def test_float_hex_snapshot_detects_one_ulp_change():
    original = {"points": [{"x": 1.0, "y": 2.0}]}
    changed = {"points": [{"x": math.nextafter(1.0, 2.0), "y": 2.0}]}
    with pytest.raises(RegressionDetected):
        assert_no_regression(
            GeometrySnapshot.capture(original),
            GeometrySnapshot.capture(changed),
        )


def test_exact_round_trip_passes():
    data = {"points": [[0.1, 0.2], [123.45678901234567, -8.25]]}
    assert_round_trip_exact(data, data)


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), -float("inf")])
def test_non_finite_coordinates_rejected(bad):
    with pytest.raises(PrecisionViolation):
        validate_coordinate_pairs([[bad, 2.0]])


def test_expected_change_detects_noop():
    data = {"piece": {"points": [[1.0, 2.0]]}}
    snap = GeometrySnapshot.capture(data)
    with pytest.raises(RegressionDetected):
        assert_expected_change(snap, snap)


def test_expected_change_accepts_changed_geometry():
    before = GeometrySnapshot.capture({"x": 1.0})
    after = GeometrySnapshot.capture({"x": 2.0})
    assert_expected_change(before, after)
