"""Per-key limiter registry."""

from __future__ import annotations

from collections.abc import Callable

from .base import Limiter


def _validate_key(key) -> str:
    if not isinstance(key, str) or not key:
        raise ValueError("key must be a non-empty string")
    return key


class KeyedLimiter:
    """One limiter per key, created lazily from a factory."""

    def __init__(self, default_factory: Callable[[], Limiter]):
        self._default = default_factory
        self._policies: dict[str, Callable[[], Limiter]] = {}
        self._limiters: dict[str, Limiter] = {}
        self._stats: dict[str, dict[str, int]] = {}

    def set_policy(self, key: str, factory: Callable[[], Limiter]) -> None:
        _validate_key(key)
        self._policies[key] = factory
        self._limiters.pop(key, None)

    def _limiter(self, key: str) -> Limiter:
        limiter = self._limiters.get(key)
        if limiter is None:
            limiter = (self._policies.get(key) or self._default)()
            self._limiters[key] = limiter
        return limiter

    def allow(self, key: str, cost: int = 1) -> bool:
        _validate_key(key)
        ok = self._limiter(key).allow(cost)
        stat = self._stats.setdefault(key, {"allowed": 0, "denied": 0})
        stat["allowed" if ok else "denied"] += 1
        return ok

    def time_until(self, key: str, cost: int = 1) -> float:
        _validate_key(key)
        return self._limiter(key).time_until(cost)

    def reset(self, key: str) -> None:
        _validate_key(key)
        self._limiters.pop(key, None)
        self._stats.pop(key, None)

    def stats(self) -> dict[str, dict[str, int]]:
        return {k: dict(v) for k, v in sorted(self._stats.items())}
