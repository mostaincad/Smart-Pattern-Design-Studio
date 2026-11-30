MODULE_ID = "measurement_verification.production_techpack_report"
MODULE_NAME = "Production Techpack Report"
VERSION = "1.0.0"

def get_metadata() -> dict:
    return {"id": MODULE_ID, "name": MODULE_NAME, "version": VERSION, "isolated": True}
