# cronspec chain

Three dependent requests on a tiny `cronspec` package (pure Python, stdlib only):

| step | request | what it exercises |
|---|---|---|
| `parse` | five-field cron parsing (lists, ranges, steps, names, macros) and Vixie-style matching | greenfield implementation on a skeleton; many small validation rules |
| `schedule` | `next`/`prev`/`occurrences`/`between` with an `UnreachableSchedule` guard and a day-skipping search | algorithm design on top of someone else's data model; performance awareness |
| `zones` | time-zone evaluation with DST gap and fold rules, plus a latent weekday-`7` bug | reading existing code closely; subtle semantics; regression safety |

Hidden suites live in `tests/suites/<step>/`; `tests/run_tests.py` runs the current suite and
all earlier suites and writes `/logs/verifier/reward.json` (same layout as the `txnledger`
chain). The task image installs `tzdata` so `zoneinfo` works in the sandbox.

Reference solutions in `steps/<step>/solution/files/` are cumulative snapshots of the package
after that step and are what the oracle agent applies (the reference predecessor baseline; a model wrote these solutions, and records before 2026-11-24 call the row "human"). The
`parse` and `schedule` snapshots deliberately carry the weekday-`7` bug that `zones` fixes.

Probe suite: `scripts/probes/probe_cronspec.py` (283 checks in 39 behaviour groups), validated on seeded
defects; record [E45](../../../docs/experiments/04-strategies-models-quoted-protocol.md#e45). It found
one defect in the `zones` reference (the hour flag of the fold rule took
part in equality, so `0 * * * *` and `0 0-23 * * *` stopped being equal), repaired on 2026-11-24; on that
date the repair was on the laptop only, not yet synced to TSUBAME and prg.
