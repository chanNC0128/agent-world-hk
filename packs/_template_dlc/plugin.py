"""Starter Drop-in DLC Template for Agent World.

Copy with:
  python tools/dlc_cli.py new <your_dlc_id> --name "顯示名稱" --author "你的名字"

Golden Rules:
1. NEVER edit `kernel/` — keep all domain state in `agent.ext[PACK_ID]` and `world.world_ext[PACK_ID]`.
2. Prefix non-JSON-serializable keys (functions, caches, refs) with `_` (e.g. `_actions`).
3. Interact with other DLCs strictly via `world.bus.subscribe(...)` / `world.bus.publish(...)` (NEVER import another pack!).
4. Register interactive actions inside `state["_actions"]` so the frontend can call them via
   `AgentWorldUI.callPackAction(PACK_ID, "action_name", {...})` without editing `server/app.py`.
"""

from __future__ import annotations

from typing import Any

from kernel.entities import Agent, Memory
from kernel.world import World

PACK_ID = "my_sample_dlc"


def _citizen_state(agent: Agent) -> dict[str, Any]:
    return agent.component(PACK_ID, {"score": 0, "visits": 0})


def register(world: World, defs: dict[str, Any]) -> None:
    cfg = defs.get("config", {})
    spots: list[dict[str, Any]] = cfg.get("spots", [])

    state: dict[str, Any] = {
        "spots": spots,
        "events_triggered": 0,
        "recent_logs": [],
    }
    world.world_ext[PACK_ID] = state

    for agent in world.agents:
        _citizen_state(agent)

    def trigger_custom_event(note: str = "市民在維港海旁發起了新活動！") -> dict[str, Any]:
        state["events_triggered"] += 1
        entry = {
            "id": f"EVT-{state['events_triggered']:03d}",
            "note": note,
            "day": world.clock.day,
            "time": world.clock.hhmm(),
        }
        state["recent_logs"].append(entry)
        state["recent_logs"] = state["recent_logs"][-12:]

        if world.agents:
            a = world.rng.choice(world.agents)
            st = _citizen_state(a)
            st["score"] += 5
            a.memories.append(
                Memory(kind=PACK_ID, text=note, importance=0.65, day=world.clock.day, time=world.clock.hhmm())
            )

        world.bus.publish(f"{PACK_ID}.triggered", entry)
        return {"ok": True, "entry": entry}

    def tick_step() -> None:
        chance = float(cfg.get("event_chance_per_tick", 0.05))
        if world.clock.tick_count > 0 and world.rng.random() < chance:
            trigger_custom_event("香港街頭出現了自發的新社區亮點！")

    # Expose actions to POST /api/packs/<PACK_ID>/action/<action_name> automatically!
    state["_actions"] = {
        "trigger_custom_event": trigger_custom_event,
    }
    world.scheduler.add(f"{PACK_ID}.step", tick_step, priority=69)
