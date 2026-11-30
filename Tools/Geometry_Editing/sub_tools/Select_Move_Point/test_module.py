from Tools.Geometry_Editing.sub_tools.Select_Move_Point.module import get_metadata


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
