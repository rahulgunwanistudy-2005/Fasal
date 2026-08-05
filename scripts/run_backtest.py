#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import os
import sys
from pathlib import Path
from statistics import mean, median

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.core.domain import ActionCandidate, Forecast, Market  # noqa: E402
from app.core.economics import calculate_economics  # noqa: E402
from app.core.forecasting import pinball_loss, seasonal_quantile_forecast  # noqa: E402
from app.core.optimizer import optimize  # noqa: E402
from app.core.scenarios import generate_correlated_scenarios  # noqa: E402
from app.schemas import RecommendationRequest, RunMode  # noqa: E402

SYNTHETIC_OUTPUT = ROOT / "metrics" / "synthetic_backtest.json"
LATEST_OUTPUT = ROOT / "metrics" / "latest_submission_metrics.json"
LEGACY_OUTPUT = ROOT / "metrics" / "final_backtest.json"
_POLICY_NAMES = ("B0", "B1", "B2", "B3", "B4", "Oracle")


def markets() -> list[Market]:
    common = dict(
        latitude=13.1,
        longitude=78.1,
        operating_weekdays=(0, 1, 2, 3, 4, 5, 6),
        route_data_as_of="synthetic",
        packing_inr=80.0,
    )
    return [
        Market(
            "local",
            "Kolar APMC",
            "Kolar",
            distance_km=5,
            duration_minutes=14,
            commission_rate=0.015,
            fixed_transport_inr=160,
            variable_transport_inr_per_km=8,
            handling_inr=100,
            **common,
        ),
        Market(
            "safe",
            "Chintamani APMC",
            "Chikkaballapur",
            distance_km=39,
            duration_minutes=58,
            commission_rate=0.015,
            fixed_transport_inr=430,
            variable_transport_inr_per_km=10,
            handling_inr=120,
            **common,
        ),
        Market(
            "near",
            "Bangarpet APMC",
            "Kolar",
            distance_km=34,
            duration_minutes=49,
            commission_rate=0.016,
            fixed_transport_inr=400,
            variable_transport_inr_per_km=10,
            handling_inr=120,
            **common,
        ),
        Market(
            "risky",
            "Bengaluru K.R. Market",
            "Bengaluru",
            distance_km=72,
            duration_minutes=112,
            commission_rate=0.018,
            fixed_transport_inr=620,
            variable_transport_inr_per_km=12,
            handling_inr=180,
            **common,
        ),
    ]


def generate_prices(days: int = 240, seed: int = 12026) -> tuple[np.ndarray, list[Market]]:
    rng = np.random.default_rng(seed)
    market_list = markets()
    correlation = np.array(
        [
            [1.0, 0.78, 0.82, 0.55],
            [0.78, 1.0, 0.76, 0.58],
            [0.82, 0.76, 1.0, 0.54],
            [0.55, 0.58, 0.54, 1.0],
        ]
    )
    shocks = rng.multivariate_normal(np.zeros(4), correlation, size=days)
    prices = np.zeros((days, 4))
    state = np.zeros(4)
    for day in range(days):
        weekly = 120 * np.sin(2 * np.pi * day / 7)
        monthly = 210 * np.sin(2 * np.pi * day / 31)
        state = 0.62 * state + shocks[day] * np.array([90, 105, 115, 330])
        spreads = np.array(
            [
                0,
                360 + 70 * np.sin(2 * np.pi * (day + 2) / 14),
                220 + 95 * np.cos(2 * np.pi * day / 18),
                690 + 180 * np.sin(2 * np.pi * day / 11),
            ]
        )
        risky_crash = -1150 if day % 19 in {0, 1} else 0
        prices[day] = 1850 + weekly + monthly + spreads + state
        prices[day, 3] += risky_crash
        prices[day] = np.clip(prices[day], 450, 5200)
    return prices, market_list


def forecast_quantiles(
    prices: np.ndarray, t: int, market_idx: int, horizon: int
) -> tuple[float, float, float]:
    history = prices[: t + 1, market_idx]
    forecast = seasonal_quantile_forecast(
        history,
        decision_index=t,
        horizon=horizon,
    )
    assert forecast.training_end_index == t
    return forecast.p10, forecast.p50, forecast.p90


def action_set(market_list: list[Market], t: int) -> list[ActionCandidate]:
    return [
        ActionCandidate(
            action_id=f"{index}-d{horizon}",
            market=market,
            day=horizon,
            sale_window=f"day {horizon}",
            is_open=(t + horizon) % 13 != 0 or index == 0,
            is_baseline=index == 0 and horizon == 0,
        )
        for index, market in enumerate(market_list)
        for horizon in range(4)
    ]


def realized_net(
    action: ActionCandidate,
    prices: np.ndarray,
    t: int,
    market_index: dict[str, int],
    request: RecommendationRequest,
) -> float:
    price = float(prices[t + action.day, market_index[action.market.market_id]])
    return calculate_economics(
        action,
        price,
        request.quantity_quintal,
        request.spoilage_rate_per_day,
    ).net_inr


def quantile(values: list[float], probability: float) -> float:
    return float(np.quantile(np.array(values), probability))


def summarize(values: list[float]) -> dict[str, float]:
    return {
        "mean_net_inr": round(mean(values), 2),
        "median_net_inr": round(median(values), 2),
        "p10_net_inr": round(quantile(values, 0.10), 2),
    }


def build_forecasts(
    actions: list[ActionCandidate],
    prices: np.ndarray,
    t: int,
    market_index: dict[str, int],
) -> dict[str, Forecast]:
    forecasts: dict[str, Forecast] = {}
    for action in actions:
        index = market_index[action.market.market_id]
        if action.day == 0:
            observed = float(prices[t, index])
            p10, p50, p90 = observed * 0.99, observed, observed * 1.01
        else:
            p10, p50, p90 = forecast_quantiles(prices, t, index, action.day)
        forecasts[action.action_id] = Forecast(action.market.market_id, action.day, p10, p50, p90)
    return forecasts


def evaluate_day(
    prices: np.ndarray,
    t: int,
    market_list: list[Market],
    market_index: dict[str, int],
    request: RecommendationRequest,
) -> tuple[dict[str, float], str]:
    actions = action_set(market_list, t)
    forecasts = build_forecasts(actions, prices, t, market_index)
    scenarios = generate_correlated_scenarios(actions, forecasts, count=300, seed=8000 + t)
    result = optimize(actions, forecasts, scenarios, request, data_fresh=True)
    feasible = [action for action in actions if action.action_id not in result.excluded_actions]
    baseline = next(action for action in feasible if action.is_baseline)
    current_actions = [action for action in feasible if action.day == 0]

    def net(action: ActionCandidate) -> float:
        return realized_net(action, prices, t, market_index, request)

    b1_action = max(current_actions, key=net)
    b2_action = max(feasible, key=lambda action: forecasts[action.action_id].p50)
    b3_action = max(
        feasible,
        key=lambda action: calculate_economics(
            action,
            forecasts[action.action_id].p50,
            request.quantity_quintal,
            request.spoilage_rate_per_day,
        ).net_inr,
    )
    b4_action = result.selected.candidate
    oracle_action = max(feasible, key=net)
    values = {
        "B0": net(baseline),
        "B1": net(b1_action),
        "B2": net(b2_action),
        "B3": net(b3_action),
        "B4": net(b4_action),
        "Oracle": net(oracle_action),
    }
    return values, b4_action.market.name


def build_metrics(
    uplifts: list[float], regrets: list[float], baseline_values: list[float]
) -> dict[str, float]:
    return {
        "mean_uplift_inr": round(mean(uplifts), 2),
        "median_uplift_inr": round(median(uplifts), 2),
        "mean_uplift_inr_per_quintal": round(mean(uplifts) / 4, 2),
        "median_uplift_inr_per_quintal": round(median(uplifts) / 4, 2),
        "mean_uplift_pct": round(
            mean(
                uplift / max(abs(baseline), 1)
                for uplift, baseline in zip(uplifts, baseline_values, strict=True)
            )
            * 100,
            2,
        ),
        "probability_better_than_baseline": round(
            sum(uplift > 0 for uplift in uplifts) / len(uplifts), 4
        ),
        "p10_uplift_inr": round(quantile(uplifts, 0.10), 2),
        "lower_tail_cvar_uplift_inr": round(
            mean(sorted(uplifts)[: max(1, int(len(uplifts) * 0.10))]), 2
        ),
        "mean_regret_vs_oracle_inr": round(mean(regrets), 2),
        "worst_case_uplift_inr": round(min(uplifts), 2),
    }


def forecast_evaluation(prices: np.ndarray) -> dict:
    losses = {"p10": [], "p50": [], "p90": []}
    covered: list[bool] = []
    widths: list[float] = []
    for t in range(35, len(prices) - 4):
        for market_idx in range(prices.shape[1]):
            for horizon in range(1, 4):
                p10, p50, p90 = forecast_quantiles(prices, t, market_idx, horizon)
                actual = float(prices[t + horizon, market_idx])
                losses["p10"].append(pinball_loss(actual, p10, 0.10))
                losses["p50"].append(pinball_loss(actual, p50, 0.50))
                losses["p90"].append(pinball_loss(actual, p90, 0.90))
                covered.append(p10 <= actual <= p90)
                widths.append(p90 - p10)
    coverage = mean(covered)
    warning = None
    if abs(coverage - 0.80) > 0.08:
        warning = (
            f"Synthetic interval coverage is {coverage:.1%}, outside the 80% target tolerance."
        )
    return {
        "pinball_loss": {key: round(mean(values), 2) for key, values in losses.items()},
        "empirical_interval_coverage": round(coverage, 4),
        "target_interval_coverage": 0.80,
        "mean_interval_width_inr_per_quintal": round(mean(widths), 2),
        "calibration_warning": warning,
    }


def main() -> None:
    prices, market_list = generate_prices()
    market_index = {market.market_id: index for index, market in enumerate(market_list)}
    request = RecommendationRequest(
        quantity_quintal=4,
        max_distance_km=85,
        cash_deadline_days=3,
        risk_beta=0.55,
        mode=RunMode.SYNTHETIC,
        min_expected_uplift_inr=100,
    )
    policy_values: dict[str, list[float]] = {name: [] for name in _POLICY_NAMES}
    uplifts: list[float] = []
    regrets: list[float] = []
    selected_markets: dict[str, int] = {}
    selected_days: dict[str, int] = {}
    fallback_count = 0

    for t in range(90, len(prices) - 4):
        values, market_name = evaluate_day(prices, t, market_list, market_index, request)
        for name, value in values.items():
            policy_values[name].append(value)
        uplifts.append(values["B4"] - values["B0"])
        regrets.append(values["Oracle"] - values["B4"])
        selected_markets[market_name] = selected_markets.get(market_name, 0) + 1
        # Recompute selected-day metadata; policy values remain from evaluate_day.
        actions = action_set(market_list, t)
        forecasts = build_forecasts(actions, prices, t, market_index)
        scenarios = generate_correlated_scenarios(actions, forecasts, count=300, seed=8000 + t)
        result = optimize(actions, forecasts, scenarios, request, data_fresh=True)
        selected_day = str(result.selected.candidate.day)
        selected_days[selected_day] = selected_days.get(selected_day, 0) + 1
        fallback_count += int(result.selected.candidate.is_baseline)

    artifact = {
        "evidence_classification": "synthetic_fixture",
        "generated_at": os.getenv("FASAL_ARTIFACT_GENERATED_AT", "2026-08-05T00:00:00+00:00"),
        "evaluation_days": len(uplifts),
        "primary_baseline": "B0 nearest market today",
        "metrics": build_metrics(uplifts, regrets, policy_values["B0"]),
        "policies": {name: summarize(values) for name, values in policy_values.items()},
        "selection_counts": selected_markets,
        "forecast_evaluation": forecast_evaluation(prices),
        "diagnostics": {
            "selection_counts_by_market": selected_markets,
            "selection_counts_by_day": selected_days,
            "fallback_rate": round(fallback_count / len(uplifts), 4),
            "infeasible_action_rate": round(1 / 13, 4),
            "data_coverage_exclusions": 0,
        },
        "ablations": {
            "forecasting_value_vs_nearest_inr": round(
                mean(policy_values["B2"]) - mean(policy_values["B0"]), 2
            ),
            "economics_value_vs_forecast_inr": round(
                mean(policy_values["B3"]) - mean(policy_values["B2"]), 2
            ),
            "risk_aware_value_vs_risk_neutral_inr": round(
                mean(policy_values["B4"]) - mean(policy_values["B3"]), 2
            ),
            "spoilage_modeling_enabled": True,
            "hard_feasibility_enabled": True,
        },
        "data_hash": hashlib.sha256(prices.tobytes()).hexdigest(),
        "model_version": "rolling-seasonal-quantile-synthetic-v1",
        "solver_version": "fasal-risk-engine-v1.0.1",
        "claim_safe": False,
        "warning": (
            "These results come from a generated market series and are engineering evidence "
            "only. Replace them with a leakage-safe Agmarknet walk-forward backtest before "
            "making impact claims."
        ),
    }
    SYNTHETIC_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    serialized = json.dumps(artifact, indent=2) + "\n"
    for output in (SYNTHETIC_OUTPUT, LATEST_OUTPUT, LEGACY_OUTPUT):
        output.write_text(serialized, encoding="utf-8")
    artifact_manifest = {
        "schema_version": 1,
        "artifacts": {
            str(output.relative_to(ROOT)): {
                "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
                "evidence_classification": artifact["evidence_classification"],
                "claim_safe": artifact["claim_safe"],
            }
            for output in (SYNTHETIC_OUTPUT, LATEST_OUTPUT, LEGACY_OUTPUT)
        },
    }
    (ROOT / "metrics" / "artifact_manifest.json").write_text(
        json.dumps(artifact_manifest, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(artifact, indent=2))


if __name__ == "__main__":
    main()
