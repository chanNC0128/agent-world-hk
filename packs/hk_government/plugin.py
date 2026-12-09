"""Hong Kong Public Governance, Hospital Authority A&E Waits, MPF & Live Policies DLC."""

from __future__ import annotations

from typing import Any

from kernel.entities import Agent, Memory
from kernel.world import World

PACK_ID = "hk_government"


def _gov_citizen(agent: Agent, init_mpf: float) -> dict[str, Any]:
    return agent.component(
        PACK_ID,
        {
            "mpf_hkd": round(init_mpf, 1),
            "transit_spend_hkd": 0.0,
            "subsidy_received_hkd": 0.0,
        },
    )


def register(world: World, defs: dict[str, Any]) -> None:
    policy_defs: list[dict[str, Any]] = [dict(p) for p in defs.get("policies", {}).get("policies", [])]
    policy_by_id = {p["id"]: p for p in policy_defs}

    ae_waits = [
        {"hospital_id": "HA-QMH", "name": "瑪麗醫院 (港島西)", "wait_hours": 3.5, "status": "繁忙"},
        {"hospital_id": "HA-RH", "name": "律敦治醫院 (灣仔)", "wait_hours": 2.5, "status": "正常"},
        {"hospital_id": "HA-QEH", "name": "伊利沙伯醫院 (九龍中)", "wait_hours": 5.0, "status": "非常繁忙"},
    ]

    state: dict[str, Any] = {
        "policies": policy_defs,
        "ae_waits": ae_waits,
        "mpf_total_hkd": 0.0,
        "subsidies_paid_hkd": 0.0,
        "policy_log": [],
    }
    world.world_ext[PACK_ID] = state

    total_mpf = 0.0
    for a in world.agents:
        age = a.ext.get("citizen_identity", {}).get("public_hkid", {}).get("age", 30)
        base_mpf = 0.0 if a.role == "student" else max(8000.0, (age - 21) * world.rng.uniform(9500.0, 18500.0))
        _gov_citizen(a, base_mpf)
        total_mpf += base_mpf
    state["mpf_total_hkd"] = round(total_mpf, 1)

    agent_by_id = {a.id: a for a in world.agents}

    def on_acted(ev: dict[str, Any]) -> None:
        agent = agent_by_id.get(ev.get("agent_id", ""))
        if not agent:
            return
        gc = _gov_citizen(agent, 0.0)
        act = ev.get("action")
        if act == "work":
            # Authentic HK MPF: 5% employee + 5% employer contribution per shift
            contrib = round(world.rng.uniform(35.0, 75.0), 1)
            gc["mpf_hkd"] = round(gc["mpf_hkd"] + contrib, 1)
            state["mpf_total_hkd"] = round(state["mpf_total_hkd"] + contrib, 1)
        elif act == "walk" and policy_by_id.get("transit_subsidy_boost", {}).get("enabled"):
            gc["transit_spend_hkd"] = round(gc["transit_spend_hkd"] + 4.8, 1)
            if gc["transit_spend_hkd"] >= 60.0:
                rebate = 20.0
                gc["transit_spend_hkd"] = 0.0
                gc["subsidy_received_hkd"] = round(gc["subsidy_received_hkd"] + rebate, 1)
                state["subsidies_paid_hkd"] = round(state["subsidies_paid_hkd"] + rebate, 1)
                octo = agent.ext.get("hk_finance")
                if octo and "octopus_hkd" in octo:
                    octo["octopus_hkd"] = round(octo["octopus_hkd"] + rebate, 1)
                    octo.setdefault("history", []).append(
                        {"time": world.clock.hhmm(), "item": "政府公共交通補貼", "amount": f"+${rebate:.1f}"}
                    )
                    octo["history"] = octo["history"][-12:]

    def on_emergency_dispatched(ev: dict[str, Any]) -> None:
        if ev.get("kind") != "ambulance":
            return
        # Slight real-time surge in nearest hospital A&E waiting time
        node_id = ev.get("node_id", "")
        target_idx = 2 if node_id in ("tst", "jor", "ymt", "mk", "hh", "wk") else (0 if node_id in ("kt", "hku", "syp") else 1)
        ae_waits[target_idx]["wait_hours"] = round(min(8.0, ae_waits[target_idx]["wait_hours"] + 0.5), 1)

    world.bus.subscribe("agent.acted", on_acted)
    world.bus.subscribe("emergency.dispatched", on_emergency_dispatched)

    def toggle_policy(policy_id: str, enabled: bool) -> dict[str, Any] | None:
        pol = policy_by_id.get(policy_id)
        if not pol:
            return None
        pol["enabled"] = bool(enabled)

        # Immediate real effect when consumption voucher is activated
        if policy_id == "consumption_voucher" and pol["enabled"]:
            for a in world.agents:
                octo = a.ext.get("hk_finance")
                if octo and "octopus_hkd" in octo:
                    octo["octopus_hkd"] = round(octo["octopus_hkd"] + 500.0, 1)
                    octo.setdefault("history", []).append(
                        {"time": world.clock.hhmm(), "item": "香港政府電子消費券", "amount": "+$500.0"}
                    )
                    octo["history"] = octo["history"][-12:]
                if world.rng.random() < 0.25:
                    a.memories.append(
                        Memory(
                            kind="gov_policy",
                            text="收到政府 HK$500 電子消費券入八達通，計劃去街坊小店和書店消費。",
                            importance=0.65,
                            day=world.clock.day,
                            time=world.clock.hhmm(),
                        )
                    )
            state["subsidies_paid_hkd"] = round(state["subsidies_paid_hkd"] + 500.0 * len(world.agents), 1)

        if policy_id == "arts_grant" and pol["enabled"]:
            for a in world.agents:
                if a.role == "creator" or world.rng.random() < 0.15:
                    a.memories.append(
                        Memory(
                            kind="gov_policy",
                            text="得悉香港藝術發展局推出「本土新苗創作資助計劃」，創作熱誠大增。",
                            importance=0.70,
                            day=world.clock.day,
                            time=world.clock.hhmm(),
                        )
                    )

        log_entry = {
            "policy_id": pol["id"],
            "title": pol["title"],
            "bureau": pol["bureau"],
            "enabled": pol["enabled"],
            "day": world.clock.day,
            "time": world.clock.hhmm(),
        }
        state["policy_log"].append(log_entry)
        state["policy_log"] = state["policy_log"][-12:]
        world.bus.publish("gov.policy_enacted", log_entry)
        return pol

    def tick_gov() -> None:
        if world.clock.tick_count > 0 and world.clock.tick_count % 4 == 0:
            weather_code = world.world_ext.get("hk_weather", {}).get("code", "SUNNY")
            surge = 0.4 if weather_code in ("T8", "BLACK_RAIN") else 0.0
            for item in ae_waits:
                nxt = item["wait_hours"] + world.rng.uniform(-0.4, 0.45) + surge
                item["wait_hours"] = round(max(1.0, min(8.0, nxt)), 1)
                item["status"] = "極度繁忙" if item["wait_hours"] >= 5.5 else ("繁忙" if item["wait_hours"] >= 3.5 else "正常")

    state["_actions"] = {"toggle_policy": toggle_policy}
    world.scheduler.add("hk_government.step", tick_gov, priority=68)
