from __future__ import annotations

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def isolated_database(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    path = tmp_path / "test.db"
    monkeypatch.setenv("FASAL_DB_PATH", str(path))
    from app.services import database

    monkeypatch.setattr(database, "DB_PATH", path)
    database.initialize_database()
    yield
