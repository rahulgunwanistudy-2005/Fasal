import json
from pathlib import Path


def test_no_historical_claim_is_hidden_in_metrics():
    metrics = json.loads(Path("metrics/synthetic_backtest.json").read_text())
    assert metrics["evidence_classification"] == "synthetic_fixture"
    assert metrics["claim_safe"] is False
    assert "generated market series" in metrics["warning"]
    assert json.loads(Path("metrics/latest_submission_metrics.json").read_text()) == metrics


def test_frontend_discloses_synthetic_fixture():
    html = Path("app/static/index.html").read_text()
    assert "clearly labeled synthetic replay" in html
    assert "not a historical farmer-impact claim" in html
