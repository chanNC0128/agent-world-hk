"""Decoupled Event Bus for inter-pack communication."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any, Callable

Handler = Callable[[dict[str, Any]], None]


@dataclass
class EventBus:
    max_history: int = 500
    _subscribers: dict[str, list[Handler]] = field(default_factory=dict)
    _history: deque[dict[str, Any]] = field(init=False)

    def __post_init__(self) -> None:
        self._history = deque(maxlen=self.max_history)

    def subscribe(self, topic: str, handler: Handler) -> None:
        self._subscribers.setdefault(topic, []).append(handler)

    def publish(self, topic: str, payload: dict[str, Any]) -> dict[str, Any]:
        event = {"topic": topic, **payload}
        self._history.append(event)
        for handler in self._subscribers.get(topic, []):
            handler(event)
        for handler in self._subscribers.get("*", []):
            handler(event)
        return event

    @property
    def history(self) -> list[dict[str, Any]]:
        return list(self._history)

    def recent(self, limit: int = 30) -> list[dict[str, Any]]:
        items = list(self._history)
        return items[-limit:]
