from app.core.economics import calculate_economics, sellable_quantity
from app.services.replays import load_replay


def test_spoilage_is_monotonic_and_not_double_counted():
    assert sellable_quantity(4, 0.05, 0) == 4
    assert sellable_quantity(4, 0.05, 1) < 4
    assert sellable_quantity(4, 0.05, 2) < sellable_quantity(4, 0.05, 1)


def test_net_revenue_reconciles_exactly():
    replay = load_replay("kolar-tomato-demo-001")
    action = next(item for item in replay.actions if item.action_id.endswith("CHINTAMANI-d1"))
    result = calculate_economics(action, 2500, 4, 0.045)
    expected = (
        result.gross_inr
        - result.transport_inr
        - result.commission_inr
        - result.handling_inr
        - result.packing_inr
    )
    assert abs(result.net_inr - expected) < 1e-9


def test_increasing_transport_cannot_increase_net():
    replay = load_replay("kolar-tomato-demo-001")
    local = next(item for item in replay.actions if item.is_baseline)
    close = calculate_economics(local, 1800, 4, 0.045)
    from dataclasses import replace

    expensive_market = replace(
        local.market, fixed_transport_inr=local.market.fixed_transport_inr + 500
    )
    expensive_action = replace(local, market=expensive_market)
    expensive = calculate_economics(expensive_action, 1800, 4, 0.045)
    assert expensive.net_inr == close.net_inr - 500
