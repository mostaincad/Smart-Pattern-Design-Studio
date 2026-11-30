"""
Smart Pattern Design Studio (SPD)
Module: Align Pattern to Grain Axis
Developer: Md. Mostain Billah | Apparels Village Limited
Gemini CAD X9 Industrial Standard: Chapter 1.5.24 / DFM-MAIN-089
"""

import math
import copy

class AlignGrainAxisSubTool:
    def __init__(self):
        self.tool_id = "DFM-MAIN-089"
        self.tool_name = "Align to Grain Axis"

    def find_target_piece(self, canvas, window=None):
        """
        Deep piece resolver to find the selected piece across all layers.
        """
        # 1. Canvas direct attributes
        for attr in ['current_piece', 'selected_piece', 'active_piece']:
            p = getattr(canvas, attr, None)
            if p: return p

        # 2. Selected collections on canvas
        for attr in ['selected_pieces', 'selected_patterns']:
            plist = getattr(canvas, attr, None)
            if plist and len(plist) > 0:
                return plist[0]

        # 3. Scene selected items
        scene_obj = getattr(canvas, 'scene', None)
        if callable(scene_obj):
            try: scene_obj = scene_obj()
            except: pass
        if scene_obj and hasattr(scene_obj, 'selectedItems'):
            try:
                for it in scene_obj.selectedItems():
                    p = getattr(it, 'piece', getattr(it, 'pattern', None))
                    if p: return p
            except Exception:
                pass

        # 4. Search all pieces by selection flag
        for attr in ['pieces', 'patterns', 'pattern_pieces', 'piece_list']:
            plist = getattr(canvas, attr, None)
            if plist:
                for p in plist:
                    if getattr(p, 'is_selected', False) or getattr(p, 'selected', False):
                        return p

        # 5. Check Properties Panel
        if window:
            pp = getattr(window, 'properties_panel', None) or getattr(window, 'prop_panel', None)
            if pp:
                for attr in ['current_piece', 'piece', 'selected_piece']:
                    p = getattr(pp, attr, None)
                    if p: return p
            for attr in ['current_piece', 'selected_piece', 'active_piece']:
                p = getattr(window, attr, None)
                if p: return p

        # 6. Fallback single piece
        for attr in ['pieces', 'patterns']:
            plist = getattr(canvas, attr, None)
            if plist and len(plist) == 1:
                return plist[0]

        return None

    def _extract_grain_vector(self, piece):
        # 1. Dedicated grain_axis
        if hasattr(piece, 'grain_axis') and piece.grain_axis:
            ga = piece.grain_axis
            if hasattr(ga, 'start') and hasattr(ga, 'end'):
                p1, p2 = ga.start, ga.end
                x1 = getattr(p1, 'x', p1[0] if isinstance(p1, (list, tuple)) else 0)
                y1 = getattr(p1, 'y', p1[1] if isinstance(p1, (list, tuple)) else 0)
                x2 = getattr(p2, 'x', p2[0] if isinstance(p2, (list, tuple)) else 1)
                y2 = getattr(p2, 'y', p2[1] if isinstance(p2, (list, tuple)) else 0)
                return (x2 - x1, y2 - y1)

        # 2. Dedicated grain_line
        if hasattr(piece, 'grain_line') and piece.grain_line:
            gl = piece.grain_line
            p1 = getattr(gl, 'start', getattr(gl, 'p1', None))
            p2 = getattr(gl, 'end', getattr(gl, 'p2', None))
            if p1 and p2:
                x1 = getattr(p1, 'x', p1[0] if isinstance(p1, (list, tuple)) else 0)
                y1 = getattr(p1, 'y', p1[1] if isinstance(p1, (list, tuple)) else 0)
                x2 = getattr(p2, 'x', p2[0] if isinstance(p2, (list, tuple)) else 1)
                y2 = getattr(p2, 'y', p2[1] if isinstance(p2, (list, tuple)) else 0)
                return (x2 - x1, y2 - y1)

        # 3. Internal lines
        if hasattr(piece, 'internal_lines') and piece.internal_lines:
            for line in piece.internal_lines:
                pts = getattr(line, 'points', line if isinstance(line, list) else [])
                if len(pts) >= 2:
                    p1, p2 = pts[0], pts[-1]
                    x1 = getattr(p1, 'x', p1[0] if isinstance(p1, (list, tuple)) else 0)
                    y1 = getattr(p1, 'y', p1[1] if isinstance(p1, (list, tuple)) else 0)
                    x2 = getattr(p2, 'x', p2[0] if isinstance(p2, (list, tuple)) else 1)
                    y2 = getattr(p2, 'y', p2[1] if isinstance(p2, (list, tuple)) else 0)
                    return (x2 - x1, y2 - y1)

        return (1.0, 0.0)

    def execute_alignment(self, canvas, window=None, mode="horiz"):
        target_piece = self.find_target_piece(canvas, window)

        if not target_piece:
            print("[Align_Grain_Axis] Error: No active piece selected.")
            return False

        piece_name = getattr(target_piece, 'name', 'Piece')

        # Calculate grain line vector and angle
        vx, vy = self._extract_grain_vector(target_piece)
        current_deg = math.degrees(math.atan2(vy, vx)) % 360.0

        target_map = {
            "horiz": 0.0,
            "horiz_inv": 180.0,
            "vert": 90.0,
            "vert_inv": 270.0
        }
        target_deg = target_map.get(mode, 0.0)

        delta_deg = target_deg - current_deg
        if delta_deg > 180.0: delta_deg -= 360.0
        elif delta_deg < -180.0: delta_deg += 360.0

        print(f"[Align_Grain_Axis] Target: '{piece_name}' | Grain Angle: {current_deg:.1f} deg | Target: {target_deg:.1f} deg | Delta: {delta_deg:.1f} deg")

        if abs(delta_deg) < 1e-2:
            if mode == "horiz":
                print(f"[Align_Grain_Axis] '{piece_name}' is ALREADY horizontal (0 deg). To rotate it 90 deg, click 'Align grain axis vertically'!")
                return True
            elif mode == "vert":
                print(f"[Align_Grain_Axis] '{piece_name}' is ALREADY vertical (90 deg).")
                return True

        # Save Undo
        if hasattr(canvas, 'save_undo_state'):
            canvas.save_undo_state(f"Align Grain Axis: {mode}")

        # Tier 1: Try built-in canvas rotation if available
        rotated_via_canvas = False
        for method_name in ['rotate_piece', 'rotate_selected_piece', 'rotate_current_piece']:
            if hasattr(canvas, method_name) and callable(getattr(canvas, method_name)):
                try:
                    getattr(canvas, method_name)(delta_deg)
                    rotated_via_canvas = True
                    print(f"[Align_Grain_Axis] Rotated via canvas.{method_name}({delta_deg:.1f})")
                    break
                except Exception as ex:
                    print(f"[Align_Grain_Axis] canvas.{method_name} notice: {ex}")

        # Tier 2: Try piece.rotate() method
        if not rotated_via_canvas and hasattr(target_piece, 'rotate') and callable(target_piece.rotate):
            try:
                target_piece.rotate(delta_deg)
                rotated_via_canvas = True
                print(f"[Align_Grain_Axis] Rotated via piece.rotate({delta_deg:.1f})")
            except Exception as ex:
                print(f"[Align_Grain_Axis] piece.rotate notice: {ex}")

        # Tier 3: Direct Geometry Transformation around Center
        all_pts = []
        if hasattr(target_piece, 'cut_contour') and target_piece.cut_contour:
            all_pts.extend(getattr(target_piece.cut_contour, 'points', []))
        if hasattr(target_piece, 'seam_contour') and target_piece.seam_contour:
            all_pts.extend(getattr(target_piece.seam_contour, 'points', []))
        if not all_pts and hasattr(target_piece, 'points'):
            all_pts.extend(target_piece.points)

        if all_pts:
            min_x = min(p.x for p in all_pts)
            max_x = max(p.x for p in all_pts)
            min_y = min(p.y for p in all_pts)
            max_y = max(p.y for p in all_pts)
            cx = (min_x + max_x) / 2.0
            cy = (min_y + max_y) / 2.0

            rad = math.radians(delta_deg)
            cos_a = math.cos(rad)
            sin_a = math.sin(rad)

            def rotate_coords(p):
                nx = cos_a * (p.x - cx) - sin_a * (p.y - cy) + cx
                ny = sin_a * (p.x - cx) + cos_a * (p.y - cy) + cy
                p.x = nx
                p.y = ny

            if not rotated_via_canvas:
                for p in all_pts:
                    rotate_coords(p)

                if hasattr(target_piece, 'internal_lines') and target_piece.internal_lines:
                    for line in target_piece.internal_lines:
                        for p in getattr(line, 'points', line if isinstance(line, list) else []):
                            rotate_coords(p)

                if hasattr(target_piece, 'grain_axis') and target_piece.grain_axis:
                    ga = target_piece.grain_axis
                    for attr in ['start', 'end', 'p1', 'p2']:
                        pt = getattr(ga, attr, None)
                        if pt and hasattr(pt, 'x'): rotate_coords(pt)
                    if hasattr(ga, 'points'):
                        for pt in ga.points: rotate_coords(pt)

                if hasattr(target_piece, 'notches') and target_piece.notches:
                    for notch in target_piece.notches:
                        if hasattr(notch, 'x'): rotate_coords(notch)
                        if hasattr(notch, 'angle'): notch.angle = (notch.angle + delta_deg) % 360.0

        # Update metadata & notify properties panel
        if hasattr(target_piece, 'rotation'):
            target_piece.rotation = (getattr(target_piece, 'rotation', 0.0) + delta_deg) % 360.0

        for update_fn in ['update_geometry', 'recalculate_seam_allowance', 'recalculate', 'build_path', 'update_paths']:
            if hasattr(target_piece, update_fn) and callable(getattr(target_piece, update_fn)):
                try: getattr(target_piece, update_fn)()
                except Exception: pass

        # Force full redraw
        if hasattr(canvas, 'update'): canvas.update()
        if hasattr(canvas, 'viewport') and callable(canvas.viewport) and canvas.viewport():
            canvas.viewport().update()

        scene_obj = getattr(canvas, 'scene', None)
        if callable(scene_obj):
            try: scene_obj = scene_obj()
            except: pass
        if scene_obj and hasattr(scene_obj, 'update'):
            scene_obj.update()

        # Update properties panel in main window
        if window:
            pp = getattr(window, 'properties_panel', None) or getattr(window, 'prop_panel', None)
            if pp:
                for fn in ['update_panel', 'load_piece_properties', 'refresh']:
                    if hasattr(pp, fn) and callable(getattr(pp, fn)):
                        try: getattr(pp, fn)(target_piece)
                        except: pass

        print(f"[Align_Grain_Axis] SUCCESS: Rotated '{piece_name}' by {delta_deg:.2f} deg to {mode}.")
        return True

align_grain_tool = AlignGrainAxisSubTool()

def execute(canvas, window=None, mode="horiz"):
    return align_grain_tool.execute_alignment(canvas, window, mode)
