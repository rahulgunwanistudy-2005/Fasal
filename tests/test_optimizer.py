from app.schemas import RecommendationRequest, RunMode
from app.services.recommendation import generate_recommendation


def test_balanced_policy_selects_chintamani_and_reconciles():
    receipt = generate_recommendation(RecommendationRequest(quantity_quintal=4), persist=False)
    assert receipt.action.market_name == "Chintamani APMC"
    assert receipt.action.day == 1
    assert receipt.risk.safety_gate_passed is True
    assert receipt.risk.probability_beat_baseline > 0.9
    assert abs(receipt.decomposition.reconciliation_error_inr) <= 0.01
    assert receipt.expected_uplift_inr > 1000


def test_risk_neutral_comparison_chases_bengaluru():
    receipt = generate_recommendation(RecommendationRequest(quantity_quintal=4), persist=False)
    highest = next(item for item in receipt.comparisons if item.label == "Highest expected revenue")
    safe = next(item for item in receipt.comparisons if item.label == "Fasal Safe")
    assert highest.action.market_name == "Bengaluru K.R. Market"
    assert highest.expected_net_inr > safe.expected_net_inr
    assert highest.lower_cvar_net_inr < safe.lower_cvar_net_inr


def test_safety_gate_returns_local_fallback():
    request = RecommendationRequest(
        quantity_quintal=4,
        min_probability_beat_baseline=1.0,
        min_p10_uplift_inr=5000,
    )
    receipt = generate_recommendation(request, persist=False)
    assert receipt.status == "safe_fallback"
    assert receipt.action.is_baseline is True
    assert receipt.expected_uplift_inr == 0


def test_distance_deadline_and_market_day_constraints_are_exposed():
    request = RecommendationRequest(quantity_quintal=4, max_distance_km=40, cash_deadline_days=1)
    receipt = generate_recommendation(request, persist=False)
    exclusions = receipt.solver.excluded_actions
    assert "distance_limit" in exclusions["KA-BENGALURU-KR-MARKET-d1"]
    assert "cash_deadline" in exclusions["KA-KOLAR-MULBAGAL-d2"]
    assert "market_closed" in exclusions["KA-KOLAR-BANGARPET-d3"]


def test_live_mode_cannot_silently_use_stale_data():
    request = RecommendationRequest(quantity_quintal=4, mode=RunMode.LIVE)
    receipt = generate_recommendation(request, persist=False)
    assert receipt.status == "safe_fallback"
    assert receipt.data_freshness.is_stale is True
    assert "data_stale" in receipt.risk.safety_gate_reasons
