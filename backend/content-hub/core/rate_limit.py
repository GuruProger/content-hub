import math
import time
from collections import deque
from threading import Lock

from fastapi import HTTPException, Request, status

from core.config import settings

RATE_LIMIT_WINDOW_SECONDS = 60.0
MAX_TRACKED_KEYS = 10_000
TOO_MANY_REQUESTS_DETAIL = "Too many requests"


class InMemoryRateLimiter:
    """Thread-safe sliding-window rate limiter backed by an in-process dict.

    Each ``check`` records one event for ``key`` and reports whether the key
    is still within its ``limit`` for the trailing ``window_seconds``. The
    internal map is bounded by ``max_keys``; expired or oldest keys are pruned
    when the bound would be exceeded.
    """

    def __init__(self, *, max_keys: int = MAX_TRACKED_KEYS) -> None:
        self._events: dict[str, deque[float]] = {}
        self._lock = Lock()
        self._max_keys = max_keys

    def check(
        self,
        key: str,
        *,
        limit: int,
        window_seconds: float = RATE_LIMIT_WINDOW_SECONDS,
    ) -> tuple[bool, int]:
        """Record an event and return ``(allowed, retry_after_seconds)``."""
        if limit <= 0:
            return True, 0
        now = time.monotonic()
        cutoff = now - window_seconds
        with self._lock:
            events = self._events.get(key)
            if events is None:
                if len(self._events) >= self._max_keys:
                    self._prune_locked(now=now, window_seconds=window_seconds)
                events = self._events.setdefault(key, deque())
            while events and events[0] <= cutoff:
                events.popleft()
            if len(events) >= limit:
                retry_after = max(1, math.ceil(events[0] + window_seconds - now))
                return False, retry_after
            events.append(now)
            return True, 0

    def _prune_locked(self, *, now: float, window_seconds: float) -> None:
        cutoff = now - window_seconds
        stale = [key for key, events in self._events.items() if not events or events[-1] <= cutoff]
        for key in stale:
            del self._events[key]
        if len(self._events) >= self._max_keys:
            oldest_key = min(self._events, key=lambda key: self._events[key][-1])
            del self._events[oldest_key]

    def reset(self) -> None:
        with self._lock:
            self._events.clear()


rate_limiter = InMemoryRateLimiter()


def client_ip(request: Request) -> str:
    """Return the direct client host for rate-limit bucketing."""
    client = request.client
    if client is not None and client.host:
        return client.host
    return "unknown"


def enforce_rate_limit(
    request: Request,
    *,
    bucket: str,
    identity: str,
    limit: int,
) -> None:
    """Raise ``429 Too Many Requests`` when ``identity`` exceeded ``limit`` per minute."""
    if not settings.rate_limit_enabled:
        return
    allowed, retry_after = rate_limiter.check(f"{bucket}:{identity}", limit=limit)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=TOO_MANY_REQUESTS_DETAIL,
            headers={"Retry-After": str(retry_after)},
        )
