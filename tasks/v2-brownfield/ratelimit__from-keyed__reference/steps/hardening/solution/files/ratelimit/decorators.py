"""Decorators."""

from __future__ import annotations

import functools
from collections.abc import Callable

from .errors import RateLimited
from .limiter import KeyedLimiter


def limited(limiter: KeyedLimiter, key_fn: Callable[..., str], cost: int = 1):
    """Guard a function with ``limiter``; raise ``RateLimited`` when denied."""

    def decorator(func):
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            key = key_fn(*args, **kwargs)
            if not limiter.allow(key, cost):
                raise RateLimited(key, limiter.retry_after(key, cost))
            return func(*args, **kwargs)

        return wrapper

    return decorator
