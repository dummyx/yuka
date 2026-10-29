# ratelimit chain

| step | request | what it exercises |
|---|---|---|
| `bucket` | deterministic `TokenBucket` with injectable clock | greenfield on a skeleton; numeric edge cases |
| `keyed` | `Limiter` protocol, `SlidingWindowLimiter`, `KeyedLimiter` registry with per-key policies and stats | designing around existing code; composition |
| `hardening` | runtime-checkable protocol, `retry_after`, `RateLimited` + `limited` decorator, LRU key bound, fix unbounded event list in the sliding window | reading for latent defects; refactoring without regressions |

Verifier layout is identical to the `txnledger` chain.
