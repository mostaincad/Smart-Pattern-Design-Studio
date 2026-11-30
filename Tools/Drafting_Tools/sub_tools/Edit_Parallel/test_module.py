from Tools.Drafting_Tools.sub_tools.Edit_Parallel.module import get_metadata


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
