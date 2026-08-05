import numpy as np

from app.core.scenarios import generate_correlated_scenarios
from app.services.replays import load_replay


def test_scenarios_are_seeded_non_negative_and_correlated():
    replay = load_replay("kolar-tomato-demo-001")
    first = generate_correlated_scenarios(replay.actions, replay.forecasts, count=500, seed=12)
    second = generate_correlated_scenarios(replay.actions, replay.forecasts, count=500, seed=12)
    assert first == second
    assert all(price > 0 for scenario in first for price in scenario.price_by_action_id.values())
    left = [scenario.price_by_action_id[replay.actions[0].action_id] for scenario in first]
    right = [scenario.price_by_action_id[replay.actions[1].action_id] for scenario in first]
    assert np.corrcoef(left, right)[0, 1] > 0.4


def test_scenario_marginals_track_quantiles():
    replay = load_replay("kolar-tomato-demo-001")
    scenarios = generate_correlated_scenarios(replay.actions, replay.forecasts, count=3000, seed=99)
    action = replay.actions[2]
    values = np.array([scenario.price_by_action_id[action.action_id] for scenario in scenarios])
    forecast = replay.forecasts[action.action_id]
    assert abs(np.quantile(values, 0.5) - forecast.p50) < 100
    assert abs(np.quantile(values, 0.1) - forecast.p10) < 150
    assert abs(np.quantile(values, 0.9) - forecast.p90) < 150
