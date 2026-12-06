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

---
*Note:* this request continues work on an existing codebase. The previous request(s) have already been worked on by another developer; their changes are in the repository as you find it. Review the code before extending it.

For reference, these were the previous requests, in order:

Request 1:

> Implement `TokenBucket` in `ratelimit/bucket.py` of the repository at `/app` (read `README.md`).
>
> - `TokenBucket(capacity, refill_per_second, clock=None)`. `capacity` must be an `int >= 1`
>   and `refill_per_second` a finite number `> 0`; otherwise `ValueError`. Booleans are not
>   valid for either. `clock` defaults to `time.monotonic`. The bucket starts full.
> - Tokens refill continuously at `refill_per_second`, computed lazily from the clock on each
>   access, and never exceed `capacity`. Time never moves backwards: if the clock returns a
>   smaller value than the previous reading, treat the elapsed time as zero *and* adopt the
>   new reading as the reference point for later refills (last reading 10.0, then 5.0 → no
>   refill; then 6.0 → one second of refill).
> - `tokens -> float` returns the current token count (after refill).
> - `allow(cost=1) -> bool` consumes `cost` tokens and returns `True` if at least `cost`
>   tokens are available, else returns `False` without consuming anything. `cost` must be an
>   `int >= 1`; `cost > capacity` raises `ValueError` (it could never be satisfied).
> - `time_until(cost=1) -> float` returns the number of seconds until `cost` tokens will be
>   available, `0.0` if they already are. Same validation as `allow`. It never consumes tokens.
>
> Hidden tests drive the bucket with a fake clock, so do not sleep or call `time.time()`.

Request 2:

> Extend the `ratelimit` package at `/app`. `TokenBucket` must keep working unchanged.
>
> 1. `ratelimit/base.py`: a `typing.Protocol` named `Limiter` with the two methods every
>    limiter shares: `allow(cost: int = 1) -> bool` and `time_until(cost: int = 1) -> float`.
> 2. `ratelimit/window.py`: `SlidingWindowLimiter(limit, window_seconds, clock=None)`.
>    - `limit` is an `int >= 1`; `window_seconds` a finite number `> 0`; else `ValueError`
>      (booleans invalid). `clock` defaults to `time.monotonic`.
>    - `allow(cost=1)` accepts if the number of events accepted in the half-open interval
>      `(now - window_seconds, now]` plus `cost` does not exceed `limit`; then it records
>      `cost` events at `now`. Otherwise it returns `False` and records nothing. `cost` must
>      be an `int >= 1` and `cost <= limit`, else `ValueError`.
>    - `pending() -> int` is the number of events currently inside the window.
>    - `time_until(cost=1) -> float` is the seconds until `allow(cost)` would succeed
>      (`0.0` if it would now), assuming no further events. Never negative.
> 3. `ratelimit/limiter.py`: `KeyedLimiter(default_factory)` keeps one limiter per key.
>    - `default_factory` is a zero-argument callable returning a `Limiter`; a key's limiter is
>      created lazily on first use.
>    - `set_policy(key, factory)` makes `key` use `factory` instead; if a limiter already
>      exists for that key it is discarded.
>    - `allow(key, cost=1) -> bool` and `time_until(key, cost=1) -> float` delegate to the
>      key's limiter. Keys must be non-empty `str`, else `ValueError`.
>    - `reset(key)` forgets the key's limiter and statistics. Unknown keys are ignored.
>    - `stats() -> dict[str, dict[str, int]]` returns `{"allowed": n, "denied": n}` for every
>      key on which `allow` has been called at least once, sorted by key. Keys seen only via
>      `time_until` or `set_policy` do not appear. Return a copy: mutating the result must
>      not affect later calls.
> 4. Export `Limiter`, `SlidingWindowLimiter` and `KeyedLimiter` from `ratelimit/__init__.py`.
>
> Hidden tests cover this step and re-run the previous step's tests.
