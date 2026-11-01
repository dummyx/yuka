# jpatch chain

Three dependent requests on a tiny `jpatch` package (pure Python, stdlib only):

| step | request | what it exercises |
|---|---|---|
| `apply` | JSON Pointer (RFC 6901) and the six JSON Patch operations (RFC 6902) with JSON-semantics equality, atomic application and error indices | greenfield on a skeleton; specification fidelity; many edge cases |
| `diff` | `make_patch` with a fully specified deterministic output and `invert_patch` with old-value capture | designing around someone else's primitives; ordering invariants |
| `merge` | recursive three-way merge with conflict records, plus a latent pointer-escaping bug in `make_patch` | composing earlier layers; reading for a defect the earlier tests did not cover |

Hidden suites live in `tests/suites/<step>/`; `tests/run_tests.py` runs the current suite and
all earlier suites and writes `/logs/verifier/reward.json` (same layout as the `txnledger`
chain).

Reference solutions in `steps/<step>/solution/files/` are cumulative snapshots of the package
after that step and are what the oracle agent applies (the "human predecessor" baseline). The
`diff` snapshot deliberately builds pointers without escaping `~` and `/`, the bug `merge`
fixes.
