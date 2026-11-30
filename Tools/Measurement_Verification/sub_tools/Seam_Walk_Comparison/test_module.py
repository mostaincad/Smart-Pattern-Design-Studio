from Tools.Measurement_Verification.sub_tools.Seam_Walk_Comparison.module import (
    get_metadata,
)


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
