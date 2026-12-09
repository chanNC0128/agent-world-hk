"""Hong Kong Law DLC: evaluates real HK ordinances on EventBus events and emits `law.violation`."""

from __future__ import annotations

from typing import Any

from kernel.world import World

PACK_ID = "hk_law"


def register(world: World, defs: dict[str, Any]) -> None:
    laws: list[dict[str, Any]] = [dict(x) for x in defs.get("laws", [])]
    law_by_id = {law["id"]: law for law in laws}

    state: dict[str, Any] = {
        "laws": laws,
        "violations_total": 0,
        "recent_violations": [],
    }
    world.world_ext[PACK_ID] = state

    def _emit_violation(law: dict[str, Any], event: dict[str, Any]) -> None:
        if not law.get("enabled", True):
            return
        state["violations_total"] += 1
        rec = {
            "id": f"VIO-{state['violations_total']:04d}",
            "law_id": law["id"],
            "ordinance": law["ordinance"],
            "title": law["title"],
            "fine_ac": int(law["fine_ac"]),
            "demerit_points": int(law.get("demerit_points", 0)),
            "agent_id": event.get("agent_id"),
            "agent_name": event.get("agent_name") or event.get("vehicle_id") or "未知當事人",
            "vehicle_id": event.get("vehicle_id"),
            "node_id": event.get("node_id", "cen"),
            "lng": event.get("lng", 114.1586),
            "lat": event.get("lat", 22.2821),
            "day": world.clock.day,
            "time": world.clock.hhmm(),
            "handled": False,
        }
        state["recent_violations"].append(rec)
        state["recent_violations"] = state["recent_violations"][-25:]
        world.bus.publish("law.violation", rec)

    for topic in ("traffic.jaywalk", "traffic.red_light", "traffic.speeding"):
        def _make_handler(t: str):
            def handler(ev: dict[str, Any]) -> None:
                for law in laws:
                    if law["trigger_topic"] == t:
                        _emit_violation(law, ev)
            return handler
        world.bus.subscribe(topic, _make_handler(topic))

    def on_gta_incident(ev: dict[str, Any]) -> None:
        if ev.get("stimulus_id") != "street_argument":
            return
        law = law_by_id.get("LAW-DISORDER")
        if not law:
            return
        witnesses = ev.get("witnesses", [])
        payload = {
            "agent_id": witnesses[0]["agent_id"] if witnesses else None,
            "agent_name": witnesses[0]["agent_name"] if witnesses else "街頭爭執當事人",
            "node_id": world.world_ext.get("core_life", {}).get("_loc_to_node", {}).get(ev.get("location_id", ""), "cen"),
            "lng": ev.get("lng", 114.1586),
            "lat": ev.get("lat", 22.2821),
        }
        _emit_violation(law, payload)

    world.bus.subscribe("gta.incident", on_gta_incident)

    def toggle_law(law_id: str, enabled: bool) -> dict[str, Any] | None:
        law = law_by_id.get(law_id)
        if not law:
            return None
        law["enabled"] = bool(enabled)
        return law

    state["_actions"] = {"toggle_law": toggle_law}
