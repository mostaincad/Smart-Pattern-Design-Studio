MODULE_ID = "pattern_management.new_pattern"
MODULE_NAME = "New Pattern"
VERSION = "1.0.0"

def get_metadata() -> dict:
    return {"id": MODULE_ID, "name": MODULE_NAME, "version": VERSION, "isolated": True}
