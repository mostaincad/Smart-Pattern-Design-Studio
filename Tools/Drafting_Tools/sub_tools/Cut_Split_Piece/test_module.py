from Tools.Drafting_Tools.sub_tools.Cut_Split_Piece.module import get_metadata


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
