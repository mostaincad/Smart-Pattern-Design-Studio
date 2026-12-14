"""Head-less GUI harness for Smart Pattern Design Studio automated tests.

* Builds the fully attached main window exactly as main.py does (build_main_window()).
* Replaces modal dialogs with recorders that return deterministic answers, so every tool
  can be driven without a human (QInputDialog / QMessageBox / QFileDialog / QDialog.exec /
  QMenu.exec).
* Captures every Python exception raised inside Qt slots / event filters
  (PySide6 routes them through sys.excepthook) so a tool that "does nothing" because it
  crashed is reported as a failure, not as a success.
* Simulates real mouse input on the canvas viewport with QTest, so application-level and
  viewport event filters see the same events a user's mouse would produce.

Run with QT_QPA_PLATFORM=offscreen on machines without a display.
"""
from __future__ import annotations

import dataclasses
import hashlib
import json
import os
import sys
import traceback

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
# Tests never read or write the user's real editor settings (core/app_settings.py).
if not os.environ.get("SPD_SETTINGS_FILE"):
    import tempfile
    os.environ["SPD_SETTINGS_FILE"] = os.path.join(tempfile.mkdtemp(prefix="spd_test_settings_"), "spd_settings.ini")

from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QDialog,
    QFileDialog,
    QInputDialog,
    QMenu,
    QMessageBox,
)

_APP = None


def app() -> QApplication:
    global _APP
    inst = QApplication.instance()
    if inst is None:
        inst = QApplication([sys.argv[0] if sys.argv else "spd-tests"])
    _APP = inst
    return inst


class EventLog:
    def __init__(self):
        self.errors: list[str] = []
        self.dialogs: list[str] = []
        self.messages: list[str] = []
        self.menus: list[list[str]] = []

    def reset(self):
        self.errors.clear()
        self.dialogs.clear()
        self.messages.clear()
        self.menus.clear()


LOG = EventLog()


def _excepthook(exc_type, exc, tb):
    LOG.errors.append("".join(traceback.format_exception(exc_type, exc, tb)))


class DialogPolicy:
    """Answers given to modal dialogs. accept_custom_dialogs=False makes custom QDialog
    subclasses return Rejected so the test only verifies that they can be built."""
    accept_custom_dialogs = False
    accept_inputs = True


POLICY = DialogPolicy()
_INSTALLED = False


def install_dialog_stubs():
    global _INSTALLED
    if _INSTALLED:
        return
    _INSTALLED = True
    sys.excepthook = _excepthook

    def get_double(parent, title, label, value=0.0, *a, **k):
        LOG.dialogs.append(f"QInputDialog.getDouble:{title}")
        return float(value), POLICY.accept_inputs

    def get_int(parent, title, label, value=0, *a, **k):
        LOG.dialogs.append(f"QInputDialog.getInt:{title}")
        return int(value), POLICY.accept_inputs

    def get_text(parent, title, label, *a, **k):
        LOG.dialogs.append(f"QInputDialog.getText:{title}")
        text = k.get("text")
        if text is None:
            # (parent, title, label, echo, text)
            text = a[1] if len(a) >= 2 else ""
        return str(text), POLICY.accept_inputs

    def get_item(parent, title, label, items, current=0, *a, **k):
        LOG.dialogs.append(f"QInputDialog.getItem:{title}")
        items = list(items)
        if not items:
            return "", False
        return items[max(0, min(int(current), len(items) - 1))], POLICY.accept_inputs

    QInputDialog.getDouble = staticmethod(get_double)
    QInputDialog.getInt = staticmethod(get_int)
    QInputDialog.getText = staticmethod(get_text)
    QInputDialog.getItem = staticmethod(get_item)

    def mb(kind):
        def _f(parent, title, text="", *a, **k):
            LOG.dialogs.append(f"QMessageBox.{kind}:{title}")
            LOG.messages.append(f"{title}|{text}")
            return QMessageBox.StandardButton.Ok
        return staticmethod(_f)

    QMessageBox.information = mb("information")
    QMessageBox.warning = mb("warning")
    QMessageBox.critical = mb("critical")

    def mb_question(parent, title, text="", *a, **k):
        LOG.dialogs.append(f"QMessageBox.question:{title}")
        return QMessageBox.StandardButton.Yes
    QMessageBox.question = staticmethod(mb_question)

    def fd_open(*a, **k):
        LOG.dialogs.append("QFileDialog.getOpenFileName")
        return "", ""

    def fd_save(*a, **k):
        LOG.dialogs.append("QFileDialog.getSaveFileName")
        return "", ""

    def fd_dir(*a, **k):
        LOG.dialogs.append("QFileDialog.getExistingDirectory")
        return ""

    QFileDialog.getOpenFileName = staticmethod(fd_open)
    QFileDialog.getOpenFileNames = staticmethod(lambda *a, **k: ([], ""))
    QFileDialog.getSaveFileName = staticmethod(fd_save)
    QFileDialog.getExistingDirectory = staticmethod(fd_dir)

    def dialog_exec(self, *a, **k):
        LOG.dialogs.append(f"QDialog.exec:{type(self).__name__}:{self.windowTitle()}")
        if isinstance(self, QMessageBox):
            return int(QMessageBox.StandardButton.Ok.value) if hasattr(QMessageBox.StandardButton.Ok, "value") else 1024
        return 1 if POLICY.accept_custom_dialogs else 0

    QDialog.exec = dialog_exec
    QDialog.exec_ = dialog_exec

    # QMenu.exec cannot be replaced on the class (the binding ignores the override), so any
    # popup menu that opens is recorded and closed by a watchdog timer instead.
    _install_popup_watchdog()


_WATCHDOG = None


def _install_popup_watchdog():
    global _WATCHDOG
    from PySide6.QtCore import QTimer
    app()
    if _WATCHDOG is not None:
        return

    def _close_popups():
        pw = QApplication.activePopupWidget()
        if isinstance(pw, QMenu):
            LOG.dialogs.append(f"QMenu.exec:{len(pw.actions())}")
            LOG.menus.append([a.text() for a in pw.actions()])
            pw.close()
        mw = QApplication.activeModalWidget()
        if isinstance(mw, QDialog):
            LOG.dialogs.append(f"modal-watchdog:{type(mw).__name__}:{mw.windowTitle()}")
            mw.reject()
    _WATCHDOG = QTimer()
    _WATCHDOG.setInterval(30)
    _WATCHDOG.timeout.connect(_close_popups)
    _WATCHDOG.start()


def build_window(fresh_settings: bool = True):
    """Build the main window exactly as the application does, sized and shown off-screen.
    fresh_settings: start from a new, empty settings file (default) so that values persisted
    by one test module (unit, grid, layers) do not leak into the next."""
    if fresh_settings:
        import tempfile
        os.environ["SPD_SETTINGS_FILE"] = os.path.join(tempfile.mkdtemp(prefix="spd_test_settings_"), "spd_settings.ini")
    install_dialog_stubs()
    app()
    import main as spd_main
    # main.py installs its own sys.excepthook on import; put the recording hook back so
    # exceptions raised inside Qt slots / timers are counted as tool errors.
    sys.excepthook = _excepthook
    w = spd_main.build_main_window()
    sys.excepthook = _excepthook
    w.resize(1380, 840)
    w.show()
    # Several add-ons re-install their event filters on top 0.4 s / 0.5 s / 1.2 s / 1.5 s
    # after start-up; wait for that so tests see the same filter order as a real user.
    pump(1700)
    return w


def pump(ms: int = 20):
    QTest.qWait(ms)


def shutdown(w):
    """Detach application-wide event filters before teardown (prevents the shutdown
    segfault observed when Python objects are collected while Qt still dispatches)."""
    mgr = getattr(w, "tool_lifecycle", None)
    if mgr is not None and hasattr(mgr, "shutdown"):
        mgr.shutdown()
    else:
        from PySide6.QtCore import QObject
        inst = QApplication.instance()
        for obj in w.findChildren(QObject):
            try:
                inst.removeEventFilter(obj)
            except Exception:
                pass
    w.close()
    w.deleteLater()
    pump(30)


# ----------------------------------------------------------------------------- project state

def project_fingerprint(project) -> str:
    def default(o):
        if dataclasses.is_dataclass(o):
            return dataclasses.asdict(o)
        if isinstance(o, (set, frozenset)):
            return sorted(o)
        return str(o)
    pieces = []
    for p in getattr(project, "pieces", []):
        d = dataclasses.asdict(p) if dataclasses.is_dataclass(p) else dict(vars(p))
        pieces.append(d)
    blob = json.dumps(pieces, sort_keys=True, default=default)
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()


def piece_scene_point(w, piece, local_xy):
    px, py = piece.position
    return QPointF(float(px) + float(local_xy[0]), float(py) + float(local_xy[1]))


def scene_to_viewport(w, scene_pt: QPointF) -> QPoint:
    return w.canvas.mapFromScene(scene_pt)


def guarded(fn, *a, **k):
    """Run a synthetic input call. Python exceptions raised inside Qt overrides propagate
    back to the QTest call site; they are recorded as tool errors instead of aborting."""
    try:
        return fn(*a, **k)
    except Exception:
        LOG.errors.append(traceback.format_exc())
        return None


def click_scene(w, scene_pt: QPointF, button=Qt.MouseButton.LeftButton, modifiers=Qt.KeyboardModifier.NoModifier):
    vp = w.canvas.viewport()
    pos = scene_to_viewport(w, scene_pt)
    guarded(QTest.mouseMove, vp, pos)
    guarded(QTest.mouseClick, vp, button, modifiers, pos)
    pump(25)


def move_scene(w, scene_pt: QPointF):
    vp = w.canvas.viewport()
    guarded(QTest.mouseMove, vp, scene_to_viewport(w, scene_pt))
    pump(10)


def first_piece(w):
    pcs = list(getattr(w.project, "pieces", []))
    return pcs[0] if pcs else None


def select_first_piece(w):
    p = first_piece(w)
    if p is not None:
        w.selected_piece = p
        w.canvas.selected_piece_id = p.id
    return p


def edge_midpoint_local(piece, edge_idx=0):
    pts = piece.points
    a, b = pts[edge_idx % len(pts)], pts[(edge_idx + 1) % len(pts)]
    return ((a.x + b.x) / 2.0, (a.y + b.y) / 2.0)


def fit_project(w):
    w.canvas.zoom_to_piece(None)
    pump(20)
