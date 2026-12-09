"""GTA-style NPC Perception, Interrupt FSM, Street Chatter & Inspiration DLC."""

from __future__ import annotations

from typing import Any

from kernel.entities import Agent, Memory
from kernel.world import World

PACK_ID = "npc_gta_ai"


def _npc_state(agent: Agent) -> dict[str, Any]:
    return agent.component(
        PACK_ID,
        {
            "mood": "Neutral",
            "alert_level": 0.0,
            "inspiration": 20,
            "last_chatter": "",
            "last_reaction": "",
        },
    )


def register(world: World, defs: dict[str, Any]) -> None:
    stimuli: list[dict[str, Any]] = defs.get("stimuli", [])
    stim_by_id = {s["id"]: s for s in stimuli}

    state: dict[str, Any] = {
        "active_incidents": [],
        "chatter_feed": [],
        "available_stimuli": [{"id": s["id"], "title": s["title"], "category": s["category"]} for s in stimuli],
    }
    world.world_ext[PACK_ID] = state

    for agent in world.agents:
        _npc_state(agent)

    def _pick_reaction(agent: Agent, stim: dict[str, Any]) -> tuple[str, str]:
        reactions: dict[str, str] = stim.get("reactions", {})
        keys = list(reactions.keys())
        if not keys:
            return ("gawk", "發生了什麼事？")
        weights: list[tuple[str, float]] = []
        eq = agent.traits.get("eq", 0.5)
        cre = agent.traits.get("creativity", 0.5)
        soc = agent.traits.get("sociability", 0.5)
        for k in keys:
            if k == "help":
                w = 0.2 + eq * 0.9 + soc * 0.4
            elif k in ("cheer", "gawk"):
                w = 0.25 + cre * 0.8 + soc * 0.3
            elif k == "flee":
                w = 0.25 + (1.0 - soc) * 0.6
            else:  # complain
                w = 0.3 + (1.0 - eq) * 0.65
            weights.append((k, w))
        chosen = world.rng.weighted_pick(weights)
        return (chosen, reactions[chosen])

    def trigger_incident(stimulus_id: str | None = None, location_id: str | None = None) -> dict[str, Any]:
        stim = stim_by_id.get(stimulus_id or "") or world.rng.choice(stimuli)
        if location_id and location_id in world.locations:
            loc_id = location_id
        else:
            # Prefer a location where at least one citizen currently is
            occupied = list({a.location_id for a in world.agents if a.location_id in world.locations})
            loc_id = world.rng.choice(occupied) if occupied else next(iter(world.locations.keys()), "central")

        loc = world.locations.get(loc_id, {"name": loc_id, "lng": 114.1588, "lat": 22.2819})
        incident = {
            "id": f"INC-{world.clock.tick_count}-{len(state['active_incidents']) + 1}",
            "stimulus_id": stim["id"],
            "title": stim["title"],
            "category": stim["category"],
            "location_id": loc_id,
            "location_name": loc["name"],
            "lng": loc["lng"],
            "lat": loc["lat"],
            "day": world.clock.day,
            "time": world.clock.hhmm(),
            "witnesses": [],
        }

        # GTA Perception radius: citizens at the same district immediately react & interrupt routine
        for agent in world.agents:
            if agent.location_id != loc_id:
                continue
            nst = _npc_state(agent)
            reaction, line = _pick_reaction(agent, stim)
            agent.action = f"react:{reaction}"
            nst["last_reaction"] = reaction
            nst["last_chatter"] = line
            nst["alert_level"] = round(float(stim.get("intensity", 0.7)), 2)
            nst["mood"] = "Excited" if reaction in ("cheer", "gawk") else ("Stressed" if reaction in ("flee", "complain") else "Empathetic")
            # Vivid street events fuel inspiration for local LLM book writing!
            gain = int(12 + agent.traits.get("creativity", 0.5) * 20)
            nst["inspiration"] = min(100, nst["inspiration"] + gain)

            agent.memories.append(
                Memory(
                    kind=f"gta_{stim['category']}",
                    text=f"在{loc['name']}目擊「{stim['title']}」，我選擇{reaction}：「{line}」",
                    importance=float(stim.get("intensity", 0.75)),
                    day=world.clock.day,
                    time=world.clock.hhmm(),
                )
            )
            chatter_entry = {
                "agent_id": agent.id,
                "agent_name": agent.name,
                "reaction": reaction,
                "line": line,
                "incident": stim["title"],
                "location_id": loc_id,
                "time": world.clock.hhmm(),
            }
            incident["witnesses"].append(chatter_entry)
            state["chatter_feed"].append(chatter_entry)

        state["chatter_feed"] = state["chatter_feed"][-30:]
        state["active_incidents"].append(incident)
        state["active_incidents"] = state["active_incidents"][-10:]

        world.bus.publish("gta.incident", incident)
        return incident

    def tick_ambient_gta() -> None:
        # Decay alert level gradually
        for agent in world.agents:
            nst = _npc_state(agent)
            nst["alert_level"] = max(0.0, round(nst["alert_level"] - 0.15, 2))
        # Every ~5 ticks (with probability), a spontaneous street event erupts
        if stimuli and world.clock.tick_count > 0 and world.rng.random() < 0.22:
            trigger_incident()

    state["_actions"] = {"trigger_incident": trigger_incident}
    world.scheduler.add("npc_gta_ai.ambient", tick_ambient_gta, priority=60)
