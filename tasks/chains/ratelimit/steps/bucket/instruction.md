Implement `TokenBucket` in `ratelimit/bucket.py` of the repository at `/app` (read `README.md`).

- `TokenBucket(capacity, refill_per_second, clock=None)`. `capacity` must be an `int >= 1`
  and `refill_per_second` a finite number `> 0`; otherwise `ValueError`. Booleans are not
  valid for either. `clock` defaults to `time.monotonic`. The bucket starts full.
- Tokens refill continuously at `refill_per_second`, computed lazily from the clock on each
  access, and never exceed `capacity`. Time never moves backwards: if the clock returns a
  smaller value than the previous reading, treat the elapsed time as zero *and* adopt the
  new reading as the reference point for later refills (last reading 10.0, then 5.0 → no
  refill; then 6.0 → one second of refill).
- `tokens -> float` returns the current token count (after refill).
- `allow(cost=1) -> bool` consumes `cost` tokens and returns `True` if at least `cost`
  tokens are available, else returns `False` without consuming anything. `cost` must be an
  `int >= 1`; `cost > capacity` raises `ValueError` (it could never be satisfied).
- `time_until(cost=1) -> float` returns the number of seconds until `cost` tokens will be
  available, `0.0` if they already are. Same validation as `allow`. It never consumes tokens.

Hidden tests drive the bucket with a fake clock, so do not sleep or call `time.time()`.
