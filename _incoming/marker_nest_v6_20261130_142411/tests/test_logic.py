"""Logic tests for MarkerNest. The C++ DLL (and Shapely, if missing) are replaced by stand-ins.
usage: python test_logic.py <project folder>"""
import sys, types, threading, time, os, unittest, importlib
ROOT = sys.argv.pop(1); sys.path.insert(0, ROOT)
sys.path.append(os.path.dirname(os.path.abspath(__file__)))
try:
    import shapely
    print("geometry: real Shapely")
except ImportError:
    import fake_shapely; fake_shapely.install()
    print("geometry: rectangle-only stand-in (Shapely not installed)")
import markernest.nesting as N
import markernest.cpp_bridge as B

class Engine:
    """Records every call; every layout places all pieces; higher seed = shorter marker."""
    def __init__(self, delay=0.05):
        self.seeds, self.live, self.peak, self.delay, self.lock = [], 0, 0, delay, threading.Lock()
    def __call__(self, pieces, width, seed=None, should_stop=None, **kw):
        with self.lock:
            self.seeds.append(seed); self.live += 1; self.peak = max(self.peak, self.live)
        time.sleep(self.delay)
        with self.lock: self.live -= 1
        r = N.Result(width=width, length=1000.0 - (seed or 0), efficiency=70.0)
        r.placements = [object()]
        return r

class Search(unittest.TestCase):
    def setUp(self):
        self.real = B.solve_with_cpp_engine
        self.pcs = [N.Piece("a", None, qty=1)]
    def tearDown(self): B.solve_with_cpp_engine = self.real

    def test_refinement_runs_after_first_layout(self):
        B.solve_with_cpp_engine = e = Engine()
        r = N.nest(self.pcs, 1500, seed=1, search_trials=4)
        print(f"\n   engine calls, seeds: {e.seeds}; returned length {r.length}")
        self.assertGreater(len(e.seeds), 1)

    def test_passes_are_different(self):
        B.solve_with_cpp_engine = e = Engine(0)
        out = [N.nest(self.pcs, 1500, seed=i, search_trials=4).length for i in range(1, 32)]
        print(f"\n   31 passes -> {len(set(out))} different result(s), {len(set(e.seeds))} different seed(s)")
        self.assertEqual(len(set(out)), 31)

    def test_uses_all_28_threads(self):
        B.solve_with_cpp_engine = e = Engine(0.3)
        old = os.cpu_count; os.cpu_count = lambda: 28
        try:
            importlib.reload(N); N.nest(self.pcs, 1500, seed=1, search_trials=28)
        finally:
            os.cpu_count = old; importlib.reload(N)
        print(f"\n   peak simultaneous engine calls on a 28-thread PC: {e.peak}")
        self.assertEqual(e.peak, 28)

    def test_engine_missing_does_not_lose_pieces(self):
        B.solve_with_cpp_engine = lambda *a, **k: None
        called = []
        old = N._nest_once
        def fallback(*a, **k):
            called.append(1); r = N.Result(width=1500, length=5); r.placements = [object()]; return r
        N._nest_once = fallback
        try: r = N.nest(self.pcs, 1500)
        finally: N._nest_once = old
        print(f"\n   placed without DLL: {len(r.placements)}, Python fallback used: {bool(called)}")
        self.assertTrue(r.placements)

    def test_locked_pieces_are_passed_on(self):
        B.solve_with_cpp_engine = e = Engine(0)
        seen = []
        old = N._nest_once
        def fallback(*a, **k):
            seen.append(k.get("fixed_placements")); r = N.Result(width=1500, length=5); r.placements = [object()]; return r
        N._nest_once = fallback
        try: N.nest(self.pcs, 1500, fixed_placements=["LOCKED"], seed=1)
        finally: N._nest_once = old
        print(f"\n   engine calls that ignore locked pieces: {len(e.seeds)}")
        self.assertEqual((len(e.seeds), seen), (0, [["LOCKED"]]))

    def test_user_stop_still_works(self):
        B.solve_with_cpp_engine = e = Engine(0)
        N.nest(self.pcs, 1500, seed=1, search_trials=8, should_stop=lambda: True)
        self.assertLessEqual(len(e.seeds), 1)

class Grain(unittest.TestCase):
    def rotations(self, mode):
        p = N.Piece("front", None, grain_mode=mode)
        q = B._effective_piece_for_solver(p, 1)
        return N._rotations_for(q, {})
    def test_one_way(self):
        r = self.rotations("oneway"); print(f"\n   one-way fabric rotations: {r}")
        self.assertEqual(r, [0.0])
    def test_one_way_without_grain_line(self):
        for m in ("one", "oneway"): self.assertEqual(self.rotations(m), [0.0])
    def test_no_grain_restriction(self): self.assertEqual(self.rotations("none"), [0.0, 180.0])
    def test_one_way_with_grain_line(self):
        class Line: is_empty = False; coords = [(0, 0), (10, 0)]
        q = B._effective_piece_for_solver(N.Piece("f", None, grain_mode="oneway"), 1)
        self.assertEqual(N._rotations_for(q, {"grain": Line()}), [0.0])
    def test_two_way(self): self.assertEqual(self.rotations("bi"), [0.0, 180.0])


from shapely.geometry import Polygon
def square(): return Polygon([(0, 0), (100, 0), (100, 100), (0, 100)])

class RowEngine:
    """Stand-in DLL: puts every item's collision outline side by side, touching."""
    def __init__(self): self.variant_counts = []
    def mn_solve_nesting_sa(self, n, item_off, poly_off, vx, vy, pair, flags, W, seed, iters, t0, alpha,
                            tabu, cb1, cb2, ud, ox, oy, ovar, ook):
        x = 0.0
        for i in range(n):
            v = item_off[i]; self.variant_counts.append(item_off[i+1] - v)
            xs = [vx[k] for k in range(poly_off[v], poly_off[v+1])]
            ox[i], oy[i], ovar[i], ook[i] = x, 0.0, 0, 1
            x += max(xs)
        return x

class Rules(unittest.TestCase):
    def run_path(self, cpp, **attrs):
        engine = RowEngine(); old = B._get_lib
        B._get_lib = (lambda: engine) if cpp else (lambda: None)
        try:
            p = N.Piece("a", square(), qty=2, allow_flip=attrs.pop("allow_flip", False), gap=attrs.pop("gap", 0.0))
            for k, v in attrs.items(): setattr(p, k, v)
            r = N.nest([p], 130, search_trials=1)
        finally: B._get_lib = old
        return p, r, engine
    def check_gap(self, cpp, want, **attrs):
        p, r, _ = self.run_path(cpp, **attrs)
        a, b = sorted((pl.poly.bounds for pl in r.placements))
        self.assertAlmostEqual(r.placements[0].poly.area, 10000, 3)   # cut outline unchanged
        self.assertAlmostEqual(p.poly.area, 10000, 3)                 # source piece unchanged
        self.assertAlmostEqual(b[0] - a[2], want, 1)
    def test_gap_cm_cpp(self): self.check_gap(True, 10.0, gap_cm=1.0)
    def test_gap_cm_python(self): self.check_gap(False, 10.0, gap_cm=1.0)
    def test_imported_gap_cpp(self): self.check_gap(True, 6.0, gap=6.0)
    def test_larger_gap_wins(self): self.check_gap(True, 20.0, gap=20.0, gap_cm=1.0)
    def test_no_mirror_cpp(self):
        for kind in ("Instance", "free", "bundle", "straight"):
            _, r, e = self.run_path(True, allow_flip=True, rot_type=kind, grain_mode="oneway")
            self.assertEqual(set(e.variant_counts), {1}, kind)
            self.assertFalse(any(pl.flipped for pl in r.placements))
    def test_no_mirror_python(self):
        self.assertFalse(any(v[3] for v in N._variants(N.Piece("a", square(), allow_flip=True))))

class Gem(unittest.TestCase):
    def test_copy_counts(self):
        import markernest.gem_importer as G
        got = [(s, n) for s, _, _, n in G._mirror_copies((1, 1, 0, 0), 2)]
        self.assertEqual(got, [("", 1), ("-FX", 1)])
        self.assertEqual(G._mirror_copies(None, 3), [("", 1, 1, 3)])
    def test_gem_import_creates_mirrored_pieces(self):
        import tempfile, markernest.gem_importer as G
        old = G._extract_binary_pieces
        rec = dict(uid=1, name="SLEEVE", qty=2, copies=(1, 1, 0, 0), sizes=["M"], chunk_len=0,
                   pts=[(0, 0), (300, 0), (300, 100), (0, 200)])
        G._extract_binary_pieces = lambda raw: ([rec], ["M"])
        try:
            with tempfile.TemporaryDirectory() as d:
                path = os.path.join(d, "t.gem")
                with open(path, "wb") as fh: fh.write(b"x")
                pcs = G.load_gem(path)[0]
        finally: G._extract_binary_pieces = old
        self.assertEqual([(p.base_name, p.qty) for p in pcs], [("SLEEVE", 1), ("SLEEVE-FX", 1)])
        left = lambda p: sorted(round(y) for x, y in p.poly.exterior.coords[:-1] if x < 1)
        self.assertNotEqual(left(pcs[0]), left(pcs[1]))               # really mirrored
        self.assertAlmostEqual(pcs[0].poly.area, pcs[1].poly.area, 3)

class Cores(unittest.TestCase):
    def test_uses_all_64_logical_processors(self):
        old_cpu, old = os.cpu_count, B.solve_with_cpp_engine
        os.cpu_count = lambda: 64
        try:
            importlib.reload(N); B.solve_with_cpp_engine = e = Engine(0.5)
            N.nest([N.Piece("a", None)], 1500, seed=1)
        finally:
            os.cpu_count, B.solve_with_cpp_engine = old_cpu, old; importlib.reload(N)
        self.assertEqual((e.peak, len(e.seeds)), (64, 64))


class Spd(unittest.TestCase):
    DOC = {"project": {"project_name": "T", "pieces": []}}
    def load(self, data):
        import tempfile, markernest.spd as S
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "a.spd")
            with open(path, "wb") as fh: fh.write(data)
            return S.load_project(path)
    def text(self): import json; return json.dumps(self.DOC)
    def test_plain_bom_utf16(self):
        for enc in ("utf-8", "utf-8-sig", "utf-16"):
            self.assertEqual(self.load(self.text().encode(enc)), self.DOC, enc)
    def test_gzip_and_zlib(self):
        import gzip, zlib
        for pack in (gzip.compress, zlib.compress):
            self.assertEqual(self.load(pack(self.text().encode())), self.DOC)
    def test_zip_with_0x9b_at_byte_11(self):
        import io, zipfile
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr(zipfile.ZipInfo("project.json", date_time=(2026, 11, 29, 19, 26, 0)), self.text())
        data = buf.getvalue(); self.assertEqual(data[11], 0x9b)
        with self.assertRaises(UnicodeDecodeError): data.decode("utf-8")
        self.assertEqual(self.load(data), self.DOC)
    def test_unknown_binary_gives_clear_message(self):
        with self.assertRaises(ValueError) as c: self.load(bytes([1, 2, 3, 0x9b, 0xff] * 20))
        self.assertNotIsInstance(c.exception, UnicodeError)
        self.assertIn("spd_inspect.py", str(c.exception))

class Compact(unittest.TestCase):
    def layout(self, spots, locked=()):
        return N.Result(width=210, unplaced=[], placements=[N.Placement("a", Polygon(
            [(x, y), (x+100, y), (x+100, y+100), (x, y+100)]), 0, locked=i in locked) for i, (x, y) in enumerate(spots)])
    def run_compact(self, spots, spacing=0.0, locked=(), seen=None):
        from markernest.compaction import compact_result
        r = self.layout(spots, locked); r.length = max(p.poly.bounds[2] for p in r.placements)
        return r, compact_result(r, [N.Piece("a", square(), qty=len(spots))], 210, spacing=spacing,
                                 time_limit=5, on_step=seen)
    def assert_clean(self, res, gap=0.0):
        b = [p.poly.bounds for p in res.placements]
        for i, a in enumerate(b):
            self.assertTrue(a[0] >= -1e-6 and a[1] >= -1e-6 and a[3] <= 210 + 1e-6)
            for c in b[i+1:]:
                dx = max(c[0]-a[2], a[0]-c[2]); dy = max(c[1]-a[3], a[1]-c[3])
                self.assertGreaterEqual(max(dx, dy), gap - 1e-3)
    def test_closes_big_gaps(self):
        frames = []
        old, new = self.run_compact([(0, 0), (400, 0), (700, 80), (950, 20)], seen=lambda *a: frames.append(1))
        self.assertLess(new.length, 215); self.assertGreater(old.length, 1000); self.assert_clean(new)
        self.assertTrue(frames)
    def test_keeps_spacing(self):
        _, new = self.run_compact([(2.5, 2.5), (500, 2.5), (900, 100)], spacing=5)
        self.assertLess(new.length, 220); self.assert_clean(new, 5)
    def test_locked_piece_stays(self):
        _, new = self.run_compact([(0, 0), (600, 0)], locked={1})
        self.assertEqual(new.placements[1].poly.bounds[0], 600)
    def test_never_longer_and_zero_time_is_noop(self):
        old, new = self.run_compact([(0, 0), (0, 100)])
        self.assertIs(new, old)

class Live(unittest.TestCase):
    def test_first_pass_zero_trials_and_status(self):
        old = B.solve_with_cpp_engine; B.solve_with_cpp_engine = e = Engine(0)
        st = {}
        try: N.nest([N.Piece("a", None)], 1500, seed=0, search_trials=0, status=st, compact_seconds=0)
        finally: B.solve_with_cpp_engine = old
        self.assertEqual(e.seeds, [0]); self.assertEqual(st["phase"], "pass finished")
    def test_worker_count_is_reported(self):
        old = B.solve_with_cpp_engine; B.solve_with_cpp_engine = Engine(0.4)
        st, seen = {}, []
        t = threading.Thread(target=lambda: N.nest([N.Piece("a", None)], 1500, seed=1, search_trials=4,
                                                   status=st, compact_seconds=0))
        os.environ["MARKERNEST_WORKERS"] = "4"
        try:
            t.start(); time.sleep(0.2); seen.append((st.get("active"), st.get("workers"))); t.join()
        finally: B.solve_with_cpp_engine = old; os.environ.pop("MARKERNEST_WORKERS")
        self.assertEqual(seen, [(4, 4)]); self.assertEqual((st["done"], st["active"]), (4, 0))

class Gui(unittest.TestCase):
    """Runs the real poll/on_pass/show_workers code with stand-in widgets (no window)."""
    def app(self):
        import ast, queue, types
        with open(os.path.join(ROOT, "markernest", "gui.py"), encoding="utf-8-sig") as fh: tree = ast.parse(fh.read())
        fns = [f for c in tree.body if isinstance(c, ast.ClassDef) for f in c.body
               if isinstance(f, ast.FunctionDef) and f.name in ("poll", "on_pass", "show_workers")]
        ns = {"queue": queue}; exec(compile(ast.Module(fns, []), "gui", "exec"), ns)
        class W:
            text = ""
            def config(self, **k): self.text = k.get("text", self.text)
        a = types.SimpleNamespace(q=queue.Queue(), running=True, draws=0, best_key=(0, 5.0), result=None,
                                  st={"placed": W()}, foot=W(), workers_lbl=W(), start_clock="", nest_status={},
                                  first_res=1, best_res="BEST", last_imp=None, history=[], after=lambda *x: None,
                                  update_panel=lambda: None, refresh_all=lambda: None, passes_done=0)
        a.draw_marker = lambda: setattr(a, "draws", a.draws + 1)
        for n in ("poll", "on_pass", "show_workers"):
            setattr(a, n, types.MethodType(ns[n], a))
        return a
    def test_canvas_updates_in_later_passes(self):
        a = self.app(); a.q.put(("step", 1, 1, "LIVE", 1.0)); a.poll()
        self.assertEqual((a.draws, a.result), (1, "LIVE"))
    def test_empty_pass_does_not_replace_best(self):
        a = self.app(); a.on_pass(3, N.Result(), 1.0)
        self.assertEqual((a.best_res, a.passes_done), ("BEST", 4))
    def test_worker_label(self):
        a = self.app(); a.nest_status = dict(active=28, workers=28, phase="searching", done=3, trials=28); a.show_workers()
        self.assertIn("28 / 28 threads", a.workers_lbl.text); self.assertIn("3/28", a.workers_lbl.text)

unittest.main(verbosity=2)
