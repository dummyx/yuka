# ratelimit chain

| step | request | what it exercises |
|---|---|---|
| `bucket` | deterministic `TokenBucket` with injectable clock | greenfield on a skeleton; numeric edge cases |
| `keyed` | `Limiter` protocol, `SlidingWindowLimiter`, `KeyedLimiter` registry with per-key policies and stats | designing around existing code; composition |
| `hardening` | runtime-checkable protocol, `retry_after`, `RateLimited` + `limited` decorator, LRU key bound, fix unbounded event list in the sliding window | reading for latent defects; refactoring without regressions |

Verifier layout is identical to the `txnledger` chain.

Probe suites: `scripts/probes/probe_ratelimit_bucket.py` and `probe_ratelimit_later.py` (`keyed`,
`hardening`), validated on seeded defects; records
[E27](../../../docs/experiments/03-writer-size-and-quality-measures.md#e27),
[E29](../../../docs/experiments/03-writer-size-and-quality-measures.md#e29) and
[E31](../../../docs/experiments/03-writer-size-and-quality-measures.md#e31). An open point on
`hardening`: the hidden test `test_window_len_tracks_stored_events` depends on the term "events", which
only the `keyed` instruction defines ([E14](../../../docs/experiments/02-budgeted-handoff-matrices.md#e14)).
