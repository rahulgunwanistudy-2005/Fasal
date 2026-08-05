from __future__ import annotations

import json
import logging
import re
import sqlite3
from contextlib import asynccontextmanager
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import APP_VERSION, configure_logging, load_settings
from app.observability import log_event, log_exception
from app.schemas import (
    BacktestSummary,
    DecisionReceipt,
    ExtractedConstraints,
    RecommendationRequest,
    ReplaySummary,
    TranscriptRequest,
)
from app.security import RateLimitExceeded, rate_limiter
from app.services.database import check_database_readiness, get_receipt, initialize_database
from app.services.gemini import extract_constraints_with_fallback
from app.services.integrity import compute_receipt_digest, verify_receipt_digest
from app.services.recommendation import generate_recommendation
from app.services.replays import ReplayNotFoundError, list_replays, load_replay

ROOT = Path(__file__).resolve().parents[1]
STATIC_DIR = ROOT / "app" / "static"
METRICS_PATH = ROOT / "metrics" / "latest_submission_metrics.json"
_TRACE_ID = re.compile(r"^[A-Za-z0-9_.:-]{1,80}$")


def _trace_id(request: Request) -> str:
    supplied = request.headers.get("X-Trace-Id", "")
    return supplied if _TRACE_ID.fullmatch(supplied) else f"trace_{uuid4().hex[:16]}"


def _apply_safety_headers(response: Response, trace_id: str, path: str) -> Response:
    response.headers["X-Trace-Id"] = trace_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Permissions-Policy"] = "camera=(), geolocation=(), payment=()"
    if load_settings().production:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; base-uri 'self'; form-action 'self'; frame-ancestors 'none'; "
        "object-src 'none'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; connect-src 'self'; media-src 'self' blob:"
    )
    if path.startswith("/v1/recommendations"):
        response.headers["Cache-Control"] = "no-store"
    return response


def _allowed_origins() -> list[str]:
    return list(load_settings().allowed_origins)


@asynccontextmanager
async def lifespan(_: FastAPI):
    settings = load_settings()
    configure_logging(settings)
    initialize_database()
    log_event(logging.INFO, "application_started", version=APP_VERSION)
    yield
    log_event(logging.INFO, "application_stopped", version=APP_VERSION)


app = FastAPI(
    title="Fasal Decision API",
    version=APP_VERSION,
    description="Risk-aware market routing for perishable harvests",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins(),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["Accept", "Content-Type", "X-Trace-Id"],
)


@app.middleware("http")
async def safety_middleware(request: Request, call_next):
    started = perf_counter()
    trace_id = _trace_id(request)
    request.state.trace_id = trace_id
    try:
        rate_limiter.check(request)
    except RateLimitExceeded as exc:
        rate_response = JSONResponse(
            status_code=429,
            content={"detail": "rate limit exceeded", "trace_id": trace_id},
            headers={"Retry-After": str(exc.retry_after_seconds)},
        )
        _apply_safety_headers(rate_response, trace_id, request.url.path)
        log_event(
            logging.WARNING,
            "request_rate_limited",
            trace_id=trace_id,
            method=request.method,
            path=request.url.path,
            status_code=429,
            duration_ms=round((perf_counter() - started) * 1000, 3),
        )
        return rate_response

    try:
        response: Response = await call_next(request)
    except Exception as exc:
        log_exception(
            "request_failed",
            trace_id=trace_id,
            method=request.method,
            path=request.url.path,
            error_type=type(exc).__name__,
            duration_ms=round((perf_counter() - started) * 1000, 3),
        )
        raise

    _apply_safety_headers(response, trace_id, request.url.path)
    log_event(
        logging.INFO,
        "request_complete",
        trace_id=trace_id,
        method=request.method,
        path=request.url.path,
        status_code=response.status_code,
        duration_ms=round((perf_counter() - started) * 1000, 3),
    )
    return response


@app.exception_handler(RequestValidationError)
async def request_validation_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={
            "detail": json.loads(json.dumps(exc.errors(), default=str)),
            "trace_id": getattr(request.state, "trace_id", None),
        },
    )


@app.exception_handler(ReplayNotFoundError)
async def replay_not_found_handler(request: Request, exc: ReplayNotFoundError):
    return JSONResponse(
        status_code=404,
        content={"detail": str(exc), "trace_id": getattr(request.state, "trace_id", None)},
    )


@app.exception_handler(ValueError)
async def value_error_handler(request: Request, exc: ValueError):
    return JSONResponse(
        status_code=422,
        content={"detail": str(exc), "trace_id": getattr(request.state, "trace_id", None)},
    )


@app.exception_handler(sqlite3.Error)
async def database_error_handler(request: Request, exc: sqlite3.Error):
    log_exception(
        "receipt_store_unavailable",
        trace_id=getattr(request.state, "trace_id", None),
        error_type=type(exc).__name__,
    )
    return JSONResponse(
        status_code=503,
        content={
            "detail": "decision receipt storage is temporarily unavailable",
            "trace_id": getattr(request.state, "trace_id", None),
        },
    )


@app.get("/", include_in_schema=False)
def index() -> FileResponse:
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/health")
def health() -> dict:
    return {
        "status": "ok",
        "service": "fasal-api",
        "version": APP_VERSION,
        "replay_ready": True,
        "numeric_authority": "deterministic_solver",
    }


@app.get("/health/live")
def health_live() -> dict:
    return {"status": "alive", "service": "fasal-api", "version": APP_VERSION}


@app.get("/health/ready")
def health_ready() -> dict:
    try:
        check_database_readiness()
        replay = load_replay("kolar-tomato-demo-001")
    except (OSError, RuntimeError, sqlite3.Error, ValueError, ReplayNotFoundError) as exc:
        raise HTTPException(status_code=503, detail="service dependencies are not ready") from exc
    return {
        "status": "ready",
        "database": "ready",
        "replay": replay.raw["replay_id"],
        "data_hash": replay.data_hash,
    }


@app.get("/v1/version")
def version() -> dict:
    return {
        "app_version": APP_VERSION,
        "solver_version": "fasal-risk-engine-v1.0.1",
        "forecast_version": "fasal-quantile-fixture-v1",
        "supported_crop": "tomato",
        "supported_origin": "Kolar, Karnataka",
        "supported_variety": "other",
        "default_mode": "replay",
    }


@app.post("/v1/constraints/extract", response_model=ExtractedConstraints)
async def constraints_extract(payload: TranscriptRequest) -> ExtractedConstraints:
    return await extract_constraints_with_fallback(payload)


@app.post("/v1/recommendations", response_model=DecisionReceipt)
def recommendations(payload: RecommendationRequest, request: Request) -> DecisionReceipt:
    return generate_recommendation(payload, trace_id=request.state.trace_id)


@app.get("/v1/recommendations/{recommendation_id}", response_model=DecisionReceipt)
def recommendation_by_id(recommendation_id: str) -> DecisionReceipt:
    if not re.fullmatch(r"rec_[a-f0-9]{16}", recommendation_id):
        raise HTTPException(status_code=400, detail="invalid recommendation id")
    payload = get_receipt(recommendation_id)
    if payload is None:
        raise HTTPException(status_code=404, detail="recommendation not found")
    return DecisionReceipt.model_validate(payload)


@app.get("/v1/recommendations/{recommendation_id}/verify")
def verify_recommendation_by_id(recommendation_id: str) -> dict:
    if not re.fullmatch(r"rec_[a-f0-9]{16}", recommendation_id):
        raise HTTPException(status_code=400, detail="invalid recommendation id")
    payload = get_receipt(recommendation_id)
    if payload is None:
        raise HTTPException(status_code=404, detail="recommendation not found")
    receipt = DecisionReceipt.model_validate(payload)
    computed = compute_receipt_digest(receipt)
    return {
        "recommendation_id": recommendation_id,
        "verified": verify_receipt_digest(receipt),
        "stored_digest": receipt.receipt_digest,
        "computed_digest": computed,
        "algorithm": "SHA-256 over canonical decision inputs, data binding, and numeric result",
    }


@app.get("/v1/replays", response_model=list[ReplaySummary])
def replays() -> list[ReplaySummary]:
    return list_replays()


@app.get("/v1/replays/{replay_id}")
def replay(replay_id: str) -> dict:
    bundle = load_replay(replay_id)
    raw = dict(bundle.raw)
    raw["data_hash"] = bundle.data_hash
    return raw


@app.get("/v1/backtest/summary", response_model=BacktestSummary)
def backtest_summary() -> BacktestSummary:
    if not METRICS_PATH.exists():
        raise HTTPException(status_code=503, detail="backtest artifact has not been generated")
    try:
        payload = json.loads(METRICS_PATH.read_text())
    except json.JSONDecodeError as exc:
        raise HTTPException(status_code=503, detail="backtest artifact is invalid") from exc
    return BacktestSummary.model_validate(payload)


@app.get("/v1/judge/evidence")
def judge_evidence() -> dict:
    bundle = load_replay("kolar-tomato-demo-001")
    metrics = None
    if METRICS_PATH.exists():
        try:
            metrics = json.loads(METRICS_PATH.read_text())
        except json.JSONDecodeError as exc:
            raise HTTPException(status_code=503, detail="backtest artifact is invalid") from exc
    return {
        "product_claim": "A risk-aware sell, hold and route decision, not another price app.",
        "model_class": "finite-horizon whole-lot stochastic action optimizer",
        "objective": "expected net proceeds plus lower-tail CVaR",
        "hard_constraints": [
            "inventory conservation",
            "vehicle capacity",
            "market operating day",
            "cash deadline",
            "maximum distance",
        ],
        "fallbacks": [
            "frozen replay data",
            "cached route matrix",
            "deterministic transcript parser",
            "local-sale safety fallback",
        ],
        "replay_provenance": {
            "classification": bundle.raw["evidence_classification"],
            "hash": bundle.data_hash,
            "claim_safe": bundle.raw["claim_safe"],
        },
        "backtest": metrics,
    }


app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
