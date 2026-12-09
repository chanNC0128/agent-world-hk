"""Core Life DLC: Real Hong Kong Island street-polyline road-following citizens & traffic signals.

Uses 18 real OpenStreetMap Hong Kong Island street polylines (`road_network.json`) so every
pedestrian, bus, tram, taxi, and police car hugs the actual Hong Kong roads with accurate bearings.
"""

from __future__ import annotations

import math
from collections import deque
from typing import Any

from kernel.clock import parse_hhmm
from kernel.entities import Agent, Memory
from kernel.world import World

PACK_ID = "core_life"

SURNAMES = ("陳", "林", "黃", "張", "李", "周", "吳", "鄭", "何", "梁", "郭", "蔡", "羅", "謝", "鄧", "許", "葉", "蘇", "潘", "馬")
GIVEN_NAMES = (
    "志明", "嘉欣", "子軒", "敏儀", "浩然", "詠詩", "家豪", "思穎", "俊傑", "雅婷",
    "偉文", "佩珊", "建邦", "曉彤", "啟聰", "婉君", "志豪", "樂怡", "家明", "凱琳",
    "文傑", "芷晴", "宇軒", "詩雅", "國強", "穎欣", "柏豪", "心怡", "兆倫", "靜雯",
)
ROLES = ("student", "worker", "creator", "commuter")

LOC_TO_NODE = {
    "kennedy_town": "kt",
    "hku": "hku",
    "central": "cen",
    "peak_luxury": "mid",
    "admiralty": "adm",
    "wanchai": "wc",
    "victoria_park": "vp",
    "quarry_bay": "qb",
    "tsim_sha_tsui": "tst",
    "mong_kok": "mk",
    "hung_hom": "hh",
    "west_kowloon": "wk",
}


def _build_adj(edges: list[dict[str, Any]], pedestrian_only: bool = False) -> dict[str, list[dict[str, Any]]]:
    adj: dict[str, list[dict[str, Any]]] = {}
    for e in edges:
        if e.get("marine"):
            continue
        if pedestrian_only and not e.get("pedestrian_ok", True):
            continue
        adj.setdefault(e["from"], []).append({**e, "next": e["to"]})
        adj.setdefault(e["to"], []).append({**e, "next": e["from"]})
    return adj


def shortest_path(adj: dict[str, list[dict[str, Any]]], start: str, goal: str) -> list[str]:
    if start == goal:
        return [start]
    q: deque[list[str]] = deque([[start]])
    seen = {start}
    while q:
        path = q.popleft()
        cur = path[-1]
        for edge in adj.get(cur, []):
            nxt = edge["next"]
            if nxt == goal:
                return path + [nxt]
            if nxt not in seen:
                seen.add(nxt)
                q.append(path + [nxt])
    return [start]


def _sample_polyline(coords: list[list[float]], progress: float, lateral_offset: float = 0.0) -> tuple[float, float, float]:
    """Arc-length sample along real WGS84 polyline. Returns (lng, lat, bearing_deg)."""
    if not coords:
        return (114.1578, 22.2819, 0.0)
    if len(coords) == 1:
        return (coords[0][0], coords[0][1], 0.0)

    t = max(0.0, min(1.0, progress))
    seg_lens = []
    total = 0.0
    for i in range(len(coords) - 1):
        dx = coords[i + 1][0] - coords[i][0]
        dy = coords[i + 1][1] - coords[i][1]
        d = math.hypot(dx, dy)
        seg_lens.append(d)
        total += d

    if total <= 1e-12:
        return (coords[0][0], coords[0][1], 0.0)

    target = t * total
    acc = 0.0
    seg_idx = len(seg_lens) - 1
    local_t = 1.0
    for i, d in enumerate(seg_lens):
        if acc + d >= target or i == len(seg_lens) - 1:
            seg_idx = i
            local_t = (target - acc) / d if d > 1e-12 else 0.0
            break
        acc += d

    p1 = coords[seg_idx]
    p2 = coords[seg_idx + 1]
    dx = p2[0] - p1[0]
    dy = p2[1] - p1[1]
    seg_d = math.hypot(dx, dy) or 1e-9

    lng = p1[0] + dx * local_t
    lat = p1[1] + dy * local_t

    # Perpendicular left-hand-traffic / sidewalk offset (left side of travel vector)
    if lateral_offset:
        nx = -dy / seg_d
        ny = dx / seg_d
        lng += nx * lateral_offset
        lat += ny * lateral_offset

    # Screen-space CSS rotation angle (0 deg = east/right, clockwise positive)
    angle_deg = round(-math.degrees(math.atan2(dy, dx)), 1)
    return (round(lng, 6), round(lat, 6), angle_deg)


def _life_state(agent: Agent) -> dict[str, Any]:
    return agent.component(
        PACK_ID,
        {
            "hunger": 0.2,
            "energy": 0.85,
            "emotion": "Calm",
            "friends": [],
            "draft": 0.0,
            "writing_skill": 20,
            "home_id": "kennedy_town",
            "node_id": "cen",
            "target_node": "cen",
            "route": [],
            "seg_progress": 0.0,
            "waiting_signal": False,
        },
    )


def register(world: World, defs: dict[str, Any]) -> None:
    locations: list[dict[str, Any]] = defs.get("locations", [])
    institutions: list[dict[str, Any]] = defs.get("institutions", [])
    road_net: dict[str, Any] = defs.get("road_network", {"nodes": [], "edges": []})

    nodes_by_id = {n["id"]: n for n in road_net.get("nodes", [])}
    edges = road_net.get("edges", [])
    ped_adj = _build_adj(edges, pedestrian_only=True)
    veh_adj = _build_adj(edges, pedestrian_only=False)

    # Index directed edge polylines (forward & reversed)
    edge_geom: dict[tuple[str, str], list[list[float]]] = {}
    for e in edges:
        pts = e.get("geometry") or [
            [nodes_by_id[e["from"]]["lng"], nodes_by_id[e["from"]]["lat"]],
            [nodes_by_id[e["to"]]["lng"], nodes_by_id[e["to"]]["lat"]],
        ]
        edge_geom[(e["from"], e["to"])] = pts
        edge_geom[(e["to"], e["from"])] = list(reversed(pts))

    def sample_edge(a_id: str, b_id: str, progress: float, lateral_offset: float = 0.0) -> tuple[float, float, float]:
        pts = edge_geom.get((a_id, b_id))
        if not pts:
            n1 = nodes_by_id.get(a_id, {"lng": 114.1578, "lat": 22.2819})
            n2 = nodes_by_id.get(b_id, n1)
            pts = [[n1["lng"], n1["lat"]], [n2["lng"], n2["lat"]]]
        return _sample_polyline(pts, progress, lateral_offset)

    def build_route_coords(stops: list[str]) -> list[list[float]]:
        """Stitch real street or marine polylines through a sequence of stops."""
        out: list[list[float]] = []
        for i in range(len(stops) - 1):
            a, b = stops[i], stops[i + 1]
            if (a, b) in edge_geom:
                seg = edge_geom[(a, b)]
                out.extend(seg if not out else seg[1:])
                continue
            sub_path = shortest_path(veh_adj, a, b)
            if len(sub_path) >= 2:
                for j in range(len(sub_path) - 1):
                    seg = edge_geom.get((sub_path[j], sub_path[j + 1]))
                    if seg:
                        out.extend(seg if not out else seg[1:])
            else:
                # Underground cross-harbour MTR link
                n1, n2 = nodes_by_id[a], nodes_by_id[b]
                out.extend([[n1["lng"], n1["lat"]], [n2["lng"], n2["lat"]]])
        return out

    for loc in locations:
        world.locations[loc["id"]] = loc

    signals = {n["id"]: ("GREEN" if i % 2 == 0 else "RED") for i, n in enumerate(road_net.get("nodes", [])) if n.get("has_signal")}

    # Compact public edges for map visualization (sampled every 3rd point so API stays snappy)
    display_edges = [
        {
            "id": e["id"],
            "name": e["name"],
            "speed_limit_kmh": e.get("speed_limit_kmh", 50),
            "points": (e["geometry"][::2] + [e["geometry"][-1]]) if len(e.get("geometry", [])) > 4 else e.get("geometry", []),
        }
        for e in edges
        if not e.get("marine")
    ]

    world.world_ext[PACK_ID] = {
        "books": [],
        "friendships_formed": 0,
        "road_nodes": road_net.get("nodes", []),
        "road_edges_geom": display_edges,
        "signals": signals,
        "_nodes_by_id": nodes_by_id,
        "_ped_adj": ped_adj,
        "_veh_adj": veh_adj,
        "_shortest_path": shortest_path,
        "_sample_edge": sample_edge,
        "_build_route_coords": build_route_coords,
        "_loc_to_node": LOC_TO_NODE,
    }

    node_ids = list(nodes_by_id.keys())
    node_to_loc = {v: k for k, v in LOC_TO_NODE.items()}

    def _place_on_sidewalk(agent: Agent, n1_id: str, n2_id: str, t: float) -> None:
        # Realistic Hong Kong sidewalk offset (~5m from road centerline so zooming to z19 stays right on sidewalk)
        side = 0.000048 if (hash(agent.id) % 2 == 0) else -0.000048
        lng, lat, _ = sample_edge(n1_id, n2_id, t, lateral_offset=side)
        agent.lng = lng
        agent.lat = lat

    if not world.agents:
        for i in range(world.n_agents):
            name = f"{SURNAMES[i % len(SURNAMES)]}{GIVEN_NAMES[(i * 3) % len(GIVEN_NAMES)]}"
            role = ROLES[i % len(ROLES)]
            start_node = node_ids[i % len(node_ids)] if node_ids else "cen"
            home_id = "peak_luxury" if (i % 7 == 0) else "kennedy_town"
            agent = Agent(
                id=f"AG-{i + 1:03d}",
                name=name,
                role=role,
                location_id=node_to_loc.get(start_node, "central"),
                traits={
                    "intelligence": world.rng.uniform(0.25, 0.95),
                    "eq": world.rng.uniform(0.25, 0.95),
                    "creativity": world.rng.uniform(0.25, 0.95),
                    "diligence": world.rng.uniform(0.25, 0.95),
                    "sociability": world.rng.uniform(0.25, 0.95),
                },
            )
            st = _life_state(agent)
            st["home_id"] = home_id
            st["node_id"] = start_node
            st["target_node"] = start_node
            st["writing_skill"] = world.rng.randint(15, 60)
            neighbors = ped_adj.get(start_node, [])
            if neighbors:
                nxt = world.rng.choice(neighbors)["next"]
                st["route"] = [start_node, nxt]
                st["seg_progress"] = world.rng.uniform(0.05, 0.90)
                _place_on_sidewalk(agent, start_node, nxt, st["seg_progress"])
            world.agents.append(agent)

    def tick_signals() -> None:
        if world.clock.tick_count % 2 == 0:
            for nid in signals:
                signals[nid] = "RED" if signals[nid] == "GREEN" else "GREEN"

    def _active_institutions(agent: Agent) -> list[dict[str, Any]]:
        matched = []
        for inst in institutions:
            if inst.get("role") and inst["role"] != agent.role:
                continue
            if inst.get("weekdays") and world.clock.weekday not in inst["weekdays"]:
                continue
            if parse_hhmm(inst["start"]) <= world.clock.minute_of_day < parse_hhmm(inst["end"]):
                matched.append(inst)
        return matched

    def provide_actions(w: World, agent: Agent) -> list[tuple[str, float, dict[str, Any]]]:
        st = _life_state(agent)
        # During Typhoon T8, rush home!
        weather = w.world_ext.get("hk_weather", {})
        if weather.get("code") == "T8":
            return [("rest", 4.0, {"location_id": st["home_id"]})]
        if len(st["route"]) >= 2:
            return [("walk", 3.5, {})]

        options: list[tuple[str, float, dict[str, Any]]] = []
        if st["hunger"] > 0.55:
            options.append(("eat", 1.3 + st["hunger"], {"location_id": agent.location_id}))
        if st["energy"] < 0.30 or w.clock.minute_of_day >= 23 * 60 or w.clock.minute_of_day < 6 * 60:
            options.append(("rest", 1.5, {"location_id": st["home_id"]}))

        dest_loc = w.rng.choice(list(LOC_TO_NODE.keys()))
        options.append(("walk", 0.95, {"location_id": dest_loc}))
        options.append(("talk", 0.25 + agent.traits.get("sociability", 0.5) * 0.5, {"location_id": agent.location_id}))
        options.append(("write", 0.14 + agent.traits.get("creativity", 0.5) * 0.5, {"location_id": "wanchai"}))
        for inst in _active_institutions(agent):
            options.append((inst["action"], 0.95 + agent.traits.get("diligence", 0.5), {"location_id": inst["location_id"]}))
        return options

    def _set_route_if_needed(agent: Agent, st: dict[str, Any], target_loc_id: str | None) -> None:
        if not target_loc_id:
            return
        goal_node = LOC_TO_NODE.get(target_loc_id)
        if not goal_node or goal_node == st["node_id"]:
            return
        st["target_node"] = goal_node
        st["route"] = shortest_path(ped_adj, st["node_id"], goal_node)
        st["seg_progress"] = 0.0

    def _advance_walk(w: World, agent: Agent, st: dict[str, Any]) -> None:
        route = st["route"]
        if len(route) < 2:
            return
        cur_node, nxt_node = route[0], route[1]
        if st["seg_progress"] == 0.0 and signals.get(cur_node) == "RED":
            jaywalk_prob = 0.025 + (1.0 - agent.traits.get("diligence", 0.5)) * 0.06
            if w.rng.random() < jaywalk_prob:
                st["waiting_signal"] = False
                w.bus.publish(
                    "traffic.jaywalk",
                    {
                        "agent_id": agent.id,
                        "agent_name": agent.name,
                        "node_id": cur_node,
                        "location_id": agent.location_id,
                        "lng": agent.lng,
                        "lat": agent.lat,
                        "day": w.clock.day,
                        "time": w.clock.hhmm(),
                    },
                )
            else:
                st["waiting_signal"] = True
                agent.action = "wait_light"
                return

        st["waiting_signal"] = False
        st["seg_progress"] += 0.32
        if st["seg_progress"] >= 1.0:
            st["seg_progress"] = 0.0
            route.pop(0)
            st["node_id"] = route[0]
            if route[0] in node_to_loc:
                agent.location_id = node_to_loc[route[0]]
            _place_on_sidewalk(agent, route[0], route[1] if len(route) >= 2 else route[0], 0.0)
        else:
            _place_on_sidewalk(agent, cur_node, nxt_node, st["seg_progress"])

    def exec_action(w: World, agent: Agent, action: str, meta: dict[str, Any]) -> None:
        st = _life_state(agent)
        if action == "walk":
            if len(st["route"]) < 2:
                _set_route_if_needed(agent, st, meta.get("location_id"))
            _advance_walk(w, agent, st)
            st["energy"] = max(0.0, st["energy"] - 0.03)
            st["hunger"] = min(1.0, st["hunger"] + 0.03)
            return

        target_loc = meta.get("location_id")
        if target_loc and LOC_TO_NODE.get(target_loc) != st["node_id"]:
            _set_route_if_needed(agent, st, target_loc)
            _advance_walk(w, agent, st)
            return

        if action == "eat":
            st["hunger"] = max(0.0, st["hunger"] - 0.5)
        elif action == "rest":
            st["energy"] = min(1.0, st["energy"] + 0.4)
        elif action == "write":
            st["draft"] += 0.25 + agent.traits.get("creativity", 0.5) * 0.35
            if st["draft"] >= 1.0:
                st["draft"] = 0.0
                books = w.world_ext[PACK_ID]["books"]
                quality = min(100, int(30 + agent.traits.get("creativity", 0.5) * 45 + st["writing_skill"] * 0.3))
                sales = max(1, int(quality * w.rng.uniform(0.4, 1.8)))
                book = {
                    "id": f"BK-{len(books) + 1:04d}",
                    "title": f"{agent.name} 的港島街頭筆記 #{len(books) + 1}",
                    "author_id": agent.id,
                    "author_name": agent.name,
                    "quality": quality,
                    "sales": sales,
                    "day": w.clock.day,
                    "time": w.clock.hhmm(),
                }
                books.append(book)
                w.bus.publish("book.released", book)
        elif action == "talk":
            others = [o for o in w.agents if o.id != agent.id and o.location_id == agent.location_id and o.id not in st["friends"]]
            if others and w.rng.random() < (0.2 + agent.traits.get("eq", 0.5) * 0.4):
                other = w.rng.choice(others)
                st["friends"].append(other.id)
                _life_state(other)["friends"].append(agent.id)
                w.world_ext[PACK_ID]["friendships_formed"] += 1
                agent.memories.append(Memory(kind="friendship", text=f"在街頭結識了 {other.name}。", importance=0.6, day=w.clock.day, time=w.clock.hhmm()))
                w.bus.publish("relationship.formed", {"agent_id": agent.id, "agent_name": agent.name, "other_id": other.id, "other_name": other.name, "location_id": agent.location_id, "day": w.clock.day, "time": w.clock.hhmm()})

    world.scheduler.add("core_life.signals", tick_signals, priority=20)
    world.register_action_provider(provide_actions)
    for act in ("walk", "eat", "rest", "talk", "write", "work", "study"):
        world.register_action_executor(act, exec_action)
