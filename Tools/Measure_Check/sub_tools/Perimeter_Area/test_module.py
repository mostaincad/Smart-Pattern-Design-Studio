from Tools.Measure_Check.sub_tools.Perimeter_Area.module import get_metadata


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
    assert meta["version"] == "1.0.0"
