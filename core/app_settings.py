"""Persistent editor settings (2026-12 stage 2).

Before this module the Editor Settings dialog applied only unit, grid step and background to
the running window and nothing was stored: every other field (automatic backup, project
folder, default seam allowance / notch depth / corner, DXF options, layer numbers) was
decorative and all values were lost on restart.

Settings are kept in an INI file (QSettings IniFormat):
  * default location: <user config dir>/SmartPatternDesignStudio/spd_settings.ini
  * override with the environment variable SPD_SETTINGS_FILE (used by the tests).

Every value is validated (type, range, choice list) on load and on save; an invalid stored
value falls back to its default instead of breaking start-up.
"""
from __future__ import annotations

import os
import re

from PySide6.QtCore import QSettings, QStandardPaths

LAYER_KEYS = ("seam_allowance", "cut_line", "seam_line", "notches", "grain_line", "points")

# key: (default, kind, constraint)
SPEC = {
    "unit": ("cm", "choice", ("cm", "mm", "inch")),
    "grid_step_mm": (50.0, "float", (1.0, 200.0)),
    "show_grid": (True, "bool", None),
    "background": ("#FFFFFF", "color", None),
    "pick_tolerance_pct": (100, "int", (50, 300)),
    "default_sa_mm": (10.0, "float", (0.0, 1000.0)),
    "default_notch_depth_mm": (6.0, "float", (1.0, 30.0)),
    "default_corner": ("mitre", "choice", ("mitre", "bevel", "round")),
    "auto_backup": (True, "bool", None),
    "auto_backup_min": (5, "int", (1, 120)),
    "project_folder": ("", "str", None),
    "dxf_export_name": (True, "bool", None),
    "dxf_export_grain_notches": (True, "bool", None),
}
for _k in LAYER_KEYS:
    SPEC[f"layer/{_k}"] = (True, "bool", None)

_HEX = re.compile(r"^#[0-9A-Fa-f]{6}$")


def default_project_folder() -> str:
    return os.path.join(os.path.expanduser("~"), "SmartPatternDesignStudio")


def settings_path() -> str:
    env = os.environ.get("SPD_SETTINGS_FILE", "").strip()
    if env:
        return env
    base = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.GenericConfigLocation) or os.path.expanduser("~")
    return os.path.join(base, "SmartPatternDesignStudio", "spd_settings.ini")


def validate(key, value):
    """Return (ok, normalised_value)."""
    if key not in SPEC:
        return False, None
    default, kind, cons = SPEC[key]
    try:
        if kind == "bool":
            if isinstance(value, str):
                v = value.strip().lower()
                if v in ("true", "1", "yes"):
                    return True, True
                if v in ("false", "0", "no"):
                    return True, False
                return False, default
            return True, bool(value)
        if kind == "float":
            v = float(value)
            if v != v or not (cons[0] <= v <= cons[1]):
                return False, default
            return True, v
        if kind == "int":
            v = int(float(value))
            if not (cons[0] <= v <= cons[1]):
                return False, default
            return True, v
        if kind == "choice":
            v = str(value)
            return (v in cons), (v if v in cons else default)
        if kind == "color":
            v = str(value)
            return bool(_HEX.match(v)), (v.upper() if _HEX.match(v) else default)
        if kind == "str":
            return True, str(value)
    except (TypeError, ValueError):
        return False, default
    return False, default


class AppSettings:
    def __init__(self, path: str | None = None):
        self.path = path or settings_path()
        self.values = {k: spec[0] for k, spec in SPEC.items()}
        self.values["project_folder"] = default_project_folder()
        self.invalid_on_load = []

    # ------------------------------------------------------------------ persistence
    def _qs(self):
        d = os.path.dirname(self.path)
        if d:
            os.makedirs(d, exist_ok=True)
        return QSettings(self.path, QSettings.Format.IniFormat)

    def load(self):
        qs = self._qs()
        self.invalid_on_load = []
        for k in SPEC:
            if qs.contains(k):
                ok, v = validate(k, qs.value(k))
                if ok:
                    self.values[k] = v
                else:
                    self.invalid_on_load.append(k)
        if not self.values.get("project_folder"):
            self.values["project_folder"] = default_project_folder()
        return self

    def save(self):
        qs = self._qs()
        for k, v in self.values.items():
            qs.setValue(k, v)
        qs.sync()
        return qs.status() == QSettings.Status.NoError

    def reset_defaults(self):
        self.values = {k: spec[0] for k, spec in SPEC.items()}
        self.values["project_folder"] = default_project_folder()

    # ------------------------------------------------------------------ access
    def get(self, key):
        return self.values.get(key, SPEC[key][0] if key in SPEC else None)

    def set(self, key, value) -> bool:
        ok, v = validate(key, value)
        if ok:
            self.values[key] = v
        return ok

    def update(self, mapping: dict):
        """Validate everything first; apply only when all values are valid.
        Returns the list of invalid keys (empty on success)."""
        bad = [k for k, v in mapping.items() if not validate(k, v)[0]]
        if bad:
            return bad
        for k, v in mapping.items():
            self.values[k] = validate(k, v)[1]
        return []


# ---------------------------------------------------------------------------- helpers
def get_settings(mw=None) -> AppSettings:
    s = getattr(mw, "_spd_settings", None) if mw is not None else None
    if s is None:
        s = AppSettings().load()
        if mw is not None:
            mw._spd_settings = s
    return s


def apply_new_piece_defaults(mw, piece):
    """Default seam allowance / corner finish for a piece created by a drawing tool."""
    s = get_settings(mw)
    piece.seam_allowance_mm = float(s.get("default_sa_mm"))
    piece.join_style = s.get("default_corner")
    return piece


def default_notch_depth_mm(mw=None) -> float:
    try:
        return float(get_settings(mw).get("default_notch_depth_mm"))
    except Exception:
        return 6.0


def pick_tolerance_factor(mw=None) -> float:
    try:
        return float(get_settings(mw).get("pick_tolerance_pct")) / 100.0
    except Exception:
        return 1.0


def apply_to_window(mw):
    """Push the stored settings into the running window."""
    s = get_settings(mw)
    from PySide6.QtGui import QColor
    cv = mw.canvas
    if hasattr(mw, "unit_combo") and mw.unit_combo.currentText() != s.get("unit"):
        mw.unit_combo.setCurrentText(s.get("unit"))
    cv.grid_step_mm = float(s.get("grid_step_mm"))
    cv.show_grid = bool(s.get("show_grid"))
    act = getattr(mw, "_act_toggle_grid", None)
    if act is not None and act.isChecked() != cv.show_grid:
        act.blockSignals(True)
        act.setChecked(cv.show_grid)
        act.blockSignals(False)
    cv.setBackgroundBrush(QColor(s.get("background")))
    rp = getattr(mw, "right_panel", None)
    for k in LAYER_KEYS:
        vis = bool(s.get(f"layer/{k}"))
        cv.layer_visibility[k] = vis
        cb = getattr(rp, "layer_checks", {}).get(k) if rp is not None else None
        if cb is not None and cb.isChecked() != vis:
            cb.blockSignals(True)
            cb.setChecked(vis)
            cb.blockSignals(False)
    cv.viewport().update()
    try:
        cv.render_project(mw.project)
    except Exception:
        pass
    _restart_autobackup(mw)


# ---------------------------------------------------------------------------- auto-backup
def autobackup_path(mw) -> str:
    s = get_settings(mw)
    folder = os.path.join(s.get("project_folder") or default_project_folder(), "autosave")
    cur = getattr(mw, "current_file_path", None)
    stem = os.path.splitext(os.path.basename(cur))[0] if cur else "untitled"
    stem = re.sub(r"[^A-Za-z0-9 _.-]", "_", stem) or "untitled"
    return os.path.join(folder, f"autosave_{stem}.spd")


def run_autobackup(mw, force: bool = False):
    """Write the rolling backup copy (one file per project name, overwritten each time;
    the user's own file is never touched). Returns the path written or None."""
    s = get_settings(mw)
    if not s.get("auto_backup") and not force:
        return None
    try:
        import dataclasses
        import json
        sig = json.dumps([dataclasses.asdict(p) for p in mw.project.pieces], sort_keys=True, default=str)
    except Exception:
        sig = None
    if not force and sig is not None and sig == getattr(mw, "_spd_autobackup_sig", None):
        return None
    path = autobackup_path(mw)
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        from persistence.spd_format import save_spd_project
        ok, _msg = save_spd_project(mw.project, path)
    except Exception as exc:
        try:
            mw.statusBar().showMessage(f"Automatic backup failed: {exc}", 5000)
        except Exception:
            pass
        return None
    if ok is False:
        return None
    mw._spd_autobackup_sig = sig
    return path


def _restart_autobackup(mw):
    from PySide6.QtCore import QTimer
    s = get_settings(mw)
    t = getattr(mw, "_spd_autobackup_timer", None)
    if t is None:
        t = QTimer(mw)
        t.timeout.connect(lambda: run_autobackup(mw))
        mw._spd_autobackup_timer = t
    t.stop()
    if s.get("auto_backup"):
        t.start(int(s.get("auto_backup_min")) * 60 * 1000)


def attach_app_settings(mw):
    """Load the stored settings at start-up, apply them and keep them in step with the
    controls that change them outside the dialog (unit combo, View > Toggle Grid, Layers
    Visibility check boxes)."""
    s = get_settings(mw)
    if s.invalid_on_load:
        try:
            mw.statusBar().showMessage(
                "Settings: invalid stored value(s) replaced by defaults: " + ", ".join(s.invalid_on_load), 6000)
        except Exception:
            pass
    apply_to_window(mw)
    if hasattr(mw, "unit_combo"):
        mw.unit_combo.currentTextChanged.connect(lambda u: mw._persist_setting("unit", u))
    rp = getattr(mw, "right_panel", None)
    if rp is not None and hasattr(rp, "layer_toggled"):
        rp.layer_toggled.connect(lambda k, v: mw._persist_setting(f"layer/{k}", v))
    return s
