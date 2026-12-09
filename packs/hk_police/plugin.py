"""Hong Kong Police DLC: Real Street Patrol, Law Enforcement & Public-Only HKID Checks."""

from __future__ import annotations

from typing import Any

from kernel.entities import Memory
from kernel.world import World

PACK_ID = "hk_police"


def register(world: World, defs: dict[str, Any]) -> None:
    core = world.world_ext.get("core_life", {})
    nodes_by_id: dict[str, dict[str, Any]] = core.get("_nodes_by_id", {})
    veh_adj: dict[str, list[dict[str, Any]]] = core.get("_veh_adj", {})
    shortest_path = core.get("_shortest_path")
    sample_edge = core.get("_sample_edge")

    cfg = defs.get("police", {})
    units: list[dict[str, Any]] = []
    for u in cfg.get("units", []):
        node_id = u["home_node"] if u["home_node"] in nodes_by_id else next(iter(nodes_by_id.keys()), "cen")
        node = nodes_by_id.get(node_id, {"lng": 114.1578, "lat": 22.2819})
        units.append(
            {
                "id": u["id"],
                "callsign": u["callsign"],
                "kind": u["kind"],
                "node_id": node_id,
                "patrol": [n for n in u["patrol"] if n in nodes_by_id] or [node_id],
                "patrol_idx": 0,
                "route": [],
                "progress": 0.0,
                "lng": float(node["lng"]),
                "lat": float(node["lat"]),
                "bearing": 0.0,
                "status": "patrolling",
                "assigned_case": None,
                "tickets_issued": 0,
                "id_checks_done": 0,
            }
        )

    state: dict[str, Any] = {
        "stations": cfg.get("stations", []),
        "units": units,
        "tickets_total": 0,
        "fines_collected_ac": 0,
        "order_index": 92,
        "recent_tickets": [],
        "recent_id_checks": [],
    }
    world.world_ext[PACK_ID] = state
    agent_by_id = {a.id: a for a in world.agents}

    def check_citizen_id(agent_id: str, officer_callsign: str = "中區巡邏警員") -> dict[str, Any]:
        """Police HKID stop-and-check: ONLY accesses public_hkid (never hidden talents/graph!)."""
        id_ext = world.world_ext.get("citizen_identity")
        if not id_ext or "_actions" not in id_ext:
            return {"ok": False, "error": "citizen_identity DLC 未啟用"}
        res = id_ext["_actions"]["police_read_hkid"](agent_id)
        if not res.get("ok"):
            return res
        hkid = res["public_hkid"]
        check_rec = {
            "officer": officer_callsign,
            "agent_id": agent_id,
            "name": hkid.get("name"),
            "age": hkid.get("age"),
            "hkid": hkid.get("hkid"),
            "occupation": hkid.get("occupation"),
            "record_count": len(hkid.get("criminal_record", [])),
            "time": world.clock.hhmm(),
        }
        state["recent_id_checks"].append(check_rec)
        state["recent_id_checks"] = state["recent_id_checks"][-15:]
        agent = agent_by_id.get(agent_id)
        if agent:
            agent.memories.append(
                Memory(kind="id_check", text=f"在街頭接受 {officer_callsign} 例行查身份證（{hkid.get('hkid')}），確認無異樣後放行。", importance=0.45, day=world.clock.day, time=world.clock.hhmm())
            )
        world.bus.publish("police.id_checked", check_rec)
        return {"ok": True, "check": check_rec, "public_hkid": hkid}

    def _issue_ticket(unit: dict[str, Any], vio: dict[str, Any]) -> None:
        vio["handled"] = True
        fine = int(vio.get("fine_ac", 500))
        unit["tickets_issued"] += 1
        state["tickets_total"] += 1
        state["fines_collected_ac"] += fine

        aid = vio.get("agent_id")
        hkid_str = ""
        if aid and aid in agent_by_id:
            agent = agent_by_id[aid]
            # Police check public HKID first before issuing ticket!
            chk = check_citizen_id(aid, unit["callsign"])
            if chk.get("ok"):
                hkid_str = f" [HKID: {chk['public_hkid'].get('hkid')}]"
                unit["id_checks_done"] += 1

            eco = agent.ext.get("economy_basic")
            if eco:
                eco["ac"] = max(0, eco["ac"] - fine)
                eco["spent"] += fine
            agent.memories.append(
                Memory(kind="police_ticket", text=f"因「{vio['title']}」被 {unit['callsign']} 查身份證並開出 {fine} AC 定額罰單。", importance=0.85, day=world.clock.day, time=world.clock.hhmm())
            )
            gta = agent.ext.get("npc_gta_ai")
            if gta:
                gta["mood"] = "Regretful"
                gta["last_chatter"] = f"慘了…被警員查身份證兼罰了 {fine} AC，下次一定守規矩！"
                gta["inspiration"] = min(100, gta["inspiration"] + 10)

        zoning = world.world_ext.get("zoning_city")
        if zoning:
            zoning["treasury_ac"] += fine

        ticket = {
            "id": f"TKT-{state['tickets_total']:04d}",
            "officer": unit["callsign"],
            "target": f"{vio.get('agent_name', '當事人')}{hkid_str}",
            "law": vio["title"],
            "fine_ac": fine,
            "time": world.clock.hhmm(),
            "day": world.clock.day,
        }
        state["recent_tickets"].append(ticket)
        state["recent_tickets"] = state["recent_tickets"][-20:]
        world.bus.publish("police.ticket_issued", ticket)

    def on_violation(vio: dict[str, Any]) -> None:
        available = [u for u in units if u["status"] == "patrolling"]
        if not available:
            return
        target_node = vio.get("node_id", "cen")
        best = min(available, key=lambda u: abs(u["lng"] - float(vio.get("lng", 114.16))) + abs(u["lat"] - float(vio.get("lat", 22.28))))
        best["status"] = "responding"
        best["assigned_case"] = vio
        if shortest_path and target_node in nodes_by_id:
            best["route"] = shortest_path(veh_adj, best["node_id"], target_node)
            best["progress"] = 0.0
        else:
            _issue_ticket(best, vio)
            best["status"] = "patrolling"
            best["assigned_case"] = None

    world.bus.subscribe("law.violation", on_violation)

    def tick_police() -> None:
        for u in units:
            speed = 0.58 if u["status"] == "responding" else (0.42 if u["kind"] != "foot_patrol" else 0.28)
            if len(u["route"]) < 2:
                if u["status"] == "responding" and u["assigned_case"]:
                    _issue_ticket(u, u["assigned_case"])
                    u["status"] = "patrolling"
                    u["assigned_case"] = None
                else:
                    # Occasional routine HKID check when foot patrol meets a citizen
                    if u["kind"] == "foot_patrol" and world.rng.random() < 0.08:
                        nearby = [a for a in world.agents if a.ext.get("core_life", {}).get("node_id") == u["node_id"]]
                        if nearby:
                            check_citizen_id(world.rng.choice(nearby).id, u["callsign"])
                            u["id_checks_done"] += 1

                u["patrol_idx"] = (u["patrol_idx"] + 1) % len(u["patrol"])
                nxt_goal = u["patrol"][u["patrol_idx"]]
                if shortest_path and nxt_goal in nodes_by_id:
                    u["route"] = shortest_path(veh_adj, u["node_id"], nxt_goal)
                    u["progress"] = 0.0

            if len(u["route"]) >= 2:
                a_id, b_id = u["route"][0], u["route"][1]
                u["progress"] += speed
                if u["progress"] >= 1.0:
                    u["progress"] = 0.0
                    u["route"].pop(0)
                    u["node_id"] = u["route"][0]
                    nxt = u["route"][1] if len(u["route"]) >= 2 else u["route"][0]
                    if sample_edge:
                        u["lng"], u["lat"], u["bearing"] = sample_edge(u["route"][0], nxt, 0.0, lateral_offset=-0.000022)
                else:
                    if sample_edge:
                        u["lng"], u["lat"], u["bearing"] = sample_edge(a_id, b_id, u["progress"], lateral_offset=-0.000022)

        law_ext = world.world_ext.get("hk_law", {})
        v_total = max(1, int(law_ext.get("violations_total", 0)))
        ratio = min(1.0, state["tickets_total"] / v_total)
        state["order_index"] = max(55, min(99, int(75 + ratio * 22)))

    state["_actions"] = {"check_citizen_id": check_citizen_id}
    world.scheduler.add("hk_police.patrol", tick_police, priority=58)
