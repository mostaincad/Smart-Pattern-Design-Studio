from PySide6.QtCore import QObject, QEvent, Qt
from PySide6.QtWidgets import QApplication, QToolButton, QPushButton

GC_ALL_NAMES = {
    "Create Grain Axis", "Align Grain H", "Align Grain V",
    "Define Symmetry Axis", "Unfold Symmetric Piece",
    "Create Dart", "Add Dart", "Slash & Spread", "Text Line",
    "Create Distance Notch", "Create Percent Notch", "Intersection Notch",
    "Corner Notch", "Add Multiple Notches", "Delete Notch",
    "Add Internal Line", "Add Drill Hole", "Add Pleat (Knife/Box)",
    "Set Fold Line", "Add Hem Allowance", "Edge Seam Allowance",
    "Uniform Seam Allowance", "Fabric Shrinkage", "Seam Walk",
    "Parallel", "Edit Parallel", "Draw Line / Polygon",
    "Draw Smooth Curve", "Draw Rectangle", "Add Point on Edge",
    "Line -> Curve", "Curve -> Line", "Cut / Split Piece"
}

class MasterToolbarClickInterceptor(QObject):
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        QApplication.instance().installEventFilter(self)

    def _trigger_tool(self, name: str) -> bool:
        name = (name or "").strip()
        if name not in GC_ALL_NAMES:
            return False

        # 1. Always apply 2026 Floating Tool Badge & Custom Crosshair Cursor
        kp = getattr(self.mw, "_cursor_uniform_mgr", None)
        if kp:
            kp.apply_uniform(name)

        # 2. Execute All 22 Garment Construction interactive mouse tools
        gc22 = getattr(self.mw, "_all_22_gc_ctrl", None)
        if gc22 and gc22.handle_command(name):
            return True

        # 3. Execute Grain Axis, Text Line, Align H/V
        g_ctrl = getattr(self.mw, "_gemini_exact_ctrl", None)
        if name == "Create Grain Axis" and g_ctrl:
            g_ctrl.activate("GRAIN_CONT"); return True
        if name == "Text Line" and g_ctrl:
            g_ctrl.activate("TEXT_CONT"); return True
        if name in ("Align Grain H", "Align Grain V"):
            if not getattr(self.mw, "selected_piece", None) and self.mw.project.pieces:
                self.mw.selected_piece = next(iter(self.mw.project.pieces))
            if self.mw.selected_piece:
                from Tools.Garment_Construction.sub_tools.Gemini_Grain_Text_Suite.module import rotate_piece_so_grain_aligns
                self.mw.undo_stack.push_state(name, self.mw.project)
                rotate_piece_so_grain_aligns(self.mw.selected_piece, "H" if name.endswith("H") else "V")
                self.mw.canvas.render_project(self.mw.project)
            return True

        # 4. Execute Symmetry & Unfold
        s_ctrl = getattr(self.mw, "_geom_seg_ctrl", None)
        if name == "Define Symmetry Axis":
            if s_ctrl: s_ctrl.start_symmetrize_2pt()
            elif g_ctrl: g_ctrl.activate("SYM_EDGE")
            return True
        if name == "Unfold Symmetric Piece":
            if not getattr(self.mw, "selected_piece", None) and self.mw.project.pieces:
                self.mw.selected_piece = next(iter(self.mw.project.pieces))
            if self.mw.selected_piece:
                from Tools.Garment_Construction.sub_tools.Gemini_Grain_Text_Suite.module import fold_or_unfold_symmetry
                self.mw.undo_stack.push_state(name, self.mw.project)
                if fold_or_unfold_symmetry(self.mw.selected_piece):
                    self.mw.canvas.render_project(self.mw.project)
            return True

        # 5. Execute Slash & Spread, Shrinkage, Seam Walk
        if name in ("Slash & Spread", "Fabric Shrinkage", "Seam Walk"):
            from Tools.Garment_Construction.sub_tools.Gemini_Batch2_Suite.module import (
                apply_slash_and_spread, apply_fabric_shrinkage, SeamWalkDialog
            )
            from PySide6.QtWidgets import QInputDialog
            from core.units import to_mm, from_mm
            u = self.mw.current_unit.value
            if name == "Seam Walk":
                if self.mw.project.pieces:
                    SeamWalkDialog(self.mw, self.mw.project, self.mw.current_unit).exec()
                return True
            if not getattr(self.mw, "selected_piece", None) and self.mw.project.pieces:
                self.mw.selected_piece = next(iter(self.mw.project.pieces))
            p = getattr(self.mw, "selected_piece", None)
            if not p: return True
            if name == "Slash & Spread":
                su, ok = QInputDialog.getDouble(self.mw, "Slash & Spread", f"Spread Width ({u}):", round(from_mm(40.0, self.mw.current_unit), 2), -500.0, 1000.0, 2)
                if ok:
                    self.mw.undo_stack.push_state("Slash & Spread", self.mw.project)
                    apply_slash_and_spread(p, to_mm(su, self.mw.current_unit))
                    self.mw.canvas.render_project(self.mw.project)
                return True
            if name == "Fabric Shrinkage":
                xp, ok1 = QInputDialog.getDouble(self.mw, "Fabric Shrinkage", "Width / Warp (%):", 2.0, -50.0, 100.0, 2)
                if not ok1: return True
                yp, ok2 = QInputDialog.getDouble(self.mw, "Fabric Shrinkage", "Length / Weft (%):", 3.0, -50.0, 100.0, 2)
                if ok2:
                    self.mw.undo_stack.push_state("Fabric Shrinkage", self.mw.project)
                    apply_fabric_shrinkage(p, xp, yp)
                    self.mw.canvas.render_project(self.mw.project)
                return True

        return False

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.MouseButtonRelease and event.button() == Qt.MouseButton.LeftButton:
            if isinstance(obj, (QToolButton, QPushButton)):
                txt = obj.text().strip()
                if not txt and hasattr(obj, "defaultAction") and obj.defaultAction():
                    txt = obj.defaultAction().text().strip()
                if txt in GC_ALL_NAMES:
                    # Intercept Garment Construction tools directly so legacy handlers never block them
                    gc_override_set = {
                        "Create Grain Axis", "Align Grain H", "Align Grain V",
                        "Define Symmetry Axis", "Unfold Symmetric Piece",
                        "Create Dart", "Add Dart", "Slash & Spread", "Text Line",
                        "Create Distance Notch", "Create Percent Notch", "Intersection Notch",
                        "Corner Notch", "Add Multiple Notches", "Delete Notch",
                        "Add Internal Line", "Add Drill Hole", "Add Pleat (Knife/Box)",
                        "Set Fold Line", "Add Hem Allowance", "Edge Seam Allowance",
                        "Uniform Seam Allowance", "Fabric Shrinkage", "Seam Walk"
                    }
                    if txt in gc_override_set:
                        self._trigger_tool(txt)
                        return False
                    else:
                        kp = getattr(self.mw, "_cursor_uniform_mgr", None)
                        if kp: kp.apply_uniform(txt)
        return False

def attach_master_interceptor(main_win):
    main_win._master_gc_interceptor = MasterToolbarClickInterceptor(main_win)

