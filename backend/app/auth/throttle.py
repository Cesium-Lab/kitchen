"""In-process login failure throttling by account and by client address.

State lives in memory, so limits apply per API process and reset on restart. The
deployment runs a single API process (documented in docs/SECURITY.md).
"""

from __future__ import annotations

import hashlib
import math
import threading
from collections import deque
from datetime import datetime, timedelta

from app.clock import Clock


def _account_key(email: str) -> str:
    return hashlib.sha256(email.encode()).hexdigest()


class LoginThrottle:
    def __init__(
        self,
        clock: Clock,
        max_per_account: int,
        max_per_client: int,
        window: timedelta,
    ) -> None:
        self._clock = clock
        self._max_account = max_per_account
        self._max_client = max_per_client
        self._window = window
        self._accounts: dict[str, deque[datetime]] = {}
        self._clients: dict[str, deque[datetime]] = {}
        self._lock = threading.Lock()

    def _prune(
        self, bucket: dict[str, deque[datetime]], key: str, now: datetime
    ) -> deque[datetime]:
        events = bucket.setdefault(key, deque())
        while events and now - events[0] >= self._window:
            events.popleft()
        if not events:
            del bucket[key]
            return deque()
        return events

    def retry_after_seconds(self, email: str, client: str) -> int | None:
        """Seconds until another attempt is allowed, or None if not throttled."""
        now = self._clock()
        with self._lock:
            waits: list[float] = []
            for bucket, key, limit in (
                (self._accounts, _account_key(email), self._max_account),
                (self._clients, client, self._max_client),
            ):
                events = self._prune(bucket, key, now)
                if len(events) >= limit:
                    waits.append((events[0] + self._window - now).total_seconds())
            return max(1, math.ceil(max(waits))) if waits else None

    def record_failure(self, email: str, client: str) -> None:
        now = self._clock()
        with self._lock:
            self._accounts.setdefault(_account_key(email), deque()).append(now)
            self._clients.setdefault(client, deque()).append(now)

    def record_success(self, email: str) -> None:
        with self._lock:
            self._accounts.pop(_account_key(email), None)
