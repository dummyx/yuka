# ratelimit

Small, dependency-free rate limiting primitives for an internal API gateway.

- `ratelimit/bucket.py` – `TokenBucket`
- `tests/` – visible tests (`python -m pytest -q tests`)

All limiters take an injectable `clock` callable returning seconds as a float (default
`time.monotonic`) so behaviour is deterministic in tests. Never sleep inside the library.
Keep the package importable as `ratelimit` from the repository root; no third-party deps.
