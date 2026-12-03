MODULE_ID = "garment_construction.symmetric_piece_fold"
MODULE_NAME = "Symmetric Piece Fold"
VERSION = "2.0.0"

from Tools.Garment_Construction.sub_tools.Pro_CAD_Symmetry_Suite.module import fold_or_unfold_symmetry

def get_metadata() -> dict:
    return {"id": MODULE_ID, "name": MODULE_NAME, "version": VERSION, "isolated": False}

def execute(context: dict = None) -> dict:
    ctx = context or dict()
    piece = ctx.get("piece")
    if piece is None:
        return {"ok": False, "message": "Select a pattern piece first."}
    ok = fold_or_unfold_symmetry(piece)
    return {"ok": ok, "message": "Symmetric Piece Fold / Unfold Applied" if ok else "Unable to fold/unfold piece."}
