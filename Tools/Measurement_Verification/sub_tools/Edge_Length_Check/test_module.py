from Tools.Measurement_Verification.sub_tools.Edge_Length_Check.module import (
    get_metadata,
)


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
