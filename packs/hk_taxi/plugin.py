"""Hong Kong Taxi DLC hugging real OSM Hong Kong Island streets with road bearings."""

from __future__ import annotations

from typing import Any

from kernel.entities import Memory
from kernel.world import World

PACK_ID = "hk_taxi"


def register(world: World, defs: dict[str, Any]) -> None:
    core = world.world_ext.get("core_life", {})
    nodes_by_id: dict[str, dict[str, Any]] = core.get("_nodes_by_id", {})
    veh_adj: dict[str, list[dict[str, Any]]] = core.get("_veh_adj", {})
    signals: dict[str, str] = core.get("signals", {})
    shortest_path = core.get("_shortest_path")
    sample_edge = core.get("_sample_edge")
    loc_to_node: dict[str, str] = core.get("_loc_to_node", {})
    node_to_loc = {v: k for k, v in loc_to_node.items()}

    all_nodes = list(nodes_by_id.keys())
    fleet_defs = defs.get("taxis", {}).get("fleet", [])

    taxis: list[dict[str, Any]] = []
    for idx, tdef in enumerate(fleet_defs):
        area = all_nodes if tdef.get("service_area") == "all" else [n for n in tdef.get("service_area", []) if n in nodes_by_id]
        if not area:
            area = all_nodes or ["cen"]
        start_node = area[idx % len(area)]
        n0 = nodes_by_id.get(start_node, {"lng": 114.1578, "lat": 22.2819})
        taxis.append(
            {
                "id": tdef["id"],
                "taxi_type": tdef["taxi_type"],  # green | red | black
                "label": tdef["label"],
                "service_area": area,
                "fare_base_ac": int(tdef.get("fare_base_ac", 100)),
                "online_hail": bool(tdef.get("online_hail", False)),
                "node_id": start_node,
                "route": [],
                "progress": 0.0,
                "lng": float(n0["lng"]),
                "lat": float(n0["lat"]),
                "bearing": 0.0,
                "status": "cruising",
                "passenger_id": None,
                "passenger_name": None,
                "pickup_node": None,
                "dropoff_node": None,
                "trips_completed": 0,
                "revenue_ac": 0,
            }
        )

    state: dict[str, Any] = {"taxis": taxis, "orders": [], "total_trips": 0, "total_revenue_ac": 0}
    world.world_ext[PACK_ID] = state
    agent_by_id = {a.id: a for a in world.agents}

    def _finish_trip(taxi: dict[str, Any]) -> None:
        fare = taxi["fare_base_ac"]
        taxi["trips_completed"] += 1
        taxi["revenue_ac"] += fare
        state["total_trips"] += 1
        state["total_revenue_ac"] += fare

        aid = taxi["passenger_id"]
        drop_node = taxi["dropoff_node"] or taxi["node_id"]
        if aid and aid in agent_by_id:
            agent = agent_by_id[aid]
            st = agent.ext.get("core_life")
            if st is not None:
                st["node_id"] = drop_node
                st["route"] = []
                st["seg_progress"] = 0.0
            if drop_node in node_to_loc:
                agent.location_id = node_to_loc[drop_node]
            agent.lng = taxi["lng"]
            agent.lat = taxi["lat"]
            agent.action = "arrived_taxi"
            eco = agent.ext.get("economy_basic")
            if eco and eco["ac"] >= fare:
                eco["ac"] -= fare
                eco["spent"] += fare
            dest_name = nodes_by_id.get(drop_node, {}).get("name", drop_node)
            agent.memories.append(
                Memory(kind="taxi_ride", text=f"搭乘 {taxi['label']} 抵達 {dest_name}（車資 {fare} AC）。", importance=0.45, day=world.clock.day, time=world.clock.hhmm())
            )
            phone = agent.ext.get("citizen_phone")
            if phone and phone.get("active_ride"):
                phone["active_ride"]["status"] = "completed"
                phone["active_ride"]["completed_at"] = world.clock.hhmm()

        world.bus.publish("taxi.trip_completed", {"taxi_id": taxi["id"], "taxi_type": taxi["taxi_type"], "passenger_id": aid, "passenger_name": taxi["passenger_name"], "fare_ac": fare, "day": world.clock.day, "time": world.clock.hhmm()})
        taxi["status"] = "cruising"
        taxi["passenger_id"] = None
        taxi["passenger_name"] = None
        taxi["pickup_node"] = None
        taxi["dropoff_node"] = None
        taxi["route"] = []

    def hail_black_taxi(agent_id: str, dest_node: str) -> dict[str, Any]:
        agent = agent_by_id.get(agent_id)
        if not agent:
            return {"ok": False, "error": "找不到該市民"}
        if dest_node not in nodes_by_id:
            dest_node = loc_to_node.get(dest_node, "cen")
        pickup_node = agent.ext.get("core_life", {}).get("node_id") or loc_to_node.get(agent.location_id, "cen")
        candidates = [t for t in taxis if t["taxi_type"] == "black" and t["online_hail"] and t["status"] == "cruising"]
        if not candidates:
            return {"ok": False, "error": "目前所有網約黑的都在載客中，請稍後再試！"}

        best = min(candidates, key=lambda t: abs(t["lng"] - agent.lng) + abs(t["lat"] - agent.lat))
        best["status"] = "dispatched"
        best["passenger_id"] = agent.id
        best["passenger_name"] = agent.name
        best["pickup_node"] = pickup_node
        best["dropoff_node"] = dest_node
        best["route"] = shortest_path(veh_adj, best["node_id"], pickup_node) if shortest_path else [pickup_node]
        best["progress"] = 0.0

        order = {
            "id": f"ORD-{len(state['orders']) + 1:04d}",
            "taxi_id": best["id"],
            "taxi_label": best["label"],
            "agent_id": agent.id,
            "agent_name": agent.name,
            "pickup_name": nodes_by_id.get(pickup_node, {}).get("name", pickup_node),
            "dropoff_name": nodes_by_id.get(dest_node, {}).get("name", dest_node),
            "fare_ac": best["fare_base_ac"],
            "status": "dispatched",
            "time": world.clock.hhmm(),
        }
        state["orders"].append(order)
        state["orders"] = state["orders"][-20:]
        phone = agent.ext.get("citizen_phone")
        if phone is not None:
            phone["active_ride"] = order
        world.bus.publish("taxi.app_hailed", order)
        return {"ok": True, "order": order}

    def tick_taxis() -> None:
        for t in taxis:
            cur_node = t["node_id"]
            if t["status"] == "cruising" and world.rng.random() < 0.16:
                nearby = [a for a in world.agents if a.ext.get("core_life", {}).get("node_id") == cur_node and a.action in ("walk", "wait_light", "idle")]
                if nearby:
                    pax = world.rng.choice(nearby)
                    dest = world.rng.choice(t["service_area"])
                    if dest != cur_node:
                        t["status"] = "carrying"
                        t["passenger_id"] = pax.id
                        t["passenger_name"] = pax.name
                        t["dropoff_node"] = dest
                        t["route"] = shortest_path(veh_adj, cur_node, dest) if shortest_path else [dest]
                        t["progress"] = 0.0

            if t["progress"] < 0.12 and signals.get(cur_node) == "RED":
                if world.rng.random() < 0.025:
                    world.bus.publish("traffic.red_light", {"vehicle_id": t["id"], "mode": "taxi", "node_id": cur_node, "lng": t["lng"], "lat": t["lat"], "day": world.clock.day, "time": world.clock.hhmm()})
                else:
                    continue

            if len(t["route"]) < 2:
                if t["status"] == "dispatched":
                    t["status"] = "carrying"
                    dest = t["dropoff_node"] or world.rng.choice(t["service_area"])
                    t["route"] = shortest_path(veh_adj, t["node_id"], dest) if shortest_path else [dest]
                    t["progress"] = 0.0
                    pax = agent_by_id.get(t["passenger_id"] or "")
                    if pax and pax.ext.get("citizen_phone", {}).get("active_ride"):
                        pax.ext["citizen_phone"]["active_ride"]["status"] = "carrying"
                elif t["status"] == "carrying":
                    _finish_trip(t)
                else:
                    nxt_goal = world.rng.choice(t["service_area"])
                    if shortest_path and nxt_goal in nodes_by_id:
                        t["route"] = shortest_path(veh_adj, t["node_id"], nxt_goal)
                        t["progress"] = 0.0

            if len(t["route"]) >= 2:
                a_id, b_id = t["route"][0], t["route"][1]
                speed = 0.48 if t["status"] in ("dispatched", "carrying") else 0.36
                t["progress"] += speed
                if t["progress"] >= 1.0:
                    t["progress"] = 0.0
                    t["route"].pop(0)
                    t["node_id"] = t["route"][0]
                    nxt = t["route"][1] if len(t["route"]) >= 2 else t["route"][0]
                    if sample_edge:
                        t["lng"], t["lat"], t["bearing"] = sample_edge(t["route"][0], nxt, 0.0, lateral_offset=0.000022)
                else:
                    if sample_edge:
                        t["lng"], t["lat"], t["bearing"] = sample_edge(a_id, b_id, t["progress"], lateral_offset=0.000022)

                if t["status"] == "carrying" and t["passenger_id"] in agent_by_id:
                    pax = agent_by_id[t["passenger_id"]]
                    pax.lng = t["lng"]
                    pax.lat = t["lat"]
                    pax.action = f"in_{t['taxi_type']}_taxi"

    state["_actions"] = {"hail_black_taxi": hail_black_taxi}
    world.scheduler.add("hk_taxi.step", tick_taxis, priority=56)
