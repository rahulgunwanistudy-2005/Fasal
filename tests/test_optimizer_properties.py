from __future__ import annotations

from dataclasses import replace

from app.core.economics import calculate_economics, sellable_quantity
from app.schemas import RecommendationRequest
from app.services.recommendation import generate_recommendation
from app.services.replays import load_replay


def test_whole_lot_conservation_and_non_negative_sellable_quantity():
    for quantity in (0.1, 1.0, 4.0, 9.5):
        for rate in (0.0, 0.02, 0.15, 0.49):
            for day in range(8):
                sellable = sellable_quantity(quantity, rate, day)
                assert 0 <= sellable <= quantity
                assert abs(sellable + (quantity - sellable) - quantity) < 1e-12


def test_selected_action_is_feasible_for_property_style_request_grid():
    for distance in (5, 40, 85):
        for deadline in (0, 1, 3):
            for beta in (0.0, 0.55, 1.0):
                receipt = generate_recommendation(
                    RecommendationRequest(
                        quantity_quintal=4,
                        max_distance_km=distance,
                        cash_deadline_days=deadline,
                        risk_beta=beta,
                    ),
                    persist=False,
                )
                assert receipt.action.action_id not in receipt.solver.excluded_actions
                assert receipt.action.distance_km <= distance
                assert receipt.action.day <= deadline


def test_increasing_any_market_cost_cannot_improve_same_action_net():
    replay = load_replay("kolar-tomato-demo-001")
    action = next(item for item in replay.actions if not item.is_baseline and item.is_open)
    original = calculate_economics(action, 2500, 4, 0.045).net_inr
    changes = {
        "fixed_transport_inr": action.market.fixed_transport_inr + 100,
        "handling_inr": action.market.handling_inr + 100,
        "packing_inr": action.market.packing_inr + 100,
        "commission_rate": action.market.commission_rate + 0.01,
    }
    for field, value in changes.items():
        expensive = replace(action, market=replace(action.market, **{field: value}))
        assert calculate_economics(expensive, 2500, 4, 0.045).net_inr < original


def test_risk_extremes_and_alpha_sensitivity_remain_feasible_and_deterministic():
    signatures: dict[tuple[float, float], tuple] = {}
    for beta in (0.0, 1.0):
        for alpha in (0.60, 0.90, 0.98):
            request = RecommendationRequest(quantity_quintal=4, risk_beta=beta, alpha=alpha)
            first = generate_recommendation(request, persist=False)
            second = generate_recommendation(request, persist=False)
            signature = (
                first.action.action_id,
                first.economics.expected_net_inr,
                first.economics.lower_cvar_net_inr,
            )
            assert signature == (
                second.action.action_id,
                second.economics.expected_net_inr,
                second.economics.lower_cvar_net_inr,
            )
            assert first.action.action_id not in first.solver.excluded_actions
            signatures[(beta, alpha)] = signature
    assert signatures[(0.0, 0.90)][0] != signatures[(1.0, 0.90)][0]
