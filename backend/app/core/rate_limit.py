"""Rate limiting middleware backed by Redis with automatic in-memory fallback."""

import time
from collections import defaultdict, deque
from typing import Callable
from fastapi import Request, Response
from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware

from app.core.config import get_settings
from app.core.logging import logger

try:
    import redis
except ImportError:  # pragma: no cover
    redis = None


class RateLimiterBackend:
    """Sliding-window rate limiter using Redis or process-local memory."""

    def __init__(self, redis_url: str, limit_per_minute: int) -> None:
        self.limit = limit_per_minute
        self.window_seconds = 60
        self._memory_windows: dict[str, deque[float]] = defaultdict(deque)
        self._redis_client = None
        if redis is not None and redis_url:
            try:
                client = redis.Redis.from_url(
                    redis_url, socket_connect_timeout=0.5, socket_timeout=0.5
                )
                client.ping()
                self._redis_client = client
                logger.info("Rate limiter connected to Redis at %s", redis_url)
            except Exception:
                logger.info("Redis unavailable; using in-memory rate limiter fallback")

    def is_allowed(self, key: str) -> tuple[bool, int]:
        now = time.time()
        if self._redis_client is not None:
            try:
                pipe = self._redis_client.pipeline()
                rkey = f"rl:{key}"
                pipe.zremrangebyscore(rkey, 0, now - self.window_seconds)
                pipe.zadd(rkey, {str(now): now})
                pipe.zcard(rkey)
                pipe.expire(rkey, self.window_seconds + 5)
                _, _, count, _ = pipe.execute()
                remaining = max(0, self.limit - int(count))
                return int(count) <= self.limit, remaining
            except Exception:
                pass

        q = self._memory_windows[key]
        cutoff = now - self.window_seconds
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= self.limit:
            return False, 0
        q.append(now)
        return True, max(0, self.limit - len(q))


class SecurityAndRateLimitMiddleware(BaseHTTPMiddleware):
    """Applies rate limiting and defensive HTTP security headers on every response."""

    def __init__(self, app, backend: RateLimiterBackend | None = None) -> None:
        super().__init__(app)
        settings = get_settings()
        self.backend = backend or RateLimiterBackend(
            settings.REDIS_URL, settings.RATE_LIMIT_REQUESTS_PER_MINUTE
        )

    async def dispatch(self, request: Request, call_next: Callable) -> Response:
        # Skip rate limit on WebSocket upgrades or health probe
        if request.url.path not in ("/health", "/api/v1/health"):
            client_ip = request.client.host if request.client else "unknown"
            allowed, remaining = self.backend.is_allowed(f"{client_ip}:{request.url.path}")
            if not allowed:
                return JSONResponse(
                    status_code=429,
                    content={"detail": "Rate limit exceeded. Please retry shortly."},
                )
        else:
            remaining = self.backend.limit

        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["X-RateLimit-Remaining"] = str(remaining)
        return response
