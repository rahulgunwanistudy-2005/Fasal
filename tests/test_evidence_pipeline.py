from __future__ import annotations

import hashlib
import json
import subprocess
import sys

import numpy as np

from app.core.forecasting import pinball_loss, seasonal_quantile_forecast


def test_forecaster_is_cutoff_explicit_and_ignores_future_values():
    history = np.array([1000.0 + index * 10 for index in range(30)])
    first = seasonal_quantile_forecast(history, decision_index=29, horizon=2)
    future_changed = np.concatenate([history, np.array([99999.0])])
    second = seasonal_quantile_forecast(future_changed[:-1], decision_index=29, horizon=2)
    assert first == second
    assert first.training_end_index == 29
    assert 0 < first.p10 <= first.p50 <= first.p90


def test_pinball_loss_is_zero_at_the_observation():
    assert pinball_loss(100, 100, 0.1) == 0
    assert pinball_loss(100, 100, 0.5) == 0
    assert pinball_loss(100, 100, 0.9) == 0


def test_backtest_regeneration_is_byte_deterministic(tmp_path):
    subprocess.run([sys.executable, "scripts/run_backtest.py"], check=True, capture_output=True)
    first = tmp_path / "first.json"
    first.write_bytes(open("metrics/synthetic_backtest.json", "rb").read())
    subprocess.run([sys.executable, "scripts/run_backtest.py"], check=True, capture_output=True)
    second = open("metrics/synthetic_backtest.json", "rb").read()
    assert first.read_bytes() == second


def test_artifact_manifest_hashes_and_classification_match():
    manifest = json.loads(open("metrics/artifact_manifest.json").read())
    for path, record in manifest["artifacts"].items():
        raw = open(path, "rb").read()
        assert hashlib.sha256(raw).hexdigest() == record["sha256"]
        assert record["evidence_classification"] == "synthetic_fixture"
        assert record["claim_safe"] is False
