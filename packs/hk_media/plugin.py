"""Hong Kong Local Newspaper & Citizen Forum DLC."""

from __future__ import annotations

from typing import Any

from kernel.world import World

PACK_ID = "hk_media"


def register(world: World, defs: dict[str, Any]) -> None:
    state: dict[str, Any] = {
        "headlines": [
            {"time": "07:00", "tag": "港聞", "title": "維港兩岸晨早交通順暢，天星小輪及港鐵港島線正常服務", "comments": ["中環返工族：今日紅隧竟然唔塞車！", "港島街坊：一陣去買杯凍檸茶先"]},
        ],
    }
    world.world_ext[PACK_ID] = state

    def _add_news(tag: str, title: str, comments: list[str]) -> None:
        state["headlines"].append({"time": world.clock.hhmm(), "tag": tag, "title": title, "comments": comments})
        state["headlines"] = state["headlines"][-18:]

    world.bus.subscribe(
        "mirofish.event_triggered",
        lambda ev: _add_news("焦點", f"【頭條】{ev['title']}（{ev.get('location_name', '香港')}）", [f"街坊熱議：{ev.get('impact', '影響甚大')}", "打工仔：希望唔好影響放工搭車！"]),
    )
    world.bus.subscribe(
        "weather.changed",
        lambda ev: _add_news("天文台", f"天文台發出 {ev['label']}（{ev['signal']}）", ["打工仔：八號波港交所仲係打風不停市呀！", "市民：記得收衫同早啲返屋企！"]),
    )
    world.bus.subscribe(
        "emergency.dispatched",
        lambda ev: _add_news("突發", f"{ev['unit']} 趕往 {ev['location_name']} 處理「{ev['title']}」", ["現場目擊者：消防救護好快到場，辛苦晒！"]),
    )
    world.bus.subscribe(
        "book.llm_written",
        lambda ev: _add_news("文化", f"本地市民作家 {ev['author_name']} 發表新作《{ev['title']}》", ["書迷：好有香港味道，一定要支持本地創作！"]),
    )
    world.bus.subscribe(
        "work.naturally_created",
        lambda ev: _add_news(
            "文化頭條",
            f"🎉 {'【全城首作】' if ev.get('is_first') else ''}市民 {ev['author_name']}（{ev.get('author_occupation', '市民')}）自然創作出{ev['form_name']}《{ev['title']}》！",
            [f"街坊：喺{ev.get('district', '香港')}由真實生活醞釀出嚟嘅作品特別感人！", "書迷：一定要收藏同分享比朋友睇！"],
        ),
    )
    world.bus.subscribe(
        "gov.policy_enacted",
        lambda ev: _add_news(
            "政經",
            f"特區政府{ev.get('bureau', '')}{'啟動' if ev.get('enabled') else '暫停'}「{ev['title']}」",
            ["打工仔：最緊要幫到手舒緩生活壓力！", "商戶：希望帶旺香港市道同人流！"],
        ),
    )
    world.bus.subscribe(
        "culture.city_moment",
        lambda ev: _add_news(
            "民生",
            f"{ev['title']}：港九市民同享香江日常",
            ["街坊：這就是我最喜歡的香港節奏！"],
        )
        if ev.get("moment_id") == "mom_symphony"
        else None,
    )
    world.bus.subscribe(
        "housing.daily_settlement",
        lambda ev: _add_news(
            "樓市",
            f"中原城市領先指數 CCL 最新報 {ev['ccl_index']}，全港平均住屋壓力指數 {ev['avg_housing_stress']}",
            ["租客：睇下今個月簡樸房同屋苑租金點走先…", "街坊：排公屋真係要啲耐性！"],
        ),
    )
