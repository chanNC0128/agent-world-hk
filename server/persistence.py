"""Atomic World Persistence & Offline Time Catch-Up Manager."""

from __future__ import annotations

import json
import os
import time
from datetime import datetime
from pathlib import Path
from typing import Any

from kernel.world import World

VALID_POLICIES = ("pause_on_close", "continue_offline")


def save_world_file(
    path: Path,
    world: World,
    *,
    time_policy: str,
    interval_sec: float,
    was_running: bool,
) -> dict[str, Any]:
    path.parent.mkdir(parents=True, exist_ok=True)
    now_epoch = time.time()
    payload = {
        "saved_at_epoch": now_epoch,
        "saved_at_iso": datetime.now().isoformat(timespec="seconds"),
        "time_policy": time_policy if time_policy in VALID_POLICIES else "pause_on_close",
        "interval_sec": float(interval_sec),
        "was_running": bool(was_running),
        "world": world.export_state(),
    }
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)
    return {
        "saved_at_epoch": now_epoch,
        "saved_at_iso": payload["saved_at_iso"],
        "tick": world.clock.tick_count,
        "clock": world.clock.to_dict(),
    }


def load_world_file(path: Path, max_catchup_ticks: int = 240) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        w_data = raw.get("world")
        if not isinstance(w_data, dict):
            return None

        world = World(
            seed=int(w_data.get("seed", 42)),
            n_agents=int(w_data.get("n_agents", 100)),
            enabled_packs=w_data.get("active_pack_ids"),
        )
        world.restore_state(w_data)

        policy = raw.get("time_policy", "pause_on_close")
        if policy not in VALID_POLICIES:
            policy = "pause_on_close"
        interval_sec = max(0.15, min(5.0, float(raw.get("interval_sec", 1.0))))
        was_running = bool(raw.get("was_running", False))
        saved_at_epoch = float(raw.get("saved_at_epoch", time.time()))
        elapsed_sec = max(0.0, time.time() - saved_at_epoch)

        catchup_ticks = 0
        works_before = world.world_ext.get("natural_creation", {}).get("total_works", 0)
        offline_summary: dict[str, Any] | None = None

        if policy == "continue_offline" and elapsed_sec >= interval_sec:
            # Advance offline elapsed time gently (capped so server restart stays instant!)
            catchup_ticks = min(max_catchup_ticks, int(elapsed_sec / max(interval_sec, 1.0)))
            if catchup_ticks > 0:
                world.run(catchup_ticks)
                works_after = world.world_ext.get("natural_creation", {}).get("total_works", 0)
                offline_summary = {
                    "elapsed_sec": round(elapsed_sec, 1),
                    "catchup_ticks": catchup_ticks,
                    "new_natural_works": max(0, works_after - works_before),
                    "resumed_clock": world.clock.to_dict(),
                }

        return {
            "world": world,
            "time_policy": policy,
            "interval_sec": interval_sec,
            "running": True if policy == "continue_offline" else False,
            "was_running": was_running,
            "saved_at_iso": raw.get("saved_at_iso", ""),
            "offline_summary": offline_summary,
        }
    except Exception:
        return None
