MODULE_ID = "measurement_verification.point_to_point_distance"
MODULE_NAME = "Point To Point Distance"
VERSION = "1.0.0"

def get_metadata() -> dict:
    return {"id": MODULE_ID, "name": MODULE_NAME, "version": VERSION, "isolated": True}
