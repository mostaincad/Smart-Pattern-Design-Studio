import sys

from PySide6.QtWidgets import QApplication

from core.tool_mode_controller import attach_tool_mode_controller
from Tools.Geometry_Editing.sub_tools.Segment_Curve_Point_Suite.module import (
    attach_geom_segment_suite,
)
from ui.cad_event_fix import apply_clean_cad_fixes
from ui.main_window import MainWindow


def run_full_audit():
    app = QApplication.instance() or QApplication(sys.argv)
    w = MainWindow()
    apply_clean_cad_fixes(w)
    attach_tool_mode_controller(w)
    attach_geom_segment_suite(w)

    results = []
    # 1. Pattern Management
    w._update_toolbar("Pattern Management")
    results.append(("Pattern Management", w.canvas.interaction_mode == "SELECT"))

    # 2. Geometry Editing (Red Hover + Edge Selection + Point Edit)
    w._update_toolbar("Geometry Editing")
    gctrl = getattr(w, "_geom_seg_ctrl", None)
    results.append(("Geometry Editing Mode", w.canvas.interaction_mode == "POINT_EDIT" and gctrl is not None))

    # 3. Drafting Tools -> Parallel
    w._update_toolbar("Drafting Tools")
    w._on_subtool_triggered("Parallel")
    results.append(("Drafting Tools -> Parallel", w.canvas.interaction_mode == "PARALLEL_DRAG" and hasattr(w, "_cad_tool_filter")))

    # 4. Pattern Grading
    w._update_toolbar("Pattern Grading")
    results.append(("Pattern Grading", w.canvas.interaction_mode == "SELECT"))

    # 5. Measurement & Verification
    w._update_toolbar("Measurement & Verification")
    results.append(("Measurement & Verification", w.canvas.interaction_mode == "SELECT"))

    # 6. Garment Construction
    w._update_toolbar("Garment Construction")
    results.append(("Garment Construction", w.canvas.interaction_mode == "SELECT"))

    # 7. Shape Generator
    w._update_toolbar("Shape Generator")
    results.append(("Shape Generator", w.canvas.interaction_mode == "SELECT"))

    print("=== FULL TOOL REGRESSION AUDIT ===")
    all_ok = True
    for name, ok in results:
        status = "PASS" if ok else "FAIL"
        if not ok: all_ok = False
        print(f"  [{status}] {name}")
    assert all_ok, "One or more tools failed regression check!"
    print("=== ALL 7 TOOL CATEGORIES VERIFIED: 100% ACTIVE ===")

if __name__ == "__main__":
    run_full_audit()
