import logging
import time
from collections import defaultdict, deque
from typing import Optional
from fastapi import HTTPException, Request, status

from app.core.config import get_settings

logger = logging.getLogger(__name__)


class InMemoryRateLimiter:
    """Sliding-window rate limiter per client IP + route key with bounded key storage."""

    MAX_TRACKED_KEYS = 10000

    def __init__(self, max_requests: int = 60, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def _prune_stale(self, cutoff: float) -> None:
        stale = [k for k, q in self._hits.items() if not q or q[-1] < cutoff]
        for k in stale:
            del self._hits[k]
        while len(self._hits) >= self.MAX_TRACKED_KEYS:
            oldest_key = next(iter(self._hits))
            del self._hits[oldest_key]

    def check(self, key: str) -> None:
        now = time.monotonic()
        cutoff = now - self.window_seconds
        if key not in self._hits and len(self._hits) >= self.MAX_TRACKED_KEYS:
            self._prune_stale(cutoff)
        q = self._hits[key]
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= self.max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please slow down.",
            )
        q.append(now)


class DistributedRateLimiter:
    """Redis-backed fixed-window rate limiter with automatic InMemoryRateLimiter fallback."""

    def __init__(self, max_requests: int = 60, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._fallback = InMemoryRateLimiter(max_requests=max_requests, window_seconds=window_seconds)
        self._redis_client = None
        self._redis_url: Optional[str] = None

    def _get_redis(self):
        url = get_settings().REDIS_URL.strip()
        if not url:
            return None
        if self._redis_client is not None and self._redis_url == url:
            return self._redis_client
        try:
            import redis.asyncio as aioredis

            self._redis_client = aioredis.from_url(url, socket_connect_timeout=1.0, socket_timeout=1.0)
            self._redis_url = url
            return self._redis_client
        except Exception:
            return None

    async def check_async(self, key: str) -> None:
        client = self._get_redis()
        if client is not None:
            try:
                redis_key = f"rl:{key}:{int(time.time() // self.window_seconds)}"
                pipe = client.pipeline()
                pipe.incr(redis_key, 1)
                pipe.expire(redis_key, self.window_seconds + 2)
                count, _ = await pipe.execute()
                if int(count) > self.max_requests:
                    raise HTTPException(
                        status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                        detail="Rate limit exceeded. Please slow down.",
                    )
                return
            except HTTPException:
                raise
            except Exception as exc:
                logger.warning("Redis rate limiter unavailable, using in-memory fallback: %s", exc)
        self._fallback.check(key)

    def check(self, key: str) -> None:
        self._fallback.check(key)


order_rate_limiter = DistributedRateLimiter(max_requests=60, window_seconds=60)
auth_rate_limiter = DistributedRateLimiter(max_requests=25, window_seconds=60)
heavy_rate_limiter = DistributedRateLimiter(max_requests=20, window_seconds=60)
ai_rate_limiter = DistributedRateLimiter(max_requests=20, window_seconds=60)


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        parts = [p.strip() for p in fwd.split(",") if p.strip()]
        if parts:
            return parts[-1]
    return request.client.host if request.client else "unknown"


async def rate_limit_orders(request: Request) -> None:
    await order_rate_limiter.check_async(f"orders:{_client_ip(request)}")


async def rate_limit_auth(request: Request) -> None:
    await auth_rate_limiter.check_async(f"auth:{_client_ip(request)}")


async def rate_limit_heavy(request: Request) -> None:
    await heavy_rate_limiter.check_async(f"heavy:{_client_ip(request)}")


async def rate_limit_ai(request: Request) -> None:
    await ai_rate_limiter.check_async(f"ai:{_client_ip(request)}")
