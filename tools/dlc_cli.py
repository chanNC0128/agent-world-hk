"""Agent World DLC Developer CLI: scaffold, list, and validate Drop-in DLCs.

Usage:
  python tools/dlc_cli.py list
  python tools/dlc_cli.py new hk_happy_valley --name "跑馬地夜馬文化" --author "Alice"
  python tools/dlc_cli.py validate
  python tools/dlc_cli.py validate hk_housing
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from kernel.pack_loader import discover_packs
from kernel.world import World

PACKS_DIR = ROOT / "packs"
TEMPLATE_DIR = PACKS_DIR / "_template_dlc"
VALID_ID_RE = re.compile(r"^[a-z][a-z0-9_]{2,31}$")


def cmd_list(packs_dir: Path = PACKS_DIR) -> int:
    packs = discover_packs(packs_dir)
    print(f"Found {len(packs)} DLC packs in {packs_dir}:")
    for pid, m in packs.items():
        flags = []
        if (m.path / "defs").is_dir():
            flags.append("defs")
        if m.has_web_plugin:
            flags.append("web.js")
        deps = ", ".join(m.depends_on) if m.depends_on else "none"
        print(f"  - {pid:<20} v{m.version:<6} deps=[{deps}] {'[' + ','.join(flags) + ']' if flags else ''}  {m.name}")
    return 0


def cmd_new(pack_id: str, name: str, author: str, description: str, with_web: bool, packs_dir: Path = PACKS_DIR) -> int:
    if not VALID_ID_RE.match(pack_id):
        print(f"ERROR: Invalid pack_id '{pack_id}'. Use lowercase snake_case (3-32 chars, e.g. hk_happy_valley).")
        return 2
    dest = packs_dir / pack_id
    if dest.exists():
        print(f"ERROR: Target DLC directory already exists: {dest}")
        return 2
    if not TEMPLATE_DIR.is_dir():
        print(f"ERROR: Starter template missing at {TEMPLATE_DIR}")
        return 2

    (dest / "defs").mkdir(parents=True, exist_ok=True)

    # 1. manifest.json
    manifest = json.loads((TEMPLATE_DIR / "manifest.json").read_text(encoding="utf-8"))
    manifest["id"] = pack_id
    manifest["name"] = name or pack_id
    manifest["author"] = author or "Community Contributor"
    manifest["description"] = description or f"{name or pack_id} — Agent World Drop-in DLC"
    (dest / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    # 2. defs/config.json
    (dest / "defs" / "config.json").write_text(
        (TEMPLATE_DIR / "defs" / "config.json").read_text(encoding="utf-8"),
        encoding="utf-8",
    )

    # 3. plugin.py
    plugin_src = (TEMPLATE_DIR / "plugin.py").read_text(encoding="utf-8").replace('PACK_ID = "my_sample_dlc"', f'PACK_ID = "{pack_id}"')
    (dest / "plugin.py").write_text(plugin_src, encoding="utf-8")

    # 4. optional web.js
    if with_web:
        web_src = (
            (TEMPLATE_DIR / "web.js")
            .read_text(encoding="utf-8")
            .replace('const PACK_ID = "my_sample_dlc";', f'const PACK_ID = "{pack_id}";')
            .replace("範例DLC", (name or pack_id)[:6])
            .replace("範例 Drop-in DLC 控制台", f"{name or pack_id} 面板")
        )
        (dest / "web.js").write_text(web_src, encoding="utf-8")

    print(f"[OK] Scaffolded new Drop-in DLC at: {dest}")
    print(f"Next steps:\n  1. Edit {dest / 'defs' / 'config.json'} and {dest / 'plugin.py'}")
    if with_web:
        print(f"  2. Customize optional UI & WebGL layer in {dest / 'web.js'}")
    print(f"  3. Validate: python tools/dlc_cli.py validate {pack_id}")
    return 0


def validate_single_pack(pack_id: str, packs_dir: Path = PACKS_DIR) -> list[str]:
    errors: list[str] = []
    packs = discover_packs(packs_dir)
    if pack_id not in packs:
        return [f"Pack '{pack_id}' not discovered in {packs_dir}"]
    manifest = packs[pack_id]

    if not VALID_ID_RE.match(manifest.id):
        errors.append(f"Invalid manifest id '{manifest.id}' (must match ^[a-z][a-z0-9_]{{2,31}}$)")
    if manifest.path.name != manifest.id:
        errors.append(f"Folder name '{manifest.path.name}' must match manifest id '{manifest.id}'")
    for dep in manifest.depends_on:
        if dep not in packs:
            errors.append(f"Missing dependency '{dep}'")

    # Cycle detection
    visiting: set[str] = set()

    def check_cycle(pid: str) -> None:
        if pid in visiting:
            errors.append(f"Dependency cycle involving '{pid}'")
            return
        if pid not in packs:
            return
        visiting.add(pid)
        for d in packs[pid].depends_on:
            check_cycle(d)
        visiting.remove(pid)

    check_cycle(pack_id)
    if errors:
        return errors

    # Isolated load + 15 ticks + JSON snapshot + zero leaked `_` keys + save/restore round-trip
    try:
        w = World(seed=42, n_agents=16, packs_dir=packs_dir, enabled_packs=[pack_id])
        if pack_id not in w.active_pack_ids:
            errors.append(f"Pack '{pack_id}' failed to activate")
            return errors
        w.run(15)
        snap = w.snapshot()
        json.dumps(snap, ensure_ascii=False)

        # Verify no private `_` key leaked into snapshot world_ext
        for pid, ext in snap.get("world_ext", {}).items():
            if isinstance(ext, dict):
                leaked = [k for k in ext if k.startswith("_")]
                if leaked:
                    errors.append(f"Private keys leaked in snapshot for '{pid}': {leaked}")

        # Verify export_state / restore_state round-trip
        exported = w.export_state()
        json.dumps(exported, ensure_ascii=False)
        w2 = World(seed=42, n_agents=16, packs_dir=packs_dir, enabled_packs=[pack_id])
        w2.restore_state(exported)
        w2.run(5)
        json.dumps(w2.snapshot(), ensure_ascii=False)
    except Exception as exc:
        errors.append(f"Runtime/serialization failure: {exc}")

    return errors


def cmd_validate(target_ids: list[str], packs_dir: Path = PACKS_DIR) -> int:
    packs = discover_packs(packs_dir)
    ids = target_ids if target_ids else list(packs.keys())
    if not ids:
        print("No packs found to validate.")
        return 1

    failed = 0
    for pid in ids:
        errs = validate_single_pack(pid, packs_dir=packs_dir)
        if errs:
            failed += 1
            print(f"[FAIL] {pid}")
            for e in errs:
                print(f"       - {e}")
        else:
            web_note = " + web.js" if packs[pid].has_web_plugin else ""
            print(f"[PASS] {pid:<20} (isolated 15 ticks + JSON + save/restore{web_note})")

    print(f"\nSummary: {len(ids) - failed}/{len(ids)} DLC packs passed.")
    return 0 if failed == 0 else 1


def main() -> int:
    parser = argparse.ArgumentParser(description="Agent World Drop-in DLC Developer CLI")
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("list", help="List all installed DLC packs")

    p_new = sub.add_parser("new", help="Scaffold a new Drop-in DLC from _template_dlc")
    p_new.add_argument("pack_id", help="Lowercase snake_case DLC id (e.g. hk_happy_valley)")
    p_new.add_argument("--name", default="", help="Display name")
    p_new.add_argument("--author", default="Community Contributor", help="Author name")
    p_new.add_argument("--description", default="", help="One-line description")
    p_new.add_argument("--no-web", action="store_true", help="Skip generating optional web.js frontend plugin")

    p_val = sub.add_parser("validate", help="Audit one or all DLC packs")
    p_val.add_argument("pack_ids", nargs="*", help="Optional specific pack IDs to validate")

    args = parser.parse_args()
    if args.cmd == "list":
        return cmd_list()
    if args.cmd == "new":
        return cmd_new(args.pack_id, args.name, args.author, args.description, with_web=(not args.no_web))
    if args.cmd == "validate":
        return cmd_validate(args.pack_ids)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
