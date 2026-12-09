"""Hong Kong Fire Services Department (HKFSD) & Hospital Authority Emergency DLC."""

from __future__ import annotations

from typing import Any

from kernel.entities import Memory
from kernel.world import World

PACK_ID = "hk_emergency"

CALL_TYPES = (
    {"id": "medical_heat", "title": "市民酷熱中暑不適", "need": "ambulance"},
    {"id": "fire_alarm", "title": "商廈火警鐘誤鳴／煙霧報告", "need": "fire_truck"},
    {"id": "traffic_bump", "title": "路口輕微交通意外需救護", "need": "ambulance"},
)


def register(world: World, defs: dict[str, Any]) -> None:
    core = world.world_ext.get("core_life", {})
    nodes_by_id: dict[str, dict[str, Any]] = core.get("_nodes_by_id", {})
    veh_adj: dict[str, list[dict[str, Any]]] = core.get("_veh_adj", {})
    shortest_path = core.get("_shortest_path")
    sample_edge = core.get("_sample_edge")

    cfg = defs.get("emergency", {})
    units: list[dict[str, Any]] = []
    for u in cfg.get("units", []):
        nid = u["home_node"] if u["home_node"] in nodes_by_id else next(iter(nodes_by_id.keys()), "cen")
        n0 = nodes_by_id.get(nid, {"lng": 114.1578, "lat": 22.2819})
        units.append(
            {
                "id": u["id"],
                "callsign": u["callsign"],
                "kind": u["kind"],  # ambulance | fire_truck
                "home_node": nid,
                "node_id": nid,
                "patrol": [n for n in u["patrol"] if n in nodes_by_id] or [nid],
                "patrol_idx": 0,
                "route": [],
                "progress": 0.0,
                "lng": float(n0["lng"]),
                "lat": float(n0["lat"]),
                "bearing": 0.0,
                "status": "standby",  # standby | responding
                "active_call": None,
                "rescues_done": 0,
            }
        )

    state: dict[str, Any] = {
        "hospitals": cfg.get("hospitals", []),
        "fire_stations": cfg.get("fire_stations", []),
        "units": units,
        "rescues_total": 0,
        "recent_calls": [],
    }
    world.world_ext[PACK_ID] = state

    def dispatch_emergency(call_id: str | None = None, node_id: str | None = None) -> dict[str, Any]:
        ctype = next((c for c in CALL_TYPES if c["id"] == call_id), None) or world.rng.choice(CALL_TYPES)
        target_node = node_id if (node_id in nodes_by_id) else world.rng.choice(list(nodes_by_id.keys()))
        candidates = [u for u in units if u["kind"] == ctype["need"] and u["status"] == "standby"]
        if not candidates:
            candidates = [u for u in units if u["status"] == "standby"]
        if not candidates:
            return {"ok": False, "error": "所有緊急救援單位正在出勤中"}

        t_pos = nodes_by_id[target_node]
        unit = min(candidates, key=lambda u: abs(u["lng"] - t_pos["lng"]) + abs(u["lat"] - t_pos["lat"]))
        call = {
            "id": f"999-{len(state['recent_calls']) + 1:03d}",
            "title": ctype["title"],
            "unit": unit["callsign"],
            "kind": unit["kind"],
            "node_id": target_node,
            "location_name": t_pos["name"],
            "time": world.clock.hhmm(),
            "status": "responding",
        }
        unit["status"] = "responding"
        unit["active_call"] = call
        if shortest_path:
            unit["route"] = shortest_path(veh_adj, unit["node_id"], target_node)
            unit["progress"] = 0.0
        state["recent_calls"].append(call)
        state["recent_calls"] = state["recent_calls"][-15:]
        world.bus.publish("emergency.dispatched", call)
        return {"ok": True, "call": call}

    def tick_emergency() -> None:
        # Occasional organic 999 call across HK Island & Kowloon
        if world.clock.tick_count > 0 and world.rng.random() < 0.06:
            dispatch_emergency()

        for u in units:
            if u["status"] == "responding":
                if len(u["route"]) < 2:
                    if u["active_call"]:
                        u["active_call"]["status"] = "resolved"
                        u["rescues_done"] += 1
                        state["rescues_total"] += 1
                        # Nearby citizens witness the rescue
                        for a in world.agents:
                            if a.ext.get("core_life", {}).get("node_id") == u["node_id"]:
                                a.memories.append(
                                    Memory(
                                        kind="emergency",
                                        text=f"目擊 {u['callsign']} 趕抵 {u['active_call']['location_name']} 處理「{u['active_call']['title']}」。",
                                        importance=0.72,
                                        day=world.clock.day,
                                        time=world.clock.hhmm(),
                                    )
                                )
                                break
                        world.bus.publish("emergency.resolved", u["active_call"])
                    u["status"] = "standby"
                    u["active_call"] = None
                    if shortest_path:
                        u["route"] = shortest_path(veh_adj, u["node_id"], u["home_node"])
                        u["progress"] = 0.0
            elif len(u["route"]) < 2:
                # Slow return/readiness patrol around hospital/station
                u["patrol_idx"] = (u["patrol_idx"] + 1) % len(u["patrol"])
                nxt = u["patrol"][u["patrol_idx"]]
                if shortest_path and nxt in nodes_by_id:
                    u["route"] = shortest_path(veh_adj, u["node_id"], nxt)
                    u["progress"] = 0.0

            if len(u["route"]) >= 2:
                a_id, b_id = u["route"][0], u["route"][1]
                speed = 0.65 if u["status"] == "responding" else 0.25
                u["progress"] += speed
                if u["progress"] >= 1.0:
                    u["progress"] = 0.0
                    u["route"].pop(0)
                    u["node_id"] = u["route"][0]
                    nxt = u["route"][1] if len(u["route"]) >= 2 else u["route"][0]
                    if sample_edge:
                        u["lng"], u["lat"], u["bearing"] = sample_edge(u["route"][0], nxt, 0.0, lateral_offset=-0.000028)
                else:
                    if sample_edge:
                        u["lng"], u["lat"], u["bearing"] = sample_edge(a_id, b_id, u["progress"], lateral_offset=-0.000028)

    state["_actions"] = {"dispatch_emergency": dispatch_emergency}
    world.scheduler.add("hk_emergency.step", tick_emergency, priority=57)
