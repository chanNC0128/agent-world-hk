"""Citizen Smartphone DLC: Clock, Calendar, Contacts/Chat App & Call Black Taxi App."""

from __future__ import annotations

from typing import Any

from kernel.entities import Agent, Memory
from kernel.world import World

PACK_ID = "citizen_phone"

AUTO_REPLIES = (
    "收到！我現在正好在港島這邊，遲點見！",
    "哈哈真巧，我剛剛也在想找你喝杯凍檸茶！",
    "好的沒問題，我處理完手頭上的事就過去。",
    "剛才街上超熱鬧的，等下見面慢慢跟你說！",
)


def _phone(agent: Agent) -> dict[str, Any]:
    return agent.component(
        PACK_ID,
        {
            "battery": 94,
            "messages": [],
            "active_ride": None,
        },
    )


def register(world: World, defs: dict[str, Any]) -> None:
    for agent in world.agents:
        _phone(agent)

    agent_by_id = {a.id: a for a in world.agents}

    def get_phone_view(agent_id: str) -> dict[str, Any]:
        agent = agent_by_id.get(agent_id) or (world.agents[0] if world.agents else None)
        if not agent:
            return {"ok": False, "error": "沒有市民"}
        ph = _phone(agent)
        life = agent.ext.get("core_life", {})
        friends = set(life.get("friends", []))

        # Calendar entries (default daily schedule + today's lived memories)
        schedule_map = {
            "student": [{"time": "08:30–12:30", "title": "香港大學晨課"}],
            "worker": [{"time": "09:00–18:00", "title": "中環核心區辦公"}],
            "creator": [{"time": "10:00–17:00", "title": "灣仔創意工作室寫作"}],
            "commuter": [{"time": "09:00–17:30", "title": "港島跨區通勤"}],
        }
        calendar_items = list(schedule_map.get(agent.role, []))
        for m in agent.memories[-6:]:
            calendar_items.append({"time": f"Day {m.day} {m.time}", "title": m.text})

        contacts = []
        for other in world.agents[:16]:
            if other.id == agent.id:
                continue
            contacts.append(
                {
                    "id": other.id,
                    "name": other.name,
                    "role": other.role,
                    "is_friend": other.id in friends,
                    "location_id": other.location_id,
                }
            )

        # Available black taxis for the Ride-Hail App
        taxi_ext = world.world_ext.get("hk_taxi", {})
        black_taxis = [
            {"id": t["id"], "label": t["label"], "status": t["status"], "fare_ac": t["fare_base_ac"]}
            for t in taxi_ext.get("taxis", [])
            if t["taxi_type"] == "black"
        ]
        road_nodes = world.world_ext.get("core_life", {}).get("road_nodes", [])
        octopus = agent.ext.get("hk_finance", {})
        headlines = world.world_ext.get("hk_media", {}).get("headlines", [])[-5:]

        return {
            "ok": True,
            "clock": world.clock.to_dict(),
            "owner": {"id": agent.id, "name": agent.name, "role": agent.role, "location_id": agent.location_id},
            "battery": ph["battery"],
            "calendar": calendar_items,
            "contacts": contacts,
            "messages": ph["messages"][-20:],
            "active_ride": ph["active_ride"],
            "black_taxis": black_taxis,
            "destinations": [{"id": n["id"], "name": n["name"]} for n in road_nodes],
            "octopus": octopus,
            "headlines": headlines,
        }

    def send_message(sender_id: str, receiver_id: str, text: str) -> dict[str, Any]:
        sender = agent_by_id.get(sender_id)
        receiver = agent_by_id.get(receiver_id)
        if not sender or not receiver:
            return {"ok": False, "error": "找不到聯絡人"}
        clean = text.strip() or "嗨，最近過得怎樣？"
        s_ph = _phone(sender)
        r_ph = _phone(receiver)

        outgoing = {
            "from_id": sender.id,
            "from_name": sender.name,
            "to_id": receiver.id,
            "to_name": receiver.name,
            "text": clean,
            "time": world.clock.hhmm(),
        }
        reply_text = world.rng.choice(AUTO_REPLIES)
        incoming = {
            "from_id": receiver.id,
            "from_name": receiver.name,
            "to_id": sender.id,
            "to_name": sender.name,
            "text": reply_text,
            "time": world.clock.hhmm(),
        }
        s_ph["messages"].extend([outgoing, incoming])
        r_ph["messages"].extend([outgoing, incoming])

        # Contacting someone adds them as a friend and writes a memory
        s_friends = sender.ext.get("core_life", {}).setdefault("friends", [])
        if receiver.id not in s_friends:
            s_friends.append(receiver.id)
        sender.memories.append(
            Memory(
                kind="phone_chat",
                text=f"用手機聯絡了 {receiver.name}：「{clean}」對方回覆：「{reply_text}」",
                importance=0.5,
                day=world.clock.day,
                time=world.clock.hhmm(),
            )
        )
        world.bus.publish("phone.message_sent", outgoing)
        return {"ok": True, "outgoing": outgoing, "reply": incoming}

    world.world_ext[PACK_ID] = {
        "enabled": True,
        "_actions": {
            "get_phone_view": get_phone_view,
            "send_message": send_message,
        },
    }
