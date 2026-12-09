"""Natural Creation Ecology & First Organic Work Observatory DLC.

Zero forced clicks needed: citizens live through real Hong Kong housing, culture, weather,
finance, transport, street events, and relationships -> organically accumulate sparks ->
incubate -> draft -> publish authentic full-text works saved to `data/works/NAT-xxxx.md`.
"""

from __future__ import annotations

import json
import time
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

from kernel.entities import Agent, Memory
from kernel.world import World

PACK_ID = "natural_creation"
WORKS_DIR = Path(__file__).resolve().parents[2] / "data" / "works"

MOTIF_BY_KIND = {
    "culture_visit": "文化光影",
    "hk_daily_moment": "維港煙火",
    "mirofish_event": "城市變局",
    "gta_incident": "街頭偶遇",
    "housing": "居所燈火",
    "weather": "風雨香江",
    "friendship": "人海相逢",
    "police_ticket": "街頭教訓",
    "emergency": "守望瞬間",
    "gov_policy": "民生百態",
}


def _short_name(full: str) -> str:
    return full.split("(")[0].split("（")[0].strip() or full


def _strip_leading_emoji(text: str) -> str:
    # Keep clean Chinese/ASCII prose without leading HUD icon characters
    parts = text.split(" ", 1)
    return parts[1].strip() if len(parts) == 2 and ord(parts[0][0]) > 0x2000 else text.strip()


def _creative_state(agent: Agent) -> dict[str, Any]:
    return agent.component(
        PACK_ID,
        {
            "stage": "dormant",  # dormant | sparked | incubating | drafting | published
            "progress": 0.0,
            "form_id": "",
            "form_name": "",
            "form_icon": "✍️",
            "sparks": [],
            "works_published": 0,
            "started_day": None,
            "started_time": None,
            "read_work_ids": [],
        },
    )


def _pick_natural_form(world: World, agent: Agent, forms: list[dict[str, Any]]) -> dict[str, Any]:
    talents = agent.ext.get("citizen_identity", {}).get("hidden_profile", {}).get("talents", {})
    if not forms:
        return {"id": "hk_short_story", "name": "香港都市短篇小說", "talent_key": "writing", "icon": "📖", "title_templates": ["《{district}的{motif}》"]}

    weights: list[tuple[dict[str, Any], float]] = []
    for f in forms:
        t_key = f.get("talent_key", "writing")
        score = float(talents.get(t_key, {}).get("value", 50))
        role_bonus = 18.0 if (agent.role == "creator" and t_key in ("writing", "music", "art")) else 0.0
        weights.append((f, max(10.0, score + role_bonus)))
    return world.rng.weighted_pick(weights)


def _detect_fast_local_llm(world: World, cache: dict[str, Any]) -> tuple[str, str, str] | None:
    """Fast non-blocking probe (cached 60s) so offline simulation NEVER stalls."""
    now = time.monotonic()
    if now - cache.get("checked_at", 0.0) < 60.0:
        return cache.get("target")
    cache["checked_at"] = now
    cache["target"] = None

    ai_ext = world.world_ext.get("ai_department", {})
    ollama_url = ai_ext.get("ollama_url", "http://127.0.0.1:11434").rstrip("/")
    lm_url = ai_ext.get("lm_studio_url", "http://127.0.0.1:1234").rstrip("/")

    for prov, url, key in (
        ("ollama", f"{ollama_url}/api/tags", "models"),
        ("lm_studio", f"{lm_url}/v1/models", "data"),
    ):
        try:
            req = urllib.request.Request(url, method="GET")
            with urllib.request.urlopen(req, timeout=0.6) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            items = data.get(key, [])
            if items:
                mdl = items[0].get("name") if prov == "ollama" else items[0].get("id")
                if mdl:
                    cache["target"] = (prov, ollama_url if prov == "ollama" else lm_url, str(mdl))
                    return cache["target"]
        except Exception:
            continue
    return None


def _try_llm_natural_work(
    target: tuple[str, str, str],
    title: str,
    form: dict[str, Any],
    agent: Agent,
    context: dict[str, Any],
    sparks: list[dict[str, Any]],
) -> str | None:
    prov, base_url, model = target
    spark_lines = "\n".join(f"- [Day {s['day']} {s['time']} · {s['district']}] {s['text']}" for s in sparks[-8:])
    rel_line = "、".join(f"{r['relation']} {r['target_name']}" for r in context["relations"][:4]) or "獨自在港打拼"
    prompt = (
        f"你是生活在 2026 年真實香港的市民 {agent.name}（{context['age']}歲，{context['occupation']}，住在{context['estate_name']} {context['sqft']}呎單位）。\n"
        f"你剛剛經歷了以下真實香港生活片段，內心湧起自然創作衝動，請以「{form['name']}」形式寫出完整作品，題為 {title}。\n"
        f"【城市當下背景】Day {context['day']} {context['weekday']} {context['time']}｜天氣：{context['weather']}｜恒指：{context['hsi']}｜樓價CCL：{context['ccl']}\n"
        f"【你身邊真實的人】{rel_line}\n"
        f"【催生這份作品的真實香港記憶】\n{spark_lines}\n\n"
        f"要求：繁體中文（可自然夾雜少許地道香港口語），600–900字，結構完整，真實融入上述記憶、地點與人物，絕不要提及 AI 或模擬器。"
    )
    try:
        if prov == "ollama":
            payload = json.dumps({"model": model, "prompt": prompt, "stream": False}).encode("utf-8")
            req = urllib.request.Request(f"{base_url}/api/generate", data=payload, headers={"Content-Type": "application/json"}, method="POST")
            with urllib.request.urlopen(req, timeout=45) as resp:
                txt = str(json.loads(resp.read().decode("utf-8")).get("response", "")).strip()
            return txt if len(txt) > 120 else None
        payload = json.dumps({"model": model, "messages": [{"role": "user", "content": prompt}], "temperature": 0.85}).encode("utf-8")
        req = urllib.request.Request(f"{base_url}/v1/chat/completions", data=payload, headers={"Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=45) as resp:
            txt = str(json.loads(resp.read().decode("utf-8"))["choices"][0]["message"]["content"]).strip()
        return txt if len(txt) > 120 else None
    except Exception:
        return None


def _compose_organic_hk_work(
    world: World,
    agent: Agent,
    form: dict[str, Any],
    sparks: list[dict[str, Any]],
) -> tuple[str, str, dict[str, Any]]:
    """Compose a richly woven, authentic Traditional Chinese Hong Kong natural work from real lived state."""
    hkid = agent.ext.get("citizen_identity", {}).get("public_hkid", {})
    rels = agent.ext.get("citizen_identity", {}).get("hidden_profile", {}).get("relationships", [])
    housing = agent.ext.get("hk_housing", {})
    culture = agent.ext.get("hk_daily_culture", {})
    finance = world.world_ext.get("hk_finance", {})
    weather = world.world_ext.get("hk_weather", {})
    housing_global = world.world_ext.get("hk_housing", {})

    loc_name = _short_name(world.locations.get(agent.location_id, {}).get("name", "維港兩岸"))
    estate_name = housing.get("estate_name", "港島舊樓")
    estate_short = _short_name(estate_name)
    sqft = housing.get("sqft", 320)
    monthly_hkd = housing.get("monthly_hkd", 9500)
    tenure = housing.get("tenure", "租客")
    atmosphere = housing.get("atmosphere", "窗外是港九交錯的燈火與未停過的車聲。")
    visited = culture.get("visited_landmarks", [])
    venue = visited[-1] if visited else "香港中央圖書館"

    # Pick dominant real motif from citizen's actual sparks
    top_spark = max(sparks, key=lambda s: s.get("weight", 1.0)) if sparks else {"kind": "hk_daily_moment", "text": "維港傍晚吹來帶著鹽味的風。", "district": loc_name, "day": world.clock.day, "time": world.clock.hhmm()}
    motif = MOTIF_BY_KIND.get(top_spark.get("kind", ""), "維港日常")

    tpl = world.rng.choice(form.get("title_templates", ["《{district}手記：{motif}》"]))
    raw_title = tpl.format(motif=motif, district=loc_name, venue=_short_name(venue), estate_short=estate_short)
    title = raw_title.strip("《》")

    context = {
        "age": hkid.get("age", 28),
        "occupation": hkid.get("occupation", agent.role),
        "hkid": hkid.get("hkid", "未登記"),
        "estate_name": estate_name,
        "estate_short": estate_short,
        "tier_label": housing.get("tier_label", "港島住宅"),
        "sqft": sqft,
        "monthly_hkd": monthly_hkd,
        "tenure": tenure,
        "venue": venue,
        "district": loc_name,
        "weather": weather.get("label", "☀️ 天晴"),
        "hsi": finance.get("hsi_index", 21480.5),
        "ccl": housing_global.get("ccl_index", 142.8),
        "day": world.clock.day,
        "weekday": world.clock.weekday,
        "time": world.clock.hhmm(),
        "relations": rels,
    }

    # Build chronological lived narrative blocks from real sparks & memories
    ordered = sparks[-7:]
    s1 = ordered[0] if len(ordered) >= 1 else top_spark
    s2 = ordered[len(ordered) // 2] if len(ordered) >= 3 else ordered[-1]
    s3 = ordered[-1]

    friend_rel = next((r for r in rels if r["relation"] in ("新結識朋友", "朋友", "同事", "同學")), None)
    family_rel = next((r for r in rels if r["relation"] in ("配偶", "母親", "父親", "老師 / 導師")), None)
    f_role = friend_rel["relation"].split("/")[0].strip() if friend_rel else ""
    fam_role = family_rel["relation"].split("/")[0].strip() if family_rel else ""
    friend_mention = f"{f_role}{friend_rel['target_name']}" if friend_rel else "同車廂裡擦肩而過的陌生街坊"
    family_mention = f"{fam_role}{family_rel['target_name']}" if family_rel else "電話另一頭掛念著我的家人"

    octo_bal = agent.ext.get("hk_finance", {}).get("octopus_hkd")
    octo_note = f"袋裡的八達通還剩 HK${octo_bal:.1f}，" if isinstance(octo_bal, (int, float)) else ""
    raw_phase = world.world_ext.get("hk_daily_culture", {}).get("current_phase", {}).get("label", "香港日常")
    phase_label = _strip_leading_emoji(raw_phase)
    weather_prose = _strip_leading_emoji(context["weather"])

    if form["id"] == "cantopop_lyrics":
        body = (
            f"# 《{title}》\n\n"
            f"> **體裁**：{form['icon']} {form['name']} ｜ **作者**：{agent.name}（{context['age']}歲，{context['occupation']}）  \n"
            f"> **誕生時刻**：Day {context['day']} {context['weekday']} {context['time']} @ {loc_name} ｜ **天氣**：{context['weather']}\n\n"
            f"### 【主歌 A｜出發】\n"
            f"清晨由{estate_short}落樓，{sqft}呎天地關上鐵閘\n"
            f"{octo_note}嘟一聲走進港九的人潮與車海\n"
            f"記得 Day {s1['day']} {s1['time']}，在{s1['district']}遇見那一刻：\n"
            f"「{s1['text']}」\n\n"
            f"### 【副歌｜維港回音】\n"
            f"如果這座城從未停下腳步\n"
            f"叮叮聲、過海浪花與霓虹一樣急促\n"
            f"請記住我們在{loc_name}抬頭看過的天空\n"
            f"與{friend_mention}笑談過一杯凍檸茶的溫度\n"
            f"即使恒指在 {context['hsi']} 點起伏、月租 HK${monthly_hkd:,} 壓在肩頭\n"
            f"香港的燈火裡，仍有我們親手寫下的音符\n\n"
            f"### 【主歌 B｜沉澱】\n"
            f"走過{_short_name(venue)}，翻開這城未說完的章節\n"
            f"腦海閃回 Day {s2['day']} {s2['time']}——{s2['text']}\n"
            f"直到 Day {s3['day']} {s3['time']}，{s3['text']}\n"
            f"回去時想發條訊息給{family_mention}：今晚維港的風很溫柔。\n\n"
            f"### 【創作手記】\n"
            f"{atmosphere}趁著此刻正是「{phase_label}」，把這幾日在港九兩岸走過、聽過的真實片段押成韻腳，留作屬於 2026 香港的一首小曲。"
        )
    elif form["id"] == "hk_film_script":
        window_desc = "寬敞明亮的落地窗台" if sqft >= 600 else "狹小卻整潔的窗台"
        body = (
            f"# 《{title}》\n\n"
            f"> **體裁**：{form['icon']} {form['name']} ｜ **編劇**：{agent.name}（{context['age']}歲，{context['occupation']}）  \n"
            f"> **誕生時刻**：Day {context['day']} {context['weekday']} {context['time']} @ {loc_name} ｜ **天氣**：{context['weather']}\n\n"
            f"### 場次 01｜內景 · {estate_name}（{sqft}呎）· 晨／夜\n"
            f"鏡頭推近{window_desc}。{atmosphere}桌上放著一張八達通與一張寫滿日常開支（每月 HK${monthly_hkd:,}）的便條。\n"
            f"主角（{context['occupation']}，{context['age']}歲）望向窗外，畫外音響起 Day {s1['day']} {s1['time']} 的真實片段：\n"
            f"——「{s1['text']}」\n\n"
            f"### 場次 02｜外景 · {s2['district']} 街頭與{_short_name(venue)} · 日\n"
            f"手持攝影機穿過電車路與過海人潮。主角巧遇{friend_mention}，兩人在茶記點了凍檸茶與兩餸飯，談起今日城中熱話：\n"
            f"**{agent.name}（對白）**：「你睇，今日天文台係{weather_prose}，恒指報 {context['hsi']}，但行過街口依然見到咁多有血有肉嘅事——{s2['text']}」\n\n"
            f"### 場次 03｜外景 · {loc_name}海旁／街角 · 暮至夜\n"
            f"遠景是維港兩岸漸次亮起的燈海。Day {s3['day']} {s3['time']}，主角記下壓軸一幕：{s3['text']}\n"
            f"手機螢幕亮起，傳來{family_mention}的短訊。主角把劇本最後一頁折好收進背包，走進香港夜色。淡出。\n\n"
            f"### 【編劇後記】\n"
            f"這份分場稿沒有虛構戲劇衝突，每一個鏡頭都長在我這幾天親身行過的港九街道裡。"
        )
    else:
        # Literary Short Story / Essay / Visual Zine / Social Column
        sec1_h = "## 一、由屋企鐵閘推開的香港" if form["id"] != "hk_column" else "## 一、現場切片：屋簷與街口"
        sec2_h = f"## 二、穿過{s2['district']}與{_short_name(venue)}"
        sec3_h = f"## 三、在{loc_name}留下的城市印記"
        extra_mems = "\n".join(f"- **Day {s['day']} {s['time']}（{s['district']}）**：{s['text']}" for s in ordered[1:-1][:3])
        extra_block = f"\n在記憶的縫隙裡，還有這些同樣真實的片刻反覆浮現：\n{extra_mems}\n" if extra_mems else ""

        body = (
            f"# 《{title}》\n\n"
            f"> **體裁**：{form['icon']} {form['name']} ｜ **作者**：{agent.name}（{context['age']}歲，{context['occupation']}，居於{estate_name}）  \n"
            f"> **誕生時刻**：Day {context['day']} {context['weekday']} {context['time']} @ {loc_name} ｜ **天氣**：{context['weather']} ｜ **恒指**：{context['hsi']} ｜ **樓價CCL**：{context['ccl']}\n\n"
            f"{sec1_h}\n\n"
            f"我叫{agent.name}，今年{context['age']}歲，在香港做{context['occupation']}。每天清晨推開{estate_name}（{context['tier_label']}，{sqft}呎，{tenure}每月約 HK${monthly_hkd:,}）的大門，{atmosphere}"
            f"{octo_note}走進港九交錯的交通網，往往在最意想不到的轉角，這座城市就會遞給你一個故事的開頭。\n\n"
            f"還記得 Day {s1['day']} {s1['time']}，在{s1['district']}發生的那一幕——{s1['text']}當時並沒有打算寫下來，但那種屬於香港街頭的節奏與人情，像潮氣一樣黏在記憶裡散不去。\n\n"
            f"{sec2_h}\n\n"
            f"後來走在{s2['district']}與{_short_name(venue)}之間，這城市的另一面慢慢浮現：{s2['text']}"
            f"中途碰到{friend_mention}，我們聊起樓價指數（CCL {context['ccl']}）、茶餐廳物價，也聊起各自在這座高密度城市裡尋找喘息空間的方法。{extra_block}\n"
            f"{sec3_h}\n\n"
            f"到了 Day {s3['day']} {s3['time']}，此刻城中正是「{phase_label}」。當我再次回味「{s3['text']}」時，忽然明白為什麼香港總能孕育出那麼多頑強又溫柔的創作——因為每一程過海渡輪、每一間二樓書店、每一盞唐樓或公屋走廊的燈，都在替生活作證。\n\n"
            f"寫完最後一句，我抬頭望向{loc_name}的街景，心裡想著待會把這篇稿子第一個拿給{family_mention}看。\n\n"
            f"---\n"
            f"*（本作品由市民 {agent.name} 在模擬城市真實經歷 {len(sparks)} 個生活火花後自然醞釀完成。）*"
        )

    return title, body, context


def register(world: World, defs: dict[str, Any]) -> None:
    cfg = defs.get("forms", {})
    forms: list[dict[str, Any]] = cfg.get("forms", [])
    form_by_id = {f["id"]: f for f in forms}
    reader_reactions: list[str] = cfg.get("reader_reactions", ["寫得真好，好有香港味道！"])
    llm_probe_cache: dict[str, Any] = {}

    state: dict[str, Any] = {
        "first_natural_work": None,
        "works": [],
        "total_works": 0,
        "arts_grant_active": False,
        "stage_counts": {"dormant": len(world.agents), "sparked": 0, "incubating": 0, "drafting": 0, "published": 0},
        "active_creators": [],
        "recent_sparks": [],
        "recent_reviews": [],
    }
    world.world_ext[PACK_ID] = state

    for a in world.agents:
        _creative_state(a)

    agent_by_id = {a.id: a for a in world.agents}

    def _add_spark(agent: Agent, kind: str, text: str, weight: float = 1.0, district: str | None = None) -> None:
        st = _creative_state(agent)
        # Avoid duplicate or overlapping spark text (e.g. memory fallback duplicating an event spark)
        if any(s["text"] == text or text in s["text"] or s["text"] in text for s in st["sparks"][-8:]):
            return
        dist = _short_name(district or world.locations.get(agent.location_id, {}).get("name", "香港"))
        spark = {
            "kind": kind,
            "text": text,
            "district": dist,
            "weight": round(weight, 2),
            "day": world.clock.day,
            "time": world.clock.hhmm(),
        }
        st["sparks"].append(spark)
        st["sparks"] = st["sparks"][-14:]

        state["recent_sparks"].append({"agent_id": agent.id, "agent_name": agent.name, **spark})
        state["recent_sparks"] = state["recent_sparks"][-18:]

        # Organic stage transitions
        n_sparks = len(st["sparks"])
        if st["stage"] == "dormant" and n_sparks >= 3:
            st["stage"] = "sparked"
            st["started_day"] = world.clock.day
            st["started_time"] = world.clock.hhmm()
            world.bus.publish(
                "work.sparked",
                {"agent_id": agent.id, "agent_name": agent.name, "sparks_count": n_sparks, "day": world.clock.day, "time": world.clock.hhmm()},
            )

    def _refresh_observatory_snapshot() -> None:
        counts = {"dormant": 0, "sparked": 0, "incubating": 0, "drafting": 0, "published": 0}
        candidates = []
        for a in world.agents:
            st = _creative_state(a)
            stg = st["stage"]
            counts[stg] = counts.get(stg, 0) + 1
            if stg in ("sparked", "incubating", "drafting") or st["works_published"] > 0:
                candidates.append(
                    {
                        "agent_id": a.id,
                        "agent_name": a.name,
                        "occupation": a.ext.get("citizen_identity", {}).get("public_hkid", {}).get("occupation", a.role),
                        "stage": stg,
                        "progress": round(st["progress"], 1),
                        "form_name": st["form_name"] or "醞釀體裁中",
                        "form_icon": st["form_icon"],
                        "sparks_count": len(st["sparks"]),
                        "latest_spark": st["sparks"][-1]["text"] if st["sparks"] else "",
                        "works_published": st["works_published"],
                        "location_id": a.location_id,
                    }
                )
        stage_rank = {"drafting": 3, "incubating": 2, "sparked": 1, "published": 0}
        candidates.sort(key=lambda c: (stage_rank.get(c["stage"], 0), c["progress"], c["sparks_count"]), reverse=True)
        state["stage_counts"] = counts
        state["active_creators"] = candidates[:10]

    def _publish_natural_work(agent: Agent, st: dict[str, Any]) -> dict[str, Any]:
        form = form_by_id.get(st["form_id"]) or _pick_natural_form(world, agent, forms)
        title, fallback_body, context = _compose_organic_hk_work(world, agent, form, st["sparks"])

        # Optional local LLM enrichment if already running locally (never slows offline mode!)
        llm_target = _detect_fast_local_llm(world, llm_probe_cache)
        used_llm = False
        body = fallback_body
        engine_label = "香港真實記憶有機敘事合成"
        if llm_target is not None:
            llm_text = _try_llm_natural_work(llm_target, title, form, agent, context, st["sparks"])
            if llm_text:
                body = llm_text
                used_llm = True
                engine_label = f"本地 LLM ({llm_target[0]} / {llm_target[2]})"

        WORKS_DIR.mkdir(parents=True, exist_ok=True)
        work_num = state.get("total_works", 0) + 1
        work_id = f"NAT-{work_num:04d}"
        file_path = WORKS_DIR / f"{work_id}.md"
        is_first = state["first_natural_work"] is None

        frontmatter = (
            f"---\n"
            f"id: {work_id}\n"
            f"title: \"{title.replace('\"', '')}\"\n"
            f"form: \"{form['name']}\"\n"
            f"author_id: {agent.id}\n"
            f"author_name: {agent.name}\n"
            f"author_occupation: \"{context['occupation']}\"\n"
            f"estate: \"{context['estate_name']}\"\n"
            f"district: \"{context['district']}\"\n"
            f"is_first_natural_work: {str(is_first).lower()}\n"
            f"used_llm: {str(used_llm).lower()}\n"
            f"sim_day: {world.clock.day}\n"
            f"sim_time: \"{world.clock.hhmm()}\"\n"
            f"sim_tick: {world.clock.tick_count}\n"
            f"sparks_count: {len(st['sparks'])}\n"
            f"created_at: \"{datetime.now().isoformat(timespec='seconds')}\"\n"
            f"---\n\n"
        )
        file_path.write_text(frontmatter + body + "\n", encoding="utf-8")

        talents = agent.ext.get("citizen_identity", {}).get("hidden_profile", {}).get("talents", {})
        t_val = int(talents.get(form.get("talent_key", "writing"), {}).get("value", 65))
        depth = int(agent.ext.get("hk_daily_culture", {}).get("cultural_depth", 30))
        quality = min(99, max(58, int(45 + t_val * 0.32 + depth * 0.22 + min(15, len(st["sparks"]) * 1.6))))

        record = {
            "id": work_id,
            "is_first": is_first,
            "title": title,
            "form_id": form["id"],
            "form_name": form["name"],
            "form_icon": form["icon"],
            "author_id": agent.id,
            "author_name": agent.name,
            "author_occupation": context["occupation"],
            "author_age": context["age"],
            "author_estate": context["estate_name"],
            "district": context["district"],
            "venue": context["venue"],
            "weather": context["weather"],
            "hsi_at_birth": context["hsi"],
            "ccl_at_birth": context["ccl"],
            "quality": quality,
            "used_llm": used_llm,
            "engine": engine_label,
            "path": str(file_path),
            "day": world.clock.day,
            "weekday": world.clock.weekday,
            "time": world.clock.hhmm(),
            "tick": world.clock.tick_count,
            "started_day": st["started_day"] or 1,
            "started_time": st["started_time"] or "07:00",
            "sparks": list(st["sparks"]),
            "excerpt": body[:420],
            "full_text": body,
            "reader_reviews": [],
            "readers_count": 0,
        }

        state["works"].append(record)
        state["total_works"] = state.get("total_works", 0) + 1
        if len(state["works"]) > 25:
            state["works"] = state["works"][-25:]
        if is_first:
            state["first_natural_work"] = record

        # Award natural royalties in AC if economy_basic enabled
        eco = agent.ext.get("economy_basic")
        if eco:
            royalty = quality * 18
            eco["ac"] += royalty
            eco["earned"] += royalty
            if "economy_basic" in world.world_ext:
                world.world_ext["economy_basic"]["gdp_ac"] += royalty
                world.world_ext["economy_basic"]["transactions"] += 1

        # Reset citizen for next organic creative cycle
        st["works_published"] += 1
        st["stage"] = "published"
        st["progress"] = 100.0
        st["sparks"] = st["sparks"][-2:]  # Keep lingering afterglow

        gta = agent.ext.get("npc_gta_ai")
        if gta:
            gta["mood"] = "Fulfilled"
            gta["last_chatter"] = f"我終於自然寫完了《{title}》！把這些日子在香港的感受都留住了。"

        agent.memories.append(
            Memory(
                kind="natural_work",
                text=f"歷經真實香港生活醞釀，自然完成了{form['name']}《{title}》（品質 {quality}/100）。",
                importance=1.0,
                day=world.clock.day,
                time=world.clock.hhmm(),
            )
        )

        pub_payload = {k: v for k, v in record.items() if k not in ("full_text", "sparks")}
        world.bus.publish("work.naturally_created", pub_payload)
        _refresh_observatory_snapshot()
        return record

    # --- Subscribe to authentic Hong Kong life events across all DLCs ---
    def on_culture_visit(ev: dict[str, Any]) -> None:
        a = agent_by_id.get(ev.get("agent_id", ""))
        if a:
            exp = ev["experience"]
            text = exp if exp.startswith("在") or exp.startswith("走進") or exp.startswith("沿") else f"到訪{ev['landmark_name']}，{exp}"
            _add_spark(a, "culture_visit", text, weight=1.45, district=ev.get("landmark_name"))

    def on_city_moment(ev: dict[str, Any]) -> None:
        for aid in ev.get("participants", []):
            a = agent_by_id.get(aid)
            if a:
                _add_spark(a, "hk_daily_moment", ev["memory"], weight=1.25)

    def on_gta_incident(ev: dict[str, Any]) -> None:
        for w_entry in ev.get("witnesses", []):
            a = agent_by_id.get(w_entry.get("agent_id", ""))
            if a:
                _add_spark(a, "gta_incident", f"目擊「{ev['title']}」，我忍不住說：「{w_entry['line']}」", weight=1.3, district=ev.get("location_name"))

    def on_mirofish(ev: dict[str, Any]) -> None:
        for a in world.agents:
            if a.location_id == ev.get("location_id") and world.rng.random() < 0.45:
                _add_spark(a, "mirofish_event", f"見證城市大事件「{ev['title']}」（{ev.get('impact', '')}）", weight=1.5, district=ev.get("location_name"))

    def on_weather(ev: dict[str, Any]) -> None:
        if ev.get("code") in ("T8", "BLACK_RAIN", "T3", "SHOWER"):
            sample = world.agents[::5]
            for a in sample:
                _add_spark(a, "weather", f"香港天文台掛起 {ev['label']}（{ev['signal']}），維港風雲變色。", weight=1.2)

    def on_housing_settlement(ev: dict[str, Any]) -> None:
        for a in world.agents:
            h = a.ext.get("hk_housing")
            if h and (h["tier"] == "bhu" or world.rng.random() < 0.16):
                _add_spark(a, "housing", f"夜返{h['estate_name']}（{h['sqft']}呎，月租 HK${h['monthly_hkd']:,}），{h['atmosphere']}", weight=1.35)

    def on_relationship(ev: dict[str, Any]) -> None:
        for key, other_key in (("agent_id", "other_name"), ("other_id", "agent_name")):
            a = agent_by_id.get(ev.get(key, ""))
            if a:
                _add_spark(a, "friendship", f"在香港街頭結識了新朋友 {ev.get(other_key, '')}，聊起彼此近況。", weight=1.1)

    def on_policy(ev: dict[str, Any]) -> None:
        if ev.get("policy_id") == "arts_grant":
            state["arts_grant_active"] = bool(ev.get("enabled", False))
        for a in world.agents[::7]:
            status_txt = "推出" if ev.get("enabled") else "調整"
            _add_spark(a, "gov_policy", f"政府{status_txt}「{ev['title']}」，街坊議論紛紛。", weight=1.05)

    def on_police_ticket(ev: dict[str, Any]) -> None:
        target = ev.get("target", "")
        for a in world.agents:
            if target.startswith(a.name):
                _add_spark(a, "police_ticket", f"被{ev['officer']}因「{ev['law']}」罰款 {ev['fine_ac']} AC，寫進難忘教訓。", weight=1.15)
                break

    world.bus.subscribe("culture.landmark_visited", on_culture_visit)
    world.bus.subscribe("culture.city_moment", on_city_moment)
    world.bus.subscribe("gta.incident", on_gta_incident)
    world.bus.subscribe("mirofish.event_triggered", on_mirofish)
    world.bus.subscribe("weather.changed", on_weather)
    world.bus.subscribe("housing.daily_settlement", on_housing_settlement)
    world.bus.subscribe("relationship.formed", on_relationship)
    world.bus.subscribe("gov.policy_enacted", on_policy)
    world.bus.subscribe("police.ticket_issued", on_police_ticket)

    # Organic citizen action: when in incubating/drafting stage, citizens naturally feel the pull to create!
    def provide_creative_actions(w: World, agent: Agent) -> list[tuple[str, float, dict[str, Any]]]:
        st = _creative_state(agent)
        if st["stage"] not in ("incubating", "drafting"):
            return []
        life = agent.ext.get("core_life", {})
        if len(life.get("route", [])) >= 2:
            return []
        weight = 0.85 if st["stage"] == "drafting" else 0.42
        if agent.role == "creator":
            weight += 0.35
        return [("create_work", weight, {"location_id": agent.location_id})]

    def exec_create_work(w: World, agent: Agent, _action: str, _meta: dict[str, Any]) -> None:
        st = _creative_state(agent)
        if st["stage"] == "incubating" and len({s["kind"] for s in st["sparks"]}) >= 2:
            st["stage"] = "drafting"
        if st["stage"] != "drafting":
            return
        talents = agent.ext.get("citizen_identity", {}).get("hidden_profile", {}).get("talents", {})
        form = form_by_id.get(st["form_id"], {})
        t_val = float(talents.get(form.get("talent_key", "writing"), {}).get("value", 55))
        grant_mult = 1.35 if state["arts_grant_active"] else 1.0
        gain = (2.6 + (t_val / 100.0) * 3.2 + agent.traits.get("creativity", 0.5) * 2.4) * grant_mult
        st["progress"] = min(100.0, round(st["progress"] + gain, 1))
        if st["progress"] >= 100.0 and w.clock.tick_count >= 52:
            _publish_natural_work(agent, st)

    def tick_natural_creation() -> None:
        for a in world.agents:
            st = _creative_state(a)
            # Re-open creative cycle later if citizen already published and gathers fresh sparks
            if st["stage"] == "published" and len(st["sparks"]) >= 6:
                st["stage"] = "sparked"
                st["progress"] = 0.0
                st["started_day"] = world.clock.day
                st["started_time"] = world.clock.hhmm()

            # Subtle organic spark from real lived Hong Kong memories even if other DLCs are toggled off
            if len(a.memories) > len(st["sparks"]) and world.rng.random() < 0.05:
                latest_mem = a.memories[-1]
                _add_spark(a, latest_mem.kind, latest_mem.text, weight=0.95)

            n_sparks = len(st["sparks"])
            distinct_kinds = len({s["kind"] for s in st["sparks"]})
            insp = a.ext.get("npc_gta_ai", {}).get("inspiration", 25)
            depth = a.ext.get("hk_daily_culture", {}).get("cultural_depth", 20)
            talents = a.ext.get("citizen_identity", {}).get("hidden_profile", {}).get("talents", {})
            best_talent = max((t["value"] for t in talents.values()), default=60)

            if st["stage"] == "sparked" and n_sparks >= 4 and distinct_kinds >= 2 and (insp >= 46 or depth >= 28 or best_talent >= 80):
                form = _pick_natural_form(world, a, forms)
                st["stage"] = "incubating"
                st["form_id"] = form["id"]
                st["form_name"] = form["name"]
                st["form_icon"] = form["icon"]
                st["progress"] = max(st["progress"], 10.0)

            elif st["stage"] == "incubating":
                # Natural quiet reflection & note-taking while living through a real Hong Kong day
                if (n_sparks >= 6 and distinct_kinds >= 3) or st["progress"] >= 32.0:
                    st["stage"] = "drafting"
                elif world.rng.random() < 0.18:
                    st["progress"] = round(min(34.0, st["progress"] + 2.5 + a.traits.get("creativity", 0.5) * 2.5), 1)

            elif st["stage"] == "drafting":
                # Evening desk reflection or writing/cultural moments gradually mature the draft
                if a.action in ("write", "visit_culture") or (world.clock.minute_of_day >= 21 * 60 and world.rng.random() < 0.45):
                    grant_mult = 1.35 if state["arts_grant_active"] else 1.0
                    step_gain = (1.1 + a.traits.get("creativity", 0.5) * 1.6) * grant_mult
                    st["progress"] = min(100.0, round(st["progress"] + step_gain, 1))
                    # Require at least half a real Hong Kong day (52 ticks = 13h, into evening 20:00+ Symphony of Lights!) before completing a full work
                    if st["progress"] >= 100.0 and world.clock.tick_count >= 52:
                        _publish_natural_work(a, st)

        # Cultural ripple: citizens naturally discover & review published works!
        if state["works"] and world.rng.random() < 0.35:
            work = state["works"][-1]
            potential_readers = [
                a
                for a in world.agents
                if a.id != work["author_id"] and work["id"] not in _creative_state(a)["read_work_ids"]
            ]
            if potential_readers:
                reader = world.rng.choice(potential_readers)
                rst = _creative_state(reader)
                rst["read_work_ids"].append(work["id"])
                tpl = world.rng.choice(reader_reactions)
                comment = tpl.format(
                    district=work["district"],
                    author=work["author_name"],
                    venue=_short_name(work["venue"]),
                )
                review = {
                    "work_id": work["id"],
                    "work_title": work["title"],
                    "reader_id": reader.id,
                    "reader_name": reader.name,
                    "reader_occupation": reader.ext.get("citizen_identity", {}).get("public_hkid", {}).get("occupation", reader.role),
                    "comment": comment,
                    "day": world.clock.day,
                    "time": world.clock.hhmm(),
                }
                work["readers_count"] += 1
                work["reader_reviews"].append(review)
                work["reader_reviews"] = work["reader_reviews"][-8:]
                state["recent_reviews"].append(review)
                state["recent_reviews"] = state["recent_reviews"][-12:]
                reader.memories.append(
                    Memory(
                        kind="read_work",
                        text=f"讀了本城市民{work['author_name']}自然創作的《{work['title']}》，深有感觸：「{comment}」",
                        importance=0.65,
                        day=world.clock.day,
                        time=world.clock.hhmm(),
                    )
                )
                world.bus.publish("work.reader_reviewed", review)

        _refresh_observatory_snapshot()

    def observe_until_natural_work(max_ticks: int = 240, target_count: int | None = None) -> dict[str, Any]:
        """Run the city naturally tick-by-tick until the first (or next) organic work emerges."""
        start_tick = world.clock.tick_count
        goal = target_count if target_count is not None else max(1, state["total_works"] + (0 if state["first_natural_work"] is None else 1))
        milestones: list[dict[str, Any]] = []
        last_max_stage = "dormant"
        stage_order = {"dormant": 0, "sparked": 1, "incubating": 2, "drafting": 3, "published": 4}

        steps_run = 0
        while steps_run < max(1, min(600, max_ticks)) and state["total_works"] < goal:
            world.step()
            steps_run += 1
            for stg in ("drafting", "incubating", "sparked"):
                if state["stage_counts"].get(stg, 0) > 0 and stage_order[stg] > stage_order[last_max_stage]:
                    last_max_stage = stg
                    lead = state["active_creators"][0] if state["active_creators"] else None
                    milestones.append(
                        {
                            "tick": world.clock.tick_count,
                            "day": world.clock.day,
                            "time": world.clock.hhmm(),
                            "stage": stg,
                            "leader": lead["agent_name"] if lead else "",
                            "form": lead["form_name"] if lead else "",
                        }
                    )
                    break

        produced = state["total_works"] >= goal
        latest_work = state["works"][-1] if state["works"] else None
        return {
            "ok": True,
            "produced": produced,
            "ticks_elapsed": world.clock.tick_count - start_tick,
            "current_clock": world.clock.to_dict(),
            "milestones": milestones,
            "first_natural_work": state["first_natural_work"],
            "latest_work": latest_work,
            "total_works": state["total_works"],
        }

    world.register_action_provider(provide_creative_actions)
    world.register_action_executor("create_work", exec_create_work)
    world.scheduler.add("natural_creation.step", tick_natural_creation, priority=64)
    state["_actions"] = {
        "observe_until_natural_work": observe_until_natural_work,
        "get_work": lambda wid: next((w for w in state["works"] if w["id"] == wid), None),
    }
    _refresh_observatory_snapshot()
