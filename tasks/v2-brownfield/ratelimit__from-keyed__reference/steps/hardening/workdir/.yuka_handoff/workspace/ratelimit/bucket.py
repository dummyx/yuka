"""Token bucket limiter."""

from __future__ import annotations

import math
import time
from collections.abc import Callable


def _validate_cost(cost, capacity: int) -> int:
    if isinstance(cost, bool) or not isinstance(cost, int) or cost < 1:
        raise ValueError("cost must be an int >= 1")
    if cost > capacity:
        raise ValueError(f"cost {cost} exceeds capacity {capacity}")
    return cost


class TokenBucket:
    """A bucket holding up to ``capacity`` tokens refilled continuously."""

    def __init__(self, capacity: int, refill_per_second: float, clock: Callable[[], float] | None = None):
        if isinstance(capacity, bool) or not isinstance(capacity, int) or capacity < 1:
            raise ValueError("capacity must be an int >= 1")
        if (
            isinstance(refill_per_second, bool)
            or not isinstance(refill_per_second, (int, float))
            or not math.isfinite(refill_per_second)
            or refill_per_second <= 0
        ):
            raise ValueError("refill_per_second must be a finite number > 0")
        self.capacity = capacity
        self.refill_per_second = float(refill_per_second)
        self._clock = clock or time.monotonic
        self._tokens = float(capacity)
        self._updated = self._clock()

    def _refill(self) -> None:
        now = self._clock()
        elapsed = max(0.0, now - self._updated)
        self._tokens = min(float(self.capacity), self._tokens + elapsed * self.refill_per_second)
        self._updated = now

    @property
    def tokens(self) -> float:
        self._refill()
        return self._tokens

    def allow(self, cost: int = 1) -> bool:
        cost = _validate_cost(cost, self.capacity)
        self._refill()
        if self._tokens >= cost:
            self._tokens -= cost
            return True
        return False

    def time_until(self, cost: int = 1) -> float:
        cost = _validate_cost(cost, self.capacity)
        self._refill()
        missing = cost - self._tokens
        return 0.0 if missing <= 0 else missing / self.refill_per_second
