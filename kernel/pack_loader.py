"""DLC / Pack discovery and dynamic loader."""

from __future__ import annotations

import importlib.util
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class PackManifest:
    id: str
    name: str
    version: str
    description: str
    enabled_by_default: bool = True
    depends_on: list[str] = field(default_factory=list)
    author: str = ""
    has_web_plugin: bool = False
    path: Path = field(default_factory=Path)

    def to_dict(self, active: bool = False) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "version": self.version,
            "description": self.description,
            "author": self.author,
            "depends_on": self.depends_on,
            "has_web_plugin": self.has_web_plugin,
            "active": active,
        }


def discover_packs(packs_dir: Path) -> dict[str, PackManifest]:
    found: dict[str, PackManifest] = {}
    if not packs_dir.is_dir():
        return found
    for child in sorted(packs_dir.iterdir()):
        if child.name.startswith(("_", ".")):
            continue
        manifest_path = child / "manifest.json"
        if not child.is_dir() or not manifest_path.is_file():
            continue
        raw = json.loads(manifest_path.read_text(encoding="utf-8"))
        manifest = PackManifest(
            id=raw["id"],
            name=raw.get("name", raw["id"]),
            version=raw.get("version", "0.1.0"),
            description=raw.get("description", ""),
            enabled_by_default=bool(raw.get("enabled_by_default", True)),
            depends_on=list(raw.get("depends_on", [])),
            author=str(raw.get("author", "")),
            has_web_plugin=(child / "web.js").is_file(),
            path=child,
        )
        found[manifest.id] = manifest
    return found


def load_pack_defs(pack_path: Path) -> dict[str, Any]:
    """Load all JSON files under `<pack>/defs/` into a dict keyed by filename stem."""
    defs_dir = pack_path / "defs"
    data: dict[str, Any] = {}
    if not defs_dir.is_dir():
        return data
    for f in sorted(defs_dir.glob("*.json")):
        data[f.stem] = json.loads(f.read_text(encoding="utf-8"))
    return data


def load_plugin_module(pack_id: str, pack_path: Path):
    plugin_file = pack_path / "plugin.py"
    if not plugin_file.is_file():
        return None
    spec = importlib.util.spec_from_file_location(f"agent_world_pack_{pack_id}", plugin_file)
    if spec is None or spec.loader is None:
        return None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
