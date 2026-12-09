"""Cities: Skylines-inspired Zoning, Roads, RCI Demand & Treasury DLC."""

from __future__ import annotations

from typing import Any

from kernel.world import World

PACK_ID = "zoning_city"


def register(world: World, defs: dict[str, Any]) -> None:
    cfg = defs.get("city_plan", {})
    state: dict[str, Any] = {
        "treasury_ac": int(cfg.get("initial_treasury_ac", 500000)),
        "tax_rate": int(cfg.get("tax_rate_percent", 9)),
        "road_cost": int(cfg.get("road_cost_per_segment", 8000)),
        "zone_cost": int(cfg.get("zone_cost_per_plot", 5000)),
        "roads": list(cfg.get("initial_roads", [])),
        "zones": list(cfg.get("initial_zones", [])),
        "rci_demand": {"residential": 68, "commercial": 54, "industrial_tech": 45},
        "happiness": 76,
        "traffic_flow": 84,
    }
    world.world_ext[PACK_ID] = state

    def recalc_city_metrics() -> None:
        zones = state["zones"]
        n_res = sum(1 for z in zones if z["kind"] == "residential")
        n_com = sum(1 for z in zones if z["kind"] == "commercial")
        n_ind = sum(1 for z in zones if z["kind"] == "industrial_tech")
        n_park = sum(1 for z in zones if z["kind"] == "park")
        pop = max(1, len(world.agents))

        # RCI Demand inspired by Cities: Skylines balancing loop
        res_d = max(10, min(100, int(65 + (n_com + n_ind) * 8 - n_res * 12)))
        com_d = max(10, min(100, int(45 + pop * 2 + n_res * 6 - n_com * 14)))
        ind_d = max(10, min(100, int(40 + n_com * 9 - n_ind * 12)))
        state["rci_demand"] = {
            "residential": res_d,
            "commercial": com_d,
            "industrial_tech": ind_d,
        }

        # Happiness responds to parks, low tax, and transport congestion
        transport = world.world_ext.get("transport_sim", {})
        avg_load = float(transport.get("avg_load_factor", 0.35))
        traffic_flow = max(35, min(98, int(92 - avg_load * 35 + min(10, len(state["roads"]) * 2))))
        state["traffic_flow"] = traffic_flow

        tax_penalty = max(0, (state["tax_rate"] - 9) * 3)
        state["happiness"] = max(20, min(100, int(68 + n_park * 5 + (traffic_flow - 70) * 0.25 - tax_penalty)))

        # Collect city tax every in-game hour (every 4 ticks)
        if world.clock.tick_count > 0 and world.clock.tick_count % 4 == 0:
            tax_income = int((pop * 60 + len(zones) * 250) * (state["tax_rate"] / 100.0))
            state["treasury_ac"] += tax_income

    def add_road(name: str, road_type: str, points: list[list[float]]) -> dict[str, Any]:
        cost = state["road_cost"] * max(1, len(points) - 1)
        road = {
            "id": f"RD-{len(state['roads']) + 1:03d}",
            "name": name or f"新建道路 #{len(state['roads']) + 1}",
            "road_type": road_type,
            "points": points,
        }
        state["roads"].append(road)
        state["treasury_ac"] -= cost
        world.bus.publish(
            "city.road_built",
            {"road_id": road["id"], "name": road["name"], "cost": cost, "time": world.clock.hhmm()},
        )
        return road

    def add_zone(kind: str, name: str, lng: float, lat: float, radius_m: int = 260) -> dict[str, Any]:
        cost = state["zone_cost"]
        zone = {
            "id": f"ZN-{len(state['zones']) + 1:03d}",
            "kind": kind,
            "name": name or f"{kind} 規劃區 #{len(state['zones']) + 1}",
            "lng": lng,
            "lat": lat,
            "radius_m": radius_m,
            "level": 1,
        }
        state["zones"].append(zone)
        state["treasury_ac"] -= cost
        # Also register as a live location so citizens can visit newly zoned districts!
        color_map = {
            "residential": "#fbc02d",
            "commercial": "#2ecc71",
            "industrial_tech": "#29b6f6",
            "entertainment": "#f06292",
            "park": "#1b5e20",
        }
        world.locations[zone["id"].lower()] = {
            "id": zone["id"].lower(),
            "name": zone["name"],
            "district_type": kind,
            "color": color_map.get(kind, "#94a3b8"),
            "lng": lng,
            "lat": lat,
        }
        recalc_city_metrics()
        world.bus.publish(
            "city.zone_created",
            {"zone_id": zone["id"], "kind": kind, "name": zone["name"], "cost": cost, "time": world.clock.hhmm()},
        )
        return zone

    # Expose clean command hooks on world_ext for the UI/API without coupling to kernel
    state["_actions"] = {
        "add_road": add_road,
        "add_zone": add_zone,
    }

    world.scheduler.add("zoning_city.metrics", recalc_city_metrics, priority=70)
