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


# --- SPD X9 grading metadata persistence compatibility layer ---
import os as _spd_x9_os
import json as _spd_x9_json
import tempfile as _spd_x9_tempfile

_spd_x9_original_save = save_spd_project
_spd_x9_original_load = load_spd_project

def _spd_x9_find_project(obj):
    if hasattr(obj, "pieces") and isinstance(getattr(obj, "pieces", None), list):
        return obj
    if isinstance(obj, (tuple, list)):
        for item in obj:
            found = _spd_x9_find_project(item)
            if found is not None:
                return found
    return None

def _spd_x9_find_path(args, kwargs):
    for key in ("file_path", "filepath", "path", "filename"):
        val = kwargs.get(key)
        if isinstance(val, (str, bytes, _spd_x9_os.PathLike)):
            return _spd_x9_os.fspath(val)
    for val in args:
        if isinstance(val, (str, bytes, _spd_x9_os.PathLike)):
            return _spd_x9_os.fspath(val)
    return None

def _spd_x9_state(project):
    state = {
        "x9_size_set": getattr(project, "x9_size_set", {}) or {},
        "base_size": getattr(project, "base_size", "M"),
        "size_set": getattr(project, "size_set", []) or [],
        "pieces": []
    }
    for pi, piece in enumerate(project.pieces):
        pstate = {"index": pi, "points": []}
        for qi, point in enumerate(getattr(piece, "points", [])):
            pstate["points"].append({
                "index": qi,
                "x9_grade": getattr(point, "x9_grade", {}) or {},
                "assigned_sizes": sorted(str(x) for x in (getattr(point, "_x9_assigned_sizes", set()) or set()))
            })
        state["pieces"].append(pstate)
    return state

def _spd_x9_write(path, project):
    if not path or not _spd_x9_os.path.isfile(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        payload = _spd_x9_json.load(f)
    if not isinstance(payload, dict):
        raise ValueError("SPD JSON root is not an object; grading metadata not saved")
    payload["__spd_x9_grading__"] = _spd_x9_state(project)
    folder = _spd_x9_os.path.dirname(_spd_x9_os.path.abspath(path))
    fd, tmp = _spd_x9_tempfile.mkstemp(prefix=".spd_x9_", suffix=".tmp", dir=folder)
    try:
        with _spd_x9_os.fdopen(fd, "w", encoding="utf-8") as f:
            _spd_x9_json.dump(payload, f, ensure_ascii=False, indent=2)
        _spd_x9_os.replace(tmp, path)
    except Exception:
        try: _spd_x9_os.unlink(tmp)
        except Exception: pass
        raise

def _spd_x9_restore(path, result):
    if not path or not _spd_x9_os.path.isfile(path):
        return result
    with open(path, "r", encoding="utf-8") as f:
        payload = _spd_x9_json.load(f)
    state = payload.get("__spd_x9_grading__", {}) if isinstance(payload, dict) else {}
    if not isinstance(state, dict) or not state:
        return result
    project = _spd_x9_find_project(result)
    if project is None:
        return result
    project.x9_size_set = state.get("x9_size_set", {}) or {}
    project.base_size = state.get("base_size", getattr(project, "base_size", "M"))
    project.size_set = state.get("size_set", getattr(project, "size_set", [])) or []
    for pstate in state.get("pieces", []):
        pi = pstate.get("index")
        if not isinstance(pi, int) or pi < 0 or pi >= len(project.pieces):
            continue
        piece = project.pieces[pi]
        for qstate in pstate.get("points", []):
            qi = qstate.get("index")
            if not isinstance(qi, int) or qi < 0 or qi >= len(piece.points):
                continue
            point = piece.points[qi]
            point.x9_grade = qstate.get("x9_grade", {}) or {}
            point._x9_assigned_sizes = set(qstate.get("assigned_sizes", []) or [])
    return result

def save_spd_project(*args, **kwargs):
    result = _spd_x9_original_save(*args, **kwargs)
    project = _spd_x9_find_project(args) or _spd_x9_find_project(kwargs)
    path = _spd_x9_find_path(args, kwargs)
    if project is not None:
        _spd_x9_write(path, project)
    return result

def load_spd_project(*args, **kwargs):
    result = _spd_x9_original_load(*args, **kwargs)
    path = _spd_x9_find_path(args, kwargs)
    return _spd_x9_restore(path, result)
# --- end SPD X9 grading metadata persistence compatibility layer ---


# --- SPD X9 grading metadata persistence compatibility layer ---
import os as _spd_x9_os
import json as _spd_x9_json
import tempfile as _spd_x9_tempfile

_spd_x9_original_save = save_spd_project
_spd_x9_original_load = load_spd_project

def _spd_x9_find_project(obj):
    if hasattr(obj, "pieces") and isinstance(getattr(obj, "pieces", None), list):
        return obj
    if isinstance(obj, (tuple, list)):
        for item in obj:
            found = _spd_x9_find_project(item)
            if found is not None:
                return found
    return None

def _spd_x9_find_path(args, kwargs):
    for key in ("file_path", "filepath", "path", "filename"):
        val = kwargs.get(key)
        if isinstance(val, (str, bytes, _spd_x9_os.PathLike)):
            return _spd_x9_os.fspath(val)
    for val in args:
        if isinstance(val, (str, bytes, _spd_x9_os.PathLike)):
            return _spd_x9_os.fspath(val)
    return None

def _spd_x9_state(project):
    state = {
        "x9_size_set": getattr(project, "x9_size_set", {}) or {},
        "base_size": getattr(project, "base_size", "M"),
        "size_set": getattr(project, "size_set", []) or [],
        "pieces": []
    }
    for pi, piece in enumerate(project.pieces):
        pstate = {"index": pi, "points": []}
        for qi, point in enumerate(getattr(piece, "points", [])):
            pstate["points"].append({
                "index": qi,
                "x9_grade": getattr(point, "x9_grade", {}) or {},
                "assigned_sizes": sorted(str(x) for x in (getattr(point, "_x9_assigned_sizes", set()) or set()))
            })
        state["pieces"].append(pstate)
    return state

def _spd_x9_write(path, project):
    if not path or not _spd_x9_os.path.isfile(path):
        return
    with open(path, "r", encoding="utf-8") as f:
        payload = _spd_x9_json.load(f)
    if not isinstance(payload, dict):
        raise ValueError("SPD JSON root is not an object; grading metadata not saved")
    payload["__spd_x9_grading__"] = _spd_x9_state(project)
    folder = _spd_x9_os.path.dirname(_spd_x9_os.path.abspath(path))
    fd, tmp = _spd_x9_tempfile.mkstemp(prefix=".spd_x9_", suffix=".tmp", dir=folder)
    try:
        with _spd_x9_os.fdopen(fd, "w", encoding="utf-8") as f:
            _spd_x9_json.dump(payload, f, ensure_ascii=False, indent=2)
        _spd_x9_os.replace(tmp, path)
    except Exception:
        try: _spd_x9_os.unlink(tmp)
        except Exception: pass
        raise

def _spd_x9_restore(path, result):
    if not path or not _spd_x9_os.path.isfile(path):
        return result
    with open(path, "r", encoding="utf-8") as f:
        payload = _spd_x9_json.load(f)
    state = payload.get("__spd_x9_grading__", {}) if isinstance(payload, dict) else {}
    if not isinstance(state, dict) or not state:
        return result
    project = _spd_x9_find_project(result)
    if project is None:
        return result
    project.x9_size_set = state.get("x9_size_set", {}) or {}
    project.base_size = state.get("base_size", getattr(project, "base_size", "M"))
    project.size_set = state.get("size_set", getattr(project, "size_set", [])) or []
    for pstate in state.get("pieces", []):
        pi = pstate.get("index")
        if not isinstance(pi, int) or pi < 0 or pi >= len(project.pieces):
            continue
        piece = project.pieces[pi]
        for qstate in pstate.get("points", []):
            qi = qstate.get("index")
            if not isinstance(qi, int) or qi < 0 or qi >= len(piece.points):
                continue
            point = piece.points[qi]
            point.x9_grade = qstate.get("x9_grade", {}) or {}
            point._x9_assigned_sizes = set(qstate.get("assigned_sizes", []) or [])
    return result

def save_spd_project(*args, **kwargs):
    result = _spd_x9_original_save(*args, **kwargs)
    project = _spd_x9_find_project(args) or _spd_x9_find_project(kwargs)
    path = _spd_x9_find_path(args, kwargs)
    if project is not None:
        _spd_x9_write(path, project)
    return result

def load_spd_project(*args, **kwargs):
    result = _spd_x9_original_load(*args, **kwargs)
    path = _spd_x9_find_path(args, kwargs)
    return _spd_x9_restore(path, result)
# --- end SPD X9 grading metadata persistence compatibility layer ---
