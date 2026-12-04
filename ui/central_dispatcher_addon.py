from PySide6.QtCore import Qt
"""
Smart Pattern Design Studio - Central Command Dispatcher Addon
Developer: Md. Mostain Billah | Apparels Village Limited
Hooks directly into w._run_cmd to guarantee execution across ALL modes.
"""
from Tools.Pattern_Management.sub_tools.Piece_Shrinkage import module as shrink_tool
from Tools.Shape_Generator.sub_tools.Slash_Spread import module as slash_tool

from Tools.Garment_Construction.sub_tools.Create_Dart import module as dart_tool
from Tools.Garment_Construction.sub_tools.Pro_CAD_Symmetry_Suite import (
    module as sym_suite,
)
from Tools.Measurement_Verification.sub_tools.Seam_Walk import module as walk_tool


def install_central_dispatcher(w):
    try:
        orig_run_cmd = getattr(w, '_run_cmd', None)

        def master_run_cmd(name: str):
            if hasattr(w, "_highlight_ribbon_tool"):
                w._highlight_ribbon_tool(name)
            if name in ("Convert Curve to Line", "Curve to Line"):
                if getattr(w, "selected_piece", None) is None and getattr(w.project, "pieces", None):
                    w.selected_piece = next(iter(w.project.pieces))
                    w.canvas.selected_piece_id = w.selected_piece.id
                w.active_command = "Convert Curve to Line"
                w.canvas.set_mode("CLICK_ACTION")
                w.canvas.viewport().setCursor(Qt.CursorShape.CrossCursor)
                w.statusBar().showMessage("Convert Curve to Line [ACTIVE - BLUE]: Click any boundary or internal curve to straighten at one click.", 6000)
                return
            cmd_name = (name or "").strip()
            print(f"[Central_Dispatcher] Executing CAD Command: '{cmd_name}'")

            # 1. Seam Walk
            if "Seam Walk" in cmd_name or "Walking" in cmd_name:
                walk_tool.execute(w)
                return True

            # 2. Clean Flip Horizontal
            if cmd_name == "Flip Horizontal":
                sym_suite.clean_flip_piece(w, horizontal=True)
                return True

            # 3. Clean Flip Vertical (Intercepts and eliminates starburst bug)
            if cmd_name == "Flip Vertical":
                # Clean any legacy starburst projection lines from active piece
                piece = getattr(w, 'selected_piece', None)
                if piece and hasattr(piece, 'internal_lines'):
                    piece.internal_lines = [l for l in piece.internal_lines if getattr(l, 'label', '') != "STARBURST"]
                sym_suite.clean_flip_piece(w, horizontal=False)
                return True

            # 4. Symmetry Fold / Unfold
            if "Symmetric Piece (Fold)" in cmd_name or "Unfold Symmetric" in cmd_name or cmd_name == "Unfold":
                sym_suite.toggle_unfold_fold(w)
                return True

            # 5. Define Symmetry Axis
            if "Define Symmetry" in cmd_name:
                sym_suite.execute_define_symmetry(w)
                return True

            # 6. Create New Symmetric Piece
            if "Create New Symmetric" in cmd_name:
                sym_suite.create_new_symmetric_piece(w)
                return True

            # 7. Piece Shrinkage (%)
            if "Shrinkage" in cmd_name:
                shrink_tool.execute(w)
                return True

            # 8. Create / Define Dart
            if "Dart" in cmd_name and ("Create" in cmd_name or "Define" in cmd_name):
                dart_tool.execute(w)
                return True

            # 9. Fullness / Slash & Spread
            if "Fullness" in cmd_name or "Slash" in cmd_name:
                slash_tool.execute(w)
                return True

            # Fallback to original command handler if not in our suite
            if orig_run_cmd:
                return orig_run_cmd(name)
            return False

        w._run_cmd = master_run_cmd
        print("[Central_Dispatcher] Master Command Dispatcher successfully active on MainWindow.")

    except Exception as e:
        print(f"[Central_Dispatcher] Warning during install: {e}")
