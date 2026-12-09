"""Realistic Hong Kong Transport Simulator DLC hugging real OSM street polylines."""

from __future__ import annotations

from typing import Any

from kernel.world import World

PACK_ID = "transport_sim"


def register(world: World, defs: dict[str, Any]) -> None:
    core = world.world_ext.get("core_life", {})
    nodes_by_id: dict[str, dict[str, Any]] = core.get("_nodes_by_id", {})
    signals: dict[str, str] = core.get("signals", {})
    sample_edge = core.get("_sample_edge")
    build_route_coords = core.get("_build_route_coords")

    line_defs: list[dict[str, Any]] = defs.get("lines", [])
    stations: dict[str, dict[str, Any]] = {}
    for nid, node in nodes_by_id.items():
        stations[nid] = {
            "id": nid,
            "name": node["name"],
            "waiting": world.rng.randint(6, 22),
            "boarded_total": 0,
        }

    lines: list[dict[str, Any]] = []
    vehicles: list[dict[str, Any]] = []

    for ldef in line_defs:
        stops = [s for s in ldef["stops"] if s in nodes_by_id]
        if len(stops) < 2:
            continue
        # Use REAL OpenStreetMap street polylines stitched across stops!
        if build_route_coords:
            full_coords = build_route_coords(stops)
            # Downsample slightly for smooth lightweight GeoJSON rendering
            coords = full_coords[::3] + ([full_coords[-1]] if full_coords else [])
        else:
            coords = [[float(nodes_by_id[s]["lng"]), float(nodes_by_id[s]["lat"])] for s in stops]

        line = {
            "id": ldef["id"],
            "name": ldef["name"],
            "mode": ldef["mode"],
            "obeys_signals": bool(ldef.get("obeys_signals", True)),
            "speed_kmh": int(ldef.get("speed_kmh", 45)),
            "color": ldef["color"],
            "capacity": int(ldef["capacity"]),
            "fare_ac": int(ldef["fare_ac"]),
            "operating_cost_per_tick": int(ldef["operating_cost_per_tick"]),
            "speed": float(ldef.get("speed_segments_per_tick", 0.35)),
            "stops": stops,
            "coords": coords,
            "revenue_ac": 0,
            "cost_ac": 0,
            "ridership": 0,
        }
        lines.append(line)

        v_count = int(ldef.get("vehicle_count", 2))
        for i in range(v_count):
            start_idx = (i * (len(stops) - 1)) // max(1, v_count)
            direction = 1 if i % 2 == 0 else -1
            if start_idx == 0:
                direction = 1
            elif start_idx == len(stops) - 1:
                direction = -1
            nxt_idx = max(0, min(len(stops) - 1, start_idx + direction))
            prog = world.rng.uniform(0.05, 0.7)
            if sample_edge:
                lng, lat, bearing = sample_edge(stops[start_idx], stops[nxt_idx], prog, lateral_offset=0.000025)
            else:
                lng, lat, bearing = nodes_by_id[stops[start_idx]]["lng"], nodes_by_id[stops[start_idx]]["lat"], 0.0
            vehicles.append(
                {
                    "id": f"{ldef['id']}-V{i + 1}",
                    "line_id": ldef["id"],
                    "line_name": ldef["name"],
                    "mode": ldef["mode"],
                    "color": ldef["color"],
                    "stop_idx": start_idx,
                    "direction": direction,
                    "progress": prog,
                    "lng": lng,
                    "lat": lat,
                    "bearing": bearing,
                    "passengers": world.rng.randint(4, max(6, int(line["capacity"] * 0.45))),
                    "capacity": line["capacity"],
                    "next_stop": nodes_by_id[stops[nxt_idx]]["name"],
                    "status": "moving",
                    "speed_kmh": line["speed_kmh"],
                }
            )

    state: dict[str, Any] = {
        "lines": lines,
        "vehicles": vehicles,
        "stations": stations,
        "total_ridership": 0,
        "net_profit_ac": 0,
        "avg_load_factor": 0.35,
    }
    world.world_ext[PACK_ID] = state
    line_by_id = {ln["id"]: ln for ln in lines}

    def tick_transport() -> None:
        m = world.clock.minute_of_day
        rush = (8 * 60 <= m <= 10 * 60) or (17 * 60 + 30 <= m <= 19 * 60 + 30)
        demand_add = 6 if rush else 2
        t8_suspend = bool(world.world_ext.get("hk_weather", {}).get("suspend_surface_transit", False))

        for st in stations.values():
            st["waiting"] = min(180, st["waiting"] + world.rng.randint(0, demand_add))

        load_sum = 0.0
        for v in vehicles:
            ln = line_by_id[v["line_id"]]
            stops = ln["stops"]
            cur_stop_id = stops[v["stop_idx"]]

            # Real Hong Kong rule: Under Typhoon Signal No. 8 (T8), buses, trams, minibuses & Star Ferry suspend; MTR keeps running!
            if t8_suspend and ln["mode"] in ("bus", "tram", "minibus", "ferry"):
                v["status"] = "suspended_t8"
                v["speed_kmh"] = 0
                load_sum += v["passengers"] / max(1, v["capacity"])
                continue

            ln["cost_ac"] += ln["operating_cost_per_tick"]
            state["net_profit_ac"] -= ln["operating_cost_per_tick"]

            if ln["obeys_signals"] and v["progress"] < 0.12 and signals.get(cur_stop_id) == "RED":
                v["status"] = "waiting_red_light"
                v["speed_kmh"] = 0
                load_sum += v["passengers"] / max(1, v["capacity"])
                continue

            v["status"] = "moving"
            v["speed_kmh"] = ln["speed_kmh"]
            v["progress"] += ln["speed"] * 0.72
            if v["progress"] >= 1.0:
                v["progress"] = 0.0
                v["stop_idx"] += v["direction"]
                if v["stop_idx"] >= len(stops) - 1:
                    v["stop_idx"] = len(stops) - 1
                    v["direction"] = -1
                elif v["stop_idx"] <= 0:
                    v["stop_idx"] = 0
                    v["direction"] = 1

                arrived_id = stops[v["stop_idx"]]
                st = stations[arrived_id]
                alighting = int(v["passengers"] * world.rng.uniform(0.25, 0.65))
                v["passengers"] = max(0, v["passengers"] - alighting)
                free_seats = v["capacity"] - v["passengers"]
                boarding = min(free_seats, st["waiting"])
                st["waiting"] -= boarding
                st["boarded_total"] += boarding
                v["passengers"] += boarding
                if boarding > 0:
                    rev = boarding * ln["fare_ac"]
                    ln["revenue_ac"] += rev
                    ln["ridership"] += boarding
                    state["total_ridership"] += boarding
                    state["net_profit_ac"] += rev

            nxt_idx = max(0, min(len(stops) - 1, v["stop_idx"] + v["direction"]))
            v["next_stop"] = nodes_by_id[stops[nxt_idx]]["name"]
            if sample_edge:
                lng, lat, bearing = sample_edge(stops[v["stop_idx"]], stops[nxt_idx], v["progress"], lateral_offset=0.000025)
                v["lng"], v["lat"], v["bearing"] = lng, lat, bearing
            load_sum += v["passengers"] / max(1, v["capacity"])

        if vehicles:
            state["avg_load_factor"] = round(load_sum / len(vehicles), 3)

    world.scheduler.add("transport_sim.step", tick_transport, priority=55)
