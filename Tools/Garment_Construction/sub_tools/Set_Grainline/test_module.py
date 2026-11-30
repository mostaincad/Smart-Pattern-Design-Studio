from Tools.Garment_Construction.sub_tools.Set_Grainline.module import get_metadata


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
