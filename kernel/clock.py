"""Deterministic simulation clock."""

from __future__ import annotations

from dataclasses import dataclass

WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")


def parse_hhmm(value: str) -> int:
    hh, mm = value.split(":")
    return int(hh) * 60 + int(mm)


@dataclass
class Clock:
    minutes: int = 7 * 60  # Start at Day 1, 07:00
    step_minutes: int = 15
    tick_count: int = 0

    @property
    def day(self) -> int:
        return self.minutes // (24 * 60) + 1

    @property
    def weekday_index(self) -> int:
        return (self.day - 1) % 7

    @property
    def weekday(self) -> str:
        return WEEKDAYS[self.weekday_index]

    @property
    def minute_of_day(self) -> int:
        return self.minutes % (24 * 60)

    def hhmm(self) -> str:
        m = self.minute_of_day
        return f"{m // 60:02d}:{m % 60:02d}"

    def advance(self) -> None:
        self.minutes += self.step_minutes
        self.tick_count += 1

    def to_dict(self) -> dict:
        return {
            "tick": self.tick_count,
            "day": self.day,
            "weekday": self.weekday,
            "time": self.hhmm(),
            "minutes": self.minutes,
        }
