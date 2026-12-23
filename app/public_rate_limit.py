from collections import defaultdict, deque
from math import ceil
from threading import Lock
from time import monotonic

from fastapi import HTTPException, Request


class PublicRateLimiter:
    """Process-local abuse throttle. No client IPs are persisted."""

    def __init__(self) -> None:
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._lock = Lock()

    def check_key(self, scope: str, subject: str, *, limit: int, window_seconds: int) -> None:
        now = monotonic()
        key = scope + ":" + subject
        retry_after = 0
        with self._lock:
            bucket = self._events[key]
            cutoff = now - window_seconds
            while bucket and bucket[0] <= cutoff:
                bucket.popleft()
            if len(bucket) >= limit:
                retry_after = max(1, ceil(window_seconds - (now - bucket[0])))
            else:
                bucket.append(now)
            if len(self._events) > 4096:
                for old_key in list(self._events):
                    old_bucket = self._events[old_key]
                    while old_bucket and old_bucket[0] <= now - 3600:
                        old_bucket.popleft()
                    if not old_bucket:
                        self._events.pop(old_key, None)
        if retry_after:
            raise HTTPException(
                status_code=429,
                detail="Muitas tentativas. Aguarde e tente novamente.",
                headers={"Retry-After": str(retry_after)},
            )

    def check_request(self, request: Request, scope: str, *, limit: int, window_seconds: int) -> None:
        subject = request.client.host if request.client is not None else "unknown"
        self.check_key(scope, subject, limit=limit, window_seconds=window_seconds)


public_rate_limiter = PublicRateLimiter()
