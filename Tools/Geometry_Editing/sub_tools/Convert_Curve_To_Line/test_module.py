from Tools.Geometry_Editing.sub_tools.Convert_Curve_To_Line.module import get_metadata


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
