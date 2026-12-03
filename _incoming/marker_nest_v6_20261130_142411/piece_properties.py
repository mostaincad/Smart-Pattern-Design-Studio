import tkinter as tk

class PiecePropertiesDialog:
    def __init__(self, parent=None, *args, **kwargs):
        target = parent if hasattr(parent, "winfo_children") else tk._default_root
        from markernest.piece_properties_dialog import open_piece_properties_dialog
        open_piece_properties_dialog(target)

def open_piece_properties_dialog_safe(app=None, *args, **kwargs):
    target = app if hasattr(app, "winfo_children") else tk._default_root
    from markernest.piece_properties_dialog import open_piece_properties_dialog
    open_piece_properties_dialog(target)

show_piece_properties = open_piece_properties_dialog_safe
open_piece_properties = open_piece_properties_dialog_safe
