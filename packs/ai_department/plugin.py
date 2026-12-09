"""AI Department DLC: Local LLM (Ollama / LM Studio / optional xAI Grok) Book Writer.

Zero third-party HTTP library needed — uses Python stdlib `urllib.request`.
"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from datetime import datetime
from pathlib import Path
from typing import Any

from kernel.entities import Agent, Memory
from kernel.world import World

PACK_ID = "ai_department"
BOOKS_DIR = Path(__file__).resolve().parents[2] / "data" / "books"


def _http_json(url: str, payload: dict[str, Any] | None = None, headers: dict[str, str] | None = None, timeout: int = 10) -> dict[str, Any]:
    req_headers = {"Content-Type": "application/json", **(headers or {})}
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=req_headers, method="POST" if data is not None else "GET")
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def detect_local_models(ollama_url: str = "http://127.0.0.1:11434", lm_studio_url: str = "http://127.0.0.1:1234") -> dict[str, Any]:
    result: dict[str, Any] = {
        "ollama": {"online": False, "url": ollama_url, "models": []},
        "lm_studio": {"online": False, "url": lm_studio_url, "models": []},
        "grok_api": {"configured": bool(os.getenv("XAI_API_KEY", "").strip())},
    }
    try:
        data = _http_json(f"{ollama_url.rstrip('/')}/api/tags", timeout=2)
        result["ollama"]["online"] = True
        result["ollama"]["models"] = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
    except Exception:
        pass
    try:
        data = _http_json(f"{lm_studio_url.rstrip('/')}/v1/models", timeout=2)
        result["lm_studio"]["online"] = True
        result["lm_studio"]["models"] = [m.get("id", "") for m in data.get("data", []) if m.get("id")]
    except Exception:
        pass
    return result


def build_book_prompt(world: World, agent: Agent, genre: str = "香港都市微小說") -> str:
    loc = world.locations.get(agent.location_id, {"name": agent.location_id})
    gta = agent.ext.get("npc_gta_ai", {})
    eco = agent.ext.get("economy_basic", {})
    memories = [f"- [Day {m.day} {m.time}] {m.text}" for m in agent.memories[-8:]]
    mem_block = "\n".join(memories) if memories else "- 今天剛開始在香港島觀察城市街景與人群。"

    return (
        f"你是人工文明模擬器 Agent World 裡的一位真實市民，請用「第一人稱」與繁體中文寫一篇約 300–500 字的《{genre}》第一章。\n"
        f"【市民身份】\n"
        f"- 姓名：{agent.name}（職業：{agent.role}）\n"
        f"- 當前地點：{loc['name']}（遊戲時間：Day {world.clock.day} {world.clock.weekday} {world.clock.hhmm()}）\n"
        f"- 性格數值：創意 {int(agent.traits.get('creativity', 0.5)*100)} / 情商 {int(agent.traits.get('eq', 0.5)*100)} / 社交 {int(agent.traits.get('sociability', 0.5)*100)}\n"
        f"- 情緒與靈感：{gta.get('mood', 'Calm')}（靈感值 {gta.get('inspiration', 30)}/100）\n"
        f"- 資產餘額：{eco.get('ac', '未啟用')} AC\n"
        f"【你最近在城市裡親身經歷的真實記憶】\n"
        f"{mem_block}\n\n"
        f"請根據以上真實記憶自然寫出書名（第一行用 # 書名）與正文，不要提自己是 AI。"
    )


def _offline_fallback_book(agent: Agent, prompt_memories: list[Memory], reason: str) -> tuple[str, str]:
    title = f"{agent.name} 的港島見聞錄（離線草稿）"
    mem_lines = "\n".join(f"> Day {m.day} {m.time}：{m.text}" for m in prompt_memories[-5:]) or "> 維港的風從堅尼地城吹向中環，城市正緩緩甦醒。"
    body = (
        f"# {title}\n\n"
        f"*(註：目前未偵測到運行中的本地 LLM，原因：`{reason}`。系統已先用市民真實記憶整理成草稿，開啟 Ollama 或 LM Studio 後可一鍵生成完整小說！)*\n\n"
        f"## 第一章：街頭與軌跡\n\n"
        f"我是 {agent.name}，一名生活在香港島的 {agent.role}。這幾天在城市裡穿梭，以下是我最難忘的片段：\n\n"
        f"{mem_lines}\n\n"
        f"當港島線列車再次駛離月台，我知道這座城市的下一個故事才剛剛開始。\n"
    )
    return title, body


def register(world: World, defs: dict[str, Any]) -> None:
    cfg = defs.get("providers", {})
    state: dict[str, Any] = {
        "ollama_url": cfg.get("ollama_url", "http://127.0.0.1:11434"),
        "lm_studio_url": cfg.get("lm_studio_url", "http://127.0.0.1:1234"),
        "default_provider": cfg.get("default_provider", "ollama"),
        "default_model": cfg.get("default_model", "qwen2.5:7b"),
        "llm_books": [],
    }
    world.world_ext[PACK_ID] = state

    def write_book(
        agent_id: str | None = None,
        provider: str | None = None,
        model: str | None = None,
        genre: str = "香港都市微小說",
    ) -> dict[str, Any]:
        # Pick requested agent or the citizen with highest inspiration
        agent = next((a for a in world.agents if a.id == agent_id), None)
        if agent is None and world.agents:
            agent = max(
                world.agents,
                key=lambda a: (a.ext.get("npc_gta_ai", {}).get("inspiration", 0), len(a.memories)),
            )
        if agent is None:
            return {"ok": False, "error": "目前沒有市民可寫書"}

        prov = (provider or state["default_provider"]).lower()
        mdl = (model or state["default_model"]).strip()
        prompt = build_book_prompt(world, agent, genre=genre)

        used_llm = False
        error_note = ""
        raw_text = ""

        try:
            if prov == "ollama":
                resp = _http_json(
                    f"{state['ollama_url'].rstrip('/')}/api/generate",
                    payload={"model": mdl, "prompt": prompt, "stream": False},
                    timeout=int(cfg.get("timeout_sec", 60)),
                )
                raw_text = str(resp.get("response", "")).strip()
                used_llm = bool(raw_text)
            elif prov in ("lm_studio", "grok"):
                if prov == "grok":
                    api_key = os.getenv("XAI_API_KEY", "").strip()
                    if not api_key:
                        raise RuntimeError("未設定環境變數 XAI_API_KEY")
                    url = "https://api.x.ai/v1/chat/completions"
                    headers = {"Authorization": f"Bearer {api_key}"}
                else:
                    url = f"{state['lm_studio_url'].rstrip('/')}/v1/chat/completions"
                    headers = {}
                resp = _http_json(
                    url,
                    payload={
                        "model": mdl,
                        "messages": [{"role": "user", "content": prompt}],
                        "temperature": 0.85,
                    },
                    headers=headers,
                    timeout=int(cfg.get("timeout_sec", 60)),
                )
                raw_text = resp["choices"][0]["message"]["content"].strip()
                used_llm = bool(raw_text)
            else:
                raise RuntimeError(f"不支援的模型供應商: {prov}")
        except Exception as exc:
            error_note = str(exc)

        if used_llm:
            first_line = raw_text.splitlines()[0].lstrip("# ").strip()
            title = first_line[:60] if first_line else f"{agent.name} 的城市創作"
            content = raw_text
        else:
            title, content = _offline_fallback_book(agent, agent.memories, error_note or "未連線")

        BOOKS_DIR.mkdir(parents=True, exist_ok=True)
        book_id = f"LLM-BK-{len(state['llm_books']) + 1:04d}"
        file_path = BOOKS_DIR / f"{book_id}.md"
        frontmatter = (
            f"---\n"
            f"id: {book_id}\n"
            f"title: \"{title.replace('\"', '')}\"\n"
            f"author_id: {agent.id}\n"
            f"author_name: {agent.name}\n"
            f"provider: {prov}\n"
            f"model: {mdl}\n"
            f"used_llm: {str(used_llm).lower()}\n"
            f"created_at: \"{datetime.now().isoformat(timespec='seconds')}\"\n"
            f"---\n\n"
        )
        file_path.write_text(frontmatter + content + "\n", encoding="utf-8")

        record = {
            "id": book_id,
            "title": title,
            "author_id": agent.id,
            "author_name": agent.name,
            "provider": prov,
            "model": mdl,
            "used_llm": used_llm,
            "error_note": error_note,
            "path": str(file_path),
            "excerpt": content[:600],
            "full_text": content,
            "day": world.clock.day,
            "time": world.clock.hhmm(),
        }
        state["llm_books"].append(record)
        agent.memories.append(
            Memory(
                kind="llm_book",
                text=f"完成了小說《{title}》（{'本地 LLM 生成' if used_llm else '離線記憶草稿'}）。",
                importance=0.95,
                day=world.clock.day,
                time=world.clock.hhmm(),
            )
        )
        world.bus.publish("book.llm_written", {k: v for k, v in record.items() if k != "full_text"})
        return {"ok": True, "book": record}

    state["_actions"] = {
        "detect_models": lambda: detect_local_models(state["ollama_url"], state["lm_studio_url"]),
        "write_book": write_book,
    }
