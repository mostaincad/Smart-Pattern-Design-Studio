"""Dynamic User Settings Store (`user_settings.json`) — Single Source of Truth with Zero Hardcoded Overrides."""
import json
import os

SETTINGS_PATH = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "user_settings.json")

SCHEMA_FALLBACKS = {
    "unit": "inch",
    "fabric_width": 65.0,
    "spacing": 0.0,
    "edge_margin": 0.0,
    "passes": 32,
    "gtol": 0.0,
    "parallel_workers": 4,
    "shrink_x": 0.0,
    "shrink_y": 0.0,
    "overlap_tolerance_mm": 0.0,
    "check_overlap_before_export": True,
    "auto_resolve_overlaps": True,
}

def load_user_settings():
    data = dict(SCHEMA_FALLBACKS)
    if os.path.isfile(SETTINGS_PATH):
        try:
            with open(SETTINGS_PATH, "r", encoding="utf-8") as fh:
                saved = json.load(fh)
            if isinstance(saved, dict):
                data.update(saved)
        except Exception:
            pass
    return data

def save_user_settings(updates):
    data = load_user_settings()
    if isinstance(updates, dict):
        data.update(updates)
    tmp = SETTINGS_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2)
    os.replace(tmp, SETTINGS_PATH)
    return data

def get_fabric_width_mm():
    s = load_user_settings()
    u = str(s.get("unit", "inch")).lower()
    w = float(s.get("fabric_width", 65.0))
    if u == "inch":
        return w * 25.4
    if u == "cm":
        return w * 10.0
    return w
