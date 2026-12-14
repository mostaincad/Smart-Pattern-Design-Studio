"""Phase 9 static validation: syntax of every .py file, import of every application module,
pyflakes static analysis summary. Usage: QT_QPA_PLATFORM=offscreen python tests/validate_project.py [root]"""
import ast
import importlib
import io
import json
import os
import pathlib
import sys
import traceback

root = pathlib.Path(sys.argv[1] if len(sys.argv) > 1 else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))).resolve()
sys.path.insert(0, str(root))
os.chdir(root)
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtWidgets import QApplication  # noqa: E402
app = QApplication.instance() or QApplication([])

skip_dirs = {"_backups", "__pycache__", ".git"}
files = [p for p in root.rglob("*.py") if not (set(p.relative_to(root).parts) & skip_dirs)]
syntax_errors = []
for p in files:
    try:
        ast.parse(p.read_text(encoding="utf-8-sig"), str(p))
    except Exception as exc:
        syntax_errors.append(f"{p.relative_to(root)}: {exc!r}")

import_fail = {}
mods = []
for p in files:
    rel = p.relative_to(root)
    if rel.parts[0] in ("tests", "SPD_Format_Upgrade") or rel.name in ("main.py", "verify_all_tools.py") or rel.name.startswith("test_"):
        continue
    if rel.parts[0] == "core" and rel.name in ("run_phase1_audit.py", "icon_generator.py", "new_tool_generator.py", "scaffold_tools.py"):
        continue  # command-line scripts with side effects when imported
    mod = ".".join(rel.with_suffix("").parts)
    if mod.endswith(".__init__"):
        mod = mod[: -len(".__init__")]
    mods.append(mod)
for mod in sorted(mods):
    try:
        importlib.import_module(mod)
    except Exception:
        import_fail[mod] = traceback.format_exc().strip().splitlines()[-1]

from pyflakes import api as pf_api, reporter as pf_rep  # noqa: E402
out, err = io.StringIO(), io.StringIO()
pf_api.checkRecursive([str(root / d) for d in os.listdir(root) if (root / d).is_dir() and d not in skip_dirs] + [str(root / "main.py")], pf_rep.Reporter(out, err))
lines = [l for l in out.getvalue().splitlines() if "_backups" not in l]
cats = {}
for l in lines:
    msg = l.split(": ", 1)[-1] if ": " in l else l
    key = msg.split(" '")[0].split(" from line")[0]
    cats[key] = cats.get(key, 0) + 1
serious = [l for l in lines if "undefined name" in l or "syntax" in l.lower()]
res = {"python_files": len(files), "syntax_errors": syntax_errors, "modules_imported": len(mods),
       "import_failures": import_fail, "pyflakes_total": len(lines), "pyflakes_by_kind": cats,
       "pyflakes_serious": serious}
print(json.dumps(res, indent=1))
os._exit(0)
