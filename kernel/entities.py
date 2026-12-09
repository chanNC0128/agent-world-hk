"""Minimal core entity shells using ECS-lite `ext` component bags.

Zero domain-specific logic (no school, no currency, no books) lives here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Memory:
    kind: str
    text: str
    importance: float
    day: int
    time: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "text": self.text,
            "importance": round(self.importance, 3),
            "day": self.day,
            "time": self.time,
        }


@dataclass
class Agent:
    id: str
    name: str
    role: str = "citizen"
    location_id: str = "central"
    lng: float = 114.1588
    lat: float = 22.2819
    action: str = "idle"
    traits: dict[str, float] = field(default_factory=dict)
    memories: list[Memory] = field(default_factory=list)
    # ECS-lite component bag: each DLC/Pack stores its own state under its pack id.
    ext: dict[str, dict[str, Any]] = field(default_factory=dict)

    def component(self, pack_id: str, defaults: dict[str, Any] | None = None) -> dict[str, Any]:
        if pack_id not in self.ext:
            self.ext[pack_id] = dict(defaults or {})
        return self.ext[pack_id]

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "role": self.role,
            "location_id": self.location_id,
            "lng": round(self.lng, 6),
            "lat": round(self.lat, 6),
            "action": self.action,
            "traits": {k: round(v, 3) for k, v in self.traits.items()},
            "memories": [m.to_dict() for m in self.memories[-10:]],
            "ext": self.ext,
        }
