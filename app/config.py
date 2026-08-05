from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parents[1]
APP_VERSION = "1.1.0"
VALID_ENVIRONMENTS = {"local", "demo", "test", "production"}
VALID_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}


@dataclass(frozen=True)
class Settings:
    environment: str
    database_path: Path
    allowed_origins: tuple[str, ...]
    rate_limit_per_minute: int
    log_level: str
    gemini_api_key: str
    gemini_model: str

    @property
    def production(self) -> bool:
        return self.environment == "production"


def _positive_integer(name: str, default: str) -> int:
    raw = os.getenv(name, default).strip()
    try:
        value = int(raw)
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer") from exc
    if value <= 0:
        raise RuntimeError(f"{name} must be positive")
    return value


def _origins(environment: str) -> tuple[str, ...]:
    default = "http://localhost:8000" if environment != "production" else ""
    origins = tuple(
        item.strip()
        for item in os.getenv("FASAL_ALLOWED_ORIGINS", default).split(",")
        if item.strip()
    )
    if not origins:
        raise RuntimeError("FASAL_ALLOWED_ORIGINS must declare at least one exact origin")
    for origin in origins:
        if origin == "*":
            raise RuntimeError("FASAL_ALLOWED_ORIGINS cannot contain '*'")
        parsed = urlparse(origin)
        valid_url = (
            parsed.scheme in {"http", "https"} and bool(parsed.netloc) and parsed.path in {"", "/"}
        )
        if not valid_url:
            raise RuntimeError(f"invalid exact origin in FASAL_ALLOWED_ORIGINS: {origin}")
        if environment == "production" and parsed.scheme != "https":
            if parsed.hostname not in {"localhost", "127.0.0.1"}:
                raise RuntimeError("production origins must use HTTPS")
    return origins


def load_settings() -> Settings:
    environment = os.getenv("FASAL_ENV", "local").strip().casefold()
    if environment not in VALID_ENVIRONMENTS:
        raise RuntimeError(f"FASAL_ENV must be one of {', '.join(sorted(VALID_ENVIRONMENTS))}")
    database_path = Path(os.getenv("FASAL_DB_PATH", str(ROOT / "fasal.db"))).expanduser()
    if database_path.exists() and database_path.is_dir():
        raise RuntimeError("FASAL_DB_PATH must be a file path, not a directory")
    log_level = os.getenv("FASAL_LOG_LEVEL", "INFO").strip().upper()
    if log_level not in VALID_LOG_LEVELS:
        raise RuntimeError(f"FASAL_LOG_LEVEL must be one of {', '.join(sorted(VALID_LOG_LEVELS))}")
    return Settings(
        environment=environment,
        database_path=database_path,
        allowed_origins=_origins(environment),
        rate_limit_per_minute=_positive_integer("FASAL_RATE_LIMIT_PER_MINUTE", "120"),
        log_level=log_level,
        gemini_api_key=os.getenv("FASAL_GEMINI_API_KEY", "").strip(),
        gemini_model=os.getenv("FASAL_GEMINI_MODEL", "gemini-3.6-flash").strip(),
    )


def configure_logging(settings: Settings) -> None:
    logging.getLogger("fasal").setLevel(settings.log_level)
