MODULE_ID = "measurement_verification.perimeter_area_check"
MODULE_NAME = "Perimeter Area Check"
VERSION = "1.0.0"

def get_metadata() -> dict:
    return {"id": MODULE_ID, "name": MODULE_NAME, "version": VERSION, "isolated": True}
