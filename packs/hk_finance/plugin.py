"""Hong Kong Finance DLC: Octopus Card, JoyYou $2 Senior Card, 2026 HK$43.1 Min Wage & HKEX HSI."""

from __future__ import annotations

from typing import Any

from kernel.entities import Agent
from kernel.world import World

PACK_ID = "hk_finance"

CHA_CHAAN_TENG = (
    ("茶餐廳凍檸茶＋菠蘿油", 42.0),
    ("大家樂燒味雙拼飯", 56.0),
    ("便利店魚蛋燒賣", 24.0),
    ("港鐵站麵包店早餐", 28.0),
    ("中環精品咖啡", 48.0),
)


def _octopus(agent: Agent, is_senior: bool, init_hkd: float) -> dict[str, Any]:
    return agent.component(
        PACK_ID,
        {
            "card_type": "樂悠咭 (60+ 優惠)" if is_senior else "成人八達通",
            "is_senior": is_senior,
            "octopus_hkd": round(init_hkd, 1),
            "history": [],
        },
    )


def register(world: World, defs: dict[str, Any]) -> None:
    stocks = [
        {"code": "0005.HK", "name": "匯豐控股概念", "price": 78.5, "change_pct": 0.4},
        {"code": "0066.HK", "name": "港鐵公司概念", "price": 27.8, "change_pct": 0.2},
        {"code": "0700.HK", "name": "港島科網控股", "price": 412.0, "change_pct": 1.1},
        {"code": "0016.HK", "name": "新鴻基地產概念", "price": 84.2, "change_pct": -0.3},
        {"code": "1299.HK", "name": "友邦保險概念", "price": 62.4, "change_pct": 0.6},
    ]
    state: dict[str, Any] = {
        "min_wage_hkd": 43.1,  # Real 2026 Hong Kong Statutory Minimum Wage
        "hsi_index": 21480.5,
        "hsi_change_pct": 0.45,
        "market_status": "開市交易中（港交所實施打風不停市）",
        "stocks": stocks,
        "octopus_taps_total": 0,
    }
    world.world_ext[PACK_ID] = state

    for a in world.agents:
        age = a.ext.get("citizen_identity", {}).get("public_hkid", {}).get("age", 30)
        _octopus(a, is_senior=(age >= 60), init_hkd=world.rng.uniform(120.0, 680.0))

    agent_by_id = {a.id: a for a in world.agents}

    def _tap(agent: Agent, item: str, base_hkd: float, is_transit: bool = False) -> None:
        age = agent.ext.get("citizen_identity", {}).get("public_hkid", {}).get("age", 30)
        octo = _octopus(agent, is_senior=(age >= 60), init_hkd=250.0)
        # Authentic 2026 Hong Kong JoyYou Card ($2 flat or 80% off over HK$10!)
        cost = base_hkd
        if is_transit and octo["is_senior"]:
            cost = 2.0 if base_hkd <= 10.0 else round(base_hkd * 0.2, 1)
        if octo["octopus_hkd"] < cost:
            octo["octopus_hkd"] = round(octo["octopus_hkd"] + 250.0, 1)  # Auto-Add Value Service (AAVS)
            octo["history"].append({"time": world.clock.hhmm(), "item": "八達通自動增值", "amount": "+$250.0"})
        octo["octopus_hkd"] = round(octo["octopus_hkd"] - cost, 1)
        octo["history"].append({"time": world.clock.hhmm(), "item": item, "amount": f"-${cost:.1f}"})
        octo["history"] = octo["history"][-12:]
        state["octopus_taps_total"] += 1

    def on_acted(ev: dict[str, Any]) -> None:
        agent = agent_by_id.get(ev.get("agent_id", ""))
        if not agent:
            return
        act = ev.get("action")
        if act == "eat":
            item, price = world.rng.choice(CHA_CHAAN_TENG)
            _tap(agent, item, price, is_transit=False)
        elif act == "walk" and world.rng.random() < 0.08:
            _tap(agent, "搭港鐵 / 叮叮 / 天星小輪", world.rng.choice([3.0, 5.0, 11.2, 12.1]), is_transit=True)

    world.bus.subscribe("agent.acted", on_acted)

    def tick_hkex() -> None:
        # HKEX Severe Weather Trading ("打風不停市"): market stays open even during T8!
        w_code = world.world_ext.get("hk_weather", {}).get("code", "SUNNY")
        if w_code == "T8":
            state["market_status"] = "🌀 八號風球照常交易（打風不停市）"
        else:
            state["market_status"] = "🟢 港交所正常交易中"

        delta_sum = 0.0
        for s in stocks:
            chg = world.rng.uniform(-0.85, 0.92)
            s["price"] = round(max(5.0, s["price"] * (1.0 + chg / 100.0)), 2)
            s["change_pct"] = round(chg, 2)
            delta_sum += chg
        avg_chg = delta_sum / len(stocks)
        state["hsi_index"] = round(state["hsi_index"] * (1.0 + avg_chg / 100.0), 1)
        state["hsi_change_pct"] = round(avg_chg, 2)

    world.scheduler.add("hk_finance.hkex", tick_hkex, priority=65)
