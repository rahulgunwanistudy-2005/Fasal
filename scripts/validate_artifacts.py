#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.schemas import BacktestSummary, DecisionReceipt  # noqa: E402
from app.services.integrity import verify_receipt_digest  # noqa: E402
from app.services.replays import load_replay  # noqa: E402


def main() -> None:
    replay = load_replay("kolar-tomato-demo-001")
    assert replay.raw["evidence_classification"] == "synthetic_fixture"
    assert replay.raw["claim_safe"] is False
    assert sum(1 for action in replay.actions if action.is_baseline) == 1
    assert all(
        forecast.p10 <= forecast.p50 <= forecast.p90 for forecast in replay.forecasts.values()
    )
    synthetic_path = ROOT / "metrics/synthetic_backtest.json"
    latest_path = ROOT / "metrics/latest_submission_metrics.json"
    metrics = BacktestSummary.model_validate(json.loads(synthetic_path.read_text()))
    latest = BacktestSummary.model_validate(json.loads(latest_path.read_text()))
    assert metrics.claim_safe is False
    assert metrics.evidence_classification == "synthetic_fixture"
    assert latest.model_dump(mode="json") == metrics.model_dump(mode="json")
    manifest_path = ROOT / "metrics/artifact_manifest.json"
    manifest = json.loads(manifest_path.read_text())
    for relative, expected in manifest["artifacts"].items():
        payload = (ROOT / relative).read_bytes()
        assert hashlib.sha256(payload).hexdigest() == expected["sha256"]
        assert expected["evidence_classification"] == "synthetic_fixture"
        assert expected["claim_safe"] is False
    demo_path = ROOT / "submission" / "artifacts" / "demo_receipt.json"
    demo = DecisionReceipt.model_validate(json.loads(demo_path.read_text()))
    assert demo.provenance.data_hash == replay.data_hash
    assert abs(demo.decomposition.reconciliation_error_inr) <= 0.01
    assert verify_receipt_digest(demo)
    print("artifact validation passed")


if __name__ == "__main__":
    main()
