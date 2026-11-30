from Tools.Geometry_Editing.sub_tools.Extend_Trim_Line.module import get_metadata


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
