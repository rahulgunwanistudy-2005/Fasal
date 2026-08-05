from fastapi.testclient import TestClient

from app.main import app

client = TestClient(app)


def test_health_and_static_app():
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["numeric_authority"] == "deterministic_solver"
    page = client.get("/")
    assert page.status_code == 200
    assert "Run Judge Mode" in page.text
    assert page.headers["x-content-type-options"] == "nosniff"


def test_recommendation_contract_and_persistence():
    payload = {
        "crop": "tomato",
        "quantity_quintal": 4,
        "origin": "Kolar, Karnataka",
        "harvest_time": "2026-08-05T10:00:00+05:30",
        "cash_deadline_days": 3,
        "max_distance_km": 85,
        "mode": "replay",
    }
    response = client.post("/v1/recommendations", json=payload)
    assert response.status_code == 200, response.text
    receipt = response.json()
    assert receipt["action"]["market_name"] == "Chintamani APMC"
    assert receipt["provenance"]["evidence_classification"] == "synthetic_fixture"
    assert receipt["provenance"]["claim_safe"] is False
    stored = client.get(f"/v1/recommendations/{receipt['recommendation_id']}")
    assert stored.status_code == 200
    assert stored.json()["trace_id"] == receipt["trace_id"]


def test_invalid_and_oversize_requests_are_rejected():
    invalid = client.post("/v1/recommendations", json={"quantity_quintal": -2})
    assert invalid.status_code == 422
    oversize = client.post(
        "/v1/constraints/extract", json={"transcript": "x" * 1001, "language": "en"}
    )
    assert oversize.status_code == 422


def test_replay_and_backtest_evidence_are_labeled():
    replays = client.get("/v1/replays")
    assert replays.status_code == 200
    assert replays.json()[0]["evidence_classification"] == "synthetic_fixture"
    summary = client.get("/v1/backtest/summary")
    assert summary.status_code == 200
    assert summary.json()["claim_safe"] is False
