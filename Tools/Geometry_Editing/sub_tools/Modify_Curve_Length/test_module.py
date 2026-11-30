from Tools.Geometry_Editing.sub_tools.Modify_Curve_Length.module import get_metadata


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
