from Tools.Measurement_Verification.sub_tools.Unit_Switch_MM_CM_INCH.module import (
    get_metadata,
)


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
