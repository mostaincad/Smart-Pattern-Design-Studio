"""Run a nesting engine at several thread counts and check every result.

python benchmark.py --engine "python reference_engine.py" --cases cases --threads 1,2,4,8,16,32
The engine is called as:  <engine> --input case.json --output result.json --threads N
"""
import argparse, csv, json, os, shlex, statistics, subprocess, sys, tempfile, time
from pathlib import Path
from validate import validate

def run_once(engine, case_path, threads, timeout):
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "result.json"
        cmd = engine + ["--input", str(case_path), "--output", str(out), "--threads", str(threads)]
        env = dict(os.environ, OMP_NUM_THREADS=str(threads))
        start = time.perf_counter()
        try:
            proc = subprocess.run(cmd, env=env, capture_output=True, text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            return dict(status="TIMEOUT", seconds=timeout)
        except OSError as e:
            return dict(status="CANNOT_START", seconds=0, detail=str(e))
        seconds = time.perf_counter() - start
        if proc.returncode != 0:
            return dict(status="CRASH", seconds=seconds, detail=proc.stderr[-300:])
        try:
            rep = validate(json.loads(case_path.read_text(encoding="utf-8")),
                           json.loads(out.read_text(encoding="utf-8")))
        except Exception as e:
            return dict(status="BAD_OUTPUT", seconds=seconds, detail=repr(e))
        return dict(status="PASS" if rep["valid"] else "INVALID", seconds=seconds,
                    detail="; ".join(rep["errors"][:3]), **{k: rep[k] for k in
                    ("pieces_placed", "marker_length_mm", "efficiency_pct")})

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--engine", required=True)
    ap.add_argument("--cases", default="cases")
    ap.add_argument("--threads", default="1,2,4,8,16,32")
    ap.add_argument("--repeats", type=int, default=3)
    ap.add_argument("--timeout", type=float, default=600)
    ap.add_argument("--report", default="report.csv")
    a = ap.parse_args()
    engine = [s.strip('"') for s in shlex.split(a.engine, posix=os.name != "nt")]
    threads = [int(t) for t in a.threads.split(",")]
    cases = sorted(Path(a.cases).glob("*.json"))
    if not cases or a.repeats < 1:
        sys.exit("need at least one case file and one repeat")
    cores = os.cpu_count()
    print(f"logical processors on this machine: {cores}")
    if max(threads) > cores:
        print("WARNING: some thread counts exceed this machine; those timings do not show scaling")
    fields = ["case", "threads", "runs", "passed", "status", "median_s", "speedup", "parallel_eff_pct",
              "best_efficiency_pct", "worst_efficiency_pct", "pieces_placed", "detail"]
    rows, all_ok = [], True
    for case in cases:
        base = None
        for t in threads:
            runs = [run_once(engine, case.resolve(), t, a.timeout) for _ in range(a.repeats)]
            good = [r for r in runs if r["status"] == "PASS"]
            bad = [r for r in runs if r["status"] != "PASS"]
            all_ok &= not bad
            row = dict(case=case.stem, threads=t, runs=len(runs), passed=len(good),
                       status=bad[0]["status"] if bad else "PASS",
                       detail=bad[0].get("detail", "") if bad else "")
            if not bad:     # timings only mean something for correct results
                med = statistics.median(r["seconds"] for r in good)
                if t == threads[0]:
                    base = med
                row.update(median_s=round(med, 3), pieces_placed=good[0]["pieces_placed"],
                           best_efficiency_pct=max(r["efficiency_pct"] for r in good),
                           worst_efficiency_pct=min(r["efficiency_pct"] for r in good))
                if base:
                    row.update(speedup=round(base/med, 2),
                               parallel_eff_pct=round(100*base/med/(t/threads[0]), 1))
            rows.append(row)
            print(" | ".join(f"{k}={row[k]}" for k in fields if row.get(k, "") != ""))
    with open(a.report, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fields); w.writeheader(); w.writerows(rows)
    print(f"report written: {a.report}")
    sys.exit(0 if all_ok else 1)

if __name__ == "__main__":
    main()
