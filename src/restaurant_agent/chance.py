"""Probability function used by the cook and serve nodes."""

from __future__ import annotations

import random
from collections.abc import Callable

# A Chance is any zero-argument callable returning True (success) or False (failure).
Chance = Callable[[], bool]


def probability_check(success_rate: float = 0.6, rng: random.Random | None = None) -> bool:
    """Return True with probability ``success_rate`` (default 60%), else False (40%)."""
    if not 0.0 <= success_rate <= 1.0:
        raise ValueError("success_rate must be between 0 and 1")
    return (rng or random).random() < success_rate


def make_chance(success_rate: float = 0.6, seed: int | None = None) -> Chance:
    rng = random.Random(seed) if seed is not None else None
    return lambda: probability_check(success_rate, rng)


COOK_FAILURE_REASONS = [
    "the kitchen ran out of a key ingredient",
    "the oven/stove malfunctioned mid-preparation",
    "the dish did not pass our quality check",
    "the chef assigned to this dish is unavailable",
]

SERVE_FAILURE_REASONS = [
    "the dish was dropped on the way to your table",
    "no server is free to bring your order right now",
    "the dish went cold while waiting and did not meet our serving standard",
    "the order was mixed up at the pass and sent to the wrong table",
]


def pick_reason(reasons: list[str], rng: random.Random | None = None) -> str:
    return (rng or random).choice(reasons)
