from Tools.Pattern_Management.sub_tools.Open_Project.module import get_metadata


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
