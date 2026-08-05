from __future__ import annotations

from fastapi.testclient import TestClient

from app.main import app
from app.schemas import RecommendationRequest
from app.services.integrity import compute_receipt_digest, verify_receipt_digest
from app.services.recommendation import generate_recommendation


def test_receipt_digest_is_stable_across_volatile_ids_and_verifies():
    request = RecommendationRequest(quantity_quintal=4)
    first = generate_recommendation(request, persist=False)
    second = generate_recommendation(request, persist=False)
    assert first.recommendation_id != second.recommendation_id
    assert first.receipt_digest == second.receipt_digest
    assert verify_receipt_digest(first)
    assert compute_receipt_digest(first) == first.receipt_digest


def test_numeric_tampering_breaks_digest():
    receipt = generate_recommendation(RecommendationRequest(quantity_quintal=4), persist=False)
    tampered = receipt.model_copy(
        update={
            "economics": receipt.economics.model_copy(
                update={"expected_net_inr": receipt.economics.expected_net_inr + 1}
            )
        }
    )
    assert verify_receipt_digest(tampered) is False


def test_persisted_receipt_verification_endpoint():
    with TestClient(app) as client:
        response = client.post(
            "/v1/recommendations",
            json={"quantity_quintal": 4, "origin": "Kolar", "mode": "replay"},
        )
        receipt = response.json()
        verified = client.get(f"/v1/recommendations/{receipt['recommendation_id']}/verify")
    assert verified.status_code == 200
    body = verified.json()
    assert body["verified"] is True
    assert body["stored_digest"] == body["computed_digest"] == receipt["receipt_digest"]
