Hardening pass on the `ratelimit` package at `/app`. All existing behaviour must keep working.

1. Make `Limiter` a `@typing.runtime_checkable` protocol so
   `isinstance(TokenBucket(1, 1.0), Limiter)` and the same for `SlidingWindowLimiter` are
   `True`.
2. `ratelimit/errors.py`: `class RateLimited(Exception)` with attributes `key: str` and
   `retry_after: float`, and a message mentioning both.
3. `KeyedLimiter.retry_after(key, cost=1) -> float`: seconds until `allow(key, cost)` would
   succeed, `0.0` if it would now (same validation as `time_until`).
4. `ratelimit/decorators.py`: `limited(limiter, key_fn, cost=1)` returns a decorator. The
   wrapped function computes `key = key_fn(*args, **kwargs)`, then calls
   `limiter.allow(key, cost)`; on success the original function is called and its result
   returned, otherwise `RateLimited(key, limiter.retry_after(key, cost))` is raised and the
   function is not called. Preserve the wrapped function's `__name__` and `__doc__`.
5. Bound memory in `KeyedLimiter`: new optional constructor argument `max_keys=None`.
   When set (an `int >= 1`, else `ValueError`), creating a limiter for a new key while
   `max_keys` keys are already tracked evicts the least recently used key (any `allow`,
   `time_until` or `retry_after` call counts as use) together with its statistics.
   `len(keyed)` returns the number of currently tracked keys.
6. Fix a latent memory bug: `SlidingWindowLimiter` keeps every event ever accepted.
   Expired events must be discarded whenever the limiter is used, and `len(window)` must
   return the number of events currently stored, so that after many requests spread over
   time it never exceeds `limit`.
7. Export `RateLimited` and `limited` from `ratelimit/__init__.py`.

Hidden tests cover this step and re-run the previous steps' tests.
