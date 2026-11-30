from Tools.Garment_Construction.sub_tools.Symmetric_Piece_Fold.module import (
    get_metadata,
)


def test_isolated_metadata():
    meta = get_metadata()
    assert meta["isolated"] is True
