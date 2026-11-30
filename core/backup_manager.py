import hashlib
import json
import os
import shutil
from datetime import datetime
from pathlib import Path

DEFAULT_BACKUP_ROOT = r"D:\SPD_Backups"

class BackupManager:
    def __init__(self, project_root: str = r"C:\Users\Mostain\SmartPatternDesignStudio", backup_root: str = DEFAULT_BACKUP_ROOT):
        self.project_root = Path(project_root)
        self.backup_root = Path(backup_root)

    def check_drive_available(self) -> tuple[bool, str]:
        drive = self.backup_root.drive
        if drive and not os.path.exists(drive + "\\"):
            return False, f"Target backup drive '{drive}\\' is not mounted or unavailable."
        try:
            self.backup_root.mkdir(parents=True, exist_ok=True)
            return True, f"Backup location ready: {self.backup_root}"
        except Exception as exc:
            return False, f"Cannot access backup path '{self.backup_root}': {exc}"

    @staticmethod
    def _sha256_file(path: Path) -> str:
        h = hashlib.sha256()
        with open(path, "rb") as f:
            for chunk in iter(lambda: f.read(65536), b""):
                h.update(chunk)
        return h.hexdigest()

    def create_verified_backup(self, category: str = "Full_Application_Backup", target_rel_path: str = "", note: str = "") -> dict:
        ok, msg = self.check_drive_available()
        if not ok:
            raise RuntimeError(f"UPDATE BLOCKED: {msg}")
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        dest_dir = self.backup_root / category / f"snapshot_{ts}"
        dest_dir.mkdir(parents=True, exist_ok=True)
        src_base = self.project_root / target_rel_path if target_rel_path else self.project_root
        hashes = {}
        copied_count = 0
        exclude_dirs = {"backups", "__pycache__", ".git", ".pytest_cache", "venv", ".venv"}
        for root, dirs, files in os.walk(src_base):
            dirs[:] = [d for d in dirs if d not in exclude_dirs]
            rel_root = Path(root).relative_to(src_base)
            for fn in files:
                if fn.endswith(".pyc"): continue
                s_file = Path(root) / fn
                d_file = dest_dir / rel_root / fn
                d_file.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(s_file, d_file)
                rel_key = str(rel_root / fn).replace("\\", "/")
                shutil_hash = self._sha256_file(s_file)
                if shutil_hash != self._sha256_file(d_file):
                    raise OSError(f"SHA-256 verification failed for {rel_key}")
                hashes[rel_key] = shutil_hash
                copied_count += 1
        manifest = {"timestamp": ts, "category": category, "note": note, "file_count": copied_count, "verified_sha256": True, "files": hashes}
        with open(dest_dir / "backup_manifest.json", "w", encoding="utf-8") as mf:
            json.dump(manifest, mf, indent=2)
        return {"status": "VERIFIED", "path": str(dest_dir), "files": copied_count}


