"""Hong Kong Daily Culture, 24-Hour City Rhythm & Authentic Cultural Landmarks DLC."""

from __future__ import annotations

from typing import Any

from kernel.entities import Agent, Memory
from kernel.world import World

PACK_ID = "hk_daily_culture"


def _phase_for_minute(m: int) -> dict[str, Any]:
    if 6 * 60 <= m < 8 * 60:
        return {"id": "morning", "label": "🌅 晨運飲茶（一盅兩件）", "ambient": "dawn"}
    if 8 * 60 <= m < 10 * 60:
        return {"id": "rush_am", "label": "🚇 早高峰返工（紅隧／港鐵潮）", "ambient": "day"}
    if 10 * 60 <= m < 12 * 60:
        return {"id": "work_am", "label": "🏙️ 港九商務與校園日常", "ambient": "day"}
    if 12 * 60 <= m < 14 * 60 + 15:
        return {"id": "lunch", "label": "🍱 午市搵食（兩餸飯／茶餐廳）", "ambient": "day"}
    if 14 * 60 + 15 <= m < 15 * 60:
        return {"id": "work_pm", "label": "💼 午後辦公與街頭穿梭", "ambient": "day"}
    if 15 * 60 <= m < 16 * 60 + 30:
        return {"id": "afternoon", "label": "🧋 三點三下午茶（西多士凍檸茶）", "ambient": "day"}
    if 16 * 60 + 30 <= m < 18 * 60:
        return {"id": "pre_rush", "label": "🌇 準備收工（夕陽西斜）", "ambient": "dusk"}
    if 18 * 60 <= m < 20 * 60:
        return {"id": "evening", "label": "⛴️ 放工黃金時間（維港日落）", "ambient": "dusk"}
    if 20 * 60 <= m < 20 * 60 + 30:
        return {"id": "symphony", "label": "✨ 幻彩詠香江（維港燈光匯演）", "ambient": "night"}
    if 20 * 60 + 30 <= m < 23 * 60 + 30:
        return {"id": "night", "label": "🌃 香港夜生活（西九 Busking／廟街宵夜）", "ambient": "night"}
    return {"id": "late_night", "label": "🌙 深夜港九（通宵小巴與夜歸人）", "ambient": "night"}


def _culture_state(agent: Agent) -> dict[str, Any]:
    return agent.component(
        PACK_ID,
        {
            "cultural_depth": 15,
            "visits_count": 0,
            "visited_landmarks": [],
            "last_venue": "",
        },
    )


def register(world: World, defs: dict[str, Any]) -> None:
    cfg = defs.get("culture", {})
    landmarks: list[dict[str, Any]] = [
        {**lm, "visits_total": 0} for lm in cfg.get("landmarks", [])
    ]
    lm_by_id = {lm["id"]: lm for lm in landmarks}
    moments: list[dict[str, Any]] = cfg.get("city_moments", [])

    state: dict[str, Any] = {
        "current_phase": _phase_for_minute(world.clock.minute_of_day),
        "landmarks": landmarks,
        "total_visits": 0,
        "night_vibes_active": False,
        "recent_moments": [],
    }
    world.world_ext[PACK_ID] = state

    for a in world.agents:
        cst = _culture_state(a)
        cst["cultural_depth"] = world.rng.randint(10, 35)

    def on_policy_enacted(ev: dict[str, Any]) -> None:
        if ev.get("policy_id") == "night_vibes":
            state["night_vibes_active"] = bool(ev.get("enabled", False))

    world.bus.subscribe("gov.policy_enacted", on_policy_enacted)

    def provide_culture_actions(w: World, agent: Agent) -> list[tuple[str, float, dict[str, Any]]]:
        if not landmarks:
            return []
        weather = w.world_ext.get("hk_weather", {})
        if weather.get("code") == "T8":
            return []
        life = agent.ext.get("core_life", {})
        if len(life.get("route", [])) >= 2:
            return []

        m = w.clock.minute_of_day
        is_weekend = w.clock.weekday in ("Sat", "Sun")
        is_leisure_hour = is_weekend or (12 * 60 <= m <= 14 * 60) or (17 * 60 + 30 <= m <= 22 * 60 + 30)
        if not is_leisure_hour and agent.role != "creator":
            return []

        cre = agent.traits.get("creativity", 0.5)
        night_boost = 0.25 if (state["night_vibes_active"] and m >= 19 * 60) else 0.0
        role_boost = 0.45 if agent.role == "creator" else (0.20 if agent.role == "student" else 0.08)
        weight = 0.16 + cre * 0.48 + role_boost + night_boost

        # Prefer a landmark in current district or a nearby favorite
        local_lms = [lm for lm in landmarks if lm["location_id"] == agent.location_id]
        chosen = w.rng.choice(local_lms) if (local_lms and w.rng.random() < 0.55) else w.rng.choice(landmarks)
        return [("visit_culture", weight, {"landmark_id": chosen["id"], "location_id": chosen["location_id"]})]

    def exec_visit_culture(w: World, agent: Agent, _action: str, meta: dict[str, Any]) -> None:
        lm = lm_by_id.get(meta.get("landmark_id", ""))
        if not lm:
            return
        # Move citizen onto the landmark coordinates gently
        agent.location_id = lm["location_id"]
        agent.lng = round(lm["lng"] + w.rng.uniform(-0.00025, 0.00025), 6)
        agent.lat = round(lm["lat"] + w.rng.uniform(-0.00025, 0.00025), 6)
        life = agent.ext.get("core_life")
        if life is not None:
            life["node_id"] = lm["node_id"]
            life["route"] = []
            life["seg_progress"] = 0.0

        lm["visits_total"] += 1
        state["total_visits"] += 1

        cst = _culture_state(agent)
        cst["visits_count"] += 1
        cst["cultural_depth"] = min(100, cst["cultural_depth"] + world.rng.randint(6, 12))
        cst["last_venue"] = lm["name"]
        if lm["name"] not in cst["visited_landmarks"]:
            cst["visited_landmarks"].append(lm["name"])
            cst["visited_landmarks"] = cst["visited_landmarks"][-8:]

        gta = agent.ext.get("npc_gta_ai")
        if gta:
            gain = int(lm.get("inspiration_gain", 15))
            gta["inspiration"] = min(100, gta["inspiration"] + gain)
            gta["mood"] = "Inspired"
            gta["last_chatter"] = f"在{lm['name']}逛了一圈，突然很有靈感！"

        agent.memories.append(
            Memory(
                kind="culture_visit",
                text=f"到訪{lm['name']}：{lm['experience']}",
                importance=0.78,
                day=w.clock.day,
                time=w.clock.hhmm(),
            )
        )
        w.bus.publish(
            "culture.landmark_visited",
            {
                "agent_id": agent.id,
                "agent_name": agent.name,
                "landmark_id": lm["id"],
                "landmark_name": lm["name"],
                "category": lm["category"],
                "location_id": lm["location_id"],
                "experience": lm["experience"],
                "day": w.clock.day,
                "time": w.clock.hhmm(),
            },
        )

    def tick_daily_culture() -> None:
        m = world.clock.minute_of_day
        phase = _phase_for_minute(m)
        state["current_phase"] = phase

        # Trigger iconic 20:00 A Symphony of Lights every single evening, plus organic HK phase moments
        weather_code = world.world_ext.get("hk_weather", {}).get("code", "SUNNY")
        if weather_code == "T8":
            return

        triggered_moment: dict[str, Any] | None = None
        if m == 20 * 60:
            triggered_moment = next((x for x in moments if x["id"] == "mom_symphony"), None)
        elif world.clock.tick_count > 0 and world.clock.tick_count % 6 == 0:
            matching = [x for x in moments if x["phase"] == phase["id"]]
            if matching and world.rng.random() < 0.65:
                triggered_moment = world.rng.choice(matching)

        if not triggered_moment:
            return

        # Select 4–8 citizens (preferring those in the district) to experience this real HK moment
        in_loc = [a for a in world.agents if a.location_id == triggered_moment["location_id"]]
        others = [a for a in world.agents if a.location_id != triggered_moment["location_id"]]
        chosen = in_loc[:5]
        while len(chosen) < min(6, len(world.agents)) and others:
            pick = world.rng.choice(others)
            if pick not in chosen:
                chosen.append(pick)
                others.remove(pick)

        participant_ids = []
        participant_names = []
        for a in chosen:
            participant_ids.append(a.id)
            participant_names.append(a.name)
            a.memories.append(
                Memory(
                    kind="hk_daily_moment",
                    text=triggered_moment["memory"],
                    importance=0.72,
                    day=world.clock.day,
                    time=world.clock.hhmm(),
                )
            )
            cst = _culture_state(a)
            cst["cultural_depth"] = min(100, cst["cultural_depth"] + 4)
            gta = a.ext.get("npc_gta_ai")
            if gta:
                gta["inspiration"] = min(100, gta["inspiration"] + 8)
                gta["last_chatter"] = f"{triggered_moment['title']}！這就是香港的味道。"

        record = {
            "id": f"MOM-{world.clock.tick_count}",
            "moment_id": triggered_moment["id"],
            "title": triggered_moment["title"],
            "location_id": triggered_moment["location_id"],
            "memory": triggered_moment["memory"],
            "participants": participant_ids,
            "participant_names": participant_names,
            "day": world.clock.day,
            "time": world.clock.hhmm(),
        }
        state["recent_moments"].append(record)
        state["recent_moments"] = state["recent_moments"][-14:]
        world.bus.publish("culture.city_moment", record)

    world.register_action_provider(provide_culture_actions)
    world.register_action_executor("visit_culture", exec_visit_culture)
    world.scheduler.add("hk_daily_culture.rhythm", tick_daily_culture, priority=30)
