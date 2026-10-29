Extend the `ratelimit` package at `/app`. `TokenBucket` must keep working unchanged.

1. `ratelimit/base.py`: a `typing.Protocol` named `Limiter` with the two methods every
   limiter shares: `allow(cost: int = 1) -> bool` and `time_until(cost: int = 1) -> float`.
2. `ratelimit/window.py`: `SlidingWindowLimiter(limit, window_seconds, clock=None)`.
   - `limit` is an `int >= 1`; `window_seconds` a finite number `> 0`; else `ValueError`
     (booleans invalid). `clock` defaults to `time.monotonic`.
   - `allow(cost=1)` accepts if the number of events accepted in the half-open interval
     `(now - window_seconds, now]` plus `cost` does not exceed `limit`; then it records
     `cost` events at `now`. Otherwise it returns `False` and records nothing. `cost` must
     be an `int >= 1` and `cost <= limit`, else `ValueError`.
   - `pending() -> int` is the number of events currently inside the window.
   - `time_until(cost=1) -> float` is the seconds until `allow(cost)` would succeed
     (`0.0` if it would now), assuming no further events. Never negative.
3. `ratelimit/limiter.py`: `KeyedLimiter(default_factory)` keeps one limiter per key.
   - `default_factory` is a zero-argument callable returning a `Limiter`; a key's limiter is
     created lazily on first use.
   - `set_policy(key, factory)` makes `key` use `factory` instead; if a limiter already
     exists for that key it is discarded.
   - `allow(key, cost=1) -> bool` and `time_until(key, cost=1) -> float` delegate to the
     key's limiter. Keys must be non-empty `str`, else `ValueError`.
   - `reset(key)` forgets the key's limiter and statistics. Unknown keys are ignored.
   - `stats() -> dict[str, dict[str, int]]` returns `{"allowed": n, "denied": n}` for every
     key on which `allow` has been called at least once, sorted by key. Keys seen only via
     `time_until` or `set_policy` do not appear. Return a copy: mutating the result must
     not affect later calls.
4. Export `Limiter`, `SlidingWindowLimiter` and `KeyedLimiter` from `ratelimit/__init__.py`.

Hidden tests cover this step and re-run the previous step's tests.
