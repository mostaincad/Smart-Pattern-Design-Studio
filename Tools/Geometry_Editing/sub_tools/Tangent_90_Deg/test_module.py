from Tools.Geometry_Editing.sub_tools.Tangent_90_Deg.module import get_metadata


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
