"""Shared limiter interface."""

from __future__ import annotations

from typing import Protocol


class Limiter(Protocol):
    def allow(self, cost: int = 1) -> bool: ...

    def time_until(self, cost: int = 1) -> float: ...
