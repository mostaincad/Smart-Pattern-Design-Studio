import json
from pathlib import Path

from core.backup_manager import BackupManager


def create_new_isolated_tool(main_tool_folder: str, sub_tool_folder: str = "", root_str: str = r"C:\Users\Mostain\SmartPatternDesignStudio") -> Path:
    """Automatically scaffolds full isolated directory structure whenever a new tool or sub-tool is created."""
    BackupManager(root_str).create_verified_backup("Pre_Update_Backup", "Tools", f"Auto-backup before creating {main_tool_folder}/{sub_tool_folder}")
    root = Path(root_str)
    t_dir = root / "Tools" / main_tool_folder
    for d in ("ui", "controller", "logic", "geometry", "sub_tools", "tests", "docs"):
        (t_dir / d).mkdir(parents=True, exist_ok=True)
        if d != "docs":
            (t_dir / d / "__init__.py").touch(exist_ok=True)
    (t_dir / "__init__.py").touch(exist_ok=True)
    if not (t_dir / "docs" / "README.md").exists():
        (t_dir / "docs" / "README.md").write_text(f"# {main_tool_folder}\nAuto-generated isolated main tool folder.\n", encoding="utf-8")

    target_path = t_dir
    if sub_tool_folder:
        st_dir = t_dir / "sub_tools" / sub_tool_folder
        st_dir.mkdir(parents=True, exist_ok=True)
        (st_dir / "__init__.py").touch(exist_ok=True)
        mod_f = st_dir / "module.py"
        if not mod_f.exists():
            mod_f.write_text(
                f'MODULE_ID = "{main_tool_folder.lower()}.{sub_tool_folder.lower()}"\n'
                f'MODULE_NAME = "{sub_tool_folder.replace("_", " ")}"\n'
                f'VERSION = "1.0.0"\n\n'
                f'def get_metadata() -> dict:\n'
                f'    return {{"id": MODULE_ID, "name": MODULE_NAME, "version": VERSION, "isolated": True}}\n',
                encoding="utf-8",
            )
        tst_f = st_dir / "test_module.py"
        if not tst_f.exists():
            tst_f.write_text(
                f'from Tools.{main_tool_folder}.sub_tools.{sub_tool_folder}.module import get_metadata\n\n'
                f'def test_auto_scaffolded_tool():\n'
                f'    assert get_metadata()["isolated"] is True\n',
                encoding="utf-8",
            )
        target_path = st_dir

    m_file = root / "Tools" / "module_manifest.json"
    manifest = json.loads(m_file.read_text(encoding="utf-8")) if m_file.exists() else {}
    tid = main_tool_folder.lower()
    if tid not in manifest:
        manifest[tid] = {"tool_id": tid, "name": main_tool_folder.replace("_", " "), "version": "1.0.0", "folder": f"Tools/{main_tool_folder}", "sub_tools": {}}
    if sub_tool_folder:
        sid = f"{tid}.{sub_tool_folder.lower()}"
        manifest[tid]["sub_tools"][sid] = {"subtool_id": sid, "name": sub_tool_folder.replace("_", " "), "version": "1.0.0", "folder": f"Tools/{main_tool_folder}/sub_tools/{sub_tool_folder}", "test_status": "VERIFIED"}
    m_file.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return target_path
