"""Seeded deterministic random number generator."""

from __future__ import annotations

import random
from typing import Sequence, TypeVar

T = TypeVar("T")


class Rng:
    def __init__(self, seed: int = 42) -> None:
        self.seed = seed
        self._r = random.Random(seed)

    def random(self) -> float:
        return self._r.random()

    def uniform(self, a: float, b: float) -> float:
        return self._r.uniform(a, b)

    def randint(self, a: int, b: int) -> int:
        return self._r.randint(a, b)

    def choice(self, seq: Sequence[T]) -> T:
        return self._r.choice(seq)

    def weighted_pick(self, items: Sequence[tuple[T, float]]) -> T:
        total = sum(max(0.0, w) for _, w in items)
        if total <= 0:
            return items[0][0]
        r = self._r.random() * total
        acc = 0.0
        for key, weight in items:
            acc += max(0.0, weight)
            if r <= acc:
                return key
        return items[-1][0]
