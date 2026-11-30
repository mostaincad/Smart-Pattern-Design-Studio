"""
Smart Pattern Design Studio (SPD)
Module: Flip Horizontal (Pattern Management)
Developer: Md. Mostain Billah | Apparels Village Limited
Gemini CAD X9 Industrial Standard Implementation
"""

import math
import copy

class FlipHorizontalSubTool:
    def __init__(self):
        self.tool_id = "DFM-MAIN-102"
        self.tool_name = "Flip Horizontal"

    def execute(self, canvas, piece=None):
        target_piece = piece
        if target_piece is None:
            if hasattr(canvas, 'current_piece') and canvas.current_piece:
                target_piece = canvas.current_piece
            elif hasattr(canvas, 'selected_pieces') and canvas.selected_pieces:
                target_piece = canvas.selected_pieces[0]
            elif hasattr(canvas, 'selected_piece') and canvas.selected_piece:
                target_piece = canvas.selected_piece

        if not target_piece:
            print("[Flip_Horizontal] No active pattern piece selected.")
            return False

        if getattr(target_piece, 'is_blocked', False):
            print(f"[Flip_Horizontal] Piece '{getattr(target_piece, 'name', '')}' is blocked/locked.")
            return False

        # ১. আনডু স্ট্যাক সংরক্ষণ
        if hasattr(canvas, 'save_undo_state'):
            canvas.save_undo_state(f"Flip Horizontal: {getattr(target_piece, 'name', 'Piece')}")

        # ২. বাউন্ডিং বক্সের আনুভূমিক কেন্দ্র (Center X)
        pts_for_bounds = []
        if hasattr(target_piece, 'cut_contour') and target_piece.cut_contour:
            pts_for_bounds.extend(getattr(target_piece.cut_contour, 'points', []))
        if hasattr(target_piece, 'seam_contour') and target_piece.seam_contour:
            pts_for_bounds.extend(getattr(target_piece.seam_contour, 'points', []))
        if not pts_for_bounds and hasattr(target_piece, 'points'):
            pts_for_bounds.extend(target_piece.points)

        if not pts_for_bounds:
            print("[Flip_Horizontal] Error: No geometry points found on target piece.")
            return False

        min_x = min(p.x for p in pts_for_bounds)
        max_x = max(p.x for p in pts_for_bounds)
        cx = (min_x + max_x) / 2.0

        # ৩. External Cut Line ফ্লিপ ও রিভার্স (সিম এলাউন্স সঠিক রাখতে)
        if hasattr(target_piece, 'cut_contour') and target_piece.cut_contour:
            c_pts = getattr(target_piece.cut_contour, 'points', [])
            for p in c_pts:
                p.x = 2.0 * cx - p.x
            if isinstance(c_pts, list):
                c_pts.reverse()

        # ৪. Internal Seam Line ফ্লিপ ও রিভার্স
        if hasattr(target_piece, 'seam_contour') and target_piece.seam_contour:
            s_pts = getattr(target_piece.seam_contour, 'points', [])
            for p in s_pts:
                p.x = 2.0 * cx - p.x
            if isinstance(s_pts, list):
                s_pts.reverse()

        # ৫. সাধারণ পয়েন্ট লিস্ট থাকলে (ফলব্যাক)
        if hasattr(target_piece, 'points') and isinstance(target_piece.points, list):
            for p in target_piece.points:
                p.x = 2.0 * cx - p.x
            target_piece.points.reverse()

        # ৬. ইন্টারনাল লাইন ও গ্রেইন লাইন ফ্লিপ
        if hasattr(target_piece, 'internal_lines') and target_piece.internal_lines:
            for line in target_piece.internal_lines:
                line_pts = getattr(line, 'points', line if isinstance(line, list) else [])
                for p in line_pts:
                    p.x = 2.0 * cx - p.x
                if isinstance(line_pts, list):
                    line_pts.reverse()

        if hasattr(target_piece, 'grain_line') and target_piece.grain_line:
            gl = target_piece.grain_line
            for attr in ['start', 'end', 'p1', 'p2']:
                pt = getattr(gl, attr, None)
                if pt and hasattr(pt, 'x'):
                    pt.x = 2.0 * cx - pt.x

        # ৭. নচ (Notches) পজিশন ও অ্যাঙ্গেল ফ্লিপ
        if hasattr(target_piece, 'notches') and target_piece.notches:
            for notch in target_piece.notches:
                if hasattr(notch, 'x'):
                    notch.x = 2.0 * cx - notch.x
                if hasattr(notch, 'angle'):
                    notch.angle = (180.0 - notch.angle) % 360.0

        # ৮. Fx প্রপার্টি টগল (স্ক্রিনশটের Fx: 0 <-> 1)
        current_fx = getattr(target_piece, 'fx', 0)
        target_piece.fx = 1 if current_fx == 0 else 0

        # ৯. জ্যামিতি আপডেট ও ক্যানভাস রিফ্রেশ
        if hasattr(target_piece, 'update_geometry'):
            target_piece.update_geometry()
        if hasattr(target_piece, 'recalculate_seam_allowance'):
            target_piece.recalculate_seam_allowance()

        if hasattr(canvas, 'update'):
            canvas.update()
        if hasattr(canvas, 'scene') and canvas.scene():
            canvas.scene().update()

        print(f"[Flip_Horizontal] Successfully flipped piece: {getattr(target_piece, 'name', 'Piece')} (Fx={target_piece.fx})")
        return True

flip_tool = FlipHorizontalSubTool()

def execute(canvas, piece=None):
    return flip_tool.execute(canvas, piece)
