MODULE_ID = "measurement_verification.edge_length_check"
MODULE_NAME = "Edge Length Check"
VERSION = "1.0.0"

def get_metadata() -> dict:
    return {"id": MODULE_ID, "name": MODULE_NAME, "version": VERSION, "isolated": True}
