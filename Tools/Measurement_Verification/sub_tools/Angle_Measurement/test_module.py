from Tools.Measurement_Verification.sub_tools.Angle_Measurement.module import (
    get_metadata,
)


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
