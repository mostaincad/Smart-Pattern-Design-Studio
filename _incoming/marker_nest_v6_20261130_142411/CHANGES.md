# MarkerNest v6 changes

## Critical: SPD / SPDBIN load for nesting

* Stronger SPDBIN parser (`markernest/spd.py`):
  - Header `SPDBIN\r\n` / `SPDBIN\n`
  - Zlib / raw deflate / gzip-style at offset 0x40 and many nearby offsets
  - Scan for zlib magic (78 01 / 78 9C / 78 DA / 78 5E)
  - Optional u32/u64 length prefix after header
  - Incremental decompress for trailing garbage
  - Bare `SPD_NATIVE_PROJECT` JSON (no outer `"project"` wrapper) is auto-wrapped
* `_json_project` accepts both wrapped and bare native projects
* GUI `Open SPD` shows piece/size count on success and clearer error + `spd_inspect.py` tip on failure
* `spd_inspect.py` reports SPDBIN + decompression offset

## 32-core industrial multi-algorithm nesting

* Default trials on high-core CPUs (>=16): at least **32** parallel trials
* Strategy catalog (12 families, cycled across workers):
  - cpp_sa / cpp_sa_hot / cpp_sa_cool / cpp_sa_deep
  - cpp_constructive
  - py_blf, py_blf_shuf, py_blf_area, py_blf_width, py_ga_like (+ shuffled variants)
* Best layout from **any** worker updates the canvas live
* Status phase: `"multi-algo parallel search"`
* Compaction still runs after search (finer 4 mm grid, 1.5 mm min gain) + pipeline_32 post when available

## Setup
1. Unzip into a **new** folder.
2. Copy your `cpp_engine/build` DLL from the previous install if you have one.
3. Open SPD → you should see a “SPD loaded” dialog with piece count.
4. Nest: status should show multi-algo parallel search and many active workers.

If SPD still fails to open, run:

    python spd_inspect.py "your file.spd"

and share the full output so the binary layout can be matched exactly.
