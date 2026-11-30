MODULE_ID = "pattern_management.export_pdf"
MODULE_NAME = "Export PDF"
VERSION = "1.0.0"

def get_metadata() -> dict:
    return {"id": MODULE_ID, "name": MODULE_NAME, "version": VERSION, "isolated": True}
