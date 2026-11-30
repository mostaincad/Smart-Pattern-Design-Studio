from Tools.Garment_Construction.sub_tools.Intersection_Notch.module import get_metadata


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
