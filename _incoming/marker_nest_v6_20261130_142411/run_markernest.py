# -*- coding: utf-8 -*-
"""
MarkerNest Industrial Execution Entry-Point
Enables direct execution without relative import issues.
"""
import sys
import os

# Set root directory
root_dir = os.path.dirname(os.path.abspath(__file__))
if root_dir not in sys.path:
    sys.path.insert(0, root_dir)

# Execute via module loader
from markernest import gui

if __name__ == "__main__":
    if hasattr(gui, "main"):
        gui.main()
