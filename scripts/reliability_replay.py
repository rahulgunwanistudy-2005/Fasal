#!/usr/bin/env python3
"""Run a deterministic 100-receipt reliability soak against the replay engine."""

from __future__ import annotations

import argparse
import json
import statistics
import sys
import tempfile
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))
OUTPUT = ROOT / "metrics" / "reliability_report.json"

from app.schemas import RecommendationRequest  # noqa: E402
from app.services import database  # noqa: E402
from app.services.integrity import verify_receipt_digest  # noqa: E402
from app.services.recommendation import generate_recommendation  # noqa: E402


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(len(ordered) * fraction) - 1))
    return ordered[index]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--runs", type=int, default=100)
    args = parser.parse_args()
    if not 1 <= args.runs <= 1_000:
        raise ValueError("runs must be between 1 and 1000")

    request = RecommendationRequest(
        crop="tomato",
        quantity_quintal=4,
        origin="Kolar, Karnataka",
        cash_deadline_days=3,
        max_distance_km=85,
        mode="replay",
    )
    with tempfile.TemporaryDirectory() as directory:
        database.DB_PATH = Path(directory) / "reliability.db"
        database.initialize_database()
        latencies: list[float] = []
        ids: set[str] = set()
        digests: set[str] = set()
        tracemalloc.start()
        memory_before, _ = tracemalloc.get_traced_memory()
        for index in range(args.runs):
            started = time.perf_counter()
            receipt = generate_recommendation(request, trace_id=f"soak_{index:04d}")
            latencies.append((time.perf_counter() - started) * 1000)
            ids.add(receipt.recommendation_id)
            digests.add(receipt.receipt_digest)
            assert verify_receipt_digest(receipt)
            stored = database.get_receipt(receipt.recommendation_id)
            assert stored is not None
            assert stored["receipt_digest"] == receipt.receipt_digest
            assert receipt.decomposition.reconciliation_error_inr == 0
        memory_after, memory_peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

    assert len(ids) == args.runs
    assert len(digests) == 1
    report = {
        "classification": "local_engineering_measurement",
        "runs": args.runs,
        "unique_ids": len(ids),
        "stable_receipt_digests": len(digests),
        "p50_ms": round(statistics.median(latencies), 3),
        "p95_ms": round(percentile(latencies, 0.95), 3),
        "max_ms": round(max(latencies), 3),
        "traced_memory_growth_bytes": memory_after - memory_before,
        "traced_memory_peak_bytes": memory_peak,
        "persistence_checks": args.runs,
        "reconciliation_failures": 0,
    }
    OUTPUT.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
