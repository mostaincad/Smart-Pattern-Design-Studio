from Tools.Geometry_Editing.sub_tools.Align_Points_Horizontal.module import get_metadata


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
