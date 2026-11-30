from Tools.Measurement_Verification.sub_tools.Point_To_Point_Distance.module import (
    get_metadata,
)


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
