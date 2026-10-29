"""Token bucket limiter."""

from __future__ import annotations

import time
from collections.abc import Callable


class TokenBucket:
    """A bucket holding up to ``capacity`` tokens refilled continuously.

    See README.md. Implement ``tokens``, ``allow`` and ``time_until``.
    """

    def __init__(self, capacity: int, refill_per_second: float, clock: Callable[[], float] | None = None):
        self.capacity = capacity
        self.refill_per_second = refill_per_second
        self._clock = clock or time.monotonic
        raise NotImplementedError

    @property
    def tokens(self) -> float:
        raise NotImplementedError

    def allow(self, cost: int = 1) -> bool:
        raise NotImplementedError

    def time_until(self, cost: int = 1) -> float:
        raise NotImplementedError
