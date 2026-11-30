# SPD Zero-Precision / Zero-Regression Guard

## What this enforces
- No decimal rounding inside the guard.
- NaN and +/-Infinity are rejected for coordinates.
- Float snapshots use `float.hex()` to preserve the exact stored IEEE-754 binary64 value.
- Snapshot comparisons detect even a one-ULP difference.
- Save/open round-trip checks can compare pre-save and post-open geometry data.

## Important limitation
“Zero precision loss” means preserving the exact stored Python float value through a
workflow. It does not mean all geometric calculations are mathematically exact:
Python `float` is IEEE-754 binary64, and arithmetic can produce rounding error.
This guard also cannot prove that a changed geometry is semantically correct. Each
operation still needs expected-result tests and manual CAD validation.

## Install in the project
Copy `spd_quality` and `tests` into the project root, or keep them in an isolated
quality folder. This package is not imported by the application at startup.

## Use
```python
from spd_quality.zero_regression_guard import (
    GeometrySnapshot, assert_no_regression, assert_round_trip_exact
)

before = GeometrySnapshot.capture(piece.to_dict())
# run operation or save/open workflow
after = GeometrySnapshot.capture(piece.to_dict())

# For operations that must preserve geometry:
assert_no_regression(before, after, context="unrelated UI action")

# For save/open:
assert_round_trip_exact(before_data, reopened_piece.to_dict())
```

For a transform that is supposed to change geometry, use
`assert_expected_change(before, after)` and add operation-specific expected
coordinates/constraints tests. Do not use `assert_no_regression` on intentional edits.

## Run tests
```powershell
python -m pytest -q tests/test_zero_regression_guard.py
```

No existing SPD source file is overwritten by this bundle.
