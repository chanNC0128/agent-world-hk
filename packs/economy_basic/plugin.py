"""Economy Basic DLC: attaches AC wallets purely via EventBus + agent.ext."""

from __future__ import annotations

from typing import Any

from kernel.entities import Agent
from kernel.world import World

PACK_ID = "economy_basic"


def _wallet(agent: Agent, initial: int) -> dict[str, Any]:
    return agent.component(PACK_ID, {"ac": initial, "earned": 0, "spent": 0})


def register(world: World, defs: dict[str, Any]) -> None:
    cfg = defs.get("economy", {})
    initial = int(cfg.get("initial_balance", 5000))
    work_wage = int(cfg.get("work_wage", 320))
    study_stipend = int(cfg.get("study_stipend", 80))
    meal_cost = int(cfg.get("meal_cost", 120))
    royalty_per_sale = int(cfg.get("book_royalty_per_sale", 15))

    world.world_ext[PACK_ID] = {
        "currency": cfg.get("currency", "AC"),
        "exchange_rate_hkd": int(cfg.get("exchange_rate_hkd", 1000)),
        "gdp_ac": 0,
        "transactions": 0,
    }

    for agent in world.agents:
        _wallet(agent, initial)

    agent_by_id = {a.id: a for a in world.agents}

    def on_acted(event: dict[str, Any]) -> None:
        agent = agent_by_id.get(event.get("agent_id", ""))
        if not agent:
            return
        w = _wallet(agent, initial)
        action = event.get("action")
        if action == "work":
            w["ac"] += work_wage
            w["earned"] += work_wage
            world.world_ext[PACK_ID]["gdp_ac"] += work_wage
            world.world_ext[PACK_ID]["transactions"] += 1
        elif action == "study":
            w["ac"] += study_stipend
            w["earned"] += study_stipend
            world.world_ext[PACK_ID]["gdp_ac"] += study_stipend
            world.world_ext[PACK_ID]["transactions"] += 1
        elif action == "eat" and w["ac"] >= meal_cost:
            w["ac"] -= meal_cost
            w["spent"] += meal_cost
            world.world_ext[PACK_ID]["gdp_ac"] += meal_cost
            world.world_ext[PACK_ID]["transactions"] += 1

    def on_book_released(event: dict[str, Any]) -> None:
        agent = agent_by_id.get(event.get("author_id", ""))
        if not agent:
            return
        w = _wallet(agent, initial)
        royalty = int(event.get("sales", 0)) * royalty_per_sale
        w["ac"] += royalty
        w["earned"] += royalty
        world.world_ext[PACK_ID]["gdp_ac"] += royalty
        world.world_ext[PACK_ID]["transactions"] += 1

    world.bus.subscribe("agent.acted", on_acted)
    world.bus.subscribe("book.released", on_book_released)
