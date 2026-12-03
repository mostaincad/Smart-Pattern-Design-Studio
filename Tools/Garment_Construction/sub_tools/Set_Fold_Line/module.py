MODULE_ID = "garment_construction.set_fold_line"
MODULE_NAME = "Set Fold Line"
VERSION = "2.0.0"

from Tools.Garment_Construction.symmetry_fold_engine import define_symmetry_axis

def get_metadata() -> dict:
    return {"id": MODULE_ID, "name": MODULE_NAME, "version": VERSION, "isolated": False}

def execute(context: dict = None) -> dict:
    ctx = context or dict()
    piece = ctx.get("piece")
    edge_idx = int(ctx.get("edge_idx", -1))
    if piece is None:
        return {"ok": False, "message": "Select a pattern piece first."}
    ok = define_symmetry_axis(piece, edge_idx=edge_idx)
    if ok:
        piece.symmetry_edge_idx = int(getattr(piece, "fold_edge_idx", 0))
    return {"ok": ok, "message": "Fold / Symmetry Axis Set" if ok else "Unable to set fold line."}
