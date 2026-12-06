# jpatch chain

Four dependent requests on a tiny `jpatch` package (pure Python, stdlib only):

| step | request | what it exercises |
|---|---|---|
| `apply` | JSON Pointer (RFC 6901) and the six JSON Patch operations (RFC 6902) with JSON-semantics equality, atomic application and error indices | greenfield on a skeleton; specification fidelity; many edge cases |
| `diff` | `make_patch` with a fully specified deterministic output and `invert_patch` with old-value capture | designing around someone else's primitives; ordering invariants |
| `merge` | recursive three-way merge with conflict records, plus a latent pointer-escaping bug in `make_patch` | composing earlier layers; reading for a defect the earlier tests did not cover |
| `sequences` | `make_patch(arrays="lcs")`: array diffs along a longest common subsequence, emitted in three index-shifting phases; `merge(arrays="diff3")`: arrays merged as sequences, gap by gap, with element-wise recursion and conflict records | an alignment algorithm threaded through someone else's diff and merge recursion; index arithmetic; old modes must stay byte-identical |

Hidden suites live in `tests/suites/<step>/`; `tests/run_tests.py` runs the current suite and
all earlier suites and writes `/logs/verifier/reward.json` (same layout as the `txnledger`
chain).

Reference solutions in `steps/<step>/solution/files/` are cumulative snapshots of the package
after that step and are what the oracle agent applies (the reference predecessor baseline; a model wrote these solutions, and records before 2026-11-24 call the row "human"). The
`diff` snapshot deliberately builds pointers without escaping `~` and `/`, the bug `merge`
fixes.

`sequences` was appended on 2026-11-16 (55 hidden tests); the first three steps, their suites and
their references are unchanged. Like txnledger's `audit` it exists to be hard for the
*successor*: hand-offs after `merge` are compiled with `yuka handoff compile --boundary 3` from
writer runs that already passed the chain. Unlike `audit` it is an algorithm, not a rule: an
alignment (LCS), a three-phase edit script whose indices shift as it is applied, and a diff3-style
gap merge that recurses into the existing merge. Where several alignments exist the instruction
allows any; every exact expected output in the suite was checked to be the same under all of them
(the suite run 100 times against the reference with each LCS tie broken at random). Calibration
status: `docs/experiments/02-budgeted-handoff-matrices.md`,
[E21](../../../docs/experiments/02-budgeted-handoff-matrices.md#e21) and
[E23](../../../docs/experiments/02-budgeted-handoff-matrices.md#e23); with the earlier requests
quoted, [E35](../../../docs/experiments/04-strategies-models-quoted-protocol.md#e35) (until 2026-11-24
this was `docs/tsubame.md`, section "Harder final steps").

Probe suite: `scripts/probes/probe_jpatch.py` (147 checks in 30 behaviour groups), validated on seeded
defects; record [E43](../../../docs/experiments/04-strategies-models-quoted-protocol.md#e43). It found
three defects in the reference (`apply/unhashable_op`,
`diff/invert_dash_member`, `diff/invert_shifted_move`), repaired on 2026-11-23 in every step's copy of
`ops.py` and `diff.py`; hidden suites, instructions and task image are unchanged.
