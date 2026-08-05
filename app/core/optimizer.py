from __future__ import annotations

from dataclasses import dataclass
from statistics import mean
from time import perf_counter

from app.core.domain import ActionCandidate, Forecast, Scenario, ScoredAction
from app.core.economics import calculate_economics
from app.core.statistics import lower_cvar, probability_positive, quantile
from app.schemas import RecommendationRequest


@dataclass(frozen=True, slots=True)
class OptimizationResult:
    selected: ScoredAction
    baseline: ScoredAction
    risk_neutral: ScoredAction
    expected_uplift: float
    p10_uplift: float
    cvar_uplift: float
    probability_beat_baseline: float
    safety_gate_passed: bool
    safety_gate_reasons: tuple[str, ...]
    used_safe_fallback: bool
    excluded_actions: dict[str, list[str]]
    candidate_count: int
    feasible_candidate_count: int
    latency_ms: float


def _score(
    candidate: ActionCandidate,
    scenarios: list[Scenario],
    request: RecommendationRequest,
) -> ScoredAction:
    prices = tuple(scenario.price_by_action_id[candidate.action_id] for scenario in scenarios)
    economics = tuple(
        calculate_economics(
            candidate,
            price,
            request.quantity_quintal,
            request.spoilage_rate_per_day,
        )
        for price in prices
    )
    nets = tuple(item.net_inr for item in economics)
    expected = mean(nets)
    cvar = lower_cvar(nets, request.alpha)
    beta = request.resolved_risk_beta()
    return ScoredAction(
        candidate=candidate,
        scenario_prices=prices,
        scenario_net=nets,
        scenario_economics=economics,
        expected_net=expected,
        p10_net=quantile(nets, 0.10),
        cvar_net=cvar,
        risk_adjusted_net=(1 - beta) * expected + beta * cvar,
    )


def _candidate_exclusions(
    candidate: ActionCandidate,
    forecasts: dict[str, Forecast],
    request: RecommendationRequest,
) -> list[str]:
    reasons: list[str] = []
    if not candidate.is_open:
        reasons.append("market_closed")
    if candidate.market.distance_km > request.max_distance_km:
        reasons.append("distance_limit")
    if candidate.day > request.cash_deadline_days:
        reasons.append("cash_deadline")
    if request.quantity_quintal > request.vehicle_capacity_quintal:
        reasons.append("vehicle_capacity")
    if candidate.action_id not in forecasts:
        reasons.append("forecast_missing")
    return reasons


def _partition_candidates(
    candidates: list[ActionCandidate],
    forecasts: dict[str, Forecast],
    request: RecommendationRequest,
) -> tuple[list[ActionCandidate], dict[str, list[str]]]:
    feasible: list[ActionCandidate] = []
    exclusions: dict[str, list[str]] = {}
    for candidate in candidates:
        reasons = _candidate_exclusions(candidate, forecasts, request)
        if reasons:
            exclusions[candidate.action_id] = reasons
        else:
            feasible.append(candidate)
    return feasible, exclusions


def _uplift_metrics(
    selected: ScoredAction,
    baseline: ScoredAction,
    alpha: float,
) -> tuple[float, float, float, float]:
    paired = tuple(
        candidate_net - baseline_net
        for candidate_net, baseline_net in zip(
            selected.scenario_net,
            baseline.scenario_net,
            strict=True,
        )
    )
    return (
        mean(paired),
        quantile(paired, 0.10),
        lower_cvar(paired, alpha),
        probability_positive(paired),
    )


def _safety_reasons(
    expected_uplift: float,
    p10_uplift: float,
    probability: float,
    request: RecommendationRequest,
    data_fresh: bool,
) -> list[str]:
    reasons: list[str] = []
    if probability < request.min_probability_beat_baseline:
        reasons.append("probability_below_threshold")
    if p10_uplift < request.min_p10_uplift_inr:
        reasons.append("p10_uplift_below_threshold")
    if expected_uplift < request.min_expected_uplift_inr:
        reasons.append("expected_uplift_below_margin")
    if not data_fresh:
        reasons.append("data_stale")
    return reasons


def optimize(
    candidates: list[ActionCandidate],
    forecasts: dict[str, Forecast],
    scenarios: list[Scenario],
    request: RecommendationRequest,
    *,
    data_fresh: bool,
) -> OptimizationResult:
    started = perf_counter()
    if not candidates:
        raise ValueError("at least one action candidate is required")
    if not scenarios:
        raise ValueError("at least one price scenario is required")

    feasible, exclusions = _partition_candidates(candidates, forecasts, request)
    baselines = [candidate for candidate in feasible if candidate.is_baseline]
    if len(baselines) != 1:
        raise ValueError("exactly one feasible local-today baseline is required")

    scores = [_score(candidate, scenarios, request) for candidate in feasible]
    baseline = next(score for score in scores if score.candidate.is_baseline)
    best_risk_adjusted = max(scores, key=lambda score: score.risk_adjusted_net)
    risk_neutral = max(scores, key=lambda score: score.expected_net)
    expected_uplift, p10_uplift, cvar_uplift, probability = _uplift_metrics(
        best_risk_adjusted, baseline, request.alpha
    )
    reasons = _safety_reasons(expected_uplift, p10_uplift, probability, request, data_fresh)
    gate_passed = not reasons or best_risk_adjusted.candidate.is_baseline
    selected = best_risk_adjusted if gate_passed else baseline
    used_fallback = selected.candidate.is_baseline and not best_risk_adjusted.candidate.is_baseline

    if selected.candidate.is_baseline:
        expected_uplift = p10_uplift = cvar_uplift = probability = 0.0

    return OptimizationResult(
        selected=selected,
        baseline=baseline,
        risk_neutral=risk_neutral,
        expected_uplift=expected_uplift,
        p10_uplift=p10_uplift,
        cvar_uplift=cvar_uplift,
        probability_beat_baseline=probability,
        safety_gate_passed=gate_passed,
        safety_gate_reasons=tuple(reasons),
        used_safe_fallback=used_fallback,
        excluded_actions=exclusions,
        candidate_count=len(candidates),
        feasible_candidate_count=len(feasible),
        latency_ms=(perf_counter() - started) * 1000,
    )
