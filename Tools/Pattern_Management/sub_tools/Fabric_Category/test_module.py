from Tools.Pattern_Management.sub_tools.Fabric_Category.module import get_metadata


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
