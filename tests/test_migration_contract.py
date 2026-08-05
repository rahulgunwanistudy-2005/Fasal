from __future__ import annotations

import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UP = (ROOT / "migrations" / "001_initial.up.sql").read_text(encoding="utf-8")
DOWN = (ROOT / "migrations" / "001_initial.down.sql").read_text(encoding="utf-8")


def tables(connection: sqlite3.Connection) -> set[str]:
    return {
        row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")
    }


def test_migration_is_idempotent_and_reversible(tmp_path: Path) -> None:
    with sqlite3.connect(tmp_path / "migration.db") as connection:
        connection.executescript(UP)
        connection.executescript(UP)
        versions = connection.execute("SELECT version FROM schema_migrations").fetchall()
        assert versions == [(1,)]
        assert "decision_receipts" in tables(connection)
        connection.executescript(DOWN)
        connection.executescript(DOWN)
        assert "decision_receipts" not in tables(connection)
        assert "schema_migrations" not in tables(connection)


def test_failed_transaction_does_not_leave_partial_schema(tmp_path: Path) -> None:
    with sqlite3.connect(tmp_path / "failed.db") as connection:
        try:
            connection.executescript(
                "BEGIN; CREATE TABLE partial_marker (id INTEGER); "
                "INSERT INTO missing_table VALUES (1); COMMIT;"
            )
        except sqlite3.OperationalError:
            connection.rollback()
        assert "partial_marker" not in tables(connection)
