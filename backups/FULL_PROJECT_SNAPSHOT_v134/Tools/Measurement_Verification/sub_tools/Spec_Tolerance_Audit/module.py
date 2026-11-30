MODULE_ID = "measurement_verification.spec_tolerance_audit"
MODULE_NAME = "Spec Tolerance Audit"
VERSION = "1.0.0"

def get_metadata() -> dict:
    return {"id": MODULE_ID, "name": MODULE_NAME, "version": VERSION, "isolated": True}
