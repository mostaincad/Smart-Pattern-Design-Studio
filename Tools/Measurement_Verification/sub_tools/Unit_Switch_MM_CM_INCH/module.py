MODULE_ID = "measurement_verification.unit_switch_mm_cm_inch"
MODULE_NAME = "Unit Switch MM CM INCH"
VERSION = "1.0.0"

def get_metadata() -> dict:
    return {"id": MODULE_ID, "name": MODULE_NAME, "version": VERSION, "isolated": True}
