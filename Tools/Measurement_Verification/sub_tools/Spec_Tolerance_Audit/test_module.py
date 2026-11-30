from Tools.Measurement_Verification.sub_tools.Spec_Tolerance_Audit.module import (
    get_metadata,
)


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
