from collections import deque
import math
import threading
import time

from fastapi import HTTPException, Request, status


class SlidingWindowRateLimiter:
    """In-memory sliding-window rate limiter for Stage 1 ₹0 deployments."""

    def __init__(self, window_seconds: int = 60) -> None:
        self.window_seconds = window_seconds
        self._buckets: dict[str, deque[float]] = {}
        self._lock = threading.Lock()

    def reset(self) -> None:
        with self._lock:
            self._buckets.clear()

    def check_and_consume(self, key: str, limit: int) -> None:
        """Consume one slot for `key` or raise HTTP 429 if limit is exceeded."""
        if limit <= 0:
            return

        now = time.monotonic()
        cutoff = now - self.window_seconds

        with self._lock:
            bucket = self._buckets.setdefault(key, deque())
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()

            if len(bucket) >= limit:
                retry_after = max(1, math.ceil(self.window_seconds - (now - bucket[0])))
                raise HTTPException(
                    status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                    detail="AI generation rate limit exceeded. Please wait a moment and try again.",
                    headers={"Retry-After": str(retry_after)},
                )

            bucket.append(now)


def extract_client_key(request: Request) -> str:
    """Derive a best-effort client identifier for rate limiting without storing PII."""
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client and request.client.host:
        return request.client.host
    return "unknown"


ai_generation_limiter = SlidingWindowRateLimiter(window_seconds=60)
