from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, slots=True)
class QuantileForecast:
    p10: float
    p50: float
    p90: float
    training_end_index: int


def seasonal_quantile_forecast(
    history: np.ndarray,
    *,
    decision_index: int,
    horizon: int,
    seasonal_period: int = 7,
) -> QuantileForecast:
    """Transparent forecast using only values available at the decision index.

    The median is the last matching seasonal observation. Empirical seasonal residuals set the
    uncertainty width. The returned training cutoff makes leakage assertions explicit.
    """
    if history.ndim != 1 or history.size == 0:
        raise ValueError("history must be a non-empty one-dimensional array")
    if decision_index != history.size - 1:
        raise ValueError("history must end exactly at the decision index")
    if horizon < 1:
        raise ValueError("forecast horizon must be positive")
    if seasonal_period < 2:
        raise ValueError("seasonal period must be at least two")

    seasonal_index = max(0, history.size - seasonal_period + horizon - 1)
    seasonal_index = min(seasonal_index, history.size - 1)
    p50 = float(history[seasonal_index])
    if history.size > seasonal_period:
        residuals = history[seasonal_period:] - history[:-seasonal_period]
        residuals = residuals[-70:]
    else:
        residuals = np.diff(history)
    residual_scale = float(np.std(residuals)) if residuals.size else 0.0
    spread = max(90.0, residual_scale * (1 + 0.28 * horizon))
    return QuantileForecast(
        p10=max(1.0, p50 - 1.2816 * spread),
        p50=p50,
        p90=p50 + 1.2816 * spread,
        training_end_index=decision_index,
    )


def pinball_loss(actual: float, predicted: float, quantile: float) -> float:
    if not 0 < quantile < 1:
        raise ValueError("quantile must be between zero and one")
    error = actual - predicted
    return max(quantile * error, (quantile - 1) * error)
