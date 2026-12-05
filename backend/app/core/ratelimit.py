import time
from collections import defaultdict, deque

from fastapi import HTTPException, Request, status

from app.core.config import get_settings


class RateLimiter:
    def __init__(self) -> None:
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check_ip(self, request: Request, bucket: str, limit: int, window_seconds: float) -> None:
        scaled = max(1, int(limit * get_settings().ip_rate_limit_scale))
        self.check(f"{bucket}:{client_ip(request)}", scaled, window_seconds)

    def check(self, key: str, limit: int, window_seconds: float) -> None:
        now = time.monotonic()
        hits = self._hits[key]
        while hits and hits[0] <= now - window_seconds:
            hits.popleft()
        if len(hits) >= limit:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail={"code": "rate_limited", "message": "Too many attempts, slow down"},
                headers={"Retry-After": str(int(window_seconds))},
            )
        hits.append(now)
        if len(self._hits) > 50_000:  # bound memory under abuse
            self._hits.clear()


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"
