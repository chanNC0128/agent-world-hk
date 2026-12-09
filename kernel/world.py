"""Pure SimulationKernel: Clock + RNG + EventBus + Scheduler + PackLoader.

Contains ZERO domain-specific logic. All civilization systems are loaded as Packs (DLCs).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Callable

from kernel.clock import Clock
from kernel.entities import Agent, Memory
from kernel.event_bus import EventBus
from kernel.pack_loader import (
    PackManifest,
    discover_packs,
    load_pack_defs,
    load_plugin_module,
)
from kernel.rng import Rng
from kernel.scheduler import Scheduler

ActionProvider = Callable[["World", Agent], list[tuple[str, float, dict[str, Any]]]]
ActionExecutor = Callable[["World", Agent, str, dict[str, Any]], None]

DEFAULT_PACKS_DIR = Path(__file__).resolve().parents[1] / "packs"


class World:
    def __init__(
        self,
        seed: int = 42,
        n_agents: int = 12,
        packs_dir: Path | None = None,
        enabled_packs: list[str] | None = None,
    ) -> None:
        self.seed = seed
        self.n_agents = n_agents
        self.packs_dir = packs_dir or DEFAULT_PACKS_DIR
        self.rng = Rng(seed)
        self.clock = Clock()
        self.bus = EventBus()
        self.scheduler = Scheduler()

        # Core registries populated by packs
        self.agents: list[Agent] = []
        self.locations: dict[str, dict[str, Any]] = {}
        self.world_ext: dict[str, Any] = {}
        self._action_providers: list[ActionProvider] = []
        self._action_executors: dict[str, ActionExecutor] = {}

        # Discover & load packs
        self.available_packs: dict[str, PackManifest] = discover_packs(self.packs_dir)
        self.active_pack_ids: list[str] = []

        target_ids = (
            list(enabled_packs)
            if enabled_packs is not None
            else [pid for pid, m in self.available_packs.items() if m.enabled_by_default]
        )
        self._load_packs(target_ids)

        # Core decision stage (priority 40) & clock advance (priority 99)
        self.scheduler.add("kernel.decide", self._tick_decisions, priority=40)
        self.scheduler.add("kernel.clock", self.clock.advance, priority=99)

    def _load_packs(self, requested_ids: list[str]) -> None:
        # Topological resolution for depends_on
        resolved: list[str] = []
        visiting: set[str] = set()

        def visit(pid: str) -> None:
            if pid in resolved or pid not in self.available_packs:
                return
            if pid in visiting:
                return
            visiting.add(pid)
            for dep in self.available_packs[pid].depends_on:
                visit(dep)
            visiting.remove(pid)
            resolved.append(pid)

        for pid in requested_ids:
            visit(pid)

        for pid in resolved:
            manifest = self.available_packs[pid]
            defs = load_pack_defs(manifest.path)
            module = load_plugin_module(pid, manifest.path)
            if module is not None and hasattr(module, "register"):
                module.register(self, defs)
            self.active_pack_ids.append(pid)
            self.bus.publish("pack.loaded", {"pack_id": pid, "version": manifest.version})

    def register_action_provider(self, provider: ActionProvider) -> None:
        self._action_providers.append(provider)

    def register_action_executor(self, action_name: str, executor: ActionExecutor) -> None:
        self._action_executors[action_name] = executor

    def _tick_decisions(self) -> None:
        if not self._action_providers:
            return
        for agent in self.agents:
            options: list[tuple[tuple[str, dict[str, Any]], float]] = []
            for provider in self._action_providers:
                for action_name, weight, meta in provider(self, agent):
                    if weight > 0:
                        jitter = 0.85 + self.rng.random() * 0.30
                        options.append(((action_name, meta), weight * jitter))
            if not options:
                continue
            action_name, meta = self.rng.weighted_pick(options)
            agent.action = action_name
            executor = self._action_executors.get(action_name)
            if executor is not None:
                executor(self, agent, action_name, meta)
            self.bus.publish(
                "agent.acted",
                {
                    "agent_id": agent.id,
                    "agent_name": agent.name,
                    "action": action_name,
                    "location_id": agent.location_id,
                    "day": self.clock.day,
                    "time": self.clock.hhmm(),
                },
            )

    def step(self) -> None:
        self.scheduler.tick()

    def run(self, ticks: int) -> None:
        for _ in range(ticks):
            self.step()

    def snapshot(self) -> dict[str, Any]:
        public_ext = {
            pid: {k: v for k, v in data.items() if not k.startswith("_")}
            if isinstance(data, dict)
            else data
            for pid, data in self.world_ext.items()
        }
        return {
            "seed": self.seed,
            "clock": self.clock.to_dict(),
            "packs": [
                m.to_dict(active=(pid in self.active_pack_ids))
                for pid, m in self.available_packs.items()
            ],
            "locations": list(self.locations.values()),
            "agents": [a.to_dict() for a in self.agents],
            "world_ext": public_ext,
            "recent_events": self.bus.recent(40),
        }

    def export_state(self) -> dict[str, Any]:
        """Serialize full world + all active DLC state cleanly (zero domain logic)."""
        static_skip = {"road_edges_geom", "road_nodes"}
        ext_dump: dict[str, Any] = {}
        for pid, data in self.world_ext.items():
            if isinstance(data, dict):
                ext_dump[pid] = {
                    k: v for k, v in data.items() if not k.startswith("_") and k not in static_skip
                }
            else:
                ext_dump[pid] = data

        r_ver, r_inner, r_gauss = self.rng._r.getstate()
        return {
            "version": 1,
            "seed": self.seed,
            "n_agents": self.n_agents,
            "active_pack_ids": list(self.active_pack_ids),
            "clock": {
                "minutes": self.clock.minutes,
                "step_minutes": self.clock.step_minutes,
                "tick_count": self.clock.tick_count,
            },
            "rng_state": [r_ver, list(r_inner), r_gauss],
            "locations": dict(self.locations),
            "agents": [
                {
                    "id": a.id,
                    "name": a.name,
                    "role": a.role,
                    "location_id": a.location_id,
                    "lng": a.lng,
                    "lat": a.lat,
                    "action": a.action,
                    "traits": dict(a.traits),
                    "memories": [m.to_dict() for m in a.memories[-25:]],
                    "ext": a.ext,
                }
                for a in self.agents
            ],
            "world_ext": ext_dump,
        }

    def restore_state(self, data: dict[str, Any]) -> None:
        """Restore full world state IN-PLACE so every DLC closure keeps valid references."""
        clk = data.get("clock", {})
        if "minutes" in clk:
            self.clock.minutes = int(clk["minutes"])
        if "step_minutes" in clk:
            self.clock.step_minutes = int(clk["step_minutes"])
        if "tick_count" in clk:
            self.clock.tick_count = int(clk["tick_count"])

        rng_state = data.get("rng_state")
        if isinstance(rng_state, list) and len(rng_state) == 3:
            try:
                self.rng._r.setstate((int(rng_state[0]), tuple(rng_state[1]), rng_state[2]))
            except Exception:
                pass

        for loc_id, loc_obj in (data.get("locations") or {}).items():
            self.locations[loc_id] = loc_obj

        # Restore agents in-place so DLC agent_by_id maps stay intact
        live_by_id = {a.id: a for a in self.agents}
        for sa in data.get("agents", []):
            agent = live_by_id.get(sa.get("id", ""))
            if not agent:
                continue
            agent.name = sa.get("name", agent.name)
            agent.role = sa.get("role", agent.role)
            agent.location_id = sa.get("location_id", agent.location_id)
            agent.lng = float(sa.get("lng", agent.lng))
            agent.lat = float(sa.get("lat", agent.lat))
            agent.action = sa.get("action", agent.action)
            if isinstance(sa.get("traits"), dict):
                agent.traits.clear()
                agent.traits.update(sa["traits"])
            agent.memories[:] = [
                Memory(
                    kind=str(m.get("kind", "note")),
                    text=str(m.get("text", "")),
                    importance=float(m.get("importance", 0.5)),
                    day=int(m.get("day", 1)),
                    time=str(m.get("time", "07:00")),
                )
                for m in sa.get("memories", [])
            ]
            for pid, comp in (sa.get("ext") or {}).items():
                if isinstance(comp, dict):
                    if isinstance(agent.ext.get(pid), dict):
                        _merge_dict_in_place(agent.ext[pid], comp)
                    else:
                        agent.ext[pid] = comp

        # Restore world_ext in-place so DLC state/list closures stay valid
        for pid, saved_ext in (data.get("world_ext") or {}).items():
            if pid not in self.world_ext:
                continue
            live_ext = self.world_ext[pid]
            if isinstance(live_ext, dict) and isinstance(saved_ext, dict):
                _merge_dict_in_place(live_ext, saved_ext)


def _item_key(obj: Any) -> str | None:
    if not isinstance(obj, dict):
        return None
    for k in ("id", "hospital_id", "code"):
        if k in obj and isinstance(obj[k], str):
            return f"{k}:{obj[k]}"
    return None


def _merge_list_in_place(live: list[Any], saved: list[Any]) -> None:
    # If both lists contain keyed entity dicts (vehicles, taxis, units, policies, stocks, lines, etc.),
    # update matching dicts IN-PLACE so plugin lookup tables (line_by_id, policy_by_id, etc.) stay synced!
    live_keyed: dict[str, dict[str, Any]] = {}
    for item in live:
        k = _item_key(item)
        if k is not None:
            live_keyed[k] = item

    if live_keyed and saved and all(_item_key(x) is not None for x in saved):
        rebuilt: list[Any] = []
        for s_item in saved:
            k = _item_key(s_item)
            if k in live_keyed:
                _merge_dict_in_place(live_keyed[k], s_item)
                rebuilt.append(live_keyed[k])
            else:
                rebuilt.append(s_item)
        live[:] = rebuilt
    else:
        live[:] = list(saved)


def _merge_dict_in_place(live: dict[str, Any], saved: dict[str, Any]) -> None:
    for k, v in saved.items():
        if k.startswith("_"):
            continue
        if k in live and isinstance(live[k], dict) and isinstance(v, dict):
            _merge_dict_in_place(live[k], v)
        elif k in live and isinstance(live[k], list) and isinstance(v, list):
            _merge_list_in_place(live[k], v)
        else:
            live[k] = v
