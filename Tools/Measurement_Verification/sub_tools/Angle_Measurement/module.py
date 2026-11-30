MODULE_ID = "measurement_verification.angle_measurement"
MODULE_NAME = "Angle Measurement"
VERSION = "1.0.0"

def get_metadata() -> dict:
    return {"id": MODULE_ID, "name": MODULE_NAME, "version": VERSION, "isolated": True}
