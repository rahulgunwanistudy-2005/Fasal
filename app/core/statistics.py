from __future__ import annotations

from collections.abc import Sequence
from math import ceil
from statistics import mean


def quantile(values: Sequence[float], q: float) -> float:
    if not values:
        raise ValueError("values cannot be empty")
    if not 0 <= q <= 1:
        raise ValueError("q must be in [0, 1]")
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, ceil(q * len(ordered)) - 1))
    return ordered[index]


def lower_cvar(values: Sequence[float], alpha: float) -> float:
    if not values:
        raise ValueError("values cannot be empty")
    if not 0 < alpha < 1:
        raise ValueError("alpha must be between zero and one")
    ordered = sorted(values)
    tail_count = max(1, ceil((1 - alpha) * len(ordered)))
    return mean(ordered[:tail_count])


def probability_positive(values: Sequence[float]) -> float:
    if not values:
        raise ValueError("values cannot be empty")
    return sum(value > 0 for value in values) / len(values)
