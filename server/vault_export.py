"""Safe, manual/daily-only Obsidian Markdown snapshot exporter.

Never writes every 2 seconds (prevents iCloud Drive sync conflict files).
"""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any


def export_daily_snapshot(snapshot: dict[str, Any], export_dir: Path) -> Path:
    export_dir.mkdir(parents=True, exist_ok=True)
    clock = snapshot["clock"]
    filename = f"Day-{clock['day']:04d}-{clock['time'].replace(':', '')}.md"
    target = export_dir / filename

    eco = snapshot.get("world_ext", {}).get("economy_basic", {})
    life = snapshot.get("world_ext", {}).get("core_life", {})
    books = life.get("books", [])

    lines = [
        "---",
        f"day: {clock['day']}",
        f"weekday: {clock['weekday']}",
        f"time: \"{clock['time']}\"",
        f"tick: {clock['tick']}",
        f"seed: {snapshot['seed']}",
        f"exported_at: \"{datetime.now().isoformat(timespec='seconds')}\"",
        "---",
        "",
        f"# Agent World — Day {clock['day']} ({clock['weekday']} {clock['time']})",
        "",
        f"- 市民人數：{len(snapshot['agents'])}",
        f"- 啟用 DLC：{', '.join(p['id'] for p in snapshot['packs'] if p['active']) or '無'}",
        f"- 累計友誼：{life.get('friendships_formed', 0)}",
        f"- 累計出版書籍：{len(books)}",
    ]
    if eco:
        lines.append(f"- 城市累計 GDP：{eco.get('gdp_ac', 0)} {eco.get('currency', 'AC')}（交易 {eco.get('transactions', 0)} 筆）")

    lines.extend(["", "## 最近重要事件", ""])
    for ev in snapshot.get("recent_events", [])[-15:]:
        topic = ev.get("topic", "event")
        if topic == "agent.acted":
            continue
        lines.append(f"- `{ev.get('time', '')}` **{topic}**: {ev}")

    target.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return target
