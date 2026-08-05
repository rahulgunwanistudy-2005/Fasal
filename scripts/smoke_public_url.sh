#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -ne 1 ]; then
  echo "usage: $0 https://your-fasal-host.example" >&2
  exit 2
fi

base_url="${1%/}"
case "$base_url" in
  https://*|http://localhost:*|http://127.0.0.1:*) ;;
  *) echo "public smoke URL must use HTTPS" >&2; exit 2 ;;
esac

workspace="$(mktemp -d)"
trap 'rm -rf "$workspace"' EXIT

curl --fail --silent --show-error --max-time 10 \
  --dump-header "$workspace/headers.txt" "$base_url/health/live" \
  --output "$workspace/live.json"
curl --fail --silent --show-error --max-time 10 \
  "$base_url/health/ready" --output "$workspace/ready.json"

curl --fail --silent --show-error --max-time 20 \
  --header 'Content-Type: application/json' \
  --data '{"crop":"tomato","quantity_quintal":4,"origin":"Kolar, Karnataka","cash_deadline_days":3,"max_distance_km":85,"mode":"replay"}' \
  "$base_url/v1/recommendations" --output "$workspace/receipt.json"

python - "$workspace" <<'PY'
import json
import sys
from pathlib import Path

root = Path(sys.argv[1])
live = json.loads((root / "live.json").read_text())
ready = json.loads((root / "ready.json").read_text())
receipt = json.loads((root / "receipt.json").read_text())
headers = (root / "headers.txt").read_text().casefold()
assert live["status"] == "alive"
assert ready["status"] == "ready"
assert ready["replay"] == "kolar-tomato-demo-001"
assert receipt["decomposition"]["reconciliation_error_inr"] == 0
assert len(receipt["receipt_digest"]) == 64
assert "x-content-type-options: nosniff" in headers
assert "x-trace-id:" in headers
print(
    "public smoke passed:",
    receipt["action"]["market_name"],
    receipt["receipt_digest"][:12],
)
PY
