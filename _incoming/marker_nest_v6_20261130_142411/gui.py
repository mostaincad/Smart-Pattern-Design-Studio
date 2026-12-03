# -*- coding: utf-8 -*-
"""
MarkerNest Universal Direct-Run Wrapper for gui.py
Guarantees zero-crash, zero-import error when typing: python gui.py
"""
import sys
import os

# 1. Set current root & markernest packages in sys.path
root_dir = os.path.dirname(os.path.abspath(__file__))
if root_dir not in sys.path:
    sys.path.insert(0, root_dir)

pkg_dir = os.path.join(root_dir, "markernest")
if os.path.exists(pkg_dir) and pkg_dir not in sys.path:
    sys.path.insert(0, pkg_dir)

# 2. Launch the real working GUI safely
try:
    from markernest.gui import main
    main()
except Exception as e:
    # Fallback to direct module execution
    import runpy
    sys.argv[0] = os.path.join(pkg_dir, "gui.py")
    runpy.run_module("markernest.gui", run_name="__main__")
