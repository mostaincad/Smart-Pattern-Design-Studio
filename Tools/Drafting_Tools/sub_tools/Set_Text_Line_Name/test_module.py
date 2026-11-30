from Tools.Drafting_Tools.sub_tools.Set_Text_Line_Name.module import get_metadata


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
