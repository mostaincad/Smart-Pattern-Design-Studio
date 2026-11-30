from typing import Tuple, Dict, Any
import json
import os
import struct
import zlib
from datetime import datetime
from models.project import SPDProject

SPDBIN_MAGIC = b"SPDBIN\r\n"
HEADER_FMT = "<8sHHIQIQII20s"
HEADER_SIZE = struct.calcsize(HEADER_FMT)
DIR_ENTRY_FMT = "<4sHHQQQI"
DIR_ENTRY_SIZE = struct.calcsize(DIR_ENTRY_FMT)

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

def _pack_spdbin(project: SPDProject) -> bytes:
    """Serialize SPDProject into modular, compressed, CRC32-verified SPDBIN v2.0 container."""
    proj_dict = project.to_dict()
    grad_state = _collect_grading_and_point_state(project)

    meta_payload = json.dumps({
        "format": "SPD_NATIVE_PROJECT",
        "binary_schema": "2.0.0",
        "saved_at": datetime.now().isoformat(),
        "project_name": proj_dict.get("project_name", ""),
        "style_code": proj_dict.get("style_code", ""),
        "buyer": proj_dict.get("buyer", ""),
        "base_size": proj_dict.get("base_size", "M"),
        "size_set": proj_dict.get("size_set", []),
        "unit": proj_dict.get("unit", "cm"),
        "schema_version": proj_dict.get("schema_version", "1.0.0"),
        "x9_size_set": proj_dict.get("x9_size_set", {}),
    }, ensure_ascii=False).encode("utf-8")

    geom_payload = json.dumps({
        "pieces": proj_dict.get("pieces", [])
    }, ensure_ascii=False).encode("utf-8")

    grad_payload = json.dumps(grad_state, ensure_ascii=False).encode("utf-8")

    sections_raw = [
        (b"META", 1, meta_payload),
        (b"GEOM", 1, geom_payload),
        (b"GRAD", 1, grad_payload),
    ]

    offset = HEADER_SIZE
    body = bytearray()
    dir_entries = bytearray()

    for tag, ver, raw_bytes in sections_raw:
        raw_len = len(raw_bytes)
        crc = zlib.crc32(raw_bytes) & 0xFFFFFFFF
        comp_bytes = zlib.compress(raw_bytes, level=6)
        comp_len = len(comp_bytes)
        dir_entries.extend(struct.pack(
            DIR_ENTRY_FMT, tag, ver, 1, offset, comp_len, raw_len, crc
        ))
        body.extend(comp_bytes)
        offset += comp_len

    dir_offset = offset
    total_size = dir_offset + len(dir_entries)
    flags = 1  # Bit 0: zlib compressed

    header_wo_crc = struct.pack(
        "<8sHHIQIQI",
        SPDBIN_MAGIC, 0x0200, 0x0200, HEADER_SIZE,
        dir_offset, len(sections_raw), total_size, flags
    )
    header_crc = zlib.crc32(header_wo_crc) & 0xFFFFFFFF
    header = struct.pack(
        HEADER_FMT,
        SPDBIN_MAGIC, 0x0200, 0x0200, HEADER_SIZE,
        dir_offset, len(sections_raw), total_size, flags,
        header_crc, b"\x00" * 20
    )
    return bytes(header + body + dir_entries)

def _unpack_spdbin(raw_file: bytes) -> Tuple[SPDProject, bool, str]:
    """Validate and deserialize SPDBIN v2.0 container."""
    if len(raw_file) < HEADER_SIZE:
        return SPDProject(), False, "Corrupt .SPD file: header truncated."

    (magic, fmt_ver, min_ver, hdr_size, dir_offset, sec_count,
     total_size, flags, hdr_crc, _) = struct.unpack(HEADER_FMT, raw_file[:HEADER_SIZE])

    if magic != SPDBIN_MAGIC:
        return SPDProject(), False, "Invalid SPDBIN magic signature."
    if len(raw_file) < total_size:
        return SPDProject(), False, "Truncated .SPD binary file."

    calc_hdr_crc = zlib.crc32(raw_file[:40]) & 0xFFFFFFFF
    if calc_hdr_crc != hdr_crc:
        return SPDProject(), False, "Corrupt .SPD header checksum mismatch."

    if dir_offset + (sec_count * DIR_ENTRY_SIZE) > len(raw_file):
        return SPDProject(), False, "Invalid section directory bounds."

    sections: Dict[bytes, bytes] = {}
    for i in range(sec_count):
        pos = dir_offset + i * DIR_ENTRY_SIZE
        tag, ver, comp_type, off, c_size, u_size, crc = struct.unpack(
            DIR_ENTRY_FMT, raw_file[pos:pos + DIR_ENTRY_SIZE]
        )
        if off + c_size > len(raw_file):
            return SPDProject(), False, f"Section {tag.decode('ascii', 'ignore')} out of bounds."
        chunk = raw_file[off:off + c_size]
        if comp_type == 1:
            chunk = zlib.decompress(chunk)
        if (zlib.crc32(chunk) & 0xFFFFFFFF) != crc:
            return SPDProject(), False, f"Checksum mismatch in section {tag.decode('ascii', 'ignore')}."
        sections[tag] = chunk

    if b"META" not in sections or b"GEOM" not in sections:
        return SPDProject(), False, "Missing mandatory META or GEOM sections."

    meta_data = json.loads(sections[b"META"].decode("utf-8"))
    geom_data = json.loads(sections[b"GEOM"].decode("utf-8"))
    meta_data["pieces"] = geom_data.get("pieces", [])

    proj = SPDProject.from_dict(meta_data)
    if b"GRAD" in sections:
        grad_data = json.loads(sections[b"GRAD"].decode("utf-8"))
        _restore_grading_and_point_state(proj, grad_data)

    return proj, True, "Loaded SPDBIN v2.0 successfully."

def save_spd_project(project: SPDProject, file_path: str, as_json: bool = False) -> Tuple[bool, str]:
    """Save project as SPDBIN v2.0 binary (default) or legacy JSON if requested."""
    try:
        if not file_path.lower().endswith(".spd"):
            file_path = file_path + ".spd"
        parent_dir = os.path.dirname(os.path.abspath(file_path))
        if parent_dir and not os.path.isdir(parent_dir):
            os.makedirs(parent_dir, exist_ok=True)
        tmp_path = file_path + ".tmp"

        if as_json:
            payload = {
                "format": "SPD_NATIVE_PROJECT",
                "saved_at": datetime.now().isoformat(),
                "project": project.to_dict(),
                "__spd_x9_grading__": _collect_grading_and_point_state(project),
            }
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(payload, f, ensure_ascii=False, indent=2)
        else:
            binary_blob = _pack_spdbin(project)
            with open(tmp_path, "wb") as f:
                f.write(binary_blob)

        os.replace(tmp_path, file_path)
        return True, f"Saved successfully to {file_path}"
    except Exception as exc:
        return False, f"Failed to save SPD file: {exc}"

def load_spd_project(file_path: str) -> Tuple[SPDProject, bool, str]:
    """Universal loader for SPDBIN v2.0, ZIP .SPD, Raw Zlib .SPD, Custom Header .SPD, and JSON .SPD."""
    try:
        if not os.path.exists(file_path):
            return SPDProject(), False, "File does not exist."
        with open(file_path, "rb") as f:
            raw_data = f.read()

        # 1. SPDBIN v2.0 Binary Container
        if raw_data.startswith(SPDBIN_MAGIC):
            return _unpack_spdbin(raw_data)

        # 2. ZIP-based .SPD Container (PK header)
        if raw_data.startswith(b"PK\x03\x04"):
            import zipfile, io
            with zipfile.ZipFile(io.BytesIO(raw_data), "r") as zf:
                json_names = [n for n in zf.namelist() if n.lower().endswith(".json")]
                if not json_names:
                    return SPDProject(), False, "ZIP .SPD archive contains no project JSON."
                target_name = next((n for n in json_names if "project" in n.lower()), json_names[0])
                payload = json.loads(zf.read(target_name).decode("utf-8-sig"))
                proj_dict = payload.get("project", payload) if isinstance(payload, dict) else dict()
                proj = SPDProject.from_dict(proj_dict)
                if isinstance(payload, dict):
                    _restore_grading_and_point_state(proj, payload.get("__spd_x9_grading__", dict()))
                return proj, True, "Loaded ZIP-container .SPD successfully."

        # 3. Try raw zlib decompression (at offset 0 or after custom 8..64 byte binary header)
        for skip in (0, 4, 8, 12, 16, 20, 24, 32, 48, 64):
            if skip >= len(raw_data):
                break
            try:
                decompressed = zlib.decompress(raw_data[skip:])
                payload = json.loads(decompressed.decode("utf-8-sig"))
                if isinstance(payload, dict):
                    proj_dict = payload.get("project", payload)
                    proj = SPDProject.from_dict(proj_dict)
                    _restore_grading_and_point_state(proj, payload.get("__spd_x9_grading__", dict()))
                    return proj, True, "Loaded compressed binary .SPD successfully."
            except Exception:
                pass

        # 4. Scan for embedded zlib stream magic (0x78 0x9C / 0x78 0xDA / 0x78 0x01)
        for z_sig in (b"\x78\x9c", b"\x78\xda", b"\x78\x01"):
            pos = raw_data.find(z_sig)
            while pos != -1 and pos < 512:
                try:
                    decompressed = zlib.decompress(raw_data[pos:])
                    payload = json.loads(decompressed.decode("utf-8-sig"))
                    if isinstance(payload, dict):
                        proj_dict = payload.get("project", payload)
                        proj = SPDProject.from_dict(proj_dict)
                        _restore_grading_and_point_state(proj, payload.get("__spd_x9_grading__", dict()))
                        return proj, True, "Loaded embedded-stream .SPD successfully."
                except Exception:
                    pass
                pos = raw_data.find(z_sig, pos + 1)

        # 5. Legacy Plain JSON .SPD format
        payload = json.loads(raw_data.decode("utf-8-sig"))
        if isinstance(payload, dict) and "project" in payload:
            proj = SPDProject.from_dict(payload["project"])
            _restore_grading_and_point_state(proj, payload.get("__spd_x9_grading__", dict()))
            return proj, True, "Loaded legacy JSON .SPD successfully."
        if isinstance(payload, dict) and "pieces" in payload:
            proj = SPDProject.from_dict(payload)
            return proj, True, "Loaded JSON .SPD successfully."
        return SPDProject(), False, "Invalid .SPD file signature."
    except Exception as exc:
        return SPDProject(), False, f"Corrupt or unreadable .SPD file: {exc}"
