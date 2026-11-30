import json
from dataclasses import dataclass, field, asdict
from pathlib import Path
from typing import Callable, Optional

@dataclass
class SubToolSpec:
    subtool_id: str
    name: str
    version: str
    folder: str
    entry_fn: Optional[Callable] = field(default=None, repr=False)
    dependencies: list[str] = field(default_factory=list)
    test_status: str = "VERIFIED"

@dataclass
class MainToolSpec:
    tool_id: str
    name: str
    version: str
    folder: str
    api_compat: str = "1.0"
    sub_tools: dict[str, SubToolSpec] = field(default_factory=dict)

class ToolRegistry:
    def __init__(self, project_root: str = r"C:\Users\Mostain\SmartPatternDesignStudio"):
        self.project_root = Path(project_root)
        self.tools: dict[str, MainToolSpec] = {}

    def register_main_tool(self, spec: MainToolSpec):
        self.tools[spec.tool_id] = spec

    def register_sub_tool(self, tool_id: str, sub: SubToolSpec):
        if tool_id not in self.tools:
            raise KeyError(f"Main tool '{tool_id}' must be registered before sub-tool '{sub.subtool_id}'")
        self.tools[tool_id].sub_tools[sub.subtool_id] = sub

    def export_manifest(self) -> Path:
        out = {}
        for tid, t in self.tools.items():
            out[tid] = {
                "tool_id": t.tool_id,
                "name": t.name,
                "version": t.version,
                "folder": t.folder,
                "api_compat": t.api_compat,
                "sub_tools": {
                    sid: {
                        "subtool_id": s.subtool_id,
                        "name": s.name,
                        "version": s.version,
                        "folder": s.folder,
                        "dependencies": s.dependencies,
                        "test_status": s.test_status,
                    }
                    for sid, s in t.sub_tools.items()
                },
            }
        m_path = self.project_root / "Tools" / "module_manifest.json"
        m_path.parent.mkdir(parents=True, exist_ok=True)
        m_path.write_text(json.dumps(out, indent=2), encoding="utf-8")
        return m_path
