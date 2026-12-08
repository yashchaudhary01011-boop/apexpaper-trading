import time
from collections import defaultdict, deque
from fastapi import HTTPException, Request, status


class InMemoryRateLimiter:
    """Sliding-window rate limiter per client IP + route key."""

    def __init__(self, max_requests: int = 60, window_seconds: int = 60):
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check(self, key: str) -> None:
        now = time.monotonic()
        q = self._hits[key]
        cutoff = now - self.window_seconds
        while q and q[0] < cutoff:
            q.popleft()
        if len(q) >= self.max_requests:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Rate limit exceeded. Please slow down.",
            )
        q.append(now)


order_rate_limiter = InMemoryRateLimiter(max_requests=60, window_seconds=60)
auth_rate_limiter = InMemoryRateLimiter(max_requests=30, window_seconds=60)


def _client_ip(request: Request) -> str:
    fwd = request.headers.get("x-forwarded-for", "")
    if fwd:
        return fwd.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def rate_limit_orders(request: Request) -> None:
    order_rate_limiter.check(f"orders:{_client_ip(request)}")


def rate_limit_auth(request: Request) -> None:
    auth_rate_limiter.check(f"auth:{_client_ip(request)}")
