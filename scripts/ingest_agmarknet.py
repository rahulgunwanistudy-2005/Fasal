#!/usr/bin/env python3
"""Normalize an exported Agmarknet CSV into versioned Fasal tables.

The script never fabricates live data. It preserves the raw bytes, validates supported
records, writes canonical ISO dates, reports conflicts, and keeps impact claims blocked.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import shutil
from collections import Counter
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
ALIASES_PATH = ROOT / "data" / "config" / "market_aliases.json"
_DATE_FORMATS = ("%Y-%m-%d", "%d/%m/%Y", "%d-%m-%Y", "%d %b %Y", "%d %B %Y")
_COLUMNS = [
    "market_id",
    "commodity",
    "variety",
    "date",
    "min_price_inr_per_quintal",
    "max_price_inr_per_quintal",
    "modal_price_inr_per_quintal",
    "snapshot_id",
    "raw_record_hash",
]


def normalize_key(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()


def load_aliases() -> dict[str, str]:
    payload = json.loads(ALIASES_PATH.read_text(encoding="utf-8"))
    if payload.get("schema_version") != 1 or not isinstance(payload.get("aliases"), dict):
        raise ValueError("market alias configuration is invalid")
    return {normalize_key(key): str(value) for key, value in payload["aliases"].items()}


def field(row: dict[str, str], *names: str) -> str:
    normalized = {normalize_key(str(key)): str(value or "") for key, value in row.items()}
    for name in names:
        value = normalized.get(normalize_key(name))
        if value is not None:
            return value.strip()
    return ""


def parse_float(value: str) -> float | None:
    cleaned = value.replace(",", "").strip()
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def parse_date(value: str) -> str | None:
    cleaned = value.strip()
    if not cleaned:
        return None
    try:
        return date.fromisoformat(cleaned[:10]).isoformat()
    except ValueError:
        pass
    for fmt in _DATE_FORMATS:
        try:
            return datetime.strptime(cleaned, fmt).date().isoformat()
        except ValueError:
            continue
    return None


def rejection_reason(
    market_id: str | None,
    commodity: str,
    modal: float | None,
    minimum: float | None,
    maximum: float | None,
    parsed_date: str | None,
) -> str | None:
    if not market_id:
        return "unresolved_market_alias"
    if commodity and "tomato" not in commodity:
        return "unsupported_commodity"
    if modal is None or modal <= 0:
        return "invalid_modal_price"
    if parsed_date is None:
        return "invalid_or_missing_date"
    if minimum is not None and minimum <= 0:
        return "invalid_min_price"
    if maximum is not None and maximum <= 0:
        return "invalid_max_price"
    if minimum is not None and maximum is not None and minimum > maximum:
        return "min_price_exceeds_max_price"
    if minimum is not None and modal < minimum:
        return "modal_price_below_min_price"
    if maximum is not None and modal > maximum:
        return "modal_price_above_max_price"
    return None


def read_rows(
    input_csv: Path, snapshot_id: str, aliases: dict[str, str]
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    accepted: list[dict[str, Any]] = []
    rejected: list[dict[str, Any]] = []
    with input_csv.open(newline="", encoding="utf-8-sig") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError("input CSV has no header row")
        for index, row in enumerate(reader, start=2):
            market_name = field(row, "Market", "Market Name")
            market_id = aliases.get(normalize_key(market_name))
            commodity = field(row, "Commodity").casefold()
            modal = parse_float(field(row, "Modal Price", "Modal_Price"))
            minimum = parse_float(field(row, "Min Price", "Min_Price"))
            maximum = parse_float(field(row, "Max Price", "Max_Price"))
            parsed_date = parse_date(field(row, "Price Date", "Arrival_Date", "Date"))
            reason = rejection_reason(market_id, commodity, modal, minimum, maximum, parsed_date)
            if reason:
                rejected.append(
                    {"line": index, "reason": reason, "market": market_name, "date": parsed_date}
                )
                continue
            accepted.append(
                {
                    "market_id": market_id,
                    "commodity": "tomato",
                    "variety": field(row, "Variety") or "other",
                    "date": parsed_date,
                    "min_price_inr_per_quintal": minimum,
                    "max_price_inr_per_quintal": maximum,
                    "modal_price_inr_per_quintal": modal,
                    "snapshot_id": snapshot_id,
                    "raw_record_hash": hashlib.sha256(
                        json.dumps(row, sort_keys=True, ensure_ascii=False).encode()
                    ).hexdigest(),
                    "source_line": index,
                }
            )
    return accepted, rejected


def deduplicate_rows(
    accepted: list[dict[str, Any]],
) -> tuple[dict[tuple[str, str, str], dict[str, Any]], list[dict[str, Any]]]:
    deduped: dict[tuple[str, str, str], dict[str, Any]] = {}
    conflicts: list[dict[str, Any]] = []
    for row in accepted:
        key = (str(row["market_id"]), str(row["variety"]), str(row["date"]))
        previous = deduped.get(key)
        price_fields = (
            "min_price_inr_per_quintal",
            "modal_price_inr_per_quintal",
            "max_price_inr_per_quintal",
        )
        if previous and any(previous[field] != row[field] for field in price_fields):
            conflicts.append(
                {
                    "key": key,
                    "first_line": previous["source_line"],
                    "second_line": row["source_line"],
                    "reason": "conflicting_duplicate_modal_price",
                }
            )
            continue
        deduped.setdefault(key, row)
    return deduped, conflicts


def write_silver(path: Path, rows: dict[tuple[str, str, str], dict[str, Any]]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(
            sorted(rows.values(), key=lambda row: (str(row["date"]), str(row["market_id"])))
        )


def build_report(
    snapshot_id: str,
    digest: str,
    accepted: list[dict[str, Any]],
    rejected: list[dict[str, Any]],
    deduped: dict[tuple[str, str, str], dict[str, Any]],
    conflicts: list[dict[str, Any]],
) -> dict[str, Any]:
    counts = Counter(str(row["market_id"]) for row in deduped.values())
    rejection_reasons = Counter(str(row["reason"]) for row in rejected)
    return {
        "snapshot_id": snapshot_id,
        "sha256": digest,
        "retrieved_at": datetime.now(UTC).isoformat(),
        "input_rows": len(accepted) + len(rejected),
        "accepted_rows": len(accepted),
        "deduplicated_rows": len(deduped),
        "rejected_rows": len(rejected),
        "conflicting_duplicates": len(conflicts),
        "market_coverage": dict(counts),
        "rejections": rejected[:100],
        "conflicts": conflicts[:100],
        "rejection_reasons": dict(rejection_reasons),
        "ready_for_modeling": bool(deduped) and not conflicts,
        "claim_safe": False,
        "claim_block_reason": (
            "Ingestion quality alone cannot validate an impact claim. A leakage-safe historical "
            "evaluation and independent review are still required."
        ),
    }


def build_manifest(
    *,
    args: argparse.Namespace,
    snapshot_id: str,
    digest: str,
    raw_bytes: int,
    deduped: dict[tuple[str, str, str], dict[str, Any]],
    rejected: list[dict[str, Any]],
    report: dict[str, Any],
) -> dict[str, Any]:
    rows = list(deduped.values())
    dates = sorted(str(row["date"]) for row in rows)
    return {
        "schema_version": 1,
        "snapshot_id": snapshot_id,
        "source_name": args.source_name,
        "source_description": args.source_description,
        "source_url": args.source_url,
        "accessed_at": report["retrieved_at"],
        "original_filename": args.input_csv.name,
        "license_or_usage_note": args.license_note,
        "sha256": digest,
        "raw_bytes": raw_bytes,
        "row_count": len(rows),
        "date_range": {
            "start": dates[0] if dates else None,
            "end": dates[-1] if dates else None,
        },
        "crop_coverage": sorted({str(row["commodity"]) for row in rows}),
        "variety_coverage": sorted({str(row["variety"]) for row in rows}),
        "market_coverage": report["market_coverage"],
        "rejection_count": len(rejected),
        "rejection_reasons": report["rejection_reasons"],
        "missing_day_policy": "no_interpolation",
        "unit_policy": "source_values_are_INR_per_quintal_no_conversion",
        "manual_mapping": "Versioned aliases from data/config/market_aliases.json",
        "evidence_classification": "historical_replay",
        "claim_safe": False,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("input_csv", type=Path)
    parser.add_argument("--output", type=Path, default=Path("data/processed"))
    parser.add_argument("--source-name", default="Agmarknet official CSV export")
    parser.add_argument(
        "--source-description", default="User-provided official market price CSV export"
    )
    parser.add_argument("--source-url")
    parser.add_argument(
        "--license-note",
        default=(
            "Usage terms were not supplied; verify official portal terms before redistribution."
        ),
    )
    args = parser.parse_args()
    if not args.input_csv.is_file():
        parser.error(f"input CSV does not exist: {args.input_csv}")

    payload = args.input_csv.read_bytes()
    if not payload:
        parser.error("input CSV is empty")
    digest = hashlib.sha256(payload).hexdigest()
    snapshot_id = f"agmarknet-{digest[:16]}"
    bronze, silver, gold = (args.output / name for name in ("bronze", "silver", "gold"))
    for path in (bronze, silver, gold):
        path.mkdir(parents=True, exist_ok=True)
    raw_target = bronze / f"{snapshot_id}{args.input_csv.suffix.casefold() or '.csv'}"
    if raw_target.exists() and raw_target.read_bytes() != payload:
        raise RuntimeError("snapshot id collision with different raw bytes")
    if not raw_target.exists():
        shutil.copy2(args.input_csv, raw_target)

    try:
        accepted, rejected = read_rows(args.input_csv, snapshot_id, load_aliases())
    except ValueError as exc:
        parser.error(str(exc))
    deduped, conflicts = deduplicate_rows(accepted)
    write_silver(silver / f"prices-{snapshot_id}.csv", deduped)
    report = build_report(snapshot_id, digest, accepted, rejected, deduped, conflicts)
    (gold / f"coverage-{snapshot_id}.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    manifest = build_manifest(
        args=args,
        snapshot_id=snapshot_id,
        digest=digest,
        raw_bytes=len(payload),
        deduped=deduped,
        rejected=rejected,
        report=report,
    )
    (gold / f"manifest-{snapshot_id}.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
