# gridcalc chain

Three dependent requests on a small spreadsheet engine, `gridcalc` (pure Python, stdlib only).
Written 2026-11-13 as the harder chain: the first three chains sat at the ceiling of the
hand-off measure (57 of 60 and 86 of 90 first steps after a hand-off passed), so this one is
built so that what a successor has to do depends on how the predecessor represented formulas.

| step | request | what it exercises |
|---|---|---|
| `formulas` | `Sheet` with numbers, text and formulas: references, ranges, operators with precedence, comparisons, `&`, error values, `SUM`/`MIN`/`MAX`/`COUNT`/`AVERAGE`/`IF` | greenfield on a skeleton; a small language with many stated rules |
| `recalc` | values computed at `set` and kept; exact evaluation counts (dependents only, once, in dependency order, stopping where values do not change); `precedents`/`dependents`; `#CYCLE!`; `on_change` | turning evaluate-on-read into an incremental engine: needs the references out of the predecessor's formulas, and an iterative algorithm (3,000-cell chains) |
| `restructure` | `insert_rows`/`delete_rows`/`insert_cols`/`delete_cols` with every formula rewritten in place (only the references change), `#REF!` as syntax and value, ranges that widen, shrink and vanish; plus a latent reversed-range bug | rewriting text the predecessor may or may not have kept positions for; keeping graph, cache and notifications consistent after a global change; reading for a defect the earlier tests did not cover |

Why later steps depend on the inherited code: `recalc` needs each formula's references (a
predecessor that kept a syntax tree hands them over; one that evaluated strings does not), and
`restructure` needs to replace references inside the original text without touching text
literals or spacing (a tokenizer that records offsets makes this a splice; anything else means
re-tokenising or rewriting the parser).

Hidden suites live in `tests/suites/<step>/` (52, 16 and 29 tests); `tests/run_tests.py` runs
the current suite and all earlier suites and writes `/logs/verifier/reward.json` (same layout as
the other chains).

Reference solutions in `steps/<step>/solution/files/` are cumulative snapshots of the package
after that step and are what the oracle agent applies (the reference predecessor baseline; a model wrote these solutions, and records before 2026-11-24 call the row "human"). The
`formulas` and `recalc` snapshots deliberately treat a range whose corners are not given
top-left first (`B2:A1`) as empty, the bug `restructure` fixes.

Calibration status and results: `docs/experiments/02-budgeted-handoff-matrices.md`,
[E15](../../../docs/experiments/02-budgeted-handoff-matrices.md#e15) to
[E18](../../../docs/experiments/02-budgeted-handoff-matrices.md#e18)
(until 2026-11-24 this was `docs/tsubame.md`, section "Harder chain: gridcalc").

Probe suite: `scripts/probes/probe_gridcalc.py` (294 / 341 / 433 checks at the three steps), validated on
seeded defects; record [E33](../../../docs/experiments/03-writer-size-and-quality-measures.md#e33). It
found a defect in the reference itself, left as it is: `=SUM(` and
`=FOO(1,` raise `IndexError` instead of `FormulaSyntaxError`. `tasks/first-steps/gridcalc` is this chain's
first step alone ([E36](../../../docs/experiments/04-strategies-models-quoted-protocol.md#e36)).
