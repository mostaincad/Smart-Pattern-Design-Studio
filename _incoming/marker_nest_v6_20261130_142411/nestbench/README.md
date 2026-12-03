# nestbench: test kit for a garment fabric nesting engine

Needs Python 3.10+ only (no packages). Works with an engine written in any language.

## 1. Check the kit
    python -m unittest test_validator
    python make_cases.py
    python benchmark.py --engine "python reference_engine.py" --threads 1,2,4

## 2. Connect your engine
It (or a small adapter around it) must accept:

    your_engine --input case.json --output result.json --threads N

N must really control the number of worker threads (OMP_NUM_THREADS is also set to N).

    python benchmark.py --engine "C:/path/your_engine.exe" --threads 1,2,4,8,16,32 --repeats 5

## Formats (mm; x = fabric length / grain, y = fabric width)
Input:

    {"fabric_width": 1500, "spacing": 2,
     "pieces": [{"id": "front", "points": [[x, y], ...], "quantity": 6,
                 "mirrored_quantity": 0, "rotations": [0, 180]}]}

Output:

    {"placements": [{"id": "front", "x": 0, "y": 0, "rotation": 180, "mirrored": false}],
     "unplaced": []}

Placed point = Rotate(rotation, counter-clockwise) * Mirror(x -> -x if mirrored) * point + (x, y).
Quantities are separate: `quantity` normal pieces plus `mirrored_quantity` mirrored pieces.
`unplaced` is accepted only for pieces too wide for the fabric.

## What is checked
Piece counts, grain rotation, fabric edges, overlap (over 0.5 mm2), spacing (0.01 mm tolerance),
marker length, efficiency (placed area / (fabric width x marker length)), run time, speedup,
parallel efficiency, crashes, time-outs.

## Reading the report
* speedup = time at first thread count / time at N threads
* parallel_eff_pct = speedup / (N / first thread count)
* For time-limited optimisers (genetic, annealing) run time stays constant: compare
  marker efficiency across thread counts instead.
* Use a machine with at least 32 logical processors, otherwise idle, and note physical core count.

## Limits
* The cases are synthetic. Add real exported patterns before judging marker quality.
* No .SPD reader yet (needs the file format and a sample).
* Holes, internal lines, plaid/stripe matching, fabric defects and shrinkage are not checked.
* Thread usage itself is not measured; watch CPU load while it runs.

## MarkerNest
`markernest_adapter.py` connects your project (needs Shapely and the built C++ DLL):

    python benchmark.py --engine "python markernest_adapter.py --project C:/path/markernest_py" --threads 1,2,4,8,16,28 --repeats 3

Multi-process option: add `--backend process` to the adapter inside the --engine text.
Timing diagnostic:  python diagnose.py --project C:/path/project_copy --threads 1,8,28 --trials 56
