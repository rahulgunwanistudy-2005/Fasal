#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.schemas import RecommendationRequest  # noqa: E402
from app.services.integrity import verify_receipt_digest  # noqa: E402
from app.services.recommendation import generate_recommendation  # noqa: E402
from app.services.replays import load_replay  # noqa: E402

OUTPUT = ROOT / "submission" / "artifacts" / "demo_receipt.json"


def main() -> None:
    replay = load_replay("kolar-tomato-demo-001")
    request = RecommendationRequest(
        crop="tomato",
        variety="other",
        quantity_quintal=4,
        origin="Kolar, Karnataka",
        cash_deadline_days=3,
        max_distance_km=85,
        risk_profile="balanced",
        mode="replay",
    )
    receipt = generate_recommendation(request, persist=False)
    receipt = receipt.model_copy(
        update={
            "recommendation_id": "rec_0000000000000000",
            "trace_id": "trace_reproducible_demo",
            "provenance": receipt.provenance.model_copy(
                update={"generated_at": "2026-08-05T00:00:00+00:00"}
            ),
            "solver": receipt.solver.model_copy(update={"latency_ms": 0.0}),
        }
    )
    if receipt.provenance.data_hash != replay.data_hash:
        raise RuntimeError("replay data hash mismatch")
    if abs(receipt.decomposition.reconciliation_error_inr) > 0.01:
        raise RuntimeError("receipt rupee decomposition does not reconcile")
    if not verify_receipt_digest(receipt):
        raise RuntimeError("receipt digest verification failed")
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(receipt.model_dump_json(indent=2) + "\n", encoding="utf-8")
    print(
        f"{receipt.action.market_name} | {receipt.action.sale_window} | "
        f"expected net INR {receipt.economics.expected_net_inr:.2f} | "
        f"uplift INR {receipt.expected_uplift_inr:.2f}"
    )
    print(f"replay SHA-256: {replay.data_hash}")
    print(f"receipt SHA-256 digest: {receipt.receipt_digest}")
    print(f"saved: {OUTPUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
