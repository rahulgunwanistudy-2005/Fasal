# Fasal deployment guide

Fasal is a single FastAPI service with bundled static assets and a SQLite receipt store. The replay demo does not require a Gemini key or any external service.

## Local container

```bash
docker compose up --build
curl --fail http://localhost:8000/health/ready
bash scripts/smoke_public_url.sh http://localhost:8000
```

The Compose volume preserves decision receipts at `/data/fasal.db` across container restarts.

## Hosted container

Build the repository Dockerfile and configure:

- `FASAL_ENV=production`
- `FASAL_DB_PATH=/data/fasal.db`
- `FASAL_ALLOWED_ORIGINS=https://your-exact-public-host.example`
- `FASAL_RATE_LIMIT_PER_MINUTE=120`, or a reviewed positive limit
- `FASAL_LOG_LEVEL=INFO`
- `FASAL_GEMINI_API_KEY`, optional and server-side only
- `FASAL_GEMINI_MODEL=gemini-3.6-flash`, only when the optional key is set

Mount durable writable storage at `/data`. Set the platform `PORT` value if it is not `8000`. The image runs as UID 10001, exposes liveness at `/health/live`, and checks database plus replay readiness at `/health/ready`.

Some serverless container platforms provide only ephemeral local filesystems. On those platforms, the demo remains functional but saved receipts can disappear after a restart unless `/data` is backed by persistent storage. For a public judging URL, choose a persistent volume or document receipt ephemerality clearly.

## Production start command without Docker

```bash
FASAL_ENV=production \
FASAL_DB_PATH=/absolute/writable/path/fasal.db \
FASAL_ALLOWED_ORIGINS=https://your-exact-public-host.example \
uvicorn app.main:app --host 0.0.0.0 --port "${PORT:-8000}" --no-access-log
```

Install `requirements.txt`, run `python scripts/run_backtest.py`, and run `bash scripts/verify.sh` before starting the service.

## Post-deploy acceptance

```bash
bash scripts/smoke_public_url.sh https://your-exact-public-host.example
```

Then open the site at desktop and mobile widths, generate a receipt, open the comparison and evidence drawer, run Judge Mode, export the JSON receipt, and confirm that the browser console is clean.

No public deployment was attempted from this repository session because no hosting account or explicit deployment credentials were provided.
