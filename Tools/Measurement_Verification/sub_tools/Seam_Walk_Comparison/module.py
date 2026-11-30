MODULE_ID = "measurement_verification.seam_walk_comparison"
MODULE_NAME = "Seam Walk Comparison"
VERSION = "1.0.0"

def get_metadata() -> dict:
    return {"id": MODULE_ID, "name": MODULE_NAME, "version": VERSION, "isolated": True}
