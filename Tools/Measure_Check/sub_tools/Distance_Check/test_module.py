from Tools.Measure_Check.sub_tools.Distance_Check.module import get_metadata


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
    assert meta["version"] == "1.0.0"
