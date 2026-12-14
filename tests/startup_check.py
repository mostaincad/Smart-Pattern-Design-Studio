"""Application start-up / shut-down test (directive Phase 9).

Runs the real main.main() entry point, lets the event loop run, closes the window through
the normal quit path and verifies the process exits with code 0 (no crash on start, no
segfault on exit). Usage:  QT_QPA_PLATFORM=offscreen python tests/startup_check.py
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.argv = [os.path.join(ROOT, "main.py")]

from PySide6.QtCore import QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

import main as spd_main  # noqa: E402

_orig_exec = QApplication.exec


def _exec_then_quit(self=None):
    app = QApplication.instance()

    def _close():
        for tw in app.topLevelWidgets():
            if type(tw).__name__ == "MainWindow":
                print("STARTUP_OK window:", tw.windowTitle(), "| lifecycle:", hasattr(tw, "tool_lifecycle"),
                      "| active tool:", tw.tool_lifecycle.get_active_tool())
                tw.close()
        app.quit()
    QTimer.singleShot(1500, _close)
    return _orig_exec()


QApplication.exec = _exec_then_quit
try:
    spd_main.main()
except SystemExit as exc:
    print("EXIT_CODE", exc.code)
    sys.exit(exc.code)
