from __future__ import annotations

import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.schemas import RecommendationRequest
from app.services.recommendation import generate_recommendation
from app.services.replays import load_replay


def recommendation_payload(**overrides):
    payload = {
        "crop": "tomato",
        "variety": "other",
        "quantity_quintal": 4,
        "origin": "Kolar, Karnataka",
        "cash_deadline_days": 3,
        "max_distance_km": 85,
        "vehicle_capacity_quintal": 10,
        "mode": "replay",
    }
    payload.update(overrides)
    return payload


@pytest.mark.parametrize(
    ("payload", "expected_fragment"),
    [
        (recommendation_payload(crop="potato"), "tomato"),
        (recommendation_payload(variety="hybrid"), "variety other"),
        (recommendation_payload(origin="Mysuru"), "Kolar"),
        (recommendation_payload(quantity_quintal=0), "greater_than"),
        (recommendation_payload(quantity_quintal=-1), "greater_than"),
        (recommendation_payload(quantity_quintal=101), "less_than_equal"),
        (
            recommendation_payload(quantity_quintal=11, vehicle_capacity_quintal=10),
            "vehicle capacity",
        ),
        (recommendation_payload(cash_deadline_days=8), "less_than_equal"),
        (recommendation_payload(unknown_field=True), "extra_forbidden"),
    ],
)
def test_invalid_recommendation_inputs_are_structured_422(payload, expected_fragment):
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/v1/recommendations", json=payload)
    assert response.status_code == 422
    assert expected_fragment in response.text
    assert response.json()["trace_id"].startswith("trace_")


def test_malformed_json_is_a_structured_422():
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post(
            "/v1/recommendations",
            content=b'{"crop":',
            headers={"Content-Type": "application/json"},
        )
    assert response.status_code == 422
    assert response.json()["trace_id"].startswith("trace_")


@pytest.mark.parametrize("literal", ["NaN", "Infinity", "-Infinity"])
def test_non_finite_json_quantity_is_rejected(literal):
    body = json.dumps(recommendation_payload()).replace("4", literal, 1)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post(
            "/v1/recommendations", content=body, headers={"Content-Type": "application/json"}
        )
    assert response.status_code == 422


def test_too_short_distance_never_selects_a_non_local_market():
    receipt = generate_recommendation(
        RecommendationRequest(quantity_quintal=4, max_distance_km=5), persist=False
    )
    assert receipt.action.is_baseline is True
    assert all(
        "distance_limit" in reasons
        for action_id, reasons in receipt.solver.excluded_actions.items()
        if action_id != receipt.baseline.action.action_id
    )


def test_closed_attractive_market_and_missing_forecast_are_excluded():
    replay = load_replay("kolar-tomato-demo-001")
    closed = next(action for action in replay.actions if not action.is_open)
    request = RecommendationRequest(quantity_quintal=4)
    receipt = generate_recommendation(request, persist=False)
    assert "market_closed" in receipt.solver.excluded_actions[closed.action_id]


def test_database_failure_returns_deliberate_503(monkeypatch):
    from app.services import database

    def unavailable(*_args, **_kwargs):
        raise sqlite3.OperationalError("simulated unavailable store")

    monkeypatch.setattr(database, "save_receipt", unavailable)
    monkeypatch.setattr("app.services.recommendation.save_receipt", unavailable)
    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.post("/v1/recommendations", json=recommendation_payload())
    assert response.status_code == 503
    assert response.json()["detail"] == "decision receipt storage is temporarily unavailable"
    assert "simulated unavailable store" not in response.text


def test_unknown_and_malformed_receipt_ids_are_deliberate():
    with TestClient(app, raise_server_exceptions=False) as client:
        malformed = client.get("/v1/recommendations/not-valid")
        unknown = client.get("/v1/recommendations/rec_0000000000000000")
    assert malformed.status_code == 400
    assert unknown.status_code == 404


def test_corrupt_replay_json_is_rejected(tmp_path: Path, monkeypatch):
    from app.services import replays

    (tmp_path / "broken-replay.json").write_text("{not json")
    monkeypatch.setattr(replays, "REPLAY_DIR", tmp_path)
    with pytest.raises(ValueError, match="invalid replay JSON"):
        load_replay("broken-replay")


def test_live_mode_is_explicitly_stale_and_falls_back():
    receipt = generate_recommendation(
        RecommendationRequest(quantity_quintal=4, mode="live"), persist=False
    )
    assert receipt.status == "safe_fallback"
    assert receipt.action.is_baseline is True
    assert receipt.data_freshness.is_stale is True
    assert "Live adapters are not configured" in receipt.data_freshness.warning
