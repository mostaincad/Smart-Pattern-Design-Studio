from Tools.Measurement_Verification.sub_tools.Perimeter_Area_Check.module import (
    get_metadata,
)


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
