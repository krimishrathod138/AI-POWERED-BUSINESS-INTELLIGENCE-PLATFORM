"""Optional Redis connection shared by the rate limiter and the KPI cache.

REDIS_URL empty → everything stays in-process (fine for one worker). With REDIS_URL set, all workers share rate-limit
counters and cached KPIs. If Redis becomes unreachable, callers fall back to their in-memory implementation and a
warning is logged (at most once a minute), so an outage degrades to single-worker behaviour instead of failing requests.

``fakeredis://`` is accepted for tests and local experiments (needs the ``fakeredis`` dev dependency).
"""
from __future__ import annotations

import logging
import threading
import time

from app.core.config import get_settings

log = logging.getLogger("insightiq.redis")
_client = None
_client_url: str | None = None
_lock = threading.Lock()
_last_warning = 0.0


def client():
    """Return a Redis client, or None when Redis is not configured."""
    global _client, _client_url
    url = get_settings().redis_url
    if not url:
        return None
    with _lock:
        if _client is None or _client_url != url:
            if url.startswith("fakeredis://"):
                import fakeredis

                _client = fakeredis.FakeRedis()
            else:
                import redis

                _client = redis.Redis.from_url(url, socket_timeout=2, socket_connect_timeout=2)
            _client_url = url
    return _client


def warn_unavailable(exc: Exception) -> None:
    global _last_warning
    now = time.monotonic()
    if now - _last_warning > 60:
        _last_warning = now
        # Only the error class: the URL may contain a password.
        log.warning("Redis unavailable (%s); using in-memory fallback", type(exc).__name__)
