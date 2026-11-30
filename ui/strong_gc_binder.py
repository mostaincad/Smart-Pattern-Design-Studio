from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QPushButton, QToolBar


def install_strong_gc_and_cursor_hooks(main_win):
    from Tools.Garment_Construction.sub_tools.All_22_GC_Tools_Suite.module import (
        All22GarmentConstructionController,
    )
    from ui.dynamic_tool_cursor_2026 import GlobalCursorKeeper

    keeper = getattr(main_win, "_cursor_uniform_mgr", None) or GlobalCursorKeeper(main_win)
    main_win._cursor_uniform_mgr = keeper

    gc22 = getattr(main_win, "_all_22_gc_ctrl", None) or All22GarmentConstructionController(main_win)
    main_win._all_22_gc_ctrl = gc22

    def on_any_tool_click(raw_name: str):
        name = (raw_name or "").strip()
        if not name:
            return
        keeper.apply_uniform(name)
        if name not in ("Create Grain Axis", "Align Grain H", "Align Grain V") and gc22.handle_command(name):
            return
        g_ctrl = getattr(main_win, "_gemini_exact_ctrl", None)
        if name == "Create Grain Axis":
            if not getattr(main_win, "selected_piece", None) and main_win.project.pieces:
                main_win.selected_piece = next(iter(main_win.project.pieces))
            gs_ctrl = getattr(main_win, "_grain_sym_ctrl", None)
            if gs_ctrl and getattr(main_win, "selected_piece", None):
                main_win.selected_piece.grain_selected = True
                gs_ctrl.right_box.show_grain(main_win.selected_piece)
            if g_ctrl:
                g_ctrl.activate("GRAIN_CONT")
            elif gs_ctrl:
                gs_ctrl.start_grain()
            return
        if name == "Text Line" and g_ctrl:
            g_ctrl.activate("TEXT_CONT"); return
        if name in ("Align Grain H", "Align Grain V"):
            if not getattr(main_win, "selected_piece", None) and main_win.project.pieces:
                main_win.selected_piece = next(iter(main_win.project.pieces))
            if main_win.selected_piece:
                gs_ctrl = getattr(main_win, "_grain_sym_ctrl", None)
                mode = "H" if name.endswith("H") else "V"
                if gs_ctrl:
                    gs_ctrl.right_box.align_piece_by_grain(mode)
                else:
                    from Tools.Garment_Construction.sub_tools.Grain_Symmetry_Suite.module import (
                        rotate_piece_to_target_grain_angle,
                    )
                    main_win.undo_stack.push_state(name, main_win.project)
                    rotate_piece_to_target_grain_angle(main_win.selected_piece, 0.0 if mode == "H" else 90.0)
                    main_win.canvas.render_project(main_win.project)
            return
        if name == "Define Symmetry Axis":
            s_ctrl = getattr(main_win, "_geom_seg_ctrl", None)
            if s_ctrl: s_ctrl.start_symmetrize_2pt()
            elif g_ctrl: g_ctrl.activate("SYM_EDGE")
            return
        if name == "Unfold Symmetric Piece":
            if not getattr(main_win, "selected_piece", None) and main_win.project.pieces:
                main_win.selected_piece = next(iter(main_win.project.pieces))
            if main_win.selected_piece:
                from Tools.Garment_Construction.sub_tools.Gemini_Grain_Text_Suite.module import (
                    fold_or_unfold_symmetry,
                )
                main_win.undo_stack.push_state(name, main_win.project)
                if fold_or_unfold_symmetry(main_win.selected_piece):
                    main_win.canvas.render_project(main_win.project)
            return
        if name == "Slash & Spread":
            if not getattr(main_win, "selected_piece", None) and main_win.project.pieces:
                main_win.selected_piece = next(iter(main_win.project.pieces))
            if main_win.selected_piece:
                from PySide6.QtWidgets import QInputDialog

                from core.units import from_mm, to_mm
                from Tools.Garment_Construction.sub_tools.Gemini_Batch2_Suite.module import (
                    apply_slash_and_spread,
                )
                u = main_win.current_unit.value
                su, ok = QInputDialog.getDouble(main_win, "Slash & Spread", f"Spread Width ({u}):", round(from_mm(40.0, main_win.current_unit), 2), -500.0, 1000.0, 2)
                if ok:
                    main_win.undo_stack.push_state("Slash & Spread", main_win.project)
                    apply_slash_and_spread(main_win.selected_piece, to_mm(su, main_win.current_unit))
                    main_win.canvas.render_project(main_win.project)
            return

    def bind_all_widgets():
        for tb in main_win.findChildren(QToolBar):
            for act in tb.actions():
                if not act.property("_spd_bound"):
                    act.setProperty("_spd_bound", True)
                    t_name = act.text()
                    act.triggered.connect(lambda chk=False, n=t_name: on_any_tool_click(n))
        for btn in main_win.findChildren(QPushButton):
            if not btn.property("_spd_bound"):
                btn.setProperty("_spd_bound", True)
                b_name = btn.text()
                btn.clicked.connect(lambda chk=False, n=b_name: on_any_tool_click(n))

    bind_all_widgets()
    timer = QTimer(main_win)
    timer.timeout.connect(bind_all_widgets)
    timer.start(800)
    main_win._strong_bind_timer = timer
