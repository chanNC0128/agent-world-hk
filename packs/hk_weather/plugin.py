"""Hong Kong Observatory Weather & Typhoon Signal DLC with optional live HKO Open Data sync."""

from __future__ import annotations

import json
import urllib.request
from typing import Any

from kernel.world import World

PACK_ID = "hk_weather"

WEATHER_STATES = {
    "SUNNY": {"code": "SUNNY", "label": "☀️ 天晴炎熱 30°C", "signal": "無警告", "suspend_surface_transit": False},
    "SHOWER": {"code": "SHOWER", "label": "🌦️ 驟雨 26°C", "signal": "雷暴警告", "suspend_surface_transit": False},
    "BLACK_RAIN": {"code": "BLACK_RAIN", "label": "⛈️ 黑色暴雨警告", "signal": "黑雨", "suspend_surface_transit": False},
    "T3": {"code": "T3", "label": "💨 三號強風信號", "signal": "T3 強風", "suspend_surface_transit": False},
    "T8": {"code": "T8", "label": "🌀 八號烈風或暴風信號", "signal": "T8 八號風球", "suspend_surface_transit": True},
}


def register(world: World, defs: dict[str, Any]) -> None:
    state: dict[str, Any] = {
        **WEATHER_STATES["SUNNY"],
        "source": "simulation",
        "temp_c": 30,
        "humidity": 74,
        "available": list(WEATHER_STATES.values()),
    }
    world.world_ext[PACK_ID] = state

    def set_weather(code: str) -> dict[str, Any]:
        target = WEATHER_STATES.get(code.upper(), WEATHER_STATES["SUNNY"])
        state.update(target)
        state["source"] = "manual"
        world.bus.publish(
            "weather.changed",
            {"code": state["code"], "label": state["label"], "signal": state["signal"], "time": world.clock.hhmm()},
        )
        return state

    def sync_live_hko() -> dict[str, Any]:
        """Pull REAL current Hong Kong weather & warnings from data.weather.gov.hk (HKO Open Data API)."""
        try:
            with urllib.request.urlopen(
                "https://data.weather.gov.hk/weatherAPI/opendata/weather.php?dataType=rhrread&lang=tc", timeout=5
            ) as r:
                rhr = json.loads(r.read().decode("utf-8"))
            temps = rhr.get("temperature", {}).get("data", [])
            hko_temp = next((t["value"] for t in temps if "天文台" in t.get("place", "")), temps[0]["value"] if temps else 28)
            hums = rhr.get("humidity", {}).get("data", [])
            hum = hums[0]["value"] if hums else 75

            with urllib.request.urlopen(
                "https://data.weather.gov.hk/weatherAPI/opendata/weather.php?dataType=warnsum&lang=tc", timeout=5
            ) as r:
                warns = json.loads(r.read().decode("utf-8")) or {}

            warn_names = [w.get("name", "") for w in warns.values() if isinstance(w, dict)]
            if any("八號" in n or "九號" in n or "十號" in n for n in warn_names):
                state.update(WEATHER_STATES["T8"])
            elif any("三號" in n for n in warn_names):
                state.update(WEATHER_STATES["T3"])
            elif any("黑色暴雨" in n for n in warn_names):
                state.update(WEATHER_STATES["BLACK_RAIN"])
            elif any("雷暴" in n or "暴雨" in n for n in warn_names):
                state.update(WEATHER_STATES["SHOWER"])
            else:
                state.update(WEATHER_STATES["SUNNY"])

            state["temp_c"] = hko_temp
            state["humidity"] = hum
            state["source"] = "hko_live"
            state["signal"] = "、".join(warn_names) if warn_names else "無警告"
            state["label"] = f"🇭🇰 天文台實時 {hko_temp}°C (濕度{hum}%)"
            world.bus.publish("weather.changed", {"code": state["code"], "label": state["label"], "signal": state["signal"], "time": world.clock.hhmm()})
            return {"ok": True, "weather": state}
        except Exception as exc:
            return {"ok": False, "error": f"離線模式（未能連線香港天文台 API：{exc}）", "weather": state}

    def tick_weather() -> None:
        if world.clock.tick_count > 0 and world.clock.tick_count % 48 == 0:
            nxt = world.rng.weighted_pick([("SUNNY", 0.55), ("SHOWER", 0.28), ("T3", 0.10), ("BLACK_RAIN", 0.05), ("T8", 0.02)])
            if nxt != state["code"]:
                set_weather(nxt)

    state["_actions"] = {"set_weather": set_weather, "sync_live_hko": sync_live_hko}
    world.scheduler.add("hk_weather.step", tick_weather, priority=15)
