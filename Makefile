.PHONY: install run test backtest verify docker

install:
	python -m pip install -r requirements-dev.txt

run:
	uvicorn app.main:app --reload --port 8000

test:
	PYTHONPATH=. pytest -q

backtest:
	PYTHONPATH=. python scripts/run_backtest.py

verify:
	bash scripts/verify.sh

docker:
	docker build -t fasal .
