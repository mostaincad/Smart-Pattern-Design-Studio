from Tools.Shape_Generator.sub_tools.Excel_Spec_To_Pattern.module import get_metadata


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
