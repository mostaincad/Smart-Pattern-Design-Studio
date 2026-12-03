import math
import os
import sys
import unittest
from types import SimpleNamespace

from shapely.affinity import translate

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

from markernest import io, order
from markernest.manual_nesting import (
    align_placement_to_grain,
    delete_placement,
    find_first_safe_spot,
    flip_placement,
    pack_left_bottom,
    recompute_result,
    replicate_group,
    rotate_placement,
    snap_placement_position,
)
from markernest.nesting import Placement, Result


def _assert_no_overlaps(test_case, placements, fabric_width, edge_margin=0.0, spacing=0.0):
    for i, p in enumerate(placements):
        minx, miny, maxx, maxy = p.poly.bounds
        test_case.assertGreaterEqual(minx, -1e-4, f"Piece {i} X < 0: {minx}")
        test_case.assertGreaterEqual(miny, edge_margin - 1e-4, f"Piece {i} Y < edge_margin: {miny}")
        test_case.assertLessEqual(maxy, fabric_width - edge_margin + 1e-4, f"Piece {i} maxY > width: {maxy}")
        for j in range(i + 1, len(placements)):
            q = placements[j]
            inter_area = p.poly.intersection(q.poly).area
            test_case.assertLessEqual(inter_area, 1e-3, f"Pieces {i} and {j} overlap: area={inter_area}")
            if spacing > 0:
                dist = p.poly.distance(q.poly)
                test_case.assertGreaterEqual(dist, spacing - 0.1, f"Pieces {i} and {j} violate spacing: {dist}")


class ManualNestingGeometryTests(unittest.TestCase):
    def setUp(self):
        self.rows = [
            {"size": "S", "file": "", "qty": 2, "scale": 0.92},
            {"size": "M", "file": "", "qty": 2},
            {"size": "L", "file": "", "qty": 1, "scale": 1.08},
        ]
        self.pieces = order.build_pieces(self.rows, rotations=(0, 180), flip=True, grain_mode="bi")
        self.width = 1651.0

    def test_tray_first_safe_spot_no_overlap(self):
        placements = []
        for p in self.pieces[:6]:
            pl = find_first_safe_spot(p, placements, self.width, spacing=2.0, edge_margin=5.0)
            self.assertIsNotNone(pl)
            placements.append(pl)
        _assert_no_overlaps(self, placements, self.width, edge_margin=5.0, spacing=2.0)

    def test_drag_snap_resolves_overlap_and_magnetic_snaps(self):
        placements = []
        for idx in range(3):
            pl = find_first_safe_spot(self.pieces[idx], placements, self.width, spacing=0.0, edge_margin=0.0)
            placements.append(pl)

        # Drag piece 1 directly on top of piece 0 -> must push out without overlap
        p0_cx, p0_cy = placements[0].poly.centroid.x, placements[0].poly.centroid.y
        p1_cx, p1_cy = placements[1].poly.centroid.x, placements[1].poly.centroid.y
        dx, dy = snap_placement_position(1, p0_cx - p1_cx, p0_cy - p1_cy, placements, self.width)
        placements[1].poly = translate(placements[1].poly, dx, dy)
        _assert_no_overlaps(self, placements, self.width)

        # Drag piece 1 slightly away from piece 0 (within 8mm) -> magnetic snap flush
        ox0, oy0, _, _ = placements[1].poly.bounds
        p0_x1 = placements[0].poly.bounds[2]
        dx2, dy2 = snap_placement_position(1, (p0_x1 + 8.0) - ox0, 0.0, placements, self.width, snap_radius=18.0)
        placements[1].poly = translate(placements[1].poly, dx2, dy2)
        _assert_no_overlaps(self, placements, self.width)
        self.assertLessEqual(placements[1].poly.bounds[0], p0_x1 + 1.0)

    def test_flip_rotate_align_pack_replicate_delete(self):
        placements = []
        p_front = next(p for p in self.pieces if p.size == "S" and p.base_name == "FRONT")
        pl = find_first_safe_spot(p_front, placements, self.width)
        placements.append(pl)

        # Move away to x=900, y=500 so Pack Left/Bottom visibly compacts it
        placements[0].poly = translate(placements[0].poly, 900.0, 500.0)
        placements[0].aux = {
            k: (translate(g, 900.0, 500.0) if g is not None and not g.is_empty else g)
            for k, g in placements[0].aux.items()
        }

        # Flip
        was_flipped = placements[0].flipped
        flip_placement(0, placements, self.width)
        self.assertNotEqual(placements[0].flipped, was_flipped)

        # Rotate 45 deg then Align to Grain
        ok, _ = rotate_placement(0, 45.0, placements, self.width)
        self.assertTrue(ok)
        ok_a, _ = align_placement_to_grain(0, placements, self.width)
        self.assertTrue(ok_a)
        g_line = placements[0].aux["grain"]
        c = list(g_line.coords)
        ang = math.degrees(math.atan2(c[-1][1] - c[0][1], c[-1][0] - c[0][0])) % 180.0
        self.assertTrue(ang < 1.0 or abs(ang - 180.0) < 1.0, f"Grain not aligned: {ang}")

        # Pack Left/Bottom
        pack_left_bottom(0, placements, self.width)
        self.assertLess(placements[0].poly.bounds[0], 1.0)
        self.assertLess(placements[0].poly.bounds[1], 1.0)

        # Replicate Group (places remaining unplaced FRONT pieces across sizes)
        added = replicate_group(0, placements, self.pieces, [], self.width)
        self.assertGreaterEqual(len(added), 1)
        _assert_no_overlaps(self, placements, self.width)

        # Delete
        before_n = len(placements)
        delete_placement(len(placements) - 1, placements, self.pieces)
        self.assertEqual(len(placements), before_n - 1)


class ManualNestingGuiTests(unittest.TestCase):
    def setUp(self):
        from markernest.gui import App
        self.app = App()
        self.app.withdraw()
        self.app.geometry("1280x800")
        self.app.demo()
        self.app.update_idletasks()
        self.app.fit_view()
        self.app.update()

    def tearDown(self):
        try:
            self.app.destroy()
        except Exception:
            pass

    def _tray_item_center(self, tag):
        ids = self.app.tray.find_withtag(tag)
        self.assertTrue(ids, f"Tray item tag {tag} not found")
        x1, y1, x2, y2 = self.app.tray.bbox(ids[0])
        return (x1 + x2) / 2.0, (y1 + y2) / 2.0

    def _piece_screen_center(self, idx):
        p = self.app.result.placements[idx]
        return self.app.pt(p.poly.centroid.x, p.poly.centroid.y)

    def test_tray_click_drag_drop_and_context_menu(self):
        app = self.app

        # 1. Click piece header in tray (tp_0) and size row (ts_1_1 -> size M of piece 1)
        cx, cy = self._tray_item_center("tp_0")
        app.on_tray_click(SimpleNamespace(x=int(cx), y=int(cy)))
        self.assertIsNotNone(app.result)
        self.assertEqual(len(app.result.placements), 1)
        self.assertIn("Placed 1/", app.st["placed"].cget("text"))

        cx2, cy2 = self._tray_item_center("ts_1_1")
        app.on_tray_click(SimpleNamespace(x=int(cx2), y=int(cy2)))
        self.assertEqual(len(app.result.placements), 2)
        self.assertEqual(app.result.placements[1].size, "M")
        _assert_no_overlaps(self, app.result.placements, app.width_mm)

        # Verify tray count text updated to 1/2 for M on group 1
        ts_texts = [
            app.tray.itemcget(it, "text")
            for it in app.tray.find_withtag("ts_1_1")
            if app.tray.type(it) == "text"
        ]
        self.assertTrue(any("1/2" in txt for txt in ts_texts), f"Expected 1/2 in {ts_texts}")

        # 2. Drag piece 1 onto piece 0 and release -> must snap without overlap & update Length/Eff%
        sx1, sy1 = self._piece_screen_center(1)
        sx0, sy0 = self._piece_screen_center(0)
        app.on_canvas_press(SimpleNamespace(x=int(sx1), y=int(sy1)))
        app.on_canvas_drag(SimpleNamespace(x=int(sx0), y=int(sy0)))
        app.on_canvas_release(SimpleNamespace(x=int(sx0), y=int(sy0)))
        _assert_no_overlaps(self, app.result.placements, app.width_mm)
        self.assertGreater(app.result.length, 0.0)
        self.assertGreater(app.result.efficiency, 0.0)
        self.assertIn("%", app.st["eff"].cget("text"))
        self.assertIn("Length", app.st["len"].cget("text"))

        # 3. Right-click context menu checks
        menu = app._build_piece_context_menu(0)
        labels = [menu.entrycget(i, "label") for i in range(menu.index("end") + 1) if menu.type(i) != "separator"]
        for req in ("Flip", "Rotate", "Align to Grain", "Lock/Unlock Piece", "Replicate Group", "Pack Left/Bottom", "Delete"):
            self.assertIn(req, labels)
        menu.destroy()

        # Lock piece 0 -> dragging must not move it, and mutating menu items must be disabled
        app._ctx_toggle_lock(0)
        self.assertTrue(app.result.placements[0].locked)
        locked_menu = app._build_piece_context_menu(0)
        self.assertEqual(locked_menu.entrycget(0, "state"), "disabled")  # Flip disabled when locked
        locked_menu.destroy()

        orig_bounds = app.result.placements[0].poly.bounds
        p0x, p0y = self._piece_screen_center(0)
        app.on_canvas_press(SimpleNamespace(x=int(p0x), y=int(p0y)))
        app.on_canvas_drag(SimpleNamespace(x=int(p0x + 80), y=int(p0y)))
        app.on_canvas_release(SimpleNamespace(x=int(p0x + 80), y=int(p0y)))
        self.assertEqual(app.result.placements[0].poly.bounds, orig_bounds)

        # Unlock piece 0 and run Flip, Rotate, Align to Grain, Replicate Group, Pack Left/Bottom, Delete
        app._ctx_toggle_lock(0)
        self.assertFalse(app.result.placements[0].locked)
        app._ctx_flip(0)
        app._ctx_rotate(0, 90.0)
        app._ctx_align_to_grain(0)
        app._ctx_pack_left_bottom(0)
        count_before_rep = len(app.result.placements)
        app._ctx_replicate_group(0)
        self.assertGreater(len(app.result.placements), count_before_rep)
        _assert_no_overlaps(self, app.result.placements, app.width_mm)

        count_before_del = len(app.result.placements)
        app._ctx_delete(len(app.result.placements) - 1)
        self.assertEqual(len(app.result.placements), count_before_del - 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
