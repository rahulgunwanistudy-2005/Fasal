#!/usr/bin/env python3
from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]


def json_pointer(payload: Any, pointer: str) -> Any:
    if not pointer.startswith("/"):
        raise ValueError(f"invalid JSON pointer: {pointer}")
    value = payload
    for token in pointer[1:].split("/"):
        key = token.replace("~1", "/").replace("~0", "~")
        value = value[int(key)] if isinstance(value, list) else value[key]
    return value


def main() -> None:
    ledger = json.loads((ROOT / "docs" / "claim_ledger.json").read_text())
    manifest = json.loads((ROOT / "metrics" / "artifact_manifest.json").read_text())
    if ledger.get("schema_version") != 1:
        raise ValueError("unsupported claim ledger schema")
    seen: set[str] = set()
    for claim in ledger["claims"]:
        claim_id = claim["claim_id"]
        if claim_id in seen:
            raise ValueError(f"duplicate claim id: {claim_id}")
        seen.add(claim_id)
        relative = claim["source_artifact"]
        path = ROOT / relative
        raw = path.read_bytes()
        digest = hashlib.sha256(raw).hexdigest()
        if digest != claim["source_sha256"]:
            raise ValueError(f"claim source hash changed: {claim_id}")
        manifest_entry = manifest["artifacts"].get(relative)
        if not manifest_entry or manifest_entry["sha256"] != digest:
            raise ValueError(f"claim source is absent from artifact manifest: {claim_id}")
        artifact = json.loads(raw)
        if artifact["evidence_classification"] != claim["evidence_classification"]:
            raise ValueError(f"claim evidence classification mismatch: {claim_id}")
        value = json_pointer(artifact, claim["json_path"])
        if abs(float(value) - float(claim["expected_value"])) > float(claim["tolerance"]):
            raise ValueError(f"claim value is outside tolerance: {claim_id}")
        warning = claim.get("required_warning")
        if warning and warning.casefold() not in artifact.get("warning", "").casefold():
            raise ValueError(f"required claim warning is missing: {claim_id}")
        if claim["evidence_classification"] == "synthetic_fixture":
            if "synthetic" not in claim["exact_wording"].casefold():
                raise ValueError(f"synthetic claim wording is ambiguous: {claim_id}")
            if "historical_impact" not in claim["blocked_surfaces"]:
                raise ValueError(f"synthetic claim does not block historical impact: {claim_id}")
    print(f"claim ledger validation passed ({len(seen)} claims)")


if __name__ == "__main__":
    main()
