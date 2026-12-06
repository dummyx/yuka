"""Sliding window limiter."""

from __future__ import annotations

import math
import time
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
        self._events: list[float] = []

    def _validate_cost(self, cost) -> int:
        if isinstance(cost, bool) or not isinstance(cost, int) or cost < 1:
            raise ValueError("cost must be an int >= 1")
        if cost > self.limit:
            raise ValueError(f"cost {cost} exceeds limit {self.limit}")
        return cost

    def _active(self, now: float) -> list[float]:
        cutoff = now - self.window_seconds
        return [t for t in self._events if t > cutoff]

    def pending(self) -> int:
        return len(self._active(self._clock()))

    def allow(self, cost: int = 1) -> bool:
        cost = self._validate_cost(cost)
        now = self._clock()
        if len(self._active(now)) + cost > self.limit:
            return False
        self._events.extend([now] * cost)
        return True

    def time_until(self, cost: int = 1) -> float:
        cost = self._validate_cost(cost)
        now = self._clock()
        active = sorted(self._active(now))
        overflow = len(active) + cost - self.limit
        if overflow <= 0:
            return 0.0
        return max(0.0, active[overflow - 1] + self.window_seconds - now)
