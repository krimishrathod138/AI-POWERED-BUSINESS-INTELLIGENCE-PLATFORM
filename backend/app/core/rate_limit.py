"""Sliding-window rate limiter: shared through Redis when REDIS_URL is set, otherwise in-memory per process."""
from __future__ import annotations

import threading
import time
import uuid
from collections import defaultdict, deque

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from app.core import redis_backend
from app.core.config import get_settings


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def allow(self, key: str, limit: int, window: float = 60.0) -> tuple[bool, int]:
        now = time.monotonic()
        with self._lock:
            q = self._hits[key]
            while q and now - q[0] > window:
                q.popleft()
            if len(q) >= limit:
                retry = int(window - (now - q[0])) + 1
                return False, retry
            q.append(now)
            return True, 0

    def reset(self) -> None:
        with self._lock:
            self._hits.clear()


class RedisRateLimiter:
    """Same sliding window, kept in a Redis sorted set per key so every worker sees the same counts."""

    def __init__(self, fallback: RateLimiter) -> None:
        self.fallback = fallback

    def allow(self, key: str, limit: int, window: float = 60.0) -> tuple[bool, int]:
        r = redis_backend.client()
        if r is None:
            return self.fallback.allow(key, limit, window)
        rkey, now, member = f"iq:rl:{key}", time.time(), uuid.uuid4().hex
        try:
            p = r.pipeline()  # MULTI/EXEC: trim, record this hit, count
            p.zremrangebyscore(rkey, 0, now - window)
            p.zadd(rkey, {member: now})
            p.zcard(rkey)
            p.expire(rkey, int(window) + 1)
            count = p.execute()[2]
            if count <= limit:
                return True, 0
            r.zrem(rkey, member)  # rejected requests don't count towards the window
            oldest = r.zrange(rkey, 0, 0, withscores=True)
            retry = int(window - (now - oldest[0][1])) + 1 if oldest else int(window)
            return False, max(retry, 1)
        except Exception as e:  # noqa: BLE001 – Redis down: degrade to per-process limiting
            redis_backend.warn_unavailable(e)
            return self.fallback.allow(key, limit, window)

    def reset(self) -> None:
        self.fallback.reset()
        r = redis_backend.client()
        if r is not None:
            for k in r.scan_iter("iq:rl:*"):
                r.delete(k)


limiter = RedisRateLimiter(RateLimiter())


class RateLimitMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        s = get_settings()
        path = request.url.path
        if not s.rate_limit_enabled or not path.startswith(s.api_prefix) or request.method == "OPTIONS":
            return await call_next(request)
        if "/auth/" in path and request.method == "POST" and not path.endswith("/refresh"):
            group, limit = "auth", s.rate_limit_auth_per_minute
        elif "/ai/" in path and request.method == "POST":
            group, limit = "ai", s.rate_limit_ai_per_minute
        else:
            group, limit = "default", s.rate_limit_default_per_minute
        client = request.client.host if request.client else "unknown"
        ok, retry = limiter.allow(f"{group}:{client}", limit)
        if not ok:
            return JSONResponse(
                {"detail": "Too many requests. Please slow down."},
                status_code=429,
                headers={"Retry-After": str(retry)},
            )
        return await call_next(request)
