"""MiroFish Swarm Prediction Oracle DLC.

Implements the MiroFish workflow:
  1. Seed input (policy draft / breaking news / story premise)
  2. Entity & Stakeholder Graph extraction
  3. Multi-agent swarm debate (uses local Ollama/LM Studio when available, or deterministic swarm fallback)
  4. Probability-Weighted Future Event Pool -> probabilistically injects events into the live city!
"""

from __future__ import annotations

import json
import urllib.request
from typing import Any

from kernel.entities import Memory
from kernel.world import World

PACK_ID = "mirofish_oracle"


def _try_llm_mirofish(seed_text: str, ollama_url: str, model: str) -> list[dict[str, Any]] | None:
    prompt = (
        f"你是 MiroFish 群體社會推演引擎。針對香港島情境「{seed_text}」，請模擬不同市民群體互動後，"
        f"推演出 3 個可能發生的城市事件，並回傳純 JSON 陣列（不要多餘文字），格式：\n"
        f'[{{"title":"事件標題","category":"culture|traffic|economy|social|media","probability":0.65,"location_id":"central|wanchai|admiralty|victoria_park|hku|quarry_bay","impact":"簡短影響"}}]'
    )
    try:
        req = urllib.request.Request(
            f"{ollama_url.rstrip('/')}/api/generate",
            data=json.dumps({"model": model, "prompt": prompt, "stream": False, "format": "json"}).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = json.loads(resp.read().decode("utf-8")).get("response", "")
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            parsed = parsed.get("events") or parsed.get("predicted_events") or []
        if isinstance(parsed, list) and parsed:
            cleaned = []
            for item in parsed[:4]:
                cleaned.append(
                    {
                        "title": str(item.get("title", "推演城市事件"))[:40],
                        "category": str(item.get("category", "social")),
                        "probability": max(0.1, min(0.95, float(item.get("probability", 0.5)))),
                        "location_id": str(item.get("location_id", "central")),
                        "impact": str(item.get("impact", "影響香港市民輿論與創作靈感"))[:80],
                    }
                )
            return cleaned
    except Exception:
        return None
    return None


def register(world: World, defs: dict[str, Any]) -> None:
    presets: list[dict[str, Any]] = defs.get("scenarios", [])
    state: dict[str, Any] = {
        "runs": [],
        "probability_pool": [],
        "triggered_events": [],
        "presets": [p["seed"] for p in presets],
    }
    world.world_ext[PACK_ID] = state

    def run_prediction(seed_text: str, use_local_llm: bool = False, model: str = "qwen2.5:7b") -> dict[str, Any]:
        clean_seed = seed_text.strip() or (presets[0]["seed"] if presets else "香港島迎來新文化浪潮")
        matched_preset = next((p for p in presets if p["seed"] in clean_seed or clean_seed in p["seed"]), None)

        used_llm = False
        predicted: list[dict[str, Any]] | None = None
        if use_local_llm:
            ai_ext = world.world_ext.get("ai_department", {})
            predicted = _try_llm_mirofish(clean_seed, ai_ext.get("ollama_url", "http://127.0.0.1:11434"), model)
            used_llm = predicted is not None

        if not predicted:
            if matched_preset:
                stakeholders = matched_preset["stakeholders"]
                predicted = [dict(ev) for ev in matched_preset["predicted_events"]]
            else:
                stakeholders = ["中環上班族", "的士司機", "青年創作者", "港大學生", "街坊商戶"]
                locs = ["central", "wanchai", "admiralty", "victoria_park", "hku", "quarry_bay"]
                predicted = [
                    {
                        "title": f"市民熱議「{clean_seed[:14]}」引發街頭快閃論壇",
                        "category": "social",
                        "probability": round(world.rng.uniform(0.55, 0.85), 2),
                        "location_id": world.rng.choice(locs),
                        "impact": "市民社交與討論熱度上升，觸發多篇寫作靈感",
                    },
                    {
                        "title": f"「{clean_seed[:12]}」帶動港島消費與網約車高峰",
                        "category": "economy",
                        "probability": round(world.rng.uniform(0.40, 0.72), 2),
                        "location_id": world.rng.choice(locs),
                        "impact": "中環與灣仔商業人流增加，黑的訂單攀升",
                    },
                    {
                        "title": f"創作者將「{clean_seed[:12]}」改編成爆紅都市小說",
                        "category": "culture",
                        "probability": round(world.rng.uniform(0.25, 0.60), 2),
                        "location_id": "wanchai",
                        "impact": "激發高靈感市民動筆寫書並引起媒體報導",
                    },
                ]
        else:
            stakeholders = ["中環白領", "運輸業界", "青年創作者", "地區商戶", "香港市民"]

        # Simulate swarm debate summary
        debate_log = [
            f"【{stakeholders[0]}】認為「{clean_seed[:18]}」會立刻改變大家的日常節奏。",
            f"【{stakeholders[1]}】表示如果人流集中，交通與警務壓力肯定會上升。",
            f"【{stakeholders[2]}】覺得這是絕佳的香港都市故事素材，準備記錄下來！",
        ]

        added_pool = []
        for idx, ev in enumerate(predicted):
            entry = {
                "id": f"MF-{len(state['runs']) + 1}-{idx + 1}",
                "seed": clean_seed,
                "title": ev["title"],
                "category": ev["category"],
                "probability": float(ev["probability"]),
                "location_id": ev["location_id"] if ev["location_id"] in world.locations else "central",
                "impact": ev["impact"],
                "triggered": False,
            }
            state["probability_pool"].append(entry)
            added_pool.append(entry)

        state["probability_pool"] = state["probability_pool"][-18:]
        run_record = {
            "id": f"RUN-{len(state['runs']) + 1:03d}",
            "seed": clean_seed,
            "used_llm": used_llm,
            "stakeholders": stakeholders,
            "debate_log": debate_log,
            "predicted_events": added_pool,
            "day": world.clock.day,
            "time": world.clock.hhmm(),
        }
        state["runs"].append(run_record)
        state["runs"] = state["runs"][-8:]
        world.bus.publish("mirofish.predicted", {"run_id": run_record["id"], "seed": clean_seed, "count": len(added_pool)})
        return {"ok": True, "run": run_record}

    # Seed an initial MiroFish prediction at startup so the probability pool is immediately alive!
    if presets:
        run_prediction(presets[0]["seed"], use_local_llm=False)

    def tick_mirofish() -> None:
        # Roll against active MiroFish probability pool each tick (scaled per tick so high-prob events fire organically)
        pending = [e for e in state["probability_pool"] if not e["triggered"]]
        for ev in pending:
            # Probability per tick proportional to MiroFish predicted probability
            if world.rng.random() < (ev["probability"] * 0.08):
                ev["triggered"] = True
                loc = world.locations.get(ev["location_id"], {"name": "香港島", "lng": 114.1586, "lat": 22.2821})
                fired = {
                    **ev,
                    "location_name": loc["name"],
                    "day": world.clock.day,
                    "time": world.clock.hhmm(),
                }
                state["triggered_events"].append(fired)
                state["triggered_events"] = state["triggered_events"][-15:]

                # Ripple into nearby citizens' memories & inspiration (feeds AI Book Writer!)
                affected = 0
                for a in world.agents:
                    if a.location_id == ev["location_id"] or affected < 3:
                        a.memories.append(
                            Memory(
                                kind="mirofish_event",
                                text=f"親歷城市大事件「{ev['title']}」（{ev['impact']}）。",
                                importance=0.88,
                                day=world.clock.day,
                                time=world.clock.hhmm(),
                            )
                        )
                        gta = a.ext.get("npc_gta_ai")
                        if gta:
                            gta["inspiration"] = min(100, gta["inspiration"] + 18)
                            gta["last_chatter"] = f"聽說了嗎？{ev['title']}！"
                        affected += 1

                world.bus.publish("mirofish.event_triggered", fired)
                break  # At most one macro event per tick

    state["_actions"] = {"run_prediction": run_prediction}
    world.scheduler.add("mirofish_oracle.roll", tick_mirofish, priority=62)
