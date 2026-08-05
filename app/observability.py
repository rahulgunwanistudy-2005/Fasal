from __future__ import annotations

import json
import logging
import os
import sys
from datetime import UTC, datetime
from typing import Any

_LOGGER = logging.getLogger("fasal")
if not _LOGGER.handlers:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter("%(message)s"))
    _LOGGER.addHandler(handler)
_LOGGER.setLevel(os.getenv("FASAL_LOG_LEVEL", "INFO").upper())
_LOGGER.propagate = False


def log_event(level: int, event: str, **fields: Any) -> None:
    payload = {
        "timestamp": datetime.now(UTC).isoformat(),
        "event": event,
        **fields,
    }
    _LOGGER.log(level, json.dumps(payload, ensure_ascii=False, default=str, sort_keys=True))


def log_exception(event: str, **fields: Any) -> None:
    payload = {
        "timestamp": datetime.now(UTC).isoformat(),
        "event": event,
        **fields,
    }
    _LOGGER.exception(json.dumps(payload, ensure_ascii=False, default=str, sort_keys=True))
