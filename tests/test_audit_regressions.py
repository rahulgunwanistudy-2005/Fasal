from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.schemas import RecommendationRequest, TranscriptRequest
from app.security import rate_limiter
from app.services.database import save_receipt
from app.services.extractor import extract_constraints
from app.services.recommendation import generate_recommendation
from app.services.replays import load_replay


def test_rate_limit_is_a_structured_429_not_a_500():
    original_limit = rate_limiter.limit
    rate_limiter.limit = 1
    rate_limiter._events.clear()
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            first = client.get("/v1/version")
            second = client.get("/v1/version")
        assert first.status_code == 200
        assert second.status_code == 429
        assert second.json()["detail"] == "rate limit exceeded"
        assert second.headers["retry-after"]
        assert second.headers["x-content-type-options"] == "nosniff"
    finally:
        rate_limiter.limit = original_limit
        rate_limiter._events.clear()


def test_unknown_replay_and_wrong_origin_are_not_silent_server_errors():
    with TestClient(app, raise_server_exceptions=False) as client:
        missing = client.get("/v1/replays/not-found")
        wrong_origin = client.post(
            "/v1/recommendations",
            json={
                "crop": "tomato",
                "quantity_quintal": 4,
                "origin": "Mumbai, Maharashtra",
                "mode": "replay",
            },
        )
    assert missing.status_code == 404
    assert wrong_origin.status_code == 422
    assert "Kolar" in wrong_origin.json()["detail"]


def test_replay_accepts_documented_kolar_alias():
    receipt = generate_recommendation(
        RecommendationRequest(quantity_quintal=4, origin="Kolar"), persist=False
    )
    assert receipt.action.market_name == "Chintamani APMC"


def test_extractor_preserves_unsupported_crop_and_parses_compound_number():
    unsupported = extract_constraints(
        TranscriptRequest(
            transcript=(
                "I have four quintals of potato near Kolar and can travel eighty five kilometres"
            ),
            language="en",
        )
    )
    assert unsupported.crop == "potato"
    assert unsupported.crop_supported is False
    assert "unsupported_crop:potato" in unsupported.needs_confirmation
    assert unsupported.max_distance_km == 85


def test_receipt_rows_are_immutable():
    request = RecommendationRequest(quantity_quintal=4)
    receipt = generate_recommendation(request, persist=False)
    save_receipt(request, receipt)
    with pytest.raises(RuntimeError, match="immutable"):
        save_receipt(request, receipt)


def test_replay_document_validation_rejects_missing_forecasts(tmp_path: Path, monkeypatch):
    from app.services import replays

    raw = json.loads(Path("data/replays/kolar-tomato-demo-001.json").read_text())
    raw["replay_id"] = "broken-replay"
    raw["forecasts"] = raw["forecasts"][:-1]
    (tmp_path / "broken-replay.json").write_text(json.dumps(raw))
    monkeypatch.setattr(replays, "REPLAY_DIR", tmp_path)
    with pytest.raises(ValueError, match="forecast"):
        load_replay("broken-replay")


def test_ingestion_never_marks_raw_ingestion_as_impact_claim_safe(tmp_path: Path):
    source = tmp_path / "agmarknet.csv"
    source.write_text(
        "Market,Commodity,Variety,Price Date,Min Price,Max Price,Modal Price\n"
        "Kolar,Tomato,Other,05-08-2026,1500,1900,1750\n"
    )
    output = tmp_path / "processed"
    result = subprocess.run(
        [sys.executable, "scripts/ingest_agmarknet.py", str(source), "--output", str(output)],
        check=True,
        capture_output=True,
        text=True,
    )
    report = json.loads(result.stdout)
    assert report["ready_for_modeling"] is True
    assert report["claim_safe"] is False
    assert "evaluation" in report["claim_block_reason"]
    snapshot_id = report["snapshot_id"]
    manifest = json.loads((output / "gold" / f"manifest-{snapshot_id}.json").read_text())
    assert manifest["sha256"] == report["sha256"]
    assert manifest["original_filename"] == source.name
    assert manifest["row_count"] == 1
    assert manifest["missing_day_policy"] == "no_interpolation"
    assert manifest["unit_policy"] == "source_values_are_INR_per_quintal_no_conversion"
    assert manifest["evidence_classification"] == "historical_replay"
    assert manifest["claim_safe"] is False


def test_service_worker_never_falls_back_to_html_for_api_requests():
    script = Path("app/static/sw.js").read_text()
    assert "url.pathname.startsWith('/v1/')" in script
    api_branch = script.split("url.pathname.startsWith('/v1/')", 1)[1].split("if (request.mode", 1)[
        0
    ]
    assert "caches.match('/')" not in api_branch
