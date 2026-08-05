from __future__ import annotations

from math import exp
from statistics import NormalDist

import numpy as np

from app.core.domain import ActionCandidate, Forecast, Scenario

_Z10 = NormalDist().inv_cdf(0.10)
_Z90 = NormalDist().inv_cdf(0.90)


def _price_from_z(z: float, forecast: Forecast) -> float:
    if z < 0:
        slope = (forecast.p50 - forecast.p10) / abs(_Z10)
        value = forecast.p50 + slope * z
    else:
        slope = (forecast.p90 - forecast.p50) / _Z90
        value = forecast.p50 + slope * z
    floor = max(1.0, forecast.p10 * 0.35)
    ceiling = max(forecast.p90 * 1.75, forecast.p90 + 1)
    return float(min(ceiling, max(floor, value)))


def _correlation_matrix(actions: list[ActionCandidate]) -> np.ndarray:
    size = len(actions)
    matrix = np.eye(size, dtype=float)
    for i, left in enumerate(actions):
        for j in range(i + 1, size):
            right = actions[j]
            same_market = left.market.market_id == right.market.market_id
            market_component = 0.88 if same_market else 0.64
            time_component = exp(-0.34 * abs(left.day - right.day))
            distance_component = exp(-abs(left.market.distance_km - right.market.distance_km) / 170)
            corr = market_component * time_component * distance_component
            matrix[i, j] = corr
            matrix[j, i] = corr
    matrix += np.eye(size) * 1e-8
    return matrix


def generate_correlated_scenarios(
    actions: list[ActionCandidate],
    forecasts: dict[str, Forecast],
    *,
    count: int = 500,
    seed: int = 4026,
) -> list[Scenario]:
    if count < 20:
        raise ValueError("at least 20 scenarios are required")
    missing = [action.action_id for action in actions if action.action_id not in forecasts]
    if missing:
        raise ValueError(f"missing forecasts for actions: {missing}")

    correlation = _correlation_matrix(actions)
    try:
        factor = np.linalg.cholesky(correlation)
    except np.linalg.LinAlgError:
        eigenvalues, eigenvectors = np.linalg.eigh(correlation)
        repaired = eigenvectors @ np.diag(np.clip(eigenvalues, 1e-6, None)) @ eigenvectors.T
        factor = np.linalg.cholesky(repaired)

    rng = np.random.default_rng(seed)
    independent = rng.standard_normal((count, len(actions)))
    correlated = independent @ factor.T

    scenarios: list[Scenario] = []
    for scenario_id, row in enumerate(correlated):
        prices = {
            action.action_id: _price_from_z(float(row[index]), forecasts[action.action_id])
            for index, action in enumerate(actions)
        }
        scenarios.append(Scenario(scenario_id=scenario_id, price_by_action_id=prices))
    return scenarios
