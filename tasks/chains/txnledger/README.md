# txnledger chain

Three dependent requests on a tiny `ledger` package (pure Python, stdlib only):

| step | request | what it exercises |
|---|---|---|
| `core` | implement `Ledger.record/balance/history/accounts` with validation | greenfield implementation on a given skeleton |
| `currency` | per-account currencies, exchange rates, atomic transfers, report | extending someone else's data model and invariants |
| `persistence` | JSON save/load with a format error type, plus a latent bug fix in `history(limit=0)` | reading existing code closely, backward compatibility |

Hidden suites live in `tests/suites/<step>/`; `tests/run_tests.py` runs the current suite and
all earlier suites and writes `/logs/verifier/reward.json` with `reward`, `step_pass`,
`step_pass_frac`, `regression_pass_frac`, `tests_total`, `tests_passed`.

Reference solutions in `steps/<step>/solution/files/` are cumulative snapshots of the package
after that step and are what the oracle agent applies (the "human predecessor" baseline).
