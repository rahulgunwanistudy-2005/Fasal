from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from threading import Lock

from app.config import load_settings
from app.schemas import DecisionReceipt, RecommendationRequest

ROOT = Path(__file__).resolve().parents[2]
MIGRATIONS_DIR = ROOT / "migrations"
DB_PATH = load_settings().database_path
_LOCK = Lock()
_SCHEMA_VERSION = 1


def _connect() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH, timeout=5.0)
    connection.execute("PRAGMA foreign_keys = ON")
    connection.execute("PRAGMA busy_timeout = 5000")
    return connection


def initialize_database() -> None:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    migration_path = MIGRATIONS_DIR / "001_initial.up.sql"
    if not migration_path.is_file():
        raise RuntimeError(f"database migration is missing: {migration_path}")
    with _connect() as connection:
        connection.execute("PRAGMA journal_mode = WAL")
        connection.executescript(migration_path.read_text(encoding="utf-8"))
        connection.commit()


def check_database_readiness() -> None:
    with _connect() as connection:
        row = connection.execute("SELECT 1").fetchone()
    if row != (1,):
        raise RuntimeError("database readiness query failed")


def save_receipt(request: RecommendationRequest, receipt: DecisionReceipt) -> None:
    payload = receipt.model_dump(mode="json")
    try:
        with _LOCK, _connect() as connection:
            connection.execute(
                """
                INSERT INTO decision_receipts
                (recommendation_id, trace_id, created_at, mode, request_json, receipt_json,
                 model_version, solver_version)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    receipt.recommendation_id,
                    receipt.trace_id,
                    receipt.provenance.generated_at,
                    receipt.mode.value,
                    json.dumps(request.model_dump(mode="json"), sort_keys=True),
                    json.dumps(payload, sort_keys=True),
                    receipt.provenance.model_version,
                    receipt.provenance.solver_version,
                ),
            )
            connection.commit()
    except sqlite3.IntegrityError as exc:
        raise RuntimeError("decision receipt ids are immutable and must be unique") from exc


def get_receipt(recommendation_id: str) -> dict | None:
    with _connect() as connection:
        row = connection.execute(
            "SELECT receipt_json FROM decision_receipts WHERE recommendation_id = ?",
            (recommendation_id,),
        ).fetchone()
    if not row:
        return None
    try:
        payload = json.loads(row[0])
    except json.JSONDecodeError as exc:
        raise ValueError("stored decision receipt is corrupt") from exc
    if not isinstance(payload, dict):
        raise ValueError("stored decision receipt has an invalid shape")
    return payload
