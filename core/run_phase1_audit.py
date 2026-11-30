import ast
import json
from pathlib import Path

from core.backup_manager import BackupManager

root = Path(r"C:\Users\Mostain\SmartPatternDesignStudio")
(root / "docs").mkdir(parents=True, exist_ok=True)

audit = {"modules": [], "line_counts": {}}
for p in sorted(root.rglob("*.py")):
    if any(x in p.parts for x in ("backups", "__pycache__", "venv", ".venv")):
        continue
    rel = str(p.relative_to(root)).replace("\\", "/")
    txt = p.read_text(encoding="utf-8", errors="ignore")
    lines = len(txt.splitlines())
    imports = []
    try:
        tree = ast.parse(txt)
        for node in ast.walk(tree):
            if isinstance(node, ast.ImportFrom) and node.module:
                imports.append(node.module)
    except Exception as e:
        imports.append(f"SYNTAX_NOTE: {e}")
    audit["modules"].append({"file": rel, "lines": lines, "imports": sorted(set(imports))})
    audit["line_counts"][rel] = lines

(root / "docs" / "PHASE1_AUDIT_REPORT.json").write_text(json.dumps(audit, indent=2), encoding="utf-8")
print("PHASE 1 AUDIT COMPLETE. Total Python modules audited:", len(audit["modules"]))
for m in audit["modules"]:
    print("  -", m["file"], f"({m['lines']} lines)")

bm = BackupManager()
res = bm.create_verified_backup("Full_Application_Backup", "", "Baseline verified snapshot before Phase 5-7 modular refactoring")
print("PHASE 4 BACKUP RESULT:", res)

