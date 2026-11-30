MODULE_ID = "measurement_verification.curve_arc_length"
MODULE_NAME = "Curve Arc Length"
VERSION = "1.0.0"

def get_metadata() -> dict:
    return {"id": MODULE_ID, "name": MODULE_NAME, "version": VERSION, "isolated": True}
