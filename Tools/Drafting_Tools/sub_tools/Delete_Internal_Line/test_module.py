from Tools.Drafting_Tools.sub_tools.Delete_Internal_Line.module import get_metadata


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
