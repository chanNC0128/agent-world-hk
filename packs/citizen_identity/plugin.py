"""Citizen Identity DLC: HKID Public Card + Hidden Talents & Family/Teacher/Friend Graph.

- `public_hkid`: Name, Gender, Age, DOB, HKID Number (e.g. K482910(3)), Occupation, Home District, Police Record.
  Police ID Checks may ONLY inspect `public_hkid`.
- `hidden_profile` (`agent_visible=False`): 10 innate Talents (0-100), Learned Skills, and full bidirectional
  Relationship Graph (Parents, Siblings, Spouse, Teacher/Mentor, Colleague, Friends).
"""

from __future__ import annotations

from typing import Any

from kernel.entities import Agent
from kernel.world import World

PACK_ID = "citizen_identity"

TALENT_KEYS = (
    ("writing", "寫作"),
    ("logic", "邏輯"),
    ("art", "藝術"),
    ("music", "音樂"),
    ("leadership", "領導"),
    ("communication", "溝通"),
    ("business", "商業"),
    ("research", "研究"),
    ("sports", "運動"),
    ("teaching", "教學"),
)

HKID_PREFIXES = ("A", "C", "D", "E", "G", "H", "K", "M", "P", "R", "V", "Y", "Z")
OCCUPATIONS_BY_ROLE = {
    "student": ("香港大學生", "中學生", "研究生", "藝術系學生"),
    "worker": ("金融分析師", "軟件工程師", "建築師", "咖啡師", "會計師", "醫生", "商舖老闆"),
    "creator": ("小說作家", "電影編劇", "獨立音樂人", "插畫師", "都市記者"),
    "commuter": ("中學老師", "物流主任", "市場策劃", "地產顧問", "公務員"),
}


def _gen_hkid(world: World) -> str:
    prefix = world.rng.choice(HKID_PREFIXES)
    digits = [world.rng.randint(0, 9) for _ in range(6)]
    # Authentic Hong Kong ID Mod-11 check digit calculation
    prefix_val = ord(prefix) - ord("A") + 10
    total = 36 * 9 + prefix_val * 8
    for idx, d in enumerate(digits):
        total += d * (7 - idx)
    rem = (11 - (total % 11)) % 11
    check = "A" if rem == 10 else str(rem)
    return f"{prefix}{''.join(str(d) for d in digits)}({check})"


def _stars(score: int) -> str:
    n = max(1, min(5, round(score / 20)))
    return "★" * n + "☆" * (5 - n)


def register(world: World, defs: dict[str, Any]) -> None:
    agents = world.agents
    agent_by_id = {a.id: a for a in agents}

    # 1. Assign permanent HKID public card + hidden talent profile
    for idx, agent in enumerate(agents):
        gender = "男" if idx % 2 == 0 else "女"
        if agent.role == "student":
            age = world.rng.randint(16, 23)
            stage = "Teenager" if age < 19 else "Young Adult"
        else:
            age = world.rng.randint(24, 68)
            stage = "Senior" if age >= 60 else "Adult"
        birth_year = 2026 - age
        dob = f"{birth_year}-{world.rng.randint(1, 12):02d}-{world.rng.randint(1, 28):02d}"
        occ_list = OCCUPATIONS_BY_ROLE.get(agent.role, ("市民",))
        occupation = world.rng.choice(occ_list)
        home_id = agent.ext.get("core_life", {}).get("home_id", "kennedy_town")
        home_name = world.locations.get(home_id, {}).get("name", "香港島")

        talents: dict[str, dict[str, Any]] = {}
        for key, label in TALENT_KEYS:
            val = world.rng.randint(18, 98)
            talents[key] = {"label": label, "value": val, "stars": _stars(val)}

        agent.ext[PACK_ID] = {
            "public_hkid": {
                "permanent_id": f"AW-{idx + 1:09d}",
                "hkid": _gen_hkid(world),
                "name": agent.name,
                "gender": gender,
                "age": age,
                "life_stage": stage,
                "dob": dob,
                "occupation": occupation,
                "home_district": home_name,
                "criminal_record": [],
            },
            "hidden_profile": {
                "agent_visible": False,
                "talents": talents,
                "skills": {
                    "writing": world.rng.randint(15, 55),
                    "social": world.rng.randint(20, 65),
                    "finance": world.rng.randint(15, 60),
                    "driving": world.rng.randint(10, 75),
                },
                "relationships": [],
            },
        }

    # 2. Construct rich bidirectional social & family graph across the 65 citizens
    def _link(a: Agent, b: Agent, rel_a_to_b: str, rel_b_to_a: str, closeness: int) -> None:
        if a.id == b.id:
            return
        rels_a = a.ext[PACK_ID]["hidden_profile"]["relationships"]
        rels_b = b.ext[PACK_ID]["hidden_profile"]["relationships"]
        if any(r["target_id"] == b.id for r in rels_a):
            return
        rels_a.append({"target_id": b.id, "target_name": b.name, "relation": rel_a_to_b, "closeness": closeness})
        rels_b.append({"target_id": a.id, "target_name": a.name, "relation": rel_b_to_a, "closeness": closeness})

    older = [a for a in agents if a.ext[PACK_ID]["public_hkid"]["age"] >= 42]
    teachers = [a for a in agents if "老師" in a.ext[PACK_ID]["public_hkid"]["occupation"] or a.ext[PACK_ID]["public_hkid"]["age"] >= 35]

    for i, a in enumerate(agents):
        age_a = a.ext[PACK_ID]["public_hkid"]["age"]
        # Assign parents to younger citizens
        if age_a <= 38 and older:
            parent = older[i % len(older)]
            if parent.id != a.id and parent.ext[PACK_ID]["public_hkid"]["age"] >= age_a + 18:
                p_role = "父親" if parent.ext[PACK_ID]["public_hkid"]["gender"] == "男" else "母親"
                c_role = "兒子" if a.ext[PACK_ID]["public_hkid"]["gender"] == "男" else "女兒"
                _link(a, parent, p_role, c_role, world.rng.randint(72, 96))

        # Assign teacher / mentor to students & creators
        if a.role in ("student", "creator") and teachers:
            mentor = teachers[(i * 3) % len(teachers)]
            if mentor.id != a.id:
                _link(a, mentor, "老師 / 導師", "學生", world.rng.randint(55, 85))

        # Assign a colleague / classmate & a neighborhood friend
        if len(agents) > 3:
            peer = agents[(i + 1) % len(agents)]
            rel_label = "同學" if a.role == "student" else "同事"
            _link(a, peer, rel_label, rel_label, world.rng.randint(45, 80))

            friend = agents[(i + 5) % len(agents)]
            _link(a, friend, "朋友", "朋友", world.rng.randint(50, 90))

        # Pair some adults as spouses
        if 26 <= age_a <= 62 and i % 4 == 0 and i + 2 < len(agents):
            partner = agents[i + 2]
            if 26 <= partner.ext[PACK_ID]["public_hkid"]["age"] <= 62:
                _link(a, partner, "配偶", "配偶", world.rng.randint(75, 98))

    # Sync new dynamic friendships formed during simulation into hidden relationship graph
    def on_relationship_formed(ev: dict[str, Any]) -> None:
        a = agent_by_id.get(ev.get("agent_id", ""))
        b = agent_by_id.get(ev.get("other_id", ""))
        if a and b:
            _link(a, b, "新結識朋友", "新結識朋友", 62)

    # Record police tickets onto public HKID criminal/traffic record
    def on_police_ticket(ev: dict[str, Any]) -> None:
        target_name = ev.get("target")
        for a in agents:
            if a.name == target_name:
                rec = a.ext[PACK_ID]["public_hkid"]["criminal_record"]
                rec.append(f"Day {ev.get('day', 1)} {ev.get('time', '')}：{ev.get('law')}（罰款 {ev.get('fine_ac')} AC）")
                break

    world.bus.subscribe("relationship.formed", on_relationship_formed)
    world.bus.subscribe("police.ticket_issued", on_police_ticket)

    def get_full_dossier(agent_id: str) -> dict[str, Any]:
        agent = agent_by_id.get(agent_id) or (agents[0] if agents else None)
        if not agent:
            return {"ok": False, "error": "找不到市民"}
        id_data = agent.ext.get(PACK_ID, {})
        return {
            "ok": True,
            "agent_id": agent.id,
            "public_hkid": id_data.get("public_hkid", {}),
            "hidden_profile": id_data.get("hidden_profile", {}),
            "traits": agent.traits,
            "memories": [m.to_dict() for m in agent.memories[-12:]],
        }

    def police_read_hkid(agent_id: str) -> dict[str, Any]:
        """Police can ONLY see public HKID info — NEVER hidden talents or relationship graph."""
        agent = agent_by_id.get(agent_id)
        if not agent:
            return {"ok": False, "error": "找不到市民"}
        return {"ok": True, "public_hkid": agent.ext.get(PACK_ID, {}).get("public_hkid", {})}

    world.world_ext[PACK_ID] = {
        "total_registered": len(agents),
        "_actions": {
            "get_full_dossier": get_full_dossier,
            "police_read_hkid": police_read_hkid,
        },
    }
