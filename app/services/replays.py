from __future__ import annotations

import hashlib
import json
import math
import re
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path
from typing import Any

from app.core.domain import ActionCandidate, Forecast, Market
from app.schemas import ReplaySummary

ROOT = Path(__file__).resolve().parents[2]
REPLAY_DIR = ROOT / "data" / "replays"
_REPLAY_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]{2,99}$")
_EVIDENCE_CLASSES = {"synthetic_fixture", "historical_replay", "live_observation"}


class ReplayNotFoundError(FileNotFoundError):
    pass


@dataclass(frozen=True, slots=True)
class ReplayBundle:
    raw: dict[str, Any]
    markets: dict[str, Market]
    actions: list[ActionCandidate]
    forecasts: dict[str, Forecast]
    data_hash: str


def validate_replay_id(replay_id: str) -> str:
    if not _REPLAY_ID.fullmatch(replay_id):
        raise ValueError("invalid replay id")
    return replay_id


def _read_replay(path: Path) -> tuple[dict[str, Any], str]:
    payload = path.read_bytes()
    try:
        raw = json.loads(payload)
    except json.JSONDecodeError as exc:
        raise ValueError(f"invalid replay JSON: {path.name}") from exc
    if not isinstance(raw, dict):
        raise ValueError(f"replay must be a JSON object: {path.name}")
    return raw, hashlib.sha256(payload).hexdigest()


def _require_list(raw: dict[str, Any], key: str) -> list[dict[str, Any]]:
    value = raw.get(key)
    if not isinstance(value, list) or not value:
        raise ValueError(f"replay {key} must be a non-empty list")
    if any(not isinstance(item, dict) for item in value):
        raise ValueError(f"replay {key} must contain objects")
    return value


def _finite(value: Any, label: str) -> float:
    try:
        parsed = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"invalid numeric value for {label}") from exc
    if not math.isfinite(parsed):
        raise ValueError(f"non-finite numeric value for {label}")
    return parsed


def _validate_metadata(raw: dict[str, Any]) -> None:
    required = {
        "replay_id",
        "title",
        "description",
        "evidence_classification",
        "claim_safe",
        "decision_date",
        "price_data_as_of",
        "route_data_as_of",
        "data_source",
        "scenario_seed",
        "scenario_count",
        "model_version",
        "solver_version",
        "origin",
        "crop",
        "markets",
        "actions",
        "forecasts",
        "assumptions",
    }
    missing = sorted(required - raw.keys())
    if missing:
        raise ValueError(f"replay is missing required fields: {missing}")
    if raw["evidence_classification"] not in _EVIDENCE_CLASSES:
        raise ValueError("invalid evidence classification")
    if not isinstance(raw["claim_safe"], bool):
        raise ValueError("replay claim_safe must be a boolean")
    if raw["evidence_classification"] == "synthetic_fixture" and raw["claim_safe"]:
        raise ValueError("synthetic replay cannot be claim safe")
    if not all(
        isinstance(raw[key], str) and raw[key].strip()
        for key in (
            "replay_id",
            "title",
            "description",
            "data_source",
            "model_version",
            "solver_version",
            "origin",
            "crop",
        )
    ):
        raise ValueError("replay text metadata must be non-empty strings")
    try:
        scenario_count = int(raw["scenario_count"])
        int(raw["scenario_seed"])
        date.fromisoformat(str(raw["decision_date"]))
        datetime.fromisoformat(str(raw["price_data_as_of"]).replace("Z", "+00:00"))
        datetime.fromisoformat(str(raw["route_data_as_of"]).replace("Z", "+00:00"))
    except (TypeError, ValueError) as exc:
        raise ValueError("replay contains an invalid count, seed or timestamp") from exc
    if not 20 <= scenario_count <= 20_000:
        raise ValueError("replay scenario_count must be between 20 and 20000")
    assumptions = raw["assumptions"]
    if not isinstance(assumptions, list) or any(not isinstance(item, str) for item in assumptions):
        raise ValueError("replay assumptions must be a list of strings")
    aliases = raw.get("origin_aliases", [])
    if not isinstance(aliases, list) or any(not isinstance(item, str) for item in aliases):
        raise ValueError("replay origin_aliases must be a list of strings")


def _validate_markets(items: list[dict[str, Any]]) -> set[str]:
    ids = [item.get("market_id") for item in items]
    if len(ids) != len(set(ids)) or any(not isinstance(item, str) or not item for item in ids):
        raise ValueError("replay market ids must be non-empty and unique")
    validated_ids = {str(item) for item in ids}
    for item in items:
        market_id = str(item["market_id"])
        try:
            latitude = _finite(item["latitude"], f"{market_id}.latitude")
            longitude = _finite(item["longitude"], f"{market_id}.longitude")
            distance = _finite(item["distance_km"], f"{market_id}.distance_km")
            duration = int(item["duration_minutes"])
            commission = _finite(item["commission_rate"], f"{market_id}.commission_rate")
            costs = [
                _finite(item[key], f"{market_id}.{key}")
                for key in (
                    "fixed_transport_inr",
                    "variable_transport_inr_per_km",
                    "handling_inr",
                    "packing_inr",
                )
            ]
            weekdays = item["operating_weekdays"]
            names = (item["name"], item["district"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"invalid market record: {market_id}") from exc
        if any(not isinstance(value, str) or not value.strip() for value in names):
            raise ValueError(f"invalid market name or district: {market_id}")
        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            raise ValueError(f"invalid market coordinates: {market_id}")
        if (
            distance < 0
            or duration < 0
            or not 0 <= commission < 1
            or any(cost < 0 for cost in costs)
        ):
            raise ValueError(f"invalid market economics: {market_id}")
        if (
            not isinstance(weekdays, list)
            or not weekdays
            or any(not isinstance(day, int) or not 0 <= day <= 6 for day in weekdays)
        ):
            raise ValueError(f"invalid operating weekdays: {market_id}")
    return validated_ids


def _validate_actions(
    items: list[dict[str, Any]], market_ids: set[str]
) -> dict[str, tuple[str, int]]:
    ids = [item.get("action_id") for item in items]
    if len(ids) != len(set(ids)) or any(not isinstance(item, str) or not item for item in ids):
        raise ValueError("replay action ids must be non-empty and unique")
    if sum(item.get("is_baseline") is True for item in items) != 1:
        raise ValueError("replay must contain exactly one baseline action")
    action_map: dict[str, tuple[str, int]] = {}
    for item in items:
        action_id = str(item["action_id"])
        market_id = item.get("market_id")
        try:
            day = int(item["day"])
            sale_window = str(item["sale_window"]).strip()
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"invalid action record: {action_id}") from exc
        if market_id not in market_ids:
            raise ValueError(f"action references unknown market: {action_id}")
        if not 0 <= day <= 7 or not sale_window:
            raise ValueError(f"invalid action timing: {action_id}")
        if not isinstance(item.get("is_open"), bool):
            raise ValueError(f"action is_open must be boolean: {action_id}")
        if item.get("is_baseline") is True and (day != 0 or not item["is_open"]):
            raise ValueError("baseline action must be open and scheduled for day 0")
        action_map[action_id] = (str(market_id), day)
    return action_map


def _validate_forecasts(
    items: list[dict[str, Any]], action_map: dict[str, tuple[str, int]]
) -> None:
    ids = [item.get("action_id") for item in items]
    if len(ids) != len(set(ids)):
        raise ValueError("replay forecast action ids must be unique")
    if set(ids) != set(action_map):
        raise ValueError("replay must contain exactly one forecast for every action")
    for item in items:
        action_id = str(item["action_id"])
        expected_market, expected_day = action_map[action_id]
        try:
            day = int(item["day"])
            p10 = _finite(item["p10"], f"{action_id}.p10")
            p50 = _finite(item["p50"], f"{action_id}.p50")
            p90 = _finite(item["p90"], f"{action_id}.p90")
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"invalid forecast record: {action_id}") from exc
        if item.get("market_id") != expected_market or day != expected_day:
            raise ValueError(f"forecast does not match its action: {action_id}")
        if p10 <= 0 or not p10 <= p50 <= p90:
            raise ValueError(f"invalid forecast quantiles for {action_id}")


def _validate_replay(raw: dict[str, Any]) -> None:
    _validate_metadata(raw)
    markets = _require_list(raw, "markets")
    actions = _require_list(raw, "actions")
    forecasts = _require_list(raw, "forecasts")
    market_ids = _validate_markets(markets)
    action_map = _validate_actions(actions, market_ids)
    _validate_forecasts(forecasts, action_map)


def load_replay(replay_id: str) -> ReplayBundle:
    safe_id = validate_replay_id(replay_id)
    path = REPLAY_DIR / f"{safe_id}.json"
    if not path.is_file():
        raise ReplayNotFoundError(f"unknown replay: {replay_id}")
    raw, data_hash = _read_replay(path)
    _validate_replay(raw)
    if raw["replay_id"] != safe_id:
        raise ValueError("replay id does not match its filename")

    markets = {
        item["market_id"]: Market(
            market_id=item["market_id"],
            name=item["name"],
            district=item["district"],
            latitude=float(item["latitude"]),
            longitude=float(item["longitude"]),
            distance_km=float(item["distance_km"]),
            duration_minutes=int(item["duration_minutes"]),
            operating_weekdays=tuple(item["operating_weekdays"]),
            commission_rate=float(item["commission_rate"]),
            fixed_transport_inr=float(item["fixed_transport_inr"]),
            variable_transport_inr_per_km=float(item["variable_transport_inr_per_km"]),
            handling_inr=float(item["handling_inr"]),
            packing_inr=float(item["packing_inr"]),
            route_data_as_of=raw["route_data_as_of"],
        )
        for item in raw["markets"]
    }
    actions = [
        ActionCandidate(
            action_id=item["action_id"],
            market=markets[item["market_id"]],
            day=int(item["day"]),
            sale_window=item["sale_window"],
            is_open=bool(item["is_open"]),
            is_baseline=bool(item.get("is_baseline", False)),
        )
        for item in raw["actions"]
    ]
    forecasts = {
        item["action_id"]: Forecast(
            market_id=item["market_id"],
            day=int(item["day"]),
            p10=float(item["p10"]),
            p50=float(item["p50"]),
            p90=float(item["p90"]),
        )
        for item in raw["forecasts"]
    }
    return ReplayBundle(raw, markets, actions, forecasts, data_hash)


def list_replays() -> list[ReplaySummary]:
    summaries: list[ReplaySummary] = []
    for path in sorted(REPLAY_DIR.glob("*.json")):
        raw, _ = _read_replay(path)
        _validate_replay(raw)
        summaries.append(
            ReplaySummary(
                replay_id=raw["replay_id"],
                title=raw["title"],
                crop=raw["crop"],
                origin=raw["origin"],
                evidence_classification=raw["evidence_classification"],
                description=raw["description"],
            )
        )
    return summaries
