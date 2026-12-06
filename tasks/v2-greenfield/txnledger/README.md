# txnledger chain

Four dependent requests on a tiny `ledger` package (pure Python, stdlib only):

| step | request | what it exercises |
|---|---|---|
| `core` | implement `Ledger.record/balance/history/accounts` with validation | greenfield implementation on a given skeleton |
| `currency` | per-account currencies, exchange rates, atomic transfers, report | extending someone else's data model and invariants |
| `persistence` | JSON save/load with a format error type, plus a latent bug fix in `history(limit=0)` | reading existing code closely, backward compatibility |
| `audit` | voiding a transaction by reversal entries (a transfer as a whole, atomically), closing accounts, both carried through save/load with old files still loading | a change that cuts across recording, transfers, queries and the file format |

Hidden suites live in `tests/suites/<step>/`; `tests/run_tests.py` runs the current suite and
all earlier suites and writes `/logs/verifier/reward.json` with `reward`, `step_pass`,
`step_pass_frac`, `regression_pass_frac`, `tests_total`, `tests_passed`.

Reference solutions in `steps/<step>/solution/files/` are cumulative snapshots of the package
after that step and are what the oracle agent applies (the reference predecessor baseline; a model wrote these solutions, and records before 2026-11-24 call the row "human").

`audit` was appended on 2026-11-15 (36 hidden tests, reference 257 → 370 lines); the first three
steps, their suites and their references are unchanged, so earlier results on them stay
comparable (a re-analysis of two older writer jobs gave identical values). It exists to be hard
for the *successor*: hand-offs after `persistence` are compiled with `yuka handoff compile
--boundary 3` from writer runs that already passed the chain, so no new writer run is needed.
The step asks for one invariant at every place an entry is added (`record`, `transfer`, `void`,
`load`), which is cheap where the predecessor left one such place and costly where it left
several. Calibration status: `docs/experiments/02-budgeted-handoff-matrices.md`,
[E19](../../../docs/experiments/02-budgeted-handoff-matrices.md#e19): as a hand-off step
`audit` was found too easy (until 2026-11-24 this was `docs/tsubame.md`, section "Harder final steps").

Probe suites: `scripts/probes/probe_txnledger_core.py`, `probe_txnledger_later.py` (`currency`,
`persistence`) and `probe_txnledger_audit.py`, validated on seeded defects; records
[E27](../../../docs/experiments/03-writer-size-and-quality-measures.md#e27),
[E29](../../../docs/experiments/03-writer-size-and-quality-measures.md#e29),
[E31](../../../docs/experiments/03-writer-size-and-quality-measures.md#e31) and
[E46](../../../docs/experiments/04-strategies-models-quoted-protocol.md#e46). The `history(limit=0)` bug
named in the table is in the `core` and `currency`
references on purpose.
