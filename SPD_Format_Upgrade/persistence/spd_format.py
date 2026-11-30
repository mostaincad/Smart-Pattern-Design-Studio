from typing import Tuple
import json
import os
from datetime import datetime
from models.project import SPDProject

def _collect_grading_and_point_state(project: SPDProject) -> dict:
    state = {
        "x9_size_set": getattr(project, "x9_size_set", dict()) or dict(),
        "base_size": getattr(project, "base_size", "M"),
        "size_set": list(getattr(project, "size_set", list()) or list()),
        "pieces": list(),
    }
    for pi, piece in enumerate(getattr(project, "pieces", list())):
        pstate = {"index": pi, "points": list()}
        for qi, point in enumerate(getattr(piece, "points", list())):
            pstate["points"].append({
                "index": qi,
                "point_type": getattr(point, "point_type", "corner"),
                "is_grade_point": bool(getattr(point, "is_grade_point", True)),
                "x9_grade": getattr(point, "x9_grade", dict()) or dict(),
                "assigned_sizes": sorted(str(x) for x in (getattr(point, "_x9_assigned_sizes", set()) or set())),
            })
        state["pieces"].append(pstate)
    return state

def _restore_grading_and_point_state(project: SPDProject, state: dict):
    if not isinstance(state, dict) or not state:
        return
    if state.get("x9_size_set"):
        project.x9_size_set = state["x9_size_set"]
    if state.get("base_size"):
        project.base_size = state["base_size"]
    if state.get("size_set"):
        project.size_set = list(state["size_set"])
    for pstate in state.get("pieces", list()):
        pi = pstate.get("index")
        if not isinstance(pi, int) or pi < 0 or pi >= len(project.pieces):
            continue
        piece = project.pieces[pi]
        for qstate in pstate.get("points", list()):
            qi = qstate.get("index")
            if not isinstance(qi, int) or qi < 0 or qi >= len(piece.points):
                continue
            point = piece.points[qi]
            if "point_type" in qstate:
                point.point_type = qstate["point_type"]
            if "is_grade_point" in qstate:
                point.is_grade_point = bool(qstate["is_grade_point"])
            point.x9_grade = qstate.get("x9_grade", dict()) or dict()
            point._x9_assigned_sizes = set(qstate.get("assigned_sizes", list()) or list())

def save_spd_project(project: SPDProject, file_path: str) -> Tuple[bool, str]:
    try:
        if not file_path.lower().endswith(".spd"):
            file_path = file_path + ".spd"
        parent_dir = os.path.dirname(os.path.abspath(file_path))
        if parent_dir and not os.path.isdir(parent_dir):
            os.makedirs(parent_dir, exist_ok=True)
        payload = {
            "format": "SPD_NATIVE_PROJECT",
            "saved_at": datetime.now().isoformat(),
            "project": project.to_dict(),
            "__spd_x9_grading__": _collect_grading_and_point_state(project),
        }
        tmp_path = file_path + ".tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)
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
        _restore_grading_and_point_state(proj, payload.get("__spd_x9_grading__", dict()))
        return proj, True, "Loaded successfully."
    except Exception as exc:
        return SPDProject(), False, f"Corrupt or unreadable .SPD file: {exc}"
