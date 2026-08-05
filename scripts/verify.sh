#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PYTHONPATH=".:${PYTHONPATH:-}"
if [ -n "${FASAL_PYTHON:-}" ]; then
  python_bin="$FASAL_PYTHON"
elif [ -x .venv/bin/python ]; then
  python_bin=.venv/bin/python
else
  python_bin=python3
fi

printf '%s\n' '[1/15] Python compilation and imports'
"$python_bin" -m compileall -q app scripts tests
"$python_bin" - <<'PY'
import app.main
import app.schemas
import app.core.optimizer
import app.services.recommendation
print('imports ok')
PY

printf '%s\n' '[2/15] JavaScript syntax'
node --check app/static/app.js
node --check app/static/sw.js

printf '%s\n' '[3/15] HTML and static contract'
"$python_bin" - <<'PY'
from html.parser import HTMLParser
from pathlib import Path

class StrictEnoughParser(HTMLParser):
    pass

html = Path('app/static/index.html').read_text(encoding='utf-8')
js = Path('app/static/app.js').read_text(encoding='utf-8')
css = Path('app/static/styles.css').read_text(encoding='utf-8')
StrictEnoughParser().feed(html)
assert 'Run Judge Mode' in html
assert 'synthetic replay' in html
assert 'id="receipt-error"' in html
assert 'id="offline-warning"' in html
assert '₹8,287' not in html and '₹1,729' not in html
assert '/v1/recommendations' in js
assert "'/v1/'" in Path('app/static/sw.js').read_text(encoding='utf-8')
assert '.receipt' in css
print('static contract ok')
PY

printf '%s\n' '[4/15] Deterministic backtest artifact'
"$python_bin" scripts/run_backtest.py >/tmp/fasal-backtest.json

printf '%s\n' '[5/15] Claim and artifact validation'
"$python_bin" scripts/reproduce_demo_receipt.py >/tmp/fasal-demo-receipt.txt
"$python_bin" scripts/validate_artifacts.py
"$python_bin" scripts/validate_claims.py

printf '%s\n' '[6/15] Reversible database migration'
"$python_bin" - <<'PY'
import sqlite3
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as directory:
    db = Path(directory) / 'migration.db'
    with sqlite3.connect(db) as connection:
        connection.executescript(Path('migrations/001_initial.up.sql').read_text())
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert {'decision_receipts', 'schema_migrations'} <= tables
        connection.executescript(Path('migrations/001_initial.down.sql').read_text())
        tables = {row[0] for row in connection.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        assert 'decision_receipts' not in tables and 'schema_migrations' not in tables
print('migration round-trip ok')
PY

printf '%s\n' '[7/15] Automated test suite'
"$python_bin" -m pytest -q

printf '%s\n' '[8/15] Static analysis and formatting'
if "$python_bin" -m ruff --version >/dev/null 2>&1; then
  "$python_bin" -m ruff check app scripts tests
  "$python_bin" -m ruff format --check app scripts tests
else
  echo 'ruff not installed; CI installs requirements-dev.txt and runs this step'
fi
if "$python_bin" -m mypy --version >/dev/null 2>&1; then
  "$python_bin" -m mypy app
else
  echo 'mypy not installed; CI installs requirements-dev.txt and runs this step'
fi

printf '%s\n' '[9/15] Security and debug-remnant scan'
if grep -RInE '(AIza[0-9A-Za-z_-]{30,}|sk-[A-Za-z0-9]{20,}|BEGIN (RSA|OPENSSH|EC|DSA) PRIVATE KEY)' \
  --exclude-dir=.git --exclude-dir=.venv --exclude-dir=__pycache__ \
  --exclude-dir=docs/winning-pack --exclude='verify.sh' .; then
  echo 'possible secret detected' >&2
  exit 1
fi
if grep -RInE '(pdb\.set_trace|breakpoint\(\)|debugger;|verify[[:space:]]*=[[:space:]]*False)' \
  --include='*.py' --include='*.js' --exclude-dir=.venv --exclude-dir=__pycache__ \
  --exclude-dir=docs/winning-pack .; then
  echo 'debug or insecure transport remnant detected' >&2
  exit 1
fi
echo 'security scan ok'

printf '%s\n' '[10/15] Dependency and source vulnerability scans'
if "$python_bin" -m bandit --version >/dev/null 2>&1; then
  "$python_bin" -m bandit -c pyproject.toml -r app scripts -q
else
  echo 'bandit not installed; CI installs requirements-dev.txt and runs this step'
fi
if "$python_bin" -m pip_audit --version >/dev/null 2>&1; then
  "$python_bin" -m pip_audit -r requirements.txt
else
  echo 'pip-audit not installed; CI installs requirements-dev.txt and runs this step'
fi

printf '%s\n' '[11/15] API and persistence smoke test'
"$python_bin" - <<'PY'
import tempfile
from pathlib import Path
from fastapi.testclient import TestClient
from app.main import app
from app.services import database

with tempfile.TemporaryDirectory() as directory:
    database.DB_PATH = Path(directory) / 'smoke.db'
    database.initialize_database()
    with TestClient(app) as client:
        assert client.get('/health/live').status_code == 200
        assert client.get('/health/ready').status_code == 200
        payload = {
            'crop': 'tomato',
            'quantity_quintal': 4,
            'origin': 'Kolar, Karnataka',
            'cash_deadline_days': 3,
            'max_distance_km': 85,
            'mode': 'replay',
        }
        response = client.post('/v1/recommendations', json=payload)
        assert response.status_code == 200, response.text
        receipt = response.json()
        assert receipt['action']['market_name'] == 'Chintamani APMC'
        assert receipt['decomposition']['reconciliation_error_inr'] == 0
        stored = client.get(f"/v1/recommendations/{receipt['recommendation_id']}")
        assert stored.status_code == 200 and stored.json() == receipt
        assert client.get('/v1/replays/not-a-real-replay').status_code == 404
        wrong_origin = payload | {'origin': 'Mumbai, Maharashtra'}
        assert client.post('/v1/recommendations', json=wrong_origin).status_code == 422
        extraction = client.post('/v1/constraints/extract', json={
            'language': 'en',
            'transcript': 'I have four quintals of potato near Kolar and can travel eighty five km.',
        })
        assert extraction.status_code == 200
        body = extraction.json()
        assert body['crop'] == 'potato' and body['crop_supported'] is False
        assert body['max_distance_km'] == 85
print('API smoke passed')
PY

printf '%s\n' '[12/15] One hundred-run reliability soak'
"$python_bin" scripts/reliability_replay.py --runs 100

printf '%s\n' '[13/15] Local performance budgets'
"$python_bin" scripts/measure_performance.py

printf '%s\n' '[14/15] Responsive browser and screenshot contracts'
"$python_bin" scripts/browser_smoke.py
if [ -f submission/assets/screenshots/01-farmer-input.png ]; then
  "$python_bin" scripts/validate_screenshots.py
else
  echo 'committed screenshots not present; browser contract passed and CI regenerates them'
fi
if [ -f submission/DEVPOST.md ] && [ -f scripts/validate_submission.py ]; then
  "$python_bin" scripts/validate_submission.py
else
  echo 'internal submission collateral is intentionally excluded from the public repository'
fi

printf '%s\n' '[15/15] Dependency declaration consistency'
"$python_bin" -m pip check
"$python_bin" - <<'PY'
from pathlib import Path
runtime = [line.strip() for line in Path('requirements.txt').read_text().splitlines() if line.strip()]
pyproject = Path('pyproject.toml').read_text()
for dependency in runtime:
    assert dependency in pyproject, f'{dependency} missing from pyproject.toml'
assert 'FASAL_LOG_LEVEL' in Path('.env.example').read_text()
print('dependency and environment contract ok')
PY

printf '%s\n' 'Fasal verification passed.'
