from Tools.Garment_Tool.sub_tools.Notch_Seam.module import get_metadata


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
    assert meta["version"] == "1.0.0"
