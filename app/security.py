from __future__ import annotations

import math
import time
from collections import defaultdict, deque
from threading import Lock

from fastapi import Request

from app.config import load_settings


class RateLimitExceeded(Exception):
    def __init__(self, retry_after_seconds: int) -> None:
        super().__init__("rate limit exceeded")
        self.retry_after_seconds = max(1, retry_after_seconds)


class SlidingWindowRateLimiter:
    def __init__(
        self,
        limit_per_minute: int | None = None,
        *,
        max_tracked_clients: int = 10_000,
    ) -> None:
        configured = (
            limit_per_minute
            if limit_per_minute is not None
            else load_settings().rate_limit_per_minute
        )
        if configured <= 0:
            raise ValueError("rate limit must be positive")
        if max_tracked_clients <= 0:
            raise ValueError("max tracked clients must be positive")
        self.limit = configured
        self.max_tracked_clients = max_tracked_clients
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()
        self._last_cleanup = 0.0

    def _cleanup(self, now: float) -> None:
        if now - self._last_cleanup < 60 and len(self._events) <= self.max_tracked_clients:
            return
        stale = [
            address
            for address, events in self._events.items()
            if not events or now - events[-1] > 60
        ]
        for address in stale:
            self._events.pop(address, None)
        if len(self._events) > self.max_tracked_clients:
            oldest = sorted(
                self._events,
                key=lambda address: self._events[address][-1] if self._events[address] else 0,
            )
            for address in oldest[: len(self._events) - self.max_tracked_clients]:
                self._events.pop(address, None)
        self._last_cleanup = now

    def check(self, request: Request) -> None:
        public_health_path = request.url.path == "/" or request.url.path.startswith("/health")
        if request.url.path.startswith("/static") or public_health_path:
            return
        address = request.client.host if request.client else "unknown"
        now = time.monotonic()
        with self._lock:
            self._cleanup(now)
            events = self._events[address]
            while events and now - events[0] >= 60:
                events.popleft()
            if len(events) >= self.limit:
                retry_after = math.ceil(60 - (now - events[0]))
                raise RateLimitExceeded(retry_after)
            events.append(now)


rate_limiter = SlidingWindowRateLimiter()
