#!/usr/bin/env python3
"""Measure local API and static delivery budgets without creating impact claims."""

from __future__ import annotations

import json
import statistics
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.services import database  # noqa: E402

OUTPUT = ROOT / "metrics" / "performance_report.json"


def percentile(values: list[float], fraction: float) -> float:
    return sorted(values)[min(len(values) - 1, int(len(values) * fraction) - 1)]


def main() -> None:
    payload = {
        "crop": "tomato",
        "quantity_quintal": 4,
        "origin": "Kolar, Karnataka",
        "cash_deadline_days": 3,
        "max_distance_km": 85,
        "mode": "replay",
    }
    with tempfile.TemporaryDirectory() as directory:
        database.DB_PATH = Path(directory) / "performance.db"
        started = time.perf_counter()
        with TestClient(app) as client:
            startup_ms = (time.perf_counter() - started) * 1000
            latencies: list[float] = []
            for _ in range(30):
                request_started = time.perf_counter()
                response = client.post("/v1/recommendations", json=payload)
                response.raise_for_status()
                latencies.append((time.perf_counter() - request_started) * 1000)

    static_paths = [
        ROOT / "app" / "static" / name
        for name in ("index.html", "styles.css", "app.js", "sw.js", "favicon.svg", "og.png")
    ]
    static_bytes = sum(path.stat().st_size for path in static_paths)
    report = {
        "classification": "local_engineering_measurement",
        "runs": len(latencies),
        "startup_ms": round(startup_ms, 3),
        "recommendation_p50_ms": round(statistics.median(latencies), 3),
        "recommendation_p95_ms": round(percentile(latencies, 0.95), 3),
        "recommendation_max_ms": round(max(latencies), 3),
        "static_first_load_requests": len(static_paths),
        "static_uncompressed_bytes": static_bytes,
        "budgets": {
            "startup_ms_max": 2_000,
            "recommendation_p95_ms_max": 500,
            "static_uncompressed_bytes_max": 2_000_000,
        },
    }
    assert report["startup_ms"] < report["budgets"]["startup_ms_max"]
    assert report["recommendation_p95_ms"] < report["budgets"]["recommendation_p95_ms_max"]
    assert report["static_uncompressed_bytes"] < report["budgets"]["static_uncompressed_bytes_max"]
    OUTPUT.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
