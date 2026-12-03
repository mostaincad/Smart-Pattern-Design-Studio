"""Shows which MarkerNest code runs and where the time goes.
python diagnose.py --project C:/path/project_copy --threads 1,8,28 --trials 56"""
import argparse, inspect, json, os, sys, threading, time
from concurrent.futures import ThreadPoolExecutor, ProcessPoolExecutor
from markernest_adapter import build_pieces

JOB = None
cpp_times, lock = [], threading.Lock()

def load(project, case_path):
    sys.path.insert(0, os.path.abspath(project))
    import markernest.nesting as N, markernest.cpp_bridge as B
    with open(case_path, encoding="utf-8") as f:
        case = json.load(f)
    pieces, _ = build_pieces(case, N.Piece)
    return N, B, (pieces, float(case["fabric_width"]), float(case.get("spacing", 0)))

def init(project, case_path):
    global JOB
    JOB = load(project, case_path)

def trial(seed, iters=200):
    N, B, (pieces, width, spacing) = JOB
    return B.solve_with_cpp_engine(pieces, width, spacing=spacing, seed=seed, use_sa=True, max_iters=iters)

def warm(_):
    time.sleep(0.5)

def main():
    global JOB
    ap = argparse.ArgumentParser()
    ap.add_argument("--project", required=True)
    ap.add_argument("--case", default="cases/06_load_240_pieces.json")
    ap.add_argument("--threads", default="1,8,28")
    ap.add_argument("--trials", type=int, default=56)
    a = ap.parse_args()
    JOB = load(a.project, a.case)
    N, B, _ = JOB
    lines = []
    def say(s):
        print(s, flush=True); lines.append(s)
    say(f"logical processors : {os.cpu_count()}")
    say(f"nesting.py         : {N.__file__}")
    source = inspect.getsource(N.nest)
    say("search code        : " + ("UPDATED" if "MARKERNEST_WORKERS" in source else
                                    "ORIGINAL (update NOT applied in this folder)"))
    lib = B._get_lib()
    if lib is None:
        sys.exit("C++ DLL not found")
    say(f"C++ library        : {getattr(lib, '_name', '?')}")
    if not hasattr(lib, "mn_solve_nesting_sa"):
        sys.exit("DLL has no mn_solve_nesting_sa function")
    real = lib.mn_solve_nesting_sa
    def timed(*args):
        t = time.perf_counter()
        try:
            return real(*args)
        finally:
            with lock:
                cpp_times.append(time.perf_counter() - t)
    lib.mn_solve_nesting_sa = timed

    say("\none call (ms)          total    in C++    in Python")
    for label, seed, iters in (("first layout", 0, 0), ("SA trial", 1, 200)):
        cpp_times.clear(); t = time.perf_counter(); r = trial(seed, iters)
        total = time.perf_counter() - t; c = sum(cpp_times)
        say(f"{label:18}{1000*total:10.1f}{1000*c:10.1f}{1000*(total-c):13.1f}   unplaced={len(r.unplaced)}")

    counts = [int(x) for x in a.threads.split(",")]
    say(f"\n{a.trials} SA trials with THREADS")
    say("workers   wall_s  speedup  cores_busy  C++_ms_per_call")
    base = None
    for n in counts:
        cpp_times.clear(); c0, t0 = time.process_time(), time.perf_counter()
        with ThreadPoolExecutor(n) as pool:
            list(pool.map(trial, range(1, a.trials + 1)))
        wall, cpu = time.perf_counter() - t0, time.process_time() - c0
        base = base or wall
        say(f"{n:7}{wall:9.2f}{base/wall:9.2f}{cpu/wall:12.1f}{1000*sum(cpp_times)/max(1,len(cpp_times)):17.1f}")

    say(f"\n{a.trials} SA trials with PROCESSES (start-up time excluded)")
    say("workers   wall_s  speedup")
    base = None
    for n in counts:
        n = min(n, 61)
        with ProcessPoolExecutor(n, initializer=init, initargs=(a.project, a.case)) as pool:
            list(pool.map(warm, range(n)))
            t0 = time.perf_counter()
            list(pool.map(trial, range(1, a.trials + 1)))
            wall = time.perf_counter() - t0
        base = base or wall
        say(f"{n:7}{wall:9.2f}{base/wall:9.2f}")
    with open("diagnose.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    print("\nsaved: diagnose.txt")

if __name__ == "__main__":
    main()
