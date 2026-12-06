"""Sliding window limiter."""

from __future__ import annotations

import math
import time
from collections import deque
from collections.abc import Callable


class SlidingWindowLimiter:
    """Allow at most ``limit`` events per trailing ``window_seconds``."""

    def __init__(self, limit: int, window_seconds: float, clock: Callable[[], float] | None = None):
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit must be an int >= 1")
        if (
            isinstance(window_seconds, bool)
            or not isinstance(window_seconds, (int, float))
            or not math.isfinite(window_seconds)
            or window_seconds <= 0
        ):
            raise ValueError("window_seconds must be a finite number > 0")
        self.limit = limit
        self.window_seconds = float(window_seconds)
        self._clock = clock or time.monotonic
        self._events: deque[float] = deque()

    def __len__(self) -> int:
        return len(self._events)

    def _validate_cost(self, cost) -> int:
        if isinstance(cost, bool) or not isinstance(cost, int) or cost < 1:
            raise ValueError("cost must be an int >= 1")
        if cost > self.limit:
            raise ValueError(f"cost {cost} exceeds limit {self.limit}")
        return cost

    def _prune(self, now: float) -> None:
        cutoff = now - self.window_seconds
        while self._events and self._events[0] <= cutoff:
            self._events.popleft()

    def pending(self) -> int:
        self._prune(self._clock())
        return len(self._events)

    def allow(self, cost: int = 1) -> bool:
        cost = self._validate_cost(cost)
        now = self._clock()
        self._prune(now)
        if len(self._events) + cost > self.limit:
            return False
        self._events.extend([now] * cost)
        return True

    def time_until(self, cost: int = 1) -> float:
        cost = self._validate_cost(cost)
        now = self._clock()
        self._prune(now)
        overflow = len(self._events) + cost - self.limit
        if overflow <= 0:
            return 0.0
        return max(0.0, self._events[overflow - 1] + self.window_seconds - now)
