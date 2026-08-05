from __future__ import annotations

import re
from uuid import uuid4

from app.core.optimizer import optimize
from app.core.scenarios import generate_correlated_scenarios
from app.schemas import DecisionReceipt, RecommendationRequest, RunMode
from app.services.database import save_receipt
from app.services.receipt import build_receipt
from app.services.replays import load_replay


def _normalized_label(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.casefold()).strip()


def generate_recommendation(
    request: RecommendationRequest,
    *,
    trace_id: str | None = None,
    persist: bool = True,
) -> DecisionReceipt:
    trace_id = trace_id or f"trace_{uuid4().hex[:16]}"
    replay = load_replay(request.replay_id)
    if request.crop != replay.raw["crop"]:
        raise ValueError(f"replay supports {replay.raw['crop']} only")
    allowed_origins = replay.raw.get("origin_aliases", [replay.raw["origin"]])
    if _normalized_label(request.origin) not in {
        _normalized_label(item) for item in allowed_origins
    }:
        raise ValueError(
            f"replay supports origin {replay.raw['origin']} only; received {request.origin}"
        )
    replay_variety = str(replay.raw.get("variety", "other"))
    if _normalized_label(request.variety) != _normalized_label(replay_variety):
        raise ValueError(f"replay supports variety {replay_variety} only")

    scenario_count = int(replay.raw["scenario_count"])
    scenarios = generate_correlated_scenarios(
        replay.actions,
        replay.forecasts,
        count=scenario_count,
        seed=int(replay.raw["scenario_seed"]),
    )
    data_fresh = request.mode in {RunMode.REPLAY, RunMode.SYNTHETIC}
    result = optimize(
        replay.actions,
        replay.forecasts,
        scenarios,
        request,
        data_fresh=data_fresh,
    )
    receipt = build_receipt(result, request, replay, trace_id)
    if persist:
        save_receipt(request, receipt)
    return receipt
