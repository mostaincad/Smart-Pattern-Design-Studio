MODULE_ID = "measurement_verification.toggle_live_dimensions"
MODULE_NAME = "Toggle Live Dimensions"
VERSION = "1.0.0"

def get_metadata() -> dict:
    return {"id": MODULE_ID, "name": MODULE_NAME, "version": VERSION, "isolated": True}
