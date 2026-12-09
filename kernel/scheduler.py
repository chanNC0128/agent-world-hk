"""Priority-ordered tick scheduler."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

TickFn = Callable[[], None]


@dataclass
class _Stage:
    name: str
    priority: int
    fn: TickFn


class Scheduler:
    def __init__(self) -> None:
        self._stages: list[_Stage] = []

    def add(self, name: str, fn: TickFn, priority: int = 50) -> None:
        self._stages.append(_Stage(name=name, priority=priority, fn=fn))
        self._stages.sort(key=lambda s: s.priority)

    def tick(self) -> None:
        for stage in self._stages:
            stage.fn()

    @property
    def stage_names(self) -> list[str]:
        return [s.name for s in self._stages]
