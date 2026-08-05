# Fasal

**Risk-Aware Market Routing for Perishable Harvests**

Fasal is a decision product for small farmers who must choose where and when to sell a perishable harvest. It does not stop at showing mandi prices. It evaluates feasible market and day combinations after transport, commission, handling, packing, spoilage, cash urgency and price uncertainty, then returns one explainable Decision Receipt.

> Not another price app. The safest better selling decision.

## What is already working

- Real finite-horizon whole-lot stochastic action optimizer
- Lower-tail CVaR risk objective and safety gate
- Correlated price scenarios with deterministic seeds
- Exact rupee decomposition with reconciliation checks
- Typed FastAPI endpoints and stored recommendation receipts
- Voice input with transcript fallback and deterministic extraction
- Farmer-first mobile interface with audio readout
- Risk-neutral vs Fasal Safe comparison
- 30-second Judge Mode
- Offline static shell and last-receipt fallback
- Frozen replay mode that does not require external services
- Synthetic walk-forward engineering backtest with explicit claim labels
- Agmarknet CSV ingestion, hashing, normalization and coverage reporting
- Unit, property, integration, security and claim-safety tests

## Important evidence status

The bundled replay and backtest are **synthetic engineering fixtures**. They prove that the complete product and evaluation pipeline work, but they must not be presented as historical farmer impact. The interface, API and metrics artifact expose this label directly.

Before making an impact claim, export a real Agmarknet dataset, run `scripts/ingest_agmarknet.py`, train and replay using only information available at each historical decision date, then change the evidence classification only after independent validation.

## The demo decision

For a 4 quintal tomato lot near Kolar, the balanced risk policy recommends Chintamani APMC tomorrow. The highest expected plan points to Bengaluru, but its downside is materially worse. Fasal selects the plan with the stronger risk-adjusted amount and provides a local-sale fallback.

Every displayed rupee comes from the solver response. No language model creates prices, fees, uplift or probability values.

## Quick start

Runtime requires Python 3.11+. The full verification command also uses Node.js 18+ for JavaScript syntax checks.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python -m playwright install chromium
bash scripts/verify.sh
uvicorn app.main:app --reload --port 8000
```

Open `http://localhost:8000`.

The first load automatically runs the bundled replay. Click **Run Judge Mode** for the timed walkthrough.

## API examples

Liveness and readiness:

```bash
curl http://localhost:8000/health/live
curl http://localhost:8000/health/ready
```

Generate a Decision Receipt:

```bash
curl -X POST http://localhost:8000/v1/recommendations \
  -H 'Content-Type: application/json' \
  -d '{
    "crop": "tomato",
    "quantity_quintal": 4,
    "origin": "Kolar, Karnataka",
    "harvest_time": "2026-08-05T10:00:00+05:30",
    "cash_deadline_days": 3,
    "max_distance_km": 85,
    "risk_profile": "balanced",
    "mode": "replay"
  }'
```

Extract constraints from a sentence:

```bash
curl -X POST http://localhost:8000/v1/constraints/extract \
  -H 'Content-Type: application/json' \
  -d '{
    "language": "en",
    "transcript": "I have four quintals of tomato near Kolar. I need money within three days. I can travel about 85 km."
  }'
```


## Validated replay scope

The bundled decision replay supports **tomato, variety `other`, originating in Kolar**. `Kolar` and `Kolar, Karnataka` are accepted aliases. A different crop, variety or origin is rejected with HTTP 422 instead of reusing Kolar economics and returning a plausible but wrong answer. Live mode remains safely blocked until verified market, route and forecast adapters are configured.

## Decision pipeline

```text
Farmer sentence or form
        ↓
Validated constraints
        ↓
Quantile forecasts P10/P50/P90
        ↓
Correlated price scenarios
        ↓
Economics and hard constraints
        ↓
Expected net plus lower-tail CVaR
        ↓
Probability, P10 and freshness safety gate
        ↓
Decision Receipt or local-sale fallback
```

The shipped model is accurately described as a **finite-horizon whole-lot stochastic action optimizer**. It includes hold-then-sell actions, but it does not claim to be a full sequential MDP policy.

## Main endpoints

| Endpoint | Purpose |
|---|---|
| `GET /health` | Backward-compatible service summary |
| `GET /health/live` | Process liveness |
| `GET /health/ready` | Database and replay readiness |
| `GET /v1/version` | App, model and solver versions |
| `POST /v1/constraints/extract` | Schema-bound transcript extraction |
| `POST /v1/recommendations` | Generate and persist a Decision Receipt |
| `GET /v1/recommendations/{id}` | Retrieve an immutable receipt |
| `GET /v1/recommendations/{id}/verify` | Recompute and verify receipt digest |
| `GET /v1/replays` | List frozen replay bundles |
| `GET /v1/replays/{id}` | Inspect replay data and provenance |
| `GET /v1/backtest/summary` | Read the signed-style metrics artifact |
| `GET /v1/judge/evidence` | One-call technical evidence bundle |

Interactive OpenAPI documentation is available at `/docs`.

## Real data ingestion

Export an Agmarknet CSV and run:

```bash
python scripts/ingest_agmarknet.py path/to/agmarknet.csv \
  --output data/processed
```

The command:

1. Saves the exact raw bytes in a bronze layer.
2. Computes a SHA-256 snapshot id.
3. Canonicalizes supported market names.
4. Validates commodity, dates and min/modal/max price consistency.
5. Detects conflicting duplicates instead of silently choosing one.
6. Writes a coverage, rejection and modeling-readiness report.

No missing price is silently filled. Ingestion always leaves `claim_safe=false`; only a leakage-safe historical evaluation and independent review can unblock an impact claim.

## Reproducibility

```bash
python scripts/run_backtest.py
python scripts/validate_artifacts.py
python scripts/validate_claims.py
python -m pytest -q
```

`metrics/final_backtest.json` stores the evaluation classification, data hash, model version, solver version, evaluation count and metrics. The UI reads this artifact instead of using manually typed performance claims.

## Failure behavior

| Dependency | Primary path | Safe fallback |
|---|---|---|
| Voice recognition | Browser speech API | Editable transcript |
| Gemini | Optional server-side structured extractor | Deterministic schema extractor |
| Live market feed | Versioned Agmarknet snapshot | Frozen replay |
| Routes API | Live route matrix | Timestamped bundled routes |
| Forecast model | Versioned quantile model | Bundled replay forecasts |
| Candidate recommendation | Risk-aware action | Nearest-market-today fallback |

Live mode intentionally fails the freshness gate until real live adapters and verified timestamps are configured.

## Security and trust boundaries

- Strict Pydantic schemas reject unknown fields and invalid units.
- Public endpoints use a bounded in-memory sliding-window rate limiter and return HTTP 429 with `Retry-After`. Use a shared gateway or datastore-backed limiter for multi-instance production.
- Content security, referrer, permission and MIME headers are set.
- Raw audio is not stored.
- Receipt numbers are generated only by deterministic components.
- Replay ids are sanitized and every replay is validated for timestamps, ids, routes, costs, action timing and forecast completeness before use.
- External keys stay server-side and are not required for the demo.
- Synthetic evidence cannot silently become a historical claim.
- Decision receipts are append-only: an existing recommendation id cannot be overwritten.
- Structured JSON request logs carry a sanitized trace id; raw transcripts and secrets are not logged.

## Repository map

```text
app/
  config.py      validated environment and production settings
  core/          economics, statistics, scenarios and optimizer
  services/      replay, extraction, receipts, persistence and orchestration
  static/        PWA interface and Judge Mode
  main.py        FastAPI application
data/replays/    frozen replay bundles
metrics/         generated evaluation artifact
scripts/         ingestion, backtest, validation and verification
tests/           unit, property, API and claim-safety tests
submission/      deployment contract and canonical receipt fixture
docs/winning-pack/ original ORION strategy and implementation pack
```

## Deployment

### Docker

```bash
docker compose up --build
bash scripts/smoke_public_url.sh http://localhost:8000
```

For production, mount persistent storage at `/data`, set `FASAL_ALLOWED_ORIGINS` to the exact HTTPS frontend origin, configure a server-side Gemini secret only if desired, place rate limiting at a shared gateway for multiple instances, and replace the bundled replay with immutable real-data assets. See `submission/DEPLOYMENT.md` for the exact contract and ephemeral-filesystem warning.


## Quality audit status

The repository includes `AUDIT_REPORT.md` and a 15-gate `scripts/verify.sh`. The command runs 68 automated tests, deterministic artifact and claim checks, migration rollback, Ruff, mypy, Bandit, dependency vulnerability scanning, API persistence smoke tests, a 100-run reliability soak, local performance budgets, eight screenshot checks, and real Chromium interaction at 360, 390, 430, 768 and 1440 px widths. The final browser run had no console problems, horizontal overflow or undersized controls.

The local Docker daemon was stopped during the final session, so the image build is an explicit GitHub Actions gate rather than a claimed local pass. No public deployment was attempted without an explicit target or credentials.

## Claim-safe submission rule

The app is submission-ready as a technical prototype. A statement such as “Fasal improved farmer income by X% on historical data” is not submission-ready until a real leakage-safe backtest produces it. Keep the synthetic badge visible until then.

## License

MIT
