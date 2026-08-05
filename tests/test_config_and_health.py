from __future__ import annotations

import sqlite3

import pytest
from fastapi.testclient import TestClient

from app.config import load_settings
from app.main import app
from app.services import database


def test_liveness_and_readiness_are_distinct() -> None:
    with TestClient(app) as client:
        live = client.get("/health/live")
        ready = client.get("/health/ready")
    assert live.status_code == 200
    assert live.json()["status"] == "alive"
    assert ready.status_code == 200
    assert ready.json()["database"] == "ready"
    assert ready.json()["replay"] == "kolar-tomato-demo-001"


def test_readiness_fails_closed_when_database_is_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def unavailable() -> None:
        raise sqlite3.OperationalError("simulated unavailable database")

    monkeypatch.setattr(database, "check_database_readiness", unavailable)
    monkeypatch.setattr("app.main.check_database_readiness", unavailable)
    with TestClient(app) as client:
        response = client.get("/health/ready")
    assert response.status_code == 503
    assert response.json()["detail"] == "service dependencies are not ready"


@pytest.mark.parametrize(
    ("name", "value", "message"),
    [
        ("FASAL_ENV", "staging-ish", "FASAL_ENV"),
        ("FASAL_RATE_LIMIT_PER_MINUTE", "0", "positive"),
        ("FASAL_LOG_LEVEL", "VERBOSE", "FASAL_LOG_LEVEL"),
    ],
)
def test_invalid_configuration_fails_fast(
    monkeypatch: pytest.MonkeyPatch, name: str, value: str, message: str
) -> None:
    monkeypatch.setenv(name, value)
    with pytest.raises(RuntimeError, match=message):
        load_settings()


def test_production_requires_exact_secure_origin(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("FASAL_ENV", "production")
    monkeypatch.setenv("FASAL_ALLOWED_ORIGINS", "*")
    with pytest.raises(RuntimeError, match="cannot contain"):
        load_settings()
    monkeypatch.setenv("FASAL_ALLOWED_ORIGINS", "http://example.com")
    with pytest.raises(RuntimeError, match="HTTPS"):
        load_settings()
    monkeypatch.setenv("FASAL_ALLOWED_ORIGINS", "https://demo.example.com")
    assert load_settings().allowed_origins == ("https://demo.example.com",)
