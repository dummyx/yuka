"""Exceptions."""

from __future__ import annotations


class RateLimited(Exception):
    """Raised by ``limited`` when a call is denied."""

    def __init__(self, key: str, retry_after: float):
        self.key = key
        self.retry_after = retry_after
        super().__init__(f"rate limited: key={key!r} retry_after={retry_after:.3f}s")
