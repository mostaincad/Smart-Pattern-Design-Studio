from Tools.Measurement_Verification.sub_tools.Curve_Arc_Length.module import (
    get_metadata,
)


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
