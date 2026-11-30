from PySide6.QtCore import QObject, QEvent, Qt
from PySide6.QtGui import QPixmap, QPainter, QPen, QColor, QFont, QCursor
from PySide6.QtWidgets import QApplication

TOOL_UNIFORMS = {
    "Parallel": ("#0F766E", "PARALLEL", "parallel"),
    "Edit Parallel": ("#DC2626", "INTERLINE", "cross"),
    "Draw Line / Polygon": ("#1D4ED8", "DRAW LINE", "pencil"),
    "Draw Smooth Curve": ("#7C3AED", "CURVE", "pencil"),
    "Draw Rectangle": ("#0369A1", "RECTANGLE", "cross"),
    "Create Grain Axis": ("#15803D", "GRAIN AXIS", "grain"),
    "Text Line": ("#1E40AF", "TEXT LINE", "text"),
    "Define Symmetry Axis": ("#2563EB", "SYMMETRY", "mirror"),
    "Create Distance Notch": ("#B45309", "DIST NOTCH", "notch"),
    "Create Percent Notch": ("#B45309", "% NOTCH", "notch"),
    "Intersection Notch": ("#B45309", "INT NOTCH", "notch"),
    "Corner Notch": ("#B45309", "CORNER NOTCH", "notch"),
    "Add Multiple Notches": ("#B45309", "MULTI NOTCH", "notch"),
    "Delete Notch": ("#DC2626", "DEL NOTCH", "notch"),
    "Add Drill Hole": ("#BE123C", "DRILL HOLE", "drill"),
    "Add Internal Line": ("#0F766E", "INT LINE", "pencil"),
    "Create Dart": ("#9333EA", "CREATE DART", "dart"),
    "Add Dart": ("#9333EA", "ADD DART", "dart"),
    "Add Pleat (Knife/Box)": ("#C2410C", "PLEAT", "dart"),
    "Set Fold Line": ("#1D4ED8", "FOLD LINE", "mirror"),
    "Add Hem Allowance": ("#0F766E", "HEM ALLOW", "ruler"),
    "Edge Seam Allowance": ("#0F766E", "EDGE SEAM", "ruler"),
    "Uniform Seam Allowance": ("#0F766E", "UNIFORM SEAM", "ruler"),
    "Add Point on Edge": ("#047857", "ADD POINT", "point"),
    "Line -> Curve": ("#0F766E", "TO CURVE", "pencil"),
    "Curve -> Line": ("#1D4ED8", "TO LINE", "pencil"),
    "Cut / Split Piece": ("#DC2626", "CUT / SPLIT", "scissors"),
    "Edge / Curve Length Measure": ("#0284C7", "MEASURE", "ruler"),
    "Point-to-Point Distance": ("#0284C7", "DISTANCE", "ruler"),
    "Seam Walk": ("#0284C7", "SEAM WALK", "ruler"),
}

def build_custom_tool_cursor(color_hex: str, badge_text: str, icon_kind: str) -> QCursor:
    w, h = 128, 42
    pm = QPixmap(w, h)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    col = QColor(color_hex)

    p.setPen(QPen(QColor("#FFFFFF"), 3.2))
    p.drawLine(4, 12, 20, 12); p.drawLine(12, 4, 12, 20)
    p.setPen(QPen(col, 2.0))
    p.drawLine(4, 12, 20, 12); p.drawLine(12, 4, 12, 20)

    if icon_kind == "parallel":
        p.drawLine(16, 4, 24, 12); p.drawLine(19, 2, 27, 10)
    elif icon_kind == "grain":
        p.drawLine(16, 8, 28, 8); p.drawLine(16, 8, 19, 5); p.drawLine(28, 8, 25, 5)
    elif icon_kind == "drill":
        p.drawEllipse(16, 3, 8, 8)
    elif icon_kind == "notch":
        p.drawLine(16, 3, 20, 10); p.drawLine(20, 10, 24, 3)
    elif icon_kind == "dart":
        p.drawLine(16, 10, 20, 2); p.drawLine(20, 2, 24, 10)
    elif icon_kind == "scissors":
        p.drawEllipse(16, 2, 4, 4); p.drawEllipse(16, 8, 4, 4); p.drawLine(20, 4, 26, 9); p.drawLine(20, 9, 26, 4)
    elif icon_kind == "ruler":
        p.drawRect(16, 3, 12, 6)

    badge_x, badge_y = 22, 16
    badge_w = max(62, len(badge_text) * 7 + 16)
    p.setBrush(col)
    p.setPen(QPen(QColor("#FFFFFF"), 1.3))
    p.drawRoundedRect(badge_x, badge_y, badge_w, 20, 5, 5)
    p.setPen(QColor("#FFFFFF"))
    p.setFont(QFont("Segoe UI", 8, QFont.Weight.Bold))
    p.drawText(badge_x + 8, badge_y + 14, badge_text)
    p.end()
    return QCursor(pm, 12, 12)

class GlobalCursorKeeper(QObject):
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.active_tool = None
        self._cache = dict()
        QApplication.instance().installEventFilter(self)

    def apply_uniform(self, name: str):
        if name in TOOL_UNIFORMS:
            self.active_tool = name
            if name not in self._cache:
                c_hex, b_txt, kind = TOOL_UNIFORMS[name]
                self._cache[name] = build_custom_tool_cursor(c_hex, b_txt, kind)
            cur = self._cache[name]
            self.mw.canvas.setCursor(cur)
            self.mw.canvas.viewport().setCursor(cur)
            self.mw.statusBar().showMessage(f"ACTIVE TOOL: {name}  |  Press ESC to return to Select", 10000)
        elif name in ("Geometry Editing", "Point Edit"):
            self.active_tool = "Geometry Editing"
            if self.active_tool not in self._cache:
                self._cache[self.active_tool] = build_custom_tool_cursor("#059669", "POINT EDIT", "point")
            cur = self._cache[self.active_tool]
            self.mw.canvas.setCursor(cur)
            self.mw.canvas.viewport().setCursor(cur)
        else:
            self.clear_uniform()

    def clear_uniform(self):
        self.active_tool = None
        self.mw.canvas.unsetCursor()
        self.mw.canvas.viewport().setCursor(Qt.CursorShape.ArrowCursor)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Type.KeyPress and event.key() == Qt.Key.Key_Escape:
            self.clear_uniform()
            return False
        if self.active_tool and event.type() == QEvent.Type.MouseMove:
            vp = self.mw.canvas.viewport()
            if obj is vp or obj is self.mw.canvas:
                cur = self._cache.get(self.active_tool)
                if cur and vp.cursor().shape() != Qt.CursorShape.BitmapCursor:
                    vp.setCursor(cur)
        return False

def attach_dynamic_cursor_2026(main_win):
    keeper = GlobalCursorKeeper(main_win)
    main_win._cursor_uniform_mgr = keeper

    # Class-level method patch on MainWindow so EVERY toolbar click goes through unified controllers
    cls = type(main_win)
    if not getattr(cls, "_spd_class_hooked", False):
        cls._spd_class_hooked = True
        orig_sub = cls._on_subtool_triggered
        orig_cat = cls._update_toolbar

        def class_update_toolbar(self, cat_name: str):
            kp = getattr(self, "_cursor_uniform_mgr", None)
            if kp:
                kp.apply_uniform(cat_name if cat_name == "Geometry Editing" else "")
            return orig_cat(self, cat_name)

        def class_on_subtool(self, name: str):
            kp = getattr(self, "_cursor_uniform_mgr", None)
            if kp:
                kp.apply_uniform(name)

            # 1. All 22 Garment Construction Tools
            gc22 = getattr(self, "_all_22_gc_ctrl", None)
            if gc22 and gc22.handle_command(name):
                return

            # 2. Grain Axis, Text Line & Piece Align
            g_ctrl = getattr(self, "_gemini_exact_ctrl", None)
            if name == "Create Grain Axis" and g_ctrl:
                g_ctrl.activate("GRAIN_CONT"); return
            if name == "Text Line" and g_ctrl:
                g_ctrl.activate("TEXT_CONT"); return
            if name == "Align Grain H":
                if not getattr(self, "selected_piece", None) and self.project.pieces:
                    self.selected_piece = next(iter(self.project.pieces))
                if self.selected_piece:
                    from Tools.Garment_Construction.sub_tools.Gemini_Grain_Text_Suite.module import rotate_piece_so_grain_aligns
                    self.undo_stack.push_state("Align Grain H", self.project)
                    rotate_piece_so_grain_aligns(self.selected_piece, "H")
                    self.canvas.render_project(self.project)
                return
            if name == "Align Grain V":
                if not getattr(self, "selected_piece", None) and self.project.pieces:
                    self.selected_piece = next(iter(self.project.pieces))
                if self.selected_piece:
                    from Tools.Garment_Construction.sub_tools.Gemini_Grain_Text_Suite.module import rotate_piece_so_grain_aligns
                    self.undo_stack.push_state("Align Grain V", self.project)
                    rotate_piece_so_grain_aligns(self.selected_piece, "V")
                    self.canvas.render_project(self.project)
                return

            # 3. Symmetry Axis & Unfold
            s_ctrl = getattr(self, "_geom_seg_ctrl", None)
            if name == "Define Symmetry Axis":
                if s_ctrl: s_ctrl.start_symmetrize_2pt()
                elif g_ctrl: g_ctrl.activate("SYM_EDGE")
                return
            if name == "Unfold Symmetric Piece":
                if not getattr(self, "selected_piece", None) and self.project.pieces:
                    self.selected_piece = next(iter(self.project.pieces))
                if self.selected_piece:
                    from Tools.Garment_Construction.sub_tools.Gemini_Grain_Text_Suite.module import fold_or_unfold_symmetry
                    self.undo_stack.push_state("Unfold Symmetric Piece", self.project)
                    if fold_or_unfold_symmetry(self.selected_piece):
                        self.canvas.render_project(self.project)
                return

            # 4. Dart, Slash & Spread, Shrinkage, Seam Walk
            if name in ("Create Dart", "Add Dart", "Slash & Spread", "Fabric Shrinkage", "Seam Walk"):
                from Tools.Garment_Construction.sub_tools.Gemini_Batch2_Suite.module import (
                    create_dart_on_edge, apply_slash_and_spread, apply_fabric_shrinkage, SeamWalkDialog, edge_lengths_list
                )
                from PySide6.QtWidgets import QInputDialog
                from core.units import to_mm, from_mm
                u = self.current_unit.value
                if name == "Seam Walk":
                    if self.project.pieces:
                        SeamWalkDialog(self, self.project, self.current_unit).exec()
                    return
                if not getattr(self, "selected_piece", None) and self.project.pieces:
                    self.selected_piece = next(iter(self.project.pieces))
                p = getattr(self, "selected_piece", None)
                if not p: return
                if name in ("Create Dart", "Add Dart"):
                    lens = edge_lengths_list(p)
                    items = [f"Edge {i+1}: {from_mm(l, self.current_unit):.2f} {u}" for i, l in enumerate(lens)]
                    sel, ok = QInputDialog.getItem(self, "Create Dart", "Select Edge:", items, 0, False)
                    if not ok: return
                    ei = items.index(sel)
                    wu, ok1 = QInputDialog.getDouble(self, "Create Dart", f"Dart Width ({u}):", round(from_mm(20.0, self.current_unit), 2), 0.2, 500.0, 2)
                    if not ok1: return
                    du, ok2 = QInputDialog.getDouble(self, "Create Dart", f"Dart Depth ({u}):", round(from_mm(80.0, self.current_unit), 2), 0.5, 1000.0, 2)
                    if ok2:
                        self.undo_stack.push_state("Create Dart", self.project)
                        create_dart_on_edge(p, ei, to_mm(wu, self.current_unit), to_mm(du, self.current_unit))
                        self.canvas.render_project(self.project)
                    return
                if name == "Slash & Spread":
                    su, ok = QInputDialog.getDouble(self, "Slash & Spread", f"Spread Width ({u}):", round(from_mm(40.0, self.current_unit), 2), -500.0, 1000.0, 2)
                    if ok:
                        self.undo_stack.push_state("Slash & Spread", self.project)
                        apply_slash_and_spread(p, to_mm(su, self.current_unit))
                        self.canvas.render_project(self.project)
                    return
                if name == "Fabric Shrinkage":
                    xp, ok1 = QInputDialog.getDouble(self, "Fabric Shrinkage", "Width / Warp (%):", 2.0, -50.0, 100.0, 2)
                    if not ok1: return
                    yp, ok2 = QInputDialog.getDouble(self, "Fabric Shrinkage", "Length / Weft (%):", 3.0, -50.0, 100.0, 2)
                    if ok2:
                        self.undo_stack.push_state("Fabric Shrinkage", self.project)
                        apply_fabric_shrinkage(p, xp, yp)
                        self.canvas.render_project(self.project)
                    return

            # 5. Geometry Segment Tools
            if s_ctrl:
                if name == "Add Point on Edge": s_ctrl.start_add_point(); return
                if name in ("Line -> Curve", "Line to Curve"): s_ctrl.do_line_to_curve(); return
                if name in ("Curve -> Line", "Curve to Line"): s_ctrl.do_curve_to_line(); return
                if name == "Divide Segment": s_ctrl.do_divide_segment(); return

            return orig_sub(self, name)

        cls._update_toolbar = class_update_toolbar
        cls._on_subtool_triggered = class_on_subtool
