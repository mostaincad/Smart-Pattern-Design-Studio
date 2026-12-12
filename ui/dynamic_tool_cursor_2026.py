from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtGui import QColor, QCursor, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QLabel, QToolBar

TOOL_UNIFORMS = {
    "Parallel": ("#0F766E", "PARALLEL", "parallel"),
    "Edit Parallel": ("#DC2626", "INTERLINE", "cross"),
    "Draw Line / Polygon": ("#1D4ED8", "DRAW LINE", "pencil"),
    "Draw Smooth Curve": ("#7C3AED", "CURVE", "pencil"),
    "Draw Rectangle": ("#0369A1", "RECTANGLE", "cross"),
    "Create Grain Axis": ("#15803D", "GRAIN AXIS", "grain"),
    "Align Grain H": ("#15803D", "ALIGN H", "grain"),
    "Align Grain V": ("#15803D", "ALIGN V", "grain"),
    "Text Line": ("#1E40AF", "TEXT LINE", "text"),
    "Define Symmetry Axis": ("#2563EB", "SYMMETRY", "mirror"),
    "Unfold Symmetric Piece": ("#2563EB", "UNFOLD", "mirror"),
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
    "Fabric Shrinkage": ("#7C3AED", "SHRINKAGE", "ruler"),
}

def build_custom_tool_cursor(color_hex: str, icon_kind: str) -> QCursor:
    pm = QPixmap(32, 32)
    pm.fill(Qt.GlobalColor.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    col = QColor(color_hex)

    # Crisp white-outlined precision crosshair at (16, 16)
    p.setPen(QPen(QColor("#FFFFFF"), 3.5))
    p.drawLine(4, 16, 28, 16); p.drawLine(16, 4, 16, 28)
    p.setPen(QPen(col, 2.0))
    p.drawLine(4, 16, 28, 16); p.drawLine(16, 4, 16, 28)

    if icon_kind == "parallel":
        p.drawLine(20, 5, 29, 14); p.drawLine(23, 3, 31, 11)
    elif icon_kind == "grain":
        p.drawLine(19, 8, 30, 8); p.drawLine(19, 8, 22, 5); p.drawLine(30, 8, 27, 5)
    elif icon_kind == "drill":
        p.drawEllipse(20, 4, 9, 9)
    elif icon_kind == "notch":
        p.drawLine(20, 4, 24, 12); p.drawLine(24, 12, 28, 4)
    elif icon_kind == "dart":
        p.drawLine(20, 12, 24, 4); p.drawLine(24, 4, 28, 12)
    elif icon_kind == "scissors":
        p.drawEllipse(20, 3, 4, 4); p.drawEllipse(20, 9, 4, 4); p.drawLine(24, 5, 30, 10); p.drawLine(24, 10, 30, 5)
    elif icon_kind == "ruler":
        p.drawRect(20, 4, 10, 6)
    p.end()
    return QCursor(pm, 16, 16)

class GlobalCursorKeeper(QObject):
    def __init__(self, main_win):
        super().__init__(main_win)
        self.mw = main_win
        self.active_tool = None
        self._cache = dict()

        # Live floating HUD badge that follows mouse cursor on canvas (2026 CAD standard)
        self.hud_badge = QLabel(main_win.canvas.viewport())
        self.hud_badge.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.hud_badge.setVisible(False)
        QApplication.instance().installEventFilter(self)

    def apply_uniform(self, name: str):
        if name in TOOL_UNIFORMS:
            self.active_tool = name
            c_hex, b_txt, kind = TOOL_UNIFORMS[name]
            if name not in self._cache:
                self._cache[name] = build_custom_tool_cursor(c_hex, kind)
            cur = self._cache[name]
            self.mw.canvas.setCursor(cur)
            self.mw.canvas.viewport().setCursor(cur)
            self.hud_badge.setText(f"  {b_txt}  ")
            self.hud_badge.setStyleSheet(
                f"background-color: {c_hex}; color: #FFFFFF; font-family: 'Segoe UI'; "
                f"font-size: 10px; font-weight: bold; border: 1.5px solid #FFFFFF; "
                f"border-radius: 5px; padding: 2px 5px;"
            )
            self.hud_badge.adjustSize()
            self.hud_badge.setVisible(True)
            self.mw.statusBar().showMessage(f"ACTIVE TOOL: {name}  |  Press ESC to return to Select", 10000)
        elif name in ("Geometry Editing", "Point Edit"):
            self.active_tool = "Geometry Editing"
            if self.active_tool not in self._cache:
                self._cache[self.active_tool] = build_custom_tool_cursor("#059669", "point")
            cur = self._cache[self.active_tool]
            self.mw.canvas.setCursor(cur)
            self.mw.canvas.viewport().setCursor(cur)
            self.hud_badge.setText("  POINT EDIT  ")
            self.hud_badge.setStyleSheet(
                "background-color: #059669; color: #FFFFFF; font-family: 'Segoe UI'; "
                "font-size: 10px; font-weight: bold; border: 1.5px solid #FFFFFF; "
                "border-radius: 5px; padding: 2px 5px;"
            )
            self.hud_badge.adjustSize()
            self.hud_badge.setVisible(True)
        else:
            self.clear_uniform()

    def clear_uniform(self):
        self.active_tool = None
        self.hud_badge.setVisible(False)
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
                if cur:
                    vp.setCursor(cur)
                pos = event.position().toPoint() if hasattr(event, "position") else vp.mapFromGlobal(QCursor.pos())
                self.hud_badge.move(pos.x() + 18, pos.y() + 18)
                self.hud_badge.setVisible(True)
                self.hud_badge.raise_()
        elif event.type() == QEvent.Type.Leave and obj is self.mw.canvas.viewport():
            self.hud_badge.setVisible(False)
        return False

def attach_dynamic_cursor_2026(main_win):
    keeper = GlobalCursorKeeper(main_win)
    main_win._cursor_uniform_mgr = keeper

    def dispatch_all(name: str):
        keeper.apply_uniform(name)
        gc22 = getattr(main_win, "_all_22_gc_ctrl", None)
        if gc22 and gc22.handle_command(name):
            return True
        g_ctrl = getattr(main_win, "_gemini_exact_ctrl", None)
        if name == "Create Grain Axis" and g_ctrl:
            g_ctrl.activate("GRAIN_CONT"); return True
        if name == "Text Line" and g_ctrl:
            g_ctrl.activate("TEXT_CONT"); return True
        if name == "Align Grain H":
            if not getattr(main_win, "selected_piece", None) and main_win.project.pieces:
                main_win.selected_piece = next(iter(main_win.project.pieces))
            if main_win.selected_piece:
                from Tools.Garment_Construction.sub_tools.Gemini_Grain_Text_Suite.module import (
                    rotate_piece_so_grain_aligns,
                )
                main_win.undo_stack.push_state("Align Grain H", main_win.project)
                rotate_piece_so_grain_aligns(main_win.selected_piece, "H")
                main_win.canvas.render_project(main_win.project)
            return True
        if name == "Align Grain V":
            if not getattr(main_win, "selected_piece", None) and main_win.project.pieces:
                main_win.selected_piece = next(iter(main_win.project.pieces))
            if main_win.selected_piece:
                from Tools.Garment_Construction.sub_tools.Gemini_Grain_Text_Suite.module import (
                    rotate_piece_so_grain_aligns,
                )
                main_win.undo_stack.push_state("Align Grain V", main_win.project)
                rotate_piece_so_grain_aligns(main_win.selected_piece, "V")
                main_win.canvas.render_project(main_win.project)
            return True
        s_ctrl = getattr(main_win, "_geom_seg_ctrl", None)
        if name == "Define Symmetry Axis":
            if hasattr(main_win, "sym_axis_card"): main_win.sym_axis_card.sync_from_piece(); main_win.sym_axis_card.show()
            if s_ctrl: s_ctrl.start_symmetrize_2pt()
            elif g_ctrl: g_ctrl.activate("SYM_EDGE")
            return True
        if name == "Unfold Symmetric Piece":
            if hasattr(main_win, "sym_axis_card"): main_win.sym_axis_card.sync_from_piece(); main_win.sym_axis_card.show()
            if not getattr(main_win, "selected_piece", None) and main_win.project.pieces:
                main_win.selected_piece = next(iter(main_win.project.pieces))
            if main_win.selected_piece:
                from Tools.Garment_Construction.sub_tools.Pro_CAD_Symmetry_Suite.module import fold_or_unfold_symmetry
                main_win.undo_stack.push_state("Unfold Symmetric Piece", main_win.project)
                if fold_or_unfold_symmetry(main_win.selected_piece):
                    main_win.canvas.render_project(main_win.project)
            return True
        if name in ("Create Dart", "Add Dart", "Slash & Spread", "Fabric Shrinkage", "Seam Walk"):
            from PySide6.QtWidgets import QInputDialog

            from core.units import from_mm, to_mm
            from Tools.Garment_Construction.sub_tools.Gemini_Batch2_Suite.module import (
                SeamWalkDialog,
                apply_fabric_shrinkage,
                apply_slash_and_spread,
                create_dart_on_edge,
                edge_lengths_list,
            )
            u = main_win.current_unit.value
            if name == "Seam Walk":
                if main_win.project.pieces:
                    SeamWalkDialog(main_win, main_win.project, main_win.current_unit).exec()
                return True
            if not getattr(main_win, "selected_piece", None) and main_win.project.pieces:
                main_win.selected_piece = next(iter(main_win.project.pieces))
            p = getattr(main_win, "selected_piece", None)
            if not p: return True
            if name in ("Create Dart", "Add Dart"):
                lens = edge_lengths_list(p)
                items = [f"Edge {i+1}: {from_mm(l, main_win.current_unit):.2f} {u}" for i, l in enumerate(lens)]
                sel, ok = QInputDialog.getItem(main_win, "Create Dart", "Select Edge:", items, 0, False)
                if not ok: return True
                ei = items.index(sel)
                wu, ok1 = QInputDialog.getDouble(main_win, "Create Dart", f"Dart Width ({u}):", round(from_mm(20.0, main_win.current_unit), 2), 0.2, 500.0, 2)
                if not ok1: return True
                du, ok2 = QInputDialog.getDouble(main_win, "Create Dart", f"Dart Depth ({u}):", round(from_mm(80.0, main_win.current_unit), 2), 0.5, 1000.0, 2)
                if ok2:
                    main_win.undo_stack.push_state("Create Dart", main_win.project)
                    create_dart_on_edge(p, ei, to_mm(wu, main_win.current_unit), to_mm(du, main_win.current_unit))
                    main_win.canvas.render_project(main_win.project)
                return True
            if name == "Slash & Spread":
                su, ok = QInputDialog.getDouble(main_win, "Slash & Spread", f"Spread Width ({u}):", round(from_mm(40.0, main_win.current_unit), 2), -500.0, 1000.0, 2)
                if ok:
                    main_win.undo_stack.push_state("Slash & Spread", main_win.project)
                    apply_slash_and_spread(p, to_mm(su, main_win.current_unit))
                    main_win.canvas.render_project(main_win.project)
                return True
            if name == "Fabric Shrinkage":
                xp, ok1 = QInputDialog.getDouble(main_win, "Fabric Shrinkage", "Width / Warp (%):", 2.0, -50.0, 100.0, 2)
                if not ok1: return True
                yp, ok2 = QInputDialog.getDouble(main_win, "Fabric Shrinkage", "Length / Weft (%):", 3.0, -50.0, 100.0, 2)
                if ok2:
                    main_win.undo_stack.push_state("Fabric Shrinkage", main_win.project)
                    apply_fabric_shrinkage(p, xp, yp)
                    main_win.canvas.render_project(main_win.project)
                return True
        if s_ctrl:
            if name == "Add Point on Edge": s_ctrl.start_add_point(); return True
            if name in ("Line -> Curve", "Line to Curve"): s_ctrl.do_line_to_curve(); return True
            if name == "Divide Segment": s_ctrl.do_divide_segment(); return True
        return False

    # Bind to every toolbar's actionTriggered so dynamically recreated buttons ALWAYS execute!
    for tb in main_win.findChildren(QToolBar):
        tb.actionTriggered.connect(lambda act: dispatch_all(act.text()))

    orig_cat = main_win._update_toolbar
    def wrapped_cat(cat_name: str):
        keeper.apply_uniform(cat_name if cat_name == "Geometry Editing" else "")
        return orig_cat(cat_name)
    pass
