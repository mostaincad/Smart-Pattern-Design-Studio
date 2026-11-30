from typing import Tuple
import json
import os
from datetime import datetime
from models.project import SPDProject

def save_spd_project(project: SPDProject, file_path: str) -> Tuple[bool, str]:
    try:
        payload = {
            "format": "SPD_NATIVE_PROJECT",
            "saved_at": datetime.now().isoformat(),
            "project": project.to_dict()
        }
        tmp_path = file_path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2)
        os.replace(tmp_path, file_path)
        return True, f"Saved successfully to {file_path}"
    except Exception as exc:
        return False, f"Failed to save SPD file: {exc}"

def load_spd_project(file_path: str) -> Tuple[SPDProject, bool, str]:
    try:
        if not os.path.exists(file_path):
            return SPDProject(), False, "File does not exist."
        with open(file_path, "r", encoding="utf-8") as f:
            payload = json.load(f)
        if payload.get("format") != "SPD_NATIVE_PROJECT":
            return SPDProject(), False, "Invalid .SPD file signature."
        proj = SPDProject.from_dict(payload["project"])
        return proj, True, "Loaded successfully."
    except Exception as exc:
        return SPDProject(), False, f"Corrupt or unreadable .SPD file: {exc}"

