from __future__ import annotations

import hashlib
import json
from typing import Any

from app.schemas import DecisionReceipt


def canonical_receipt_payload(receipt: DecisionReceipt | dict[str, Any]) -> dict[str, Any]:
    parsed = (
        receipt if isinstance(receipt, DecisionReceipt) else DecisionReceipt.model_validate(receipt)
    )
    return {
        "decision_inputs": parsed.decision_inputs.model_dump(mode="json"),
        "data_binding": {
            "data_hash": parsed.provenance.data_hash,
            "replay_id": parsed.provenance.replay_id,
            "model_version": parsed.provenance.model_version,
            "solver_version": parsed.provenance.solver_version,
            "scenario_seed": parsed.provenance.scenario_seed,
            "scenario_count": parsed.provenance.scenario_count,
            "evidence_classification": parsed.provenance.evidence_classification,
            "claim_safe": parsed.provenance.claim_safe,
        },
        "numeric_result": {
            "status": parsed.status,
            "action": parsed.action.model_dump(mode="json"),
            "economics": parsed.economics.model_dump(mode="json"),
            "baseline": parsed.baseline.model_dump(mode="json"),
            "expected_uplift_inr": parsed.expected_uplift_inr,
            "risk": parsed.risk.model_dump(mode="json"),
            "decomposition": parsed.decomposition.model_dump(mode="json"),
            "comparisons": [item.model_dump(mode="json") for item in parsed.comparisons],
            "fallback": parsed.fallback.model_dump(mode="json"),
            "solver": {
                "algorithm": parsed.solver.algorithm,
                "candidate_count": parsed.solver.candidate_count,
                "feasible_candidate_count": parsed.solver.feasible_candidate_count,
                "excluded_actions": parsed.solver.excluded_actions,
                "objective": parsed.solver.objective,
            },
        },
    }


def compute_receipt_digest(receipt: DecisionReceipt | dict[str, Any]) -> str:
    payload = json.dumps(
        canonical_receipt_payload(receipt),
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
        sort_keys=True,
    ).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def verify_receipt_digest(receipt: DecisionReceipt | dict[str, Any]) -> bool:
    parsed = (
        receipt if isinstance(receipt, DecisionReceipt) else DecisionReceipt.model_validate(receipt)
    )
    return compute_receipt_digest(parsed) == parsed.receipt_digest
