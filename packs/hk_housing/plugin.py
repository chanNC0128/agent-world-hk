"""Hong Kong Housing & Property Market DLC (PRH / HOS / Private / Basic Housing Units / Mid-Levels + CCL)."""

from __future__ import annotations

from typing import Any

from kernel.entities import Agent, Memory
from kernel.world import World

PACK_ID = "hk_housing"


def _assign_estate(world: World, agent: Agent, estates_by_tier: dict[str, list[dict[str, Any]]]) -> dict[str, Any]:
    home_id = agent.ext.get("core_life", {}).get("home_id", "kennedy_town")
    age = agent.ext.get("citizen_identity", {}).get("public_hkid", {}).get("age", 30)
    if home_id == "peak_luxury" and estates_by_tier.get("luxury"):
        return world.rng.choice(estates_by_tier["luxury"])

    if agent.role == "creator":
        tier = world.rng.weighted_pick([("bhu", 0.45), ("prh", 0.25), ("hos", 0.20), ("private", 0.10)])
    elif agent.role == "student":
        tier = world.rng.weighted_pick([("prh", 0.42), ("hos", 0.30), ("bhu", 0.18), ("private", 0.10)])
    elif age >= 58:
        tier = world.rng.weighted_pick([("prh", 0.45), ("hos", 0.30), ("private", 0.20), ("luxury", 0.05)])
    elif agent.role == "worker":
        tier = world.rng.weighted_pick([("private", 0.34), ("hos", 0.30), ("prh", 0.20), ("bhu", 0.12), ("luxury", 0.04)])
    else:
        tier = world.rng.weighted_pick([("prh", 0.34), ("hos", 0.28), ("private", 0.22), ("bhu", 0.16)])

    pool = estates_by_tier.get(tier) or next(iter(estates_by_tier.values()))
    return world.rng.choice(pool)


def register(world: World, defs: dict[str, Any]) -> None:
    cfg = defs.get("estates", {})
    estates: list[dict[str, Any]] = cfg.get("estates", [])
    estates_by_tier: dict[str, list[dict[str, Any]]] = {}
    for est in estates:
        estates_by_tier.setdefault(est["tier"], []).append(est)

    tier_counts: dict[str, int] = {"prh": 0, "hos": 0, "private": 0, "bhu": 0, "luxury": 0}

    for agent in world.agents:
        est = _assign_estate(world, agent, estates_by_tier)
        tier_counts[est["tier"]] = tier_counts.get(est["tier"], 0) + 1
        tenure = "業主供樓" if est["tier"] in ("hos", "private", "luxury") and world.rng.random() < 0.58 else "租客"
        sqft = max(85, int(est["avg_sqft"] * world.rng.uniform(0.88, 1.15)))
        monthly_hkd = int(est["monthly_hkd"] * world.rng.uniform(0.92, 1.12))
        on_prh_queue = est["tier"] == "bhu" and world.rng.random() < 0.72
        queue_years = round(world.rng.uniform(0.8, 5.1), 1) if on_prh_queue else 0.0

        agent.ext[PACK_ID] = {
            "estate_id": est["id"],
            "estate_name": est["name"],
            "tier": est["tier"],
            "tier_label": est["tier_label"],
            "tenure": tenure,
            "sqft": sqft,
            "monthly_hkd": monthly_hkd,
            "daily_ac": est["daily_ac"],
            "housing_stress": min(100, max(5, int(est["base_stress"] + world.rng.randint(-8, 10)))),
            "on_prh_queue": on_prh_queue,
            "prh_queue_years": queue_years,
            "atmosphere": est["atmosphere"],
            "location_id": est["location_id"],
        }
        # Align citizen home district with real estate location when present
        life = agent.ext.get("core_life")
        if life is not None and est["location_id"] in world.locations:
            life["home_id"] = est["location_id"]

    state: dict[str, Any] = {
        "ccl_index": float(cfg.get("ccl_initial", 142.8)),
        "ccl_change_pct": 0.0,
        "prh_wait_years": float(cfg.get("prh_wait_years", 5.3)),
        "tier_counts": tier_counts,
        "avg_housing_stress": 0,
        "bhu_subsidy_active": False,
        "estates": estates,
        "rent_events_recent": [],
    }
    world.world_ext[PACK_ID] = state

    def _recalc_avg_stress() -> None:
        if not world.agents:
            return
        vals = [a.ext.get(PACK_ID, {}).get("housing_stress", 30) for a in world.agents]
        state["avg_housing_stress"] = round(sum(vals) / len(vals), 1)

    _recalc_avg_stress()

    def on_policy_enacted(ev: dict[str, Any]) -> None:
        pid = ev.get("policy_id")
        enabled = bool(ev.get("enabled", False))
        if pid == "bhu_subsidy":
            state["bhu_subsidy_active"] = enabled
            delta = -14 if enabled else 10
            for a in world.agents:
                h = a.ext.get(PACK_ID)
                if h and h["tier"] == "bhu":
                    h["housing_stress"] = max(12, min(98, h["housing_stress"] + delta))
                    if enabled:
                        a.memories.append(
                            Memory(
                                kind="housing_relief",
                                text=f"獲發簡樸房過渡搬遷津貼，在{h['estate_name']}的生活壓力稍為舒緩。",
                                importance=0.68,
                                day=world.clock.day,
                                time=world.clock.hhmm(),
                            )
                        )
            _recalc_avg_stress()

    world.bus.subscribe("gov.policy_enacted", on_policy_enacted)

    def tick_housing() -> None:
        # Update Centa-City Leading Index (CCL) every 4 ticks (1 in-game hour)
        if world.clock.tick_count > 0 and world.clock.tick_count % 4 == 0:
            hsi_chg = float(world.world_ext.get("hk_finance", {}).get("hsi_change_pct", 0.0))
            res_zones = sum(
                1 for z in world.world_ext.get("zoning_city", {}).get("zones", []) if z.get("kind") == "residential"
            )
            supply_drag = -0.04 * max(0, res_zones - 2)
            chg = round(hsi_chg * 0.12 + supply_drag + world.rng.uniform(-0.22, 0.24), 2)
            state["ccl_change_pct"] = chg
            state["ccl_index"] = round(max(95.0, state["ccl_index"] * (1.0 + chg / 100.0)), 2)

        # Evening rent / home reflection at 21:30 every day
        if world.clock.minute_of_day == 21 * 60 + 30:
            total_rent_ac = 0
            stressed_sample: list[str] = []
            for a in world.agents:
                h = a.ext.get(PACK_ID)
                if not h:
                    continue
                daily_cost = int(h["daily_ac"] * (0.82 if (state["bhu_subsidy_active"] and h["tier"] == "bhu") else 1.0))
                eco = a.ext.get("economy_basic")
                if eco:
                    paid = min(eco["ac"], daily_cost)
                    eco["ac"] -= paid
                    eco["spent"] += paid
                    total_rent_ac += paid
                    if eco["ac"] < daily_cost * 3:
                        h["housing_stress"] = min(99, h["housing_stress"] + 4)
                    else:
                        h["housing_stress"] = max(8, h["housing_stress"] - 1)

                # Authentic home memory & creative spark material for selected citizens
                if world.rng.random() < 0.14:
                    if h["tier"] == "bhu":
                        note = f"回到{h['estate_name']} {h['sqft']} 呎單位（月租 HK${h['monthly_hkd']:,}），聽著冷氣滴水聲算著月底開支。"
                        stressed_sample.append(a.name)
                    elif h["tier"] == "prh":
                        note = f"回到{h['estate_name']}，屋邨街坊在走廊寒暄，慶幸租金穩定。"
                    elif h["tier"] == "luxury":
                        note = f"在{h['estate_name']}窗邊俯瞰維港夜色，思考明天港股與樓市走勢。"
                    else:
                        note = f"在{h['estate_name']}整理每月 {h['tenure']} 帳單（HK${h['monthly_hkd']:,}），為香港生活打拼。"
                    a.memories.append(
                        Memory(kind="housing", text=note, importance=0.62, day=world.clock.day, time=world.clock.hhmm())
                    )
                    gta = a.ext.get("npc_gta_ai")
                    if gta and h["tier"] == "bhu":
                        gta["inspiration"] = min(100, gta["inspiration"] + 8)

            _recalc_avg_stress()
            summary = {
                "day": world.clock.day,
                "time": world.clock.hhmm(),
                "ccl_index": state["ccl_index"],
                "avg_housing_stress": state["avg_housing_stress"],
                "total_rent_ac": total_rent_ac,
                "stressed_citizens": stressed_sample[:5],
            }
            state["rent_events_recent"].append(summary)
            state["rent_events_recent"] = state["rent_events_recent"][-8:]
            world.bus.publish("housing.daily_settlement", summary)

    world.scheduler.add("hk_housing.step", tick_housing, priority=66)
