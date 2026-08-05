from __future__ import annotations

from datetime import UTC, datetime
from statistics import mean
from typing import Literal
from uuid import uuid4

from app.core.domain import ScoredAction
from app.core.economics import calculate_economics, sellable_quantity
from app.core.optimizer import OptimizationResult
from app.schemas import (
    ActionView,
    BaselineView,
    DataFreshness,
    DecisionInputs,
    DecisionReceipt,
    EconomicsView,
    MoneyBreakdown,
    PlanComparison,
    Provenance,
    RecommendationRequest,
    RiskView,
    RunMode,
    SolverMetadata,
    UpliftDecomposition,
)
from app.services.integrity import compute_receipt_digest
from app.services.replays import ReplayBundle


def _round_money(value: float) -> float:
    return round(float(value), 2)


def _action_view(score: ScoredAction, quantity: float) -> ActionView:
    candidate = score.candidate
    return ActionView(
        action_id=candidate.action_id,
        action="sell" if candidate.day == 0 else "hold_then_sell",
        market_id=candidate.market.market_id,
        market_name=candidate.market.name,
        day=candidate.day,
        sale_window=candidate.sale_window,
        distance_km=candidate.market.distance_km,
        duration_minutes=candidate.market.duration_minutes,
        quantity_quintal=quantity,
        is_baseline=candidate.is_baseline,
    )


def _money_breakdown(score: ScoredAction) -> MoneyBreakdown:
    values = score.scenario_economics
    return MoneyBreakdown(
        gross_inr=_round_money(mean(item.gross_inr for item in values)),
        transport_inr=_round_money(mean(item.transport_inr for item in values)),
        commission_inr=_round_money(mean(item.commission_inr for item in values)),
        handling_inr=_round_money(mean(item.handling_inr for item in values)),
        packing_inr=_round_money(mean(item.packing_inr for item in values)),
        net_inr=_round_money(mean(item.net_inr for item in values)),
        sellable_quantity_quintal=round(mean(item.sellable_quantity_quintal for item in values), 3),
        estimated_spoilage_quantity_quintal=round(
            mean(item.estimated_spoilage_quantity_quintal for item in values), 3
        ),
    )


def _economics_view(score: ScoredAction) -> EconomicsView:
    return EconomicsView(
        expected_net_inr=_round_money(score.expected_net),
        p10_net_inr=_round_money(score.p10_net),
        lower_cvar_net_inr=_round_money(score.cvar_net),
        expected_price_inr_per_quintal=_round_money(mean(score.scenario_prices)),
        expected_breakdown=_money_breakdown(score),
    )


def _comparison(
    label: str,
    score: ScoredAction,
    baseline: ScoredAction,
    quantity: float,
    selected: bool,
) -> PlanComparison:
    paired = [a - b for a, b in zip(score.scenario_net, baseline.scenario_net, strict=True)]
    probability = sum(item > 0 for item in paired) / len(paired)
    return PlanComparison(
        label=label,
        action=_action_view(score, quantity),
        expected_net_inr=_round_money(score.expected_net),
        p10_net_inr=_round_money(score.p10_net),
        lower_cvar_net_inr=_round_money(score.cvar_net),
        probability_beat_baseline=round(probability, 4),
        selected=selected,
    )


def _decomposition(
    selected: ScoredAction,
    baseline: ScoredAction,
    request: RecommendationRequest,
) -> UpliftDecomposition:
    if selected.candidate.is_baseline:
        return UpliftDecomposition(
            price_effect_inr=0,
            spoilage_effect_inr=0,
            transport_effect_inr=0,
            commission_effect_inr=0,
            handling_effect_inr=0,
            packing_effect_inr=0,
            total_uplift_inr=0,
            reconciliation_error_inr=0,
        )

    candidate_price = mean(selected.scenario_prices)
    baseline_price = mean(baseline.scenario_prices)
    candidate_qty = sellable_quantity(
        request.quantity_quintal,
        request.spoilage_rate_per_day,
        selected.candidate.day,
    )
    baseline_qty = sellable_quantity(
        request.quantity_quintal,
        request.spoilage_rate_per_day,
        baseline.candidate.day,
    )
    candidate_econ = calculate_economics(
        selected.candidate,
        candidate_price,
        request.quantity_quintal,
        request.spoilage_rate_per_day,
    )
    baseline_econ = calculate_economics(
        baseline.candidate,
        baseline_price,
        request.quantity_quintal,
        request.spoilage_rate_per_day,
    )

    price_effect = candidate_qty * (candidate_price - baseline_price)
    spoilage_effect = (candidate_qty - baseline_qty) * baseline_price
    transport_effect = -(candidate_econ.transport_inr - baseline_econ.transport_inr)
    commission_effect = -(candidate_econ.commission_inr - baseline_econ.commission_inr)
    handling_effect = -(candidate_econ.handling_inr - baseline_econ.handling_inr)
    packing_effect = -(candidate_econ.packing_inr - baseline_econ.packing_inr)
    components = [
        price_effect,
        spoilage_effect,
        transport_effect,
        commission_effect,
        handling_effect,
        packing_effect,
    ]
    total = selected.expected_net - baseline.expected_net
    reconciliation = sum(components) - total
    return UpliftDecomposition(
        price_effect_inr=_round_money(price_effect),
        spoilage_effect_inr=_round_money(spoilage_effect),
        transport_effect_inr=_round_money(transport_effect),
        commission_effect_inr=_round_money(commission_effect),
        handling_effect_inr=_round_money(handling_effect),
        packing_effect_inr=_round_money(packing_effect),
        total_uplift_inr=_round_money(total),
        reconciliation_error_inr=_round_money(reconciliation),
    )


def _explanation_facts(result: OptimizationResult, request: RecommendationRequest) -> list[str]:
    selected = result.selected
    baseline = result.baseline
    facts = [
        f"{selected.candidate.market.name} has an expected net of "
        f"₹{selected.expected_net:,.0f} after costs.",
        f"The local-today baseline is ₹{baseline.expected_net:,.0f} after costs.",
        f"The chance of beating the local sale is {result.probability_beat_baseline * 100:.0f}%.",
        f"The worst-tail average net is ₹{selected.cvar_net:,.0f} at alpha {request.alpha:.2f}.",
    ]
    if result.used_safe_fallback:
        facts.append("The safety gate rejected the higher-scoring trip and returned local sale.")
    elif selected.candidate.day > 0:
        facts.append(
            "Holding is recommended only because the forecasted price gain remains positive "
            "after spoilage and travel costs."
        )
    return facts


def _plan_comparisons(
    result: OptimizationResult, request: RecommendationRequest
) -> list[PlanComparison]:
    selected = result.selected
    baseline = result.baseline
    quantity = request.quantity_quintal
    return [
        _comparison("Local today", baseline, baseline, quantity, selected is baseline),
        _comparison(
            "Highest expected revenue",
            result.risk_neutral,
            baseline,
            quantity,
            selected is result.risk_neutral,
        ),
        _comparison("Fasal Safe", selected, baseline, quantity, True),
    ]


def _freshness(mode: RunMode, replay: ReplayBundle) -> DataFreshness:
    is_stale = mode is RunMode.LIVE
    warning = "Live adapters are not configured. A frozen replay was used." if is_stale else None
    return DataFreshness(
        price_data_as_of=replay.raw["price_data_as_of"],
        route_data_as_of=replay.raw["route_data_as_of"],
        is_stale=is_stale,
        warning=warning,
    )


def _solver_metadata(result: OptimizationResult) -> SolverMetadata:
    return SolverMetadata(
        algorithm="finite-horizon whole-lot stochastic action optimizer with lower-tail CVaR",
        candidate_count=result.candidate_count,
        feasible_candidate_count=result.feasible_candidate_count,
        excluded_actions=result.excluded_actions,
        latency_ms=round(result.latency_ms, 3),
        objective="maximize (1-beta)*expected_net + beta*lower_CVaR",
    )


def _provenance(replay: ReplayBundle) -> Provenance:
    raw = replay.raw
    return Provenance(
        evidence_classification=raw["evidence_classification"],
        data_source=raw["data_source"],
        replay_id=raw["replay_id"],
        data_hash=replay.data_hash,
        model_version=raw["model_version"],
        solver_version=raw["solver_version"],
        scenario_seed=int(raw["scenario_seed"]),
        scenario_count=int(raw["scenario_count"]),
        generated_at=datetime.now(UTC).isoformat(),
        claim_safe=bool(raw.get("claim_safe", False)),
    )


def build_receipt(
    result: OptimizationResult,
    request: RecommendationRequest,
    replay: ReplayBundle,
    trace_id: str,
) -> DecisionReceipt:
    selected = result.selected
    baseline = result.baseline
    raw = replay.raw
    selected_action = _action_view(selected, request.quantity_quintal)
    baseline_action = _action_view(baseline, request.quantity_quintal)
    status: Literal["recommended", "safe_fallback"] = (
        "safe_fallback" if result.used_safe_fallback else "recommended"
    )

    receipt = DecisionReceipt(
        recommendation_id=f"rec_{uuid4().hex[:16]}",
        trace_id=trace_id,
        receipt_digest="0" * 64,
        mode=request.mode,
        status=status,
        action=selected_action,
        economics=_economics_view(selected),
        baseline=BaselineView(
            policy="nearest feasible mandi today",
            action=baseline_action,
            expected_net_inr=_round_money(baseline.expected_net),
            p10_net_inr=_round_money(baseline.p10_net),
        ),
        expected_uplift_inr=_round_money(result.expected_uplift),
        risk=RiskView(
            alpha=request.alpha,
            beta=request.resolved_risk_beta(),
            probability_beat_baseline=round(result.probability_beat_baseline, 4),
            p10_uplift_inr=_round_money(result.p10_uplift),
            lower_cvar_uplift_inr=_round_money(result.cvar_uplift),
            safety_gate_passed=result.safety_gate_passed,
            safety_gate_reasons=list(result.safety_gate_reasons),
        ),
        decomposition=_decomposition(selected, baseline, request),
        comparisons=_plan_comparisons(result, request),
        assumptions=[
            *list(raw["assumptions"]),
            f"Replay decisions use the frozen decision date {raw['decision_date']}; "
            "request harvest time is not used in replay mode.",
            f"Replay routes and forecasts are valid only for origin {raw['origin']} "
            f"and variety {raw.get('variety', 'other')}.",
        ],
        data_freshness=_freshness(request.mode, replay),
        fallback=baseline_action,
        explanation_facts=_explanation_facts(result, request),
        solver=_solver_metadata(result),
        provenance=_provenance(replay),
        decision_inputs=DecisionInputs(
            crop=request.crop,
            variety=request.variety,
            quantity_quintal=request.quantity_quintal,
            origin=request.origin,
            cash_deadline_days=request.cash_deadline_days,
            max_distance_km=request.max_distance_km,
            vehicle_capacity_quintal=request.vehicle_capacity_quintal,
            spoilage_rate_per_day=request.spoilage_rate_per_day,
            risk_profile=request.risk_profile,
            risk_beta=request.resolved_risk_beta(),
            alpha=request.alpha,
            min_probability_beat_baseline=request.min_probability_beat_baseline,
            min_p10_uplift_inr=request.min_p10_uplift_inr,
            min_expected_uplift_inr=request.min_expected_uplift_inr,
            mode=request.mode,
            replay_id=request.replay_id,
            language=request.language,
        ),
    )
    return receipt.model_copy(update={"receipt_digest": compute_receipt_digest(receipt)})
