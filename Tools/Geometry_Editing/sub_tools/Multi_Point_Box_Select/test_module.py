from Tools.Geometry_Editing.sub_tools.Multi_Point_Box_Select.module import get_metadata


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
