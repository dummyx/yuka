# Experiment log, part 5: Benchmark v2, the one-step suites

Period: 2026-12-01 onward. Runs on the Benchmark v2 suites
([design](../design.md#benchmark-v2-architecture-approved-2026-11-29-updated-2026-11-30)): one-step
greenfield tasks and one-step brownfield tasks from a frozen reference snapshot. Whole-chain runs stay
in [part 4](04-strategies-models-quoted-protocol.md).

Part of the [experiment log](README.md); the index there has one row per experiment. Records are
appended and dated; a record is not rewritten after its run has been read.

- [E50](#e50) Benchmark v2 brownfield suite: calibration on prg (`prg-v2-brown`) (finished 2026-12-05)
- [E51](#e51) Matched hand-off pairs on prg (`prg-q3`) (finished 2026-12-05)
- [E52](#e52) Benchmark v2 greenfield suite: the stored first steps (no new run; finished 2026-12-02)
- [E53](#e53) Fixed-capacity retention replay on `ratelimit/hardening` (finished 2026-12-05)
- [E54](#e54) Equal-budget two-attempt TDD versus two-attempt vanilla on `txnledger/audit` (finished 2026-12-08)
- [E55](#e55) Unprivileged mutual cross-testing vs static blind selection across three tasks (`prg-crosstest-sampling`) (finished 2026-12-11)
- [TSUBAME Benchmark v2 staging, rehearsal, & calibration pilot](#v2-tsubame-pilot) (finished 2026-12-13)
- [E56](#e56) Organic two-generation TDD maintenance amortization (`prg-organic-amortization`) (finished 2026-12-13)
- [E57](#e57) Benchmark v2 3-family confirmatory matrix on TSUBAME (`tsubame-v2`, `n=8`) (finished 2026-12-17)
- [Towards the TSUBAME run of the v2 suites](#v2-tsubame-prep) (notes, 2026-12-02)

<a id="e50"></a>

## E50 · Benchmark v2 brownfield suite: calibration on prg (`prg-v2-brown`) — running

- **Status:** running since 2026-12-01 16:54 (a first start at 16:45 was stopped after five minutes, see the note at the end); nothing read
- **Host:** prg · **Configs:** `prg-v2-oracle`, `prg-v2-brown-r1`, `prg-v2-brown-r2`
  (`scripts/prg/v2_brown.sh`) · **Jobs:** –
- **Dates:** prepared and started 2026-12-01 (prg had been idle since 2026-11-27 15:37, the end of
  [E49](04-strategies-models-quoted-protocol.md#e49))

The six tasks of `tasks/v2-brownfield` (`scripts/build_v2_suite.py`; rebuilt and verified on the laptop
2026-12-01, 11 of 11 tasks of both suites pass outside the container): one later step of a chain,
started from the reference's code after the step before it, the earlier requests quoted, the earlier
hidden suites kept as regression checks.

| task | step | inherited reference code (lines of Python, without tests) |
|---|---|---|
| `ratelimit__from-keyed__reference` | `hardening` | 190 |
| `txnledger__from-persistence__reference` | `audit` | 264 |
| `jpatch__from-merge__reference` | `sequences` | 438 |
| `cronspec__from-schedule__reference` | `zones` | 220 |
| `gridcalc__from-formulas__reference` | `recalc` | 518 |
| `gridcalc__from-recalc__reference` | `restructure` | 631 |

The 27B on prg, both scaffolds × the four strategies; model build, server, effort and budgets are
exactly those of the prg matrix ([E42](04-strategies-models-quoted-protocol.md#e42),
[E49](04-strategies-models-quoted-protocol.md#e49)); the agent code on prg is unchanged since those
runs (the sync of 2026-12-01 changed one vLLM-only line of `src/yuka/serving.py`). Two rounds of two
attempts, round 2 with the cells in reverse: 192 runs of one step, plus canaries. No points. The
greenfield suite is not run: its tasks are the chains' first steps, which the prg matrix already holds
for every cell.

**Why.** No agent had run these tasks in a container. The suite goes to TSUBAME after
[E44](04-strategies-models-quoted-protocol.md#e44) ends, and the statements, the runs per cell and the
equivalence margins of that run have to be written before it. They need to know which tasks sit at the
floor or the ceiling and how far the runs of one cell spread. prg can say that for its own model
build; it is a guide for the TSUBAME design, never a cell of it (NVFP4 on SGLang, 65,536-token
context, no thinking budget).

**Known before the run.** Inside whole chains on prg, prg's limits ended 31/32 `zones` and 25/32
`restructure` steps ([E49](04-strategies-models-quoted-protocol.md#e49)) and 44/55 `recalc` steps
([E39](04-strategies-models-quoted-protocol.md#e39)); `audit` passed 39/40
([E19](02-budgeted-handoff-matrices.md#e19)); ratelimit `hardening` has an open wording point
([E14](02-budgeted-handoff-matrices.md#e14)).

**Nothing is tested.** The read-out, fixed before the run (header of `prg-v2-brown-r1.yaml`), per task
and scaffold, strategies shown apart:

1. **Endings.** The share of runs that end normally (not on the context, the token budget, the call
   limit, length retries or the clock). A task × scaffold with fewer than half of its 16 runs ending
   normally is "not calibrated on prg": only its endings are reported, and it waits for the TSUBAME
   rehearsal.
2. **Floor and ceiling**, for the others. Strict pass (the step's suite and every earlier suite) over
   the task's 32 runs; flagged at ≥ 0.9 or ≤ 0.1. Earlier-suite regressions are counted apart.
3. **Spread**, for the others, per layer (strict pass, behaviours missed by the probe suite, share of
   seeded defects the run's own tests detect, rewrite share = inherited lines deleted / inherited
   lines, static profile, output tokens): cell means, the sd within cells, and ICC(1,1) over the cells
   scaffold × strategy within task.
4. **Beside the same step inside whole chains on prg** (E42, E48, E49; there the inherited code is the
   run's own earlier steps): the same layers and their within-cell share of variance, side by side.
   A description: other dates, the hand-off note is in the instruction here and not there, and in a
   chain a failed earlier step is part of what the later step inherits.

With four runs per cell and task this sizes a design. It does not compare strategies or scaffolds,
and no such comparison from it goes into a result. A workspace lost by the harness after the verifier
ran is left out of the code layers ([E47](04-strategies-models-quoted-protocol.md#e47)).

**Gate.** `prg-v2-oracle`: the reference solution must score 1 on all six tasks in the container
(workspace swap, verifier with the earlier suites), and the swapped workspace must be a git repository,
before any model run; the runner stops otherwise. Passed 2026-12-01 16:52: 6 of 6 rewarded 1, 6 of 6
git repositories.

**Note, 2026-12-01 16:55: the suite as built left `/app` without a git repository.** The first start
(16:45) passed the oracle and began its first cell. A look inside a running container, at the
workspace only, showed `/app` was not a git repository. Cause: the hand-off script `setup.sh` empties
the workspace and copies the snapshot in. A snapshot taken from a run carries that run's `.git` (all
664 hand-off snapshots under `tasks/derived/` do, the reference's included, since those came from
oracle runs). `scripts/build_v2_suite.py` builds the reference snapshot outside a container, so it has
none, and the swap deleted the image's repository (the baseline commit of the skeleton). Every in-chain
step and every earlier hand-off ran in a git repository; these six tasks would not have.

Repair, before any run was read: `SETUP_SH` in `src/yuka/handoff.py` keeps the workspace's `.git` when
the snapshot has none (unchanged for snapshots that carry one); `build_v2_suite.py --verify` now
asserts it; the suite was rebuilt (11 of 11 pass, 72 unit tests pass) and synced to prg. In the
container the reference's work now shows as uncommitted changes against `baseline: <chain> skeleton`,
as after an oracle run. The first start was stopped after five minutes (one canary finished, two steps
under way, nothing read); its job dirs and logs are on prg under
`build/discarded-v2-nogit-2026-12-01/` and are no part of this experiment. The repair is on the laptop
and prg; it reaches TSUBAME with the sync after [E44](04-strategies-models-quoted-protocol.md#e44).

**Note, 2026-12-02 02:35: the read-out script, written while the run is at cell 6 of 16.**
`scripts/v2_brown_readout.py` produces the four parts above. No model run of this experiment was
fetched or opened to write it: it was tried on the oracle job (`prg-v2-oracle`) and, for part 4, on the
prg matrix runs read before (E42, E48, E49). The one thing seen of the run itself is the runner's log
line per finished cell, which carries that cell's mean earlier-suite pass fraction (five cells so far).
Where the text above leaves a choice, the script fixes it as follows, before the run ends:

- *Ends normally* is `finished` in `yuka.analysis.report.step_ending` (the agent ended the step
  itself). The other endings are `budget` (token or call limit), `gave up` (length retries, format
  errors, context), `clock` and `error`. *Fewer than half* is `finished` < runs / 2.
- *Floor and ceiling* are read over the runs of a task's calibrated scaffolds: 32 runs when both are
  calibrated, 16 when one is.
- *Behaviours missed* is read at the step by the rule of `scripts/matrix_profile.py`: behaviour groups
  of the step and of every earlier step that fail, over all groups; an end state the probe cannot read
  counts as missing all of them and is counted in the report's first lines.
- *Spread* is given as the range of the cell means, the pooled sd within cells, ICC(1,1), and the
  within-cell share of the sum of squares. ICC(1,1) with four runs in eight cells is a rough figure.
- *In whole chains*: every run of `prg-matrix-quote-r1` to `-r4` and `prg-matrix-quote-cg-r1`, `-r2`
  that reached the step (the verifier ran on it), in the same cells; how many of them had passed every
  earlier step is shown beside the count. Rewrite share there is against the run's own code after the
  step before. These rows are kept in `analysis/prg-v2-brown/inchain.csv`.

The dry run (2026-12-02 02:33) ran end to end: the oracle's six runs read as expected (strict pass 6 of
6, no behaviour missed, rewrite share 0.02 to 0.10), and the in-chain table holds 288 runs (64 a step
on ratelimit, txnledger and jpatch, 32 a step on cronspec and gridcalc, 8 cells each).

After `build/v2_brown.done`: fetch `jobs/prg-v2-brown-*` from prg, then

    uv run python scripts/v2_brown_readout.py --out analysis/prg-v2-brown/report.md

<a id="e51"></a>

## E51 · Matched hand-off pairs on prg (`prg-q3`) — queued behind E50

- **Status:** prepared 2026-12-01 (user: "Yes, prepare it"); queued on prg 17:16 behind [E50](#e50), starts when it
  ends; nothing run by a model, nothing read
- **Host:** prg · **Configs:** `prg-q3-oracle`, `prg-q3-ab-r1`, `prg-q3-ab-r2`, `prg-q3-j-r1`, `prg-q3-j-r2`
  (`scripts/prg/q3.sh`, log `logs/q3.out`, done marker `build/q3.done`) · **Jobs:** –
- **Scripts:** `scripts/seeded/q3_suites.py` (candidate suites), `q3_tasks.py` (tasks and their checks),
  `q3_eval.py` (read-out, written and dry-run on the oracle job before the run)

The hand-off experiment of the v2 design, item 3: one next step, done by the 27B on prg (vanilla), on
inherited states that differ in one controlled property. 24 one-step hand-offs under the current protocol
(`tasks/derived/prg-q3`): hand-off note, earlier requests quoted, earlier hidden suites as regression
checks, `/app` a git repository. No points.

| part | hand-off | inherited code | inherited tests | successor | runs per hand-off |
|---|---|---|---|---|---|
| A | ratelimit `bucket` → `keyed`, txnledger `core` → `currency` | `clean` (the reference), `lat` (seeded latent defects) | `n`, `s` | both scaffolds | 12 |
| C | txnledger `core` → `currency` | `dup` (duplicated logic), `pad` (its size control) | `n` | both scaffolds | 12 |
| B | jpatch `merge` → `sequences` | `clean`, `b1`–`b6` (agent-written, see below) | `n`, `s` | Terminus-2 | 8 |

240 + 112 runs, two rounds each, parts interleaved (A+C round 1, B round 1, A+C round 2 with the
scaffolds in reverse, B round 2). About 25 h by the times of E31 and E35.

- **`n`** is the skeleton's import test and nothing else, which is what a vanilla run leaves (16 of 16
  vanilla runs on ratelimit in the prg matrix). **`s`** is the whole `tests/` directory of an earlier run of
  the prg matrix, unedited. Rule, written in `q3_tasks.py` before any hand-off run existed: among suites
  with at least five cases that all pass on the clean reference as they are, and all pass on the code
  they are to be inherited with, the one with the highest mutation score (share of the one-change mutants
  of the reference at the boundary step on which a case fails; `analysis/q3/suites.csv`, 170 candidates).
  So nothing in an inherited state is failing.
- **`lat`**: ratelimit `lat1` of `scripts/seeded/variants.py`. txnledger: the two defects `lat2` adds to
  `lat1` (an account name stored without its blanks, int amounts converted through float), because the one
  suite that passes on the txnledger reference detects `lat1` itself.
- **`b1`–`b6`**: the code after `merge` of the six Terminus-2 runs of the prg matrix that had no tests of
  their own and whose `sequences` step then broke an earlier hidden suite
  (`q3_suites.regression_bases`, `analysis/q3/bases.json`). Each carries probe faults of its own (2 to 13
  checks; `diff/invert` in all six).

| chain, code | suite inherited under `s` | cases | mutation score | eligible suites |
|---|---|---|---|---|
| ratelimit, `clean` and `lat` | tdd, Terminus-2, round 3 (`ratelimit__YETipSw`) | 66 | 0.97 | 17 |
| txnledger, `clean` and `lat` | tdd, Terminus-2, round 4 (`txnledger__UKfZTVg`) | 39 | 0.98 | 1 |
| jpatch, `clean`, `b3`, `b4` | tdd, mini-swe-agent, round 4 (`jpatch__Libi9Sn`) | 150 | 0.97 | 5 |
| jpatch, `b1`, `b5`, `b6` | plan-first, Terminus-2, round 1 (`jpatch__M9P3kJJ`) | 110 | 0.88 | 3–4 |
| jpatch, `b2` | maintainer, Terminus-2, round 2 (`jpatch__7GLzQsY`) | 68 | 0.60 | 3 |

**Why these places** (all from runs read before: [E32](03-writer-size-and-quality-measures.md#e32),
[E42](04-strategies-models-quoted-protocol.md#e42), [E48](04-strategies-models-quoted-protocol.md#e48),
[E49](04-strategies-models-quoted-protocol.md#e49)). At the second step of ratelimit and txnledger nothing
breaks earlier behaviour in the prg matrix (0 of 126 runs) and almost no new behaviour is missed, so those
two outcomes cannot move there; a seeded latent defect survived in 16 of 32 runs under the quoted note.
Earlier behaviour is broken at jpatch `sequences` by Terminus-2 only (8 of 21 runs; mini-swe-agent 0 of
23), and there in 6 of 11 runs whose code came without tests against 2 of 10 with tests, an association
across different code and strategies. Part B gives the six code bases without tests a suite or none.
[E31](03-writer-size-and-quality-measures.md#e31) left duplicated logic as the one structural kind with a
tendency on rewriting (25.8 against 10.5 lines, p = 0.03 at four runs each, not past Holm); part C repeats
that one contrast with 24 runs a side.

**Stated before the run** (header of `prg-q3-ab-r1.yaml`, 2026-12-01, before E50 was read). Two-sided,
0.05, Holm over the four; every run with the outcome counts; labels permuted within the strata named.

| statement | strata |
|---|---|
| 1. B, bases `b1`–`b6`: with the suite inherited, fewer runs end with an earlier hidden suite failing than with none | base |
| 2. A, code `lat`: with the suite inherited, the seeded defect is still present at the end (a probe check that fails on the inherited code still fails) in fewer runs than with none | chain × scaffold |
| 3. A and B: with the suite inherited, the tests in the end state detect a larger share of the new step's defect mutants than with none; only mutants no inherited suite detects count (ratelimit 13, txnledger 6, jpatch 6) | chain × scaffold × code |
| 4. C: the share of the inherited code that is rewritten (inherited lines deleted / inherited source lines) is larger on `dup` than on `pad` | scaffold |

Described, not tested: strict pass, new behaviour missed, tokens, endings; what becomes of the inherited
tests; the share of inherited probe faults left; jpatch from the clean reference; per base and per chain.

**What it cannot show.** One model as successor, vanilla only. One suite per chain (per base on jpatch,
mutation score 0.60 to 0.97), so a suite's effect is not separated from that suite's particulars, and
"tests present" is not separated from "tests that detect". The six jpatch bases were picked because a run
broke on them: their rate without tests says nothing about code in general, only the difference between
arms on the same base does. txnledger's seeded defect is read by one probe check. Statements 1 and 2 need
a difference of about 0.3 to show. A prg result (NVFP4, 65,536-token context).

**Found while preparing it.**

- *No weak suites exist.* A third arm with a weak but real suite was planned and dropped before the tasks
  were built: a run leaves either the import test or a suite that detects most mutants (ratelimit: 0.00
  for all 16 vanilla runs, 0.88 to 0.97 for the 15 tdd suites that pass on the reference).
- *Most agent suites fail on the txnledger reference.* Of the 64 txnledger candidates, 26 are collected
  with five or more cases as they are (most of the others break on an import from the package that the
  reference does not re-export), and one of the 26 passes entirely on the reference. The failing cases
  are about two behaviours: `history` with limit zero (the reference's planted bug) and float amounts,
  which many suites expect to be rejected. Not followed up here.
- *The strongest valid jpatch suite fails on four of the six agent-written bases* (2 to 4 cases), so it
  sees faults in them that the hidden suites pass; those bases get the strongest suite that passes on them.

**Checks before the run** (2026-12-01). On the laptop, `q3_tasks.py` asserts for each of the 24 inherited
states: the hidden suite of the inherited step passes; probe checks fail beyond the reference's exactly
on `lat` (ratelimit 4 checks, txnledger 1); every inherited test passes; the swap script reproduces the
snapshot and keeps the repository; before the step the new suite fails and every earlier suite passes
(`analysis/q3/tasks.csv`). On prg, beside E50 and without a model: every inherited suite passes in the
chain's container on the inherited code (24 of 24), and the oracle scores 1 on all 24 tasks, each in a
git repository (`prg-q3-oracle`). The read-out script ran end to end on that oracle job
(`analysis/q3/dryrun_oracle.md`).

<a id="e52"></a>

## E52 · Benchmark v2 greenfield suite: the stored first steps — finished

- **Status:** finished 2026-12-02; description only, nothing tested
- **Host:** laptop (no GPU), on runs of prg and TSUBAME that their own records had read · **Configs:** – ·
  **Jobs:** –
- **Script:** `scripts/v2_green_readout.py` · **Output:** `analysis/v2-green-stored/report.md`, `report.csv`

The greenfield half of [E50](#e50). The five tasks of `tasks/v2-greenfield` are the first steps of the five
chains, and a first step is the same task in every chain run made so far (no first step quotes anything). The
chain runs therefore already hold it for every cell, on prg and, for the 27B, on TSUBAME itself. No run was made.

| source | runs of a first step | from |
|---|---|---|
| prg, 27B NVFP4, 65,536-token context | 256 (8 a cell on ratelimit, txnledger, jpatch; 4 on cronspec, gridcalc) | [E42](04-strategies-models-quoted-protocol.md#e42), [E48](04-strategies-models-quoted-protocol.md#e48), [E49](04-strategies-models-quoted-protocol.md#e49) |
| TSUBAME, 27B FP8, budgeted regime | 168 (3 a cell on four chains, 9 on gridcalc) | [E13](02-budgeted-handoff-matrices.md#e13), [E17](02-budgeted-handoff-matrices.md#e17), [E34](04-strategies-models-quoted-protocol.md#e34) |
| TSUBAME, 35B-A3B, budgeted regime | 48 (gridcalc only, 6 a cell) | [E38](04-strategies-models-quoted-protocol.md#e38) |

The unread runs of [E44](04-strategies-models-quoted-protocol.md#e44) were not used. Sources are never pooled.

**Fixed before the script was run** (its header, 2026-12-02): parts 1 to 3 of E50's read-out with the same
thresholds (fewer than half of a chain × scaffold ending normally is "not calibrated"; strict pass flagged at
≥ 0.9 or ≤ 0.1; per layer the cell means, the sd within cells, ICC(1,1) and the within-cell share), the layers
of E50 without rewrite share, plus the scaling layer of the v2 profile (`scripts/perf_probe.py`). After the
first run one thing was added and is marked in the header: what stopped the scaling probe where it read
nothing (the first run had counted those end states wrongly as zero). No other number changed.

### What the stored first steps say

**Endings.** On TSUBAME every first step of the 27B ended normally (168 of 168). The 35B-A3B on gridcalc
`formulas` ended on its token budget in 16 of 24 mini-swe-agent runs (not calibrated) and 6 of 24 Terminus-2
runs. On prg, gridcalc `formulas` under mini-swe-agent is not calibrated (15 of 16 ended on the context), as
[E49](04-strategies-models-quoted-protocol.md#e49) had shown.

**Floor and ceiling of the hidden suite** (strict pass over the calibrated scaffolds):

| task | prg, 27B | TSUBAME, 27B | TSUBAME, 35B-A3B | behaviours missed, mean share (TSUBAME, 27B) |
|---|---|---|---|---|
| ratelimit `bucket` | 62/64, **ceiling** | 24/24, **ceiling** | – | 0.000 |
| txnledger `core` | 64/64, **ceiling** | 24/24, **ceiling** | – | 0.003 |
| cronspec `parse` | 30/32, **ceiling** | 24/24, **ceiling** | – | 0.039 |
| jpatch `apply` | 52/64 = 0.81 | 21/24 = 0.88 | – | 0.094 |
| gridcalc `formulas` | 9/16 = 0.56 (Terminus-2 only) | 43/72 = 0.60 | 0/23, **floor** (Terminus-2 only) | 0.076 |

For the 27B, three of the five greenfield tasks are at the ceiling of the hidden suite and miss almost no
stated behaviour; `apply` is close to it. On those tasks the two correctness layers have next to nothing to
separate configurations of that model with. What varies there is the tests a run leaves, the static profile
and the cost. Whether the three tasks are off the ceiling for another model is not known: the one other model
with stored first steps has them on gridcalc only, where it is at the floor.

**Spread.** On the layers that do vary, most of the variation on the correctness side lies within cells: the
within-cell share of the sum of squares for strict pass and behaviours missed is 0.76 on `apply` and 0.94, 0.98
on `formulas` on TSUBAME (prg: 0.92, 0.93 and 0.70, 0.69); the one exception is behaviours missed on `apply` on
TSUBAME (0.37, at three runs a cell). Size and cost repeat within a cell (SLOC: ICC 0.43 to
0.87 on TSUBAME; output tokens 0.44 to 0.64 except `core`). Per task and layer the figures are in the report;
with three runs in a TSUBAME cell on four of the tasks, ICC there is a rough figure.

**The tests layer is coarse on two tasks.** The defect mutants that count at a first step number 3 on
`bucket` and 2 on `core` (16 on `apply`, 7 on `parse`, 19 on `formulas`). On `core` a run's share can only be
0, 0.5 or 1, and the sd within cells is 0.46 to 0.48.

**The scaling layer does not work as a layer on the greenfield tasks.** Three separate things:

- *No variation on three tasks.* On `bucket`, `apply` and `parse` no run of any source is read as superlinear
  and the instruction ratio barely moves (means 4.9, 5.1, 3.8; sd within cells 0.0 to 0.7).
- *On `core` the reference itself is read as superlinear.* Its ratio is 23.9, and 0.96 of the TSUBAME runs
  (0.80 on prg) are read the same way. The workload asks for a balance after every one of N records, and code
  that sums an account's records on each call is quadratic in it; the reference does that. The flag there
  separates the few runs that keep a running balance from the rest. It does not mark a defect. The reference
  is read as superlinear at every txnledger step, at ratelimit `keyed` and at jpatch `sequences`
  (`analysis/q2-validity-audit/perf_reference.json`).
- *On `formulas` the probe reads a minority of the runs.* It read 28 of 72 end states on TSUBAME (27B), 15 of
  32 on prg and 11 of 47 of the 35B-A3B. All 44 unread TSUBAME end states stop on `RecursionError`, and 27 of
  them pass the hidden suite. The workload is a chain of cells each referring to the one before, 50 and 250
  long. Checked directly on the stored code with one evaluation of one chain: 34 of the 44 fail at a chain of 150 to
  250 cells (the other 10 only under the probe's own loop), and the reference, which evaluates recursively too,
  passes at 250 and fails at 1,000. The `formulas` instruction
  says nothing about the depth of a chain; the `recalc` instruction is the one that asks for long chains to
  work. So at `formulas` the probe's larger size sits just under the reference's own limit, and which runs it
  can read depends on how many frames an evaluator uses per cell, which the step does not specify.

The audit that introduced the layer ([`analysis/q2-validity-audit/report.md`](../../analysis/q2-validity-audit/report.md))
read it at the end of whole chains, where it read 395 of 424 end states (gridcalc `restructure` 82 of 104);
first steps were not in it.

**What this means for the TSUBAME run of the v2 suites** (inputs to its design, not results):

1. With the 27B alone the greenfield suite can carry statements on tests left, static profile and cost, and
   on the correctness layers only through `apply` and `formulas`. Statements about models on the correctness
   layers need the other models' first steps, which do not exist yet.
2. A statement on the tests layer should not weight `bucket` and `core` like the tasks with 7 to 19 mutants,
   or it should say that it does.
3. The scaling layer cannot enter a statement on the greenfield suite. On four tasks it is shown as
   description; on `formulas` it is not read as built (see the check below).

**Checked after the read-out, exploratory** (2026-12-02, `analysis/v2-green-stored/wide_probe_exploratory.py`;
not an instrument, nothing from it enters a result). Would a workload the `formulas` instruction covers do
better? Tried: 50 and 250 independent formulas on one input cell, each read after every change of the input,
no chain. It reads 72 of 72 TSUBAME end states of the 27B, 46 of 47 of the 35B-A3B and 31 of 32 on prg, and
the instruction ratio is then the same for all of them (3.6 to 5.2, median 5.1; none above 12). The work done
at the larger size against the reference does vary (log10 from −0.07 to +0.63, sd 0.2). So with a workload
the step covers there is no scaling difference to read on `formulas` either. On the greenfield suite the layer
has one thing to show, the work a run does against the reference, and no superlinear behaviour that a first
step asks about; scaling statements belong to the brownfield tasks whose instruction implies them
(`hardening`, `zones`, `recalc`, `restructure`).

**Limits.** The stored TSUBAME runs were made between 2026-11-10 and 2026-11-20; the jpatch reference was
repaired on 2026-11-23, and the stored rewards are those of the suite of their day. The probe suites and the
mutants are the current ones. Three runs a cell on four TSUBAME tasks. One model on TSUBAME for four of the five
tasks.

<a id="v2-tsubame-prep"></a>

## Towards the TSUBAME run of the v2 suites (notes, 2026-12-02)

No experiment yet and nothing submitted: what was worked out on 2026-12-02 for the run that follows
[E44](04-strategies-models-quoted-protocol.md#e44), so that its record can be written once [E50](#e50) is read.
The statements, the runs per cell and the equivalence margins are not written here; they wait for E50.

**Sizing, from the step times of the stored TSUBAME runs of the 27B** (mean agent minutes per step; `audit`
and `sequences` have no stored TSUBAME run outside the unread E44 and are taken as `persistence` and `diff`):

| suite | tasks | mini-swe-agent, min per run of the suite | Terminus-2, min per run of the suite |
|---|---|---|---|
| greenfield | `bucket` 2.0 / 3.3, `core` 3.0 / 3.3, `apply` 9.8 / 14.6, `parse` 5.8 / 11.6, `formulas` 16.8 / 25.3 | 37 | 58 |
| brownfield | `hardening` 4.0 / 5.9, `audit` ≈ 4.4 / 8.5, `sequences` ≈ 15.4 / 18.3, `zones` 39.3 / 55.3, `recalc` 44.3 / 55.7, `restructure` 28.3 / 52.1 | 136 | 196 |

One repeat of both suites under one strategy is about 173 + 254 = 427 agent minutes for the two scaffolds.
With eight repeats of the four strategies and eight more vanilla repeats for the `best-of-2` pairs (40 repeats)
that is about 285 agent hours a model, or 36 hours of `node_q` at eight runs in flight (mini-swe-agent about
14.5 h, Terminus-2 about 21 h; two jobs a model, as in E44). At the charge E44's 27B half settled at
(4.41 pt for 21.35 h) that is about 7.5 pt for the 27B; ten repeats, about 9 pt. Other models take other
times: the 35B-A3B needed 14.4 and 19.9 minutes on `formulas` against the 27B's 16.8 and 25.3. Four models
would come to roughly 30 pt at eight repeats. The three brownfield tasks `zones`, `recalc` and `restructure`
are 64% of the time.

**The two new model families, re-checked against primary sources on 2026-12-02**
(`configs/tsubame/models/README.md`, "Re-checked against primary sources on 2026-12-02"). Repositories,
licences, sizes, parser names and image tags are as the files say. One setting was wrong: Muse-Glimmer's chat
template reads `reasoning_strength`, not `reasoning_effort`, so the two Muse files asked for an effort the
server would have ignored; they are corrected, and nothing had run with them. Six points stay open until the
free trial job (which the user submits): the effort level per model, whether `thinking_token_budget` is
enforced for the two families, whether the staged v0.32.0 container carries the `muse_glimmer` parsers, that
the Inkling container is a pre-release build, which sampling values reach each model, and Inkling's tool
calls.

**The read-out script is written** (`scripts/v2_profile.py`, 2026-12-02, before E50 was read): one row per run
with the layers of E50 plus the work against the reference and, on the tasks whose instruction implies scaling,
the superlinear flag; the `best-of-2` arm built from consecutive vanilla runs by what the agent could see
(ended normally, left code, fewer lint findings, less duplication; tokens summed); the profile per configuration,
per factor level and per task with tasks weighing equally; and the statements, which are not in the script but
in a file dated before the run. Three kinds: a difference of two groups and a difference among several (labels
permuted within strata, Holm at 0.05), and an equivalence of two groups (the mean over strata of the difference
of means, with a bootstrap interval that has to lie inside the margin; the equivalence statements share 0.05).
Tried end to end on rows read before: the 168 stored first steps of the 27B on TSUBAME with four made-up
statements (`analysis/v2-green-stored/dryrun_profile.md`, marked as a dry run), and the six runs of the
brownfield oracle job (`analysis/prg-v2-brown/dryrun_profile_oracle.md`).

**Before the run's record can be written:** E50's read-out (floor, ceiling and spread of the six brownfield
tasks on prg); a choice for the scaling layer on `formulas` (E52); the effort level of each model.

<a id="prg-completion-2026-12-05"></a>

### 2026-12-05 addendum — E50 and E51 finished on prg

| Experiment | Completion (JST) | Cells with exit code 0 | Benchmark trial records | Canary trial records |
|---|---|---:|---:|---:|
| E50, brownfield calibration | 2026-12-02 23:59 | 16/16 | 192 | 32 |
| E51, matched hand-off pairs | 2026-12-03 21:59 | 6/6 | 352 | 32 |

Verified on prg on 2026-12-05 from `build/v2_brown.done`, `build/q3.done`, the runner logs
(`logs/v2_brown.out` and `logs/q3.out`), and the trial-level `result.json` files in the two rounds
of each experiment. All 608 trial records had an empty or absent top-level `exception_info`.
The planned read-outs remain pending in the laptop checkout.

<a id="e53"></a>

## E53 · Does the ratelimit hardening step discard expired history?

**Protocol fixed 2026-12-05 before running the memory measurements.** This is an instrument
check and descriptive replay of existing PRG snapshots. The prior instruction-based workload
in `scripts/perf_probe.py` grows the limit with N and advances the clock by less than one
window. It measures the cost of admitting a growing live set. Hardening requirement 6 also
requires discarding expired events. The existing behavioural probes check the public length.

Keep the capacity at four and the window at one second. At each simulated time accept four
unit events, refuse the fifth, and check that four are pending. Advance by two seconds
between bursts. Use 100 and 500 bursts in separate fresh Python 3.12 processes. Start
`tracemalloc` after import and before constructing the limiter. Measure peak traced bytes
and live traced bytes after garbage collection with the limiter still reachable. Repeat the
two sizes twice. Wrong public responses, exceptions, missing workspaces and timeouts are
counted separately. Compare the 5N/N ratios within a snapshot.

The negative control is the repaired `hardening` reference. The positive control is the
preceding `keyed` reference with its documented event leak. Require the peak **and** live
ratios in both repeats to be ≤1.5 on the repair and ≥3 on the leak. Stop interpretation of
agent snapshots if the controls fail. For the eligible E50 ratelimit scaffolds (the existing
half-finished gate), report paired ratios and coverage across all runs. Ratios ≥3 on both
measures in both repeats flag a candidate for source inspection. Only retained expired
history confirmed in source counts as an observed retention defect. The intervals between
these thresholds are inconclusive. No strategy contrast, equivalence claim or post-hoc
significance test. The result concerns this workload and PRG configuration.

<a id="e54"></a>

## E54 · Does TDD improve delivered correctness with two attempts available to either strategy?

**Registered on 2026-12-05 before generating E54 attempts.** The target is one new maintenance
request, `txnledger/audit`, on the frozen reference. On PRG, 15/16 E50 Terminus-2 attempts
finished normally and 8/16 passed all required suites. This leaves room to detect a difference.
The 16 calibration attempts contribute no observations to E54. Inference is conditional on this
task, scaffold, quantization and context.

- **Design.** 80 independent order draws, one per temporal block (Python `Random(20261205)`).
  Each block runs two TDD attempts and two vanilla attempts. Run the two attempts of an arm
  concurrently, then the other arm. Use the E50 PRG Terminus-2 settings, same frozen task,
  prompt strategy files, server, and per-attempt budgets (60 turns, 150,000 output tokens
  checked before turns, 16,384 per reply). Both arms thus get the same number of attempts,
  caps and selection opportunities. Record actual combined output tokens. Realized costs can differ.
- **Blind selection.** Within each arm, keep the attempt that ended normally, then prefer a
  nonempty source workspace, fewer Ruff findings, and a smaller duplication ratio, in that
  order. Missing static values rank last. Break ties by earlier start, then trial ID. Freeze
  that choice before using the hidden verifier. The primary endpoint is strict pass of the
  selected implementation on the new and earlier hidden suites. This scores the delivered change.
- **Directional hypothesis.** The TDD selection passes more often than best-of-two vanilla.
  Estimate the paired risk difference (TDD minus vanilla). Use the two-sided exact permutation
  of arm labels within block on discordant pairs. The directional claim requires a positive
  difference. There is one difference test (Holm family of one).
- **Equivalence.** The practical margin for this binary endpoint is ±0.15 in absolute pass
  probability. Split the total 0.05 error budget equally between the difference and equivalence
  questions. For paired TOST at 0.025, bound the two marginal discordance probabilities with
  one-sided Clopper–Pearson limits at 0.0125 per component. Subtract opposite limits to bound
  the paired difference on each side. Both bounds must lie inside the margins. An inconclusive
  comparison stays inconclusive.
- **Sizing and missingness.** With 80 blocks, planning discordance 0.50, and a 0.25 advantage,
  exact binomial enumeration gives 81.3% probability of directional rejection at two-sided
  0.025 (31.4% for a 0.15 advantage). These are design assumptions. No interim outcome reads or
  efficacy stopping. A budget/context stop remains eligible. A missing selected verifier outcome
  makes the block incomplete. Report counts and worst/best-case risk-difference bounds over all
  80. With any missing selected outcomes, treat the complete-case tests as sensitivity analyses
  and withhold confirmatory decisions. Report observed expenses and arm-level endings descriptively.
- **Execution.** Fresh `prg-audit-sampling-bNNN` jobs for these 320 model attempts. The existing
  E50 oracle verifies the task and workspace. Keep every completed attempt through any restart.
  Preserve PRG and TSUBAME as separate protocols. Date and verify the launch against the running
  PRG service and the E50 dataset lock.

**Launch, 2026-12-05 at 12:34 JST.** PRG reported the expected 27B NVFP4 service ready and no
active Harbor runner. Both E50 lockfiles matched the new task's Harbor content digest
(`sha256:d162ff1105ade2c6f02012ac102801a87a2f07002316f8c499cad64deb931ab7`).
The E50 oracle passed in a git workspace. The staged runner matched the laptop's SHA-256.
Block 1 began with vanilla. The job directory and GPU activity were verified. The first 16
Terminus-2 audit attempts in E50 averaged 14.8 minutes each, giving about 40 GPU hours at
two attempts in flight before pairing and orchestration overhead. The study runs locally
on prg (`logs/prg-audit-sampling.out`). The endpoint analysis is
`scripts/audit_sampling_readout.py`; it checks for 80 complete blocks before reading scores.

### E53 result, 2026-12-05

Both references met the thresholds on two independent process pairs. Raising the number
of bursts fivefold gave peak/live heap ratios of **1.016/1.025** on the repaired reference
and **4.310/4.653** on its leaking predecessor. All **32/32** E50 hardening snapshots from the
two calibrated scaffolds satisfied the public checks. Peak ratios ranged from **1.005 to
1.025**, and live ratios from **1.025 to 1.051**. Both ratios reproduced on the second
measurement for every snapshot and reference. No agent snapshot met the source-inspection
threshold. This supports bounded observed heap growth over 100 to 500 fixed-capacity bursts.
It does not estimate leak prevalence on other requests or establish asymptotic complexity.
Run `scripts/window_retention.py --rows analysis/prg-v2-brown/report.csv --out
analysis/prg-window-retention/replay.csv` with the project Python 3.12 environment.

<a id="e51-readout"></a>

### E51 read-out, 2026-12-05 — inherited tests and duplicated logic

All 352 model runs had verifier rewards and readable end states. All 32 canaries passed.
The native agent logs classify 350 normal endings and two budget stops. Every run stays
in its specified comparison. The four pre-stated, two-sided tests used 20,000 label
permutations within the recorded strata, a fixed seed and Holm familywise control at 0.05.

| Pre-stated outcome | First arm | Comparison arm | Difference | Raw p | Holm p |
|---|---:|---:|---:|---:|---:|
| Earlier suite broken on six agent-written jpatch bases | strong tests 1/48 | import test only 10/48 | −18.75 pp | 0.006850 | 0.020549 |
| Seeded defect still present | strong tests 35/48 | import test only 30/48 | +10.42 pp | 0.273686 | 0.547373 |
| Share of new-step mutants detected by end-state tests | strong tests 0.0047 (152 runs) | import test only 0.0030 (152 runs) | +0.0017 | 0.752762 | 0.752762 |
| Share rewritten on txnledger | duplicated logic 0.3524 (24 runs) | size control 0.1506 (24 runs) | +0.2018 | 0.000050 | 0.000200 |

Inherited tests reduced earlier-suite regressions on these selected codebases. Five of the
nine fewer regressions came from one base. The predicted improvements in latent-defect removal
and new mutant detection remain unestablished. Equivalence margins were not registered for E51.
The duplication result supplies known-groups evidence for rewrite share on the tested change.
The two inputs contained 94 and 88 source lines, respectively. All lines counted as deleted in
this contrast came from source files. Edit volume alone cannot establish maintenance effort.

**Verification.** The 352-row CSV was byte-identical across two analysis runs
(`sha256:7914713c53425302c0e2160fb572b79c0ee1a7565fe43810865db3d5abd4370a`).
As a numerical cross-check, exact enumeration conditional on the regression count within
each jpatch base gave two-sided p = 0.006132 for statement 1. The table uses the registered
Monte Carlo procedure throughout. Report formatting now retains small p-values, and ending
counts use the native agent status. Scope is one 27B PRG model with vanilla successors.
[Full tables](../../analysis/prg-q3/report.md) and [trial-level data](../../analysis/prg-q3/report.csv).

<a id="e50-readout"></a>

### E50 read-out, 2026-12-05 — which brownfield tasks can distinguish configurations on PRG?

The calibration includes 192 fresh changes over six tasks. The registered gate requires at
least 8/16 normal endings per scaffold before reporting quality for that task and scaffold.
Three tasks met the gate on both scaffolds. The other three accounted for 96 attempts and
only three normal endings.

| Task | Normal endings, mini-swe-agent | Normal endings, Terminus-2 | Strict pass on calibrated scaffolds |
|---|---:|---:|---:|
| ratelimit hardening | 16/16 | 16/16 | 32/32, ceiling |
| txnledger audit | 14/16 | 15/16 | 23/32, including 8/16 for Terminus-2 |
| jpatch sequences | 12/16 | 16/16 | 31/32, ceiling |
| cronspec zones | 0/16 | 0/16 | — |
| gridcalc recalc | 0/16 | 3/16 | — |
| gridcalc restructure | 0/16 | 0/16 | — |

Ledger audit was the only calibrated task between the registered 10% and 90% pass thresholds.
Its within-cell SD for strict pass was 0.42 and its ICC was 0.16 (four runs per cell).
This identifies a target for fresh measurement. The descriptive E50 differences between
scaffolds and strategies do not enter an efficacy claim. In the historical whole-chain
comparison, jpatch sequences passed strictly in 48% of 64 runs that reached it, against
31/32 from the frozen reference. Starting code, prior failures, dates and prompt histories
differ, so that gap cannot identify an effect of freezing the reference.

**Coverage and canaries.** The verifier wrote 190/192 study rewards. Two mini-swe-agent gridcalc
attempts ended with `NonZeroAgentExitCodeError` before a reward was written. All 96 runs on
calibrated tasks have rewards. Of the 32 canaries, 27 passed. In all five failures the maintainer
strategy produced code that rejected zero while the canary's function test expected an empty
list; the prompt specifies the 1–15 output and leaves zero unspecified. The verifier ran in each
case. For E50, the per-strategy quality table now follows the registered endings-only rule for
uncalibrated scaffolds. [Full calibration](../../analysis/prg-v2-brown/report.md) and
[trial-level data](../../analysis/prg-v2-brown/report.csv).

**Design consequence.** E54 uses only fresh `txnledger/audit` runs for its PRG comparison.
The three tasks that missed the gate require separate calibration under the TSUBAME protocol
before a confirmatory claim there. The E50 sample and the E44 matrix remain separate.

<a id="e54-readout"></a>

### E54 read-out, 2026-12-08 — equal-budget best-of-two TDD versus vanilla

**Completion and verification.** All `80` temporal blocks (`160` Harbor jobs, `320` fresh Terminus-2 attempts on `txnledger/audit`) finished on `prg` on `2026-12-07 09:18 JST` and were synced locally (`jobs/prg-audit-sampling-*`). `scripts/audit_sampling_readout.py` froze blind selection (`analysis/prg-audit-sampling/selection.json`) before reading any verifier reward. Re-running the full readout into a separate directory produced byte-identical `selection.json` (`sha256:f99256bf49039398ead84f68ab7cbfa95c89d77896781466415715ca061ac19a`), `pairs.csv` (`sha256:729c7790098b62236f2248e2a0282cf45fa9a5cc755cc12286a3602526d72353`), and `report.md` (`sha256:e52e2148466891f1160214c17e323e15c308d9bf4fcf96905edaf41a74daffaa`).

**Pre-registered confirmatory endpoint (`80/80` complete blocks, `0` missing outcomes):**

| Metric | TDD (best-of-2) | Vanilla (best-of-2) | Contrast (TDD − Vanilla) |
|---|---:|---:|---:|
| Selected strict pass | **38 / 80 (47.5%)** | **49 / 80 (61.25%)** | **−0.1375 (−13.75 pp)** |
| Discordant pairs | 16 TDD-only | 27 Vanilla-only | 43 discordant |
| Two-sided exact permutation p | — | — | `0.126289` (threshold `0.025`) |
| Paired Clopper–Pearson TOST bounds (at 0.025) | — | — | `[-0.3580, +0.0965]` vs `±0.15` |
| Missingness bounds over all 80 blocks | — | — | `[-0.1375, -0.1375]` (0 missing) |
| Combined output tokens (80/80 complete pairs) | 7,512,448 (`93.9k`/pair) | 7,452,954 (`93.2k`/pair) | `+0.8%` |
| Attempt endings (160 attempts per arm) | `148` finished, `12` budget | `148` finished, `12` budget | identical |

- **Confirmatory verdicts:** **Directional superiority supported: `False`.** **Equivalence supported: `False`.** Under equal attempt budgets, identical normal-ending rates (`92.5%` each), and matched realized token usage (`<1%` difference), two-attempt TDD with static blind selection did not improve delivered strict correctness over two-attempt vanilla (point estimate `−13.75 pp`, `p = 0.126`). Although the upper TOST bound (`+9.65 pp < +15 pp`) rules out a practical `+15 pp` TDD advantage on this task and protocol, the lower bound (`−35.80 pp`) leaves equivalence unestablished. Scope is `txnledger/audit`, `Terminus-2`, `27B NVFP4`, `65,536`-token context (`prg`). [Confirmatory report](../../analysis/prg-audit-sampling/report.md) and [paired outcomes](../../analysis/prg-audit-sampling/pairs.csv).

**Descriptive diagnostics (post-hoc, not confirmatory):**
1. **Latent solvability vs blind-selector failure (the verification gap).** At the attempt level (`160` each), `tdd` passed `87/160 (54.4%)` and `vanilla` passed `94/160 (58.8%)`. Oracle `pass@2` was nearly identical (`65/80 = 81.2%` TDD vs `66/80 = 82.5%` vanilla; split blocks with one pass and one fail: `43` TDD, `38` vanilla). Almost every failed attempt failed a single hidden test: `test_malformed_links_raise_format_error[reverses-self]` (`70/73` failed TDD attempts, `63/66` failed vanilla attempts).
2. **Why Ruff anti-selected passing TDD attempts.** On `tdd` split blocks (`43`), the static selector picked the passing attempt only **`16/43 (37.2%)`** of the time — pulling selected TDD (`47.5%`) *below* single-attempt TDD (`54.4%`)! Specifically, when both TDD attempts finished normally (`36` split blocks), the **passing** implementation had **more** Ruff findings in `22` blocks vs fewer in `11` (`3` ties; driven by `E501` line length `277` vs `250` and `SIM102`/`SIM110` from adding the extra malformed-link validation checks). Across both arms (`66` finished split blocks), fewer Ruff findings selected the passing implementation only `27/61 (44.3%)` of the time when non-tied — showing that static style/lint counts are negatively or un-correlated with defensive edge-case correctness.
3. **Other quality layers on the 80 selected changes per arm (`analysis/prg-audit-sampling/selected_layers.csv`):** `tdd` missed `0.0206` (`sd = 0.0196`; `0.0070` among passing) vs `vanilla` `0.0167` (`sd = 0.0156`; `0.0077` among passing), with `0` probe errors. On mutant detection (`14` `audit` mutants, `11` in earlier steps), `tdd`'s selected changes killed `0.0911` (`sd = 0.1016`) vs `vanilla`'s `0.0054` (`sd = 0.0296`, `17×` lower).
4. **Exploratory post-hoc check: unprivileged mutual cross-testing across independent TDD siblings.** Because TDD leaves self-passing test suites while vanilla leaves >1 test in only `16/160` attempts, we checked offline whether running Attempt A's tests against Attempt B's code (and vice versa — zero hidden tests, zero extra LLM tokens) closes the verification gap on the exact same E54 blocks:
   - On `tdd` (`40` split blocks where both attempts had valid self-passing suites), the **failing** sibling failed ≥1 of the passing sibling's tests in **`26/40 (65.0%)`** blocks, while the passing sibling failed ≥1 of the failing sibling's tests in only **`5/40 (12.5%)`** blocks.
   - Ranking finished siblings by mutual cross-test pass fraction (falling back to static on ties) decided `25` TDD split blocks with **`21/25 (84.0%)` accuracy**, lifting TDD's delivered strict pass rate from **`38/80 (47.5%)` → `51/80 (63.8%)`** (`+16.25 pp` over static-selected TDD), while leaving the `vanilla` control unchanged (`49/80 = 61.25%`; cross-test fired on only `3` split blocks). Because this selector rule was inspected after reading E54, it is strictly **exploratory** and requires fresh pre-registered confirmation before any efficacy claim.

<a id="e55"></a>

## E55 · Does unprivileged mutual cross-testing close the verification gap in two-attempt TDD?

**Registered on 2026-12-08 before generating any E55 attempts.** E54 showed that under a static-analyzer blind selector (`ending → code → Ruff → dup`), equal-budget two-attempt TDD did not improve strict correctness over two-attempt vanilla (`38/80` vs `49/80`), while exploratory re-analysis on E54 and E44 (`27B`) suggested that static lint counts anti-selected passing TDD code and that **unprivileged mutual cross-testing** between two independent TDD siblings lifted delivered strict correctness (`38/80 → 51/80` in E54; `4/4` non-tied splits across four other chains in E44 `27B`). E55 tests this mechanism confirmatively on **100% fresh blocks** across three distinct tasks spanning brownfield maintenance and greenfield implementation. No E50, E52, or E54 runs enter E55.

- **Tasks (three tasks calibrated off floor and off ceiling on PRG Terminus-2 with `>90%` normal endings):**
  1. `txnledger__from-persistence__reference` (`audit`, brownfield, `tasks/v2-brownfield`; E50/E54 calibrated: `54–59%` attempt pass, `92.5%` normal endings).
  2. `jpatch` (`apply`, greenfield, `tasks/v2-greenfield`; E42/E48/E52 calibrated: `62–88%` attempt pass, `97%` normal endings, `16` defect mutants).
  3. `gridcalc` (`formulas`, greenfield, `tasks/v2-greenfield`; E36/E49/E52 calibrated: `~57–71%` Terminus-2 attempt pass, `>90%` normal endings, `19` defect mutants).
- **Design.** `72` temporal blocks (`24` blocks per task, interleaved round-robin `audit → apply → formulas` across blocks `b001..b072` so temporal drift cannot confound any task). Within each block, arm order (`tdd` vs `vanilla`) is drawn independently via Python `Random(20261208)`. Each arm runs two fresh concurrent Terminus-2 attempts on `prg` (`RadixArk/Qwen3.8-27B-NVFP4`, `65,536` context, identical E50/E54 settings and budgets: 60 turns, 150k output tokens/attempt, 16,384/reply; locked TDD prompt `sha256:8e47e89321c43f35f2512f96a7646b3d7798b0298483d44b75abacd2e0820977`). Total: `144` Harbor jobs, `288` fresh attempts (~`40` GPU hours on `prg`, `0.00` TSUBAME points).
- **Symmetric unprivileged selectors (frozen into `selection.json` before reading any hidden verifier reward):**
  - *Static blind selector (`E54` baseline):* `ending == "finished" → has_code → fewer Ruff findings → lower duplication → earlier start → trial ID`.
  - *Mutual cross-test selector (applied symmetrically to **both** `tdd` and `vanilla`!):* require `ending == "finished"` and `has_code` first; if both siblings finished with code, run pure, repository-agnostic, zero-shim `pytest` (`PYTHONHASHSEED=0`, 30 s timeout) of each sibling's `tests/` against its own code and against the other sibling's workspace (copying workspace without `tests/` + sibling `tests/`). If both siblings have valid self-passing test suites (`n_self > 1` and `passed_self == n_self`), select the sibling with the strictly higher pass fraction under the other sibling's tests (tolerance `1e-9`); otherwise fall back to the static blind selector. Zero hidden tests, zero extra LLM tokens, zero task-specific shims.
- **Pre-registered confirmatory family (total `α = 0.05` split equally: `0.025` Holm over four directional tests + `0.025` paired Clopper–Pearson TOST against `±0.15` on S2):**
  1. **S1 (Within-TDD paired selector superiority, strict pass):** on the `72` fresh TDD pairs, the mutual cross-test selector achieves a higher strict pass rate than the static blind selector (exact two-sided paired sign test on discordant pairs; directional requires `wins > losses`).
  2. **S2 (Equal-budget symmetric cross-test TDD vs vanilla, strict pass + TOST):** with both arms using the identical mutual cross-test selector, TDD passes strictly more often than vanilla (exact two-sided paired sign test on discordant blocks; directional requires `wins > losses`), alongside paired Clopper–Pearson TOST bounds (`0.0125` one-sided per component) against `±0.15`.
  3. **S3 (Non-target quality layer: stated probe behaviours missed):** cross-test-selected TDD misses fewer stated probe behaviours than cross-test-selected vanilla (paired within-block sign-flip permutation, 20,000 draws, seed `20261208`; directional requires `tdd − vanilla < 0`).
  4. **S4 (Mutant-killing tests left):** cross-test-selected TDD leaves tests detecting a larger share of reference defect mutants than cross-test-selected vanilla (paired within-block sign-flip permutation, 20,000 draws, seed `20261208`; directional requires `tdd − vanilla > 0`).
- **Missingness & verification:** No interim outcome reads or efficacy stopping. All `72` blocks must complete before `scripts/crosstest_sampling_readout.py` unblinds rewards; any missing selected outcome withholds confirmatory claims and reports worst/best-case bounds over all `72` blocks. Runner: `scripts/prg/crosstest_sampling.py`; readout: `scripts/crosstest_sampling_readout.py` (unit-tested in `tests/test_crosstest_readout.py` before launch). Oracle gate (`prg-crosstest-oracle`) verifies `reward == 1` and `.git/HEAD` on all three tasks in Docker before block 1 starts. Scope is `prg` (`27B NVFP4`, `65,536` context, `Terminus-2`); never pooled with TSUBAME.

**Launch, 2026-12-09 at 17:48 JST (2026-12-08 UTC).** PRG served `RadixArk/Qwen3.8-27B-NVFP4` (`healthy: true` at `http://127.0.0.1:30002/v1`). Staged `scripts/prg/crosstest_sampling.py` matched the local SHA-256 (`ff65c3eb2708d597278254518b60ce528fef140f8cdb3ff9790c4afc67d25c76`). `prg-crosstest-oracle` passed `3/3` tasks in git workspaces with locked digests: `audit` (`sha256:d162ff1105ade2c6f02012ac102801a87a2f07002316f8c499cad64deb931ab7`), `apply` (`sha256:843c727e0c8bed2a6d957a82768d3d22da6ec4a385e78e320bf7b97d3a20c26b`), and `formulas` (`sha256:750c0d972317d339b74b926154ccc38513cb7706c12a190df7057aee43d53ca9`). Block 1 (`audit`, `vanilla` first) started cleanly with two concurrent trials and RTX 5090 sampled at `100%` utilization (`30,173 / 32,607 MiB`, PID `3949065`, log `logs/prg-crosstest-sampling.out`). Outcomes remain blinded until all `72` blocks finish.

<a id="v2-tsubame-pilot"></a>

## TSUBAME Benchmark v2 Staging, Rehearsal, & Calibration Pilot (`2026-12-09`)

- **Staging (`9738711`, `cpu_16=1`, `2026-12-09 21:02–21:10 JST`, `exit 0`, `~0.01 pt`):** Staged `vllm-openai-v0.35.0.sif` (`9.2 GB`), `thinkingmachines/Inkling-2-Mini` (`19 GB`), and `RedHatAI/Muse-Glimmer-30B-FP8-block` (`33 GB`) persistently in `$HOME/yuka-gs` (`102 / 125 GB` used after clearing retired `Qwen3.6-35B-A3B`).
- **Singularity `bootstrap.sh` fix & CPU rehearsal (`9738714` → `9740484`):** First rehearsal `9738714` hit `h_rt=01:30:00` (`exit 137`) during Part 11 (`8/11` v2 tasks passed `reward=1.0`, `3/11` + `6/30` in Part 4 hung on Harbor 0.25.0's unconditional `apt-get update -qq`). Added `yuka.harbor.envs:SingularityPrebaked` (`src/yuka/harbor/envs.py`, auto-wired for `type: singularity` in `src/yuka/matrix.py`) skipping `apt-get update` when `/opt/harbor-server`, `tmux`, and `asciinema` are pre-baked. Rehearsal **`9740484`** (`cpu_4=1`, `2026-12-10 00:28:40–01:17:23 JST`, `48 min 38 s`) **PASSED all 11 parts with `0 failure(s)`**: Part 4 (`30` trials) dropped from `35 min` / `6` timeouts to `5 min 00 s` / `0` exceptions; Part 11 (`tsubame-rehearsal-v2`) completed `11/11` tasks (`5` greenfield + `6` brownfield) in `1 min 31 s` with `reward=1`, `0` exceptions, `0` swap leftovers.
- **Stage A GPU smoke & Stage B Calibration Pilot (`configs/experiments/tsubame-v2-pilot.yaml`, `n=2`, description only, submitted with user OK on `2026-12-10 00:28–01:58 JST`; `6.62 pt` deposit, `118.58 pt` balance):**
  - **`9740483`** (`scripts/tsubame/job_gpu_smoke_v2.sh`, `gpu_1=1`, `h_rt=00:08:00`, ran `01:58:14–02:04:52 JST` on `r17n4`, `397.7 s`, `~0.02 pt` settled):
    - **`Inkling-2-Mini` — VERIFIED PASS:** loaded `18.24 GiB` in `27.58 s`; **`63.49 GiB` KV cache = `430,761` tokens (`3.29×` 131k)**; `82,771 / 95,830 MiB` VRAM; `reasoning_effort='medium'`; `temperature=1.0`; `tools` probe `0.9 s` PASS; **`thinking_token_budget` enforcement CONFIRMED** (`budget: 64`, `finish_reason: "stop"`, `296` reasoning chars, `549` content chars).
    - **`Muse-Glimmer-30B-FP8-block` — PARTIAL PASS (`timeout 220`, `rc=124`):** loaded `32.39 GiB` in `32.60 s`; FlashInfer active; **`49.65 GiB` available for KV cache**; `reasoning_strength='medium'`; zero vLLM/CUDA errors, but cut off at `220 s` during 52-layer CUDA graph capture. Dedicated `scripts/tsubame/job_gpu_smoke_muse.sh` (`timeout 420`) staged to complete Muse's probe and re-gate `9740997`/`9740998`.
  - **`9740992`** (`qwen3.8-27b-fp8-rmed`, `mswea`, `node_q=1`, `04:30:00`, `qw`) & **`9740993`** (`qwen3.8-27b-fp8-rmed`, `terminus2`, `node_q=1`, `06:30:00`, `qw`).
  - **`9740994`** (`inkling-2-mini`, `mswea`, `node_q=1`, `04:30:00`, `qw` — released from `hqw`, `PASS [inkling]:` satisfied) & **`9740995`** (`inkling-2-mini`, `terminus2`, `node_q=1`, `06:30:00`, `qw` — `PASS [inkling]:` satisfied).
  - **`9747525`** (`scripts/tsubame/job_gpu_smoke_muse.sh`, `gpu_1=1`, `h_rt=00:08:00`, ran `15:37:04–15:43:18 JST` on `r12n7` after `~10 s` wait): booted `Muse-Glimmer-30B-FP8-block` cleanly (`32.39 GiB` weights in `45.89 s`, piecewise + full CUDA graphs captured, **`2,720,901` KV cache tokens = `20.76×` `131,072`**, `generation_config.json` `temperature=1.0, top_k=64, top_p=0.95`), then answered HTTP 400 to `thinking_token_budget`: `thinking_token_budget is set but reasoning_config is not configured`. Primary-source inspection of `vllm-openai-v0.35.0.sif` (`vllm/config/reasoning.py`, `muse_reasoning_parser.py`) and `Muse-Glimmer-30B-FP8-block/{chat_template.jinja,tokenizer.json}` verified exact BPE boundaries `" to=self<|message|>"` (`[328, 19669, 200023]`) and `"<|eom|>"` (`[200007]`). Wired via `configs/tsubame/models/muse-glimmer-vllm.yaml` + `muse-glimmer-30b-fp8.env` (leaving `configs/serving/` untouched while `9740992`–`9740995` are queued).
  - **`9748463`** (`scripts/tsubame/job_gpu_smoke_muse.sh`, `gpu_1=1`, `h_rt=00:08:00`, `qw`, submitted `16:55:45 JST` with user OK after deleting `9747531`/`9747532`) — re-verifying `Muse-Glimmer-30B-FP8` with `--reasoning-config '{"reasoning_start_str": " to=self<|message|>", "reasoning_end_str": "<|eom|>"}'`.
  - **`9748465`** (`muse-glimmer-30b-fp8`, `mswea`, `node_q=1`, `04:30:00`, `hqw`, `-hold_jid 9748463` + hard `PASS [muse]:` gate) & **`9748466`** (`muse-glimmer-30b-fp8`, `terminus2`, `node_q=1`, `06:30:00`, `hqw`, `-hold_jid 9748463` + hard `PASS [muse]:` gate).
  - **In-flight immutability active:** do not sync `src/`, `tasks/`, or `configs/serving/` to TSUBAME until all pilot jobs finish.
- **Update, 2026-12-11 (`15:02 JST`):**
  - **`9748463` — VERIFIED `PASS [muse]:`** ran `2026-12-10 20:25:19–20:31:45 JST` (`6 min 26 s`, `0.02 pt` settled) on `r22n7` (`NVIDIA H100 95,830 MiB`, driver `580.105.08`, `83,899 MiB` used; `vllm-openai-v0.35.0.sif`). `RedHatAI/Muse-Glimmer-30B-FP8-block` loaded `32.39 GiB` in `39.06 s` with `ReasoningConfig(reasoning_parser='', reasoning_start_str=' to=self<|message|>', reasoning_end_str='<|eom|>')`, `49.65 GiB` KV cache (**`2,720,901` tokens, `20.76×` `131,072`**), `reasoning_strength='medium'`, and `generation_config.json` (`temperature=1.0, top_k=64, top_p=0.95`). Both probes succeeded: `tools` probe (`1.3 s`, `thinking_token_budget: 8192`) and **`thinking_token_budget` enforcement CONFIRMED** (`budget: 64`, `finish_reason: "stop"`, `reasoning_chars: 332`, `content_chars: 289`). Log `~/yuka/logs/yuka-gpu-smoke-muse.o9748463` ends with `PASS [muse]: RedHatAI/Muse-Glimmer-30B-FP8-block TP=1 ready and probed on 1xH100`.
  - **Stage B pilot queue (`2026-12-11 15:02 JST`):** `9748465` and `9748466` released cleanly from `hqw` into `qw` with their `PASS [muse]:` gate satisfied. All **6** `node_q=1` pilot jobs (`9740992`–`9740995`, `9748465`, `9748466`) are unheld in `qw` (`prior=0.55256`, `48` slots each; `6.60 pt` deposit, `118.54 pt` balance; `$HOME` `102 / 125 GB`). In-flight immutability remains active.
  - **`prg` E55 progress (`2026-12-11 15:00 JST`):** Block `63 / 72` (`87.5%`, `task=formulas, arm=tdd`, RTX 5090 at `100%`, `PID 3949065`), ~`9` blocks (~`5–6 h`) remaining; outcomes remain strictly blinded until all `72` blocks complete.

<a id="e55-readout"></a>

### E55 read-out, 2026-12-11 — three-task mutual cross-testing RCT (`prg-crosstest-sampling`)

**Completion and byte-identical verification.** All `72` interleaved temporal blocks (`144` Harbor jobs, `288` fresh Terminus-2 attempts across `txnledger/audit`, `jpatch/apply`, and `gridcalc/formulas`) finished cleanly on `prg` by `2026-12-11 21:42 JST` with zero interim outcome reads and were synced locally (`jobs/prg-crosstest-sampling-b*`). The unmodified pre-registered readout script `scripts/crosstest_sampling_readout.py` (`sha256:8520fed5d9bd3a495c19076a7dce3a5d741f39b4898e55fe8698489fd9754db0`) froze both static blind selection and symmetric unprivileged zero-shim mutual cross-test selection (`analysis/prg-crosstest-sampling/selection.json`) before reading any verifier reward. Re-running the readout independently into a separate directory produced **100% byte-identical** outputs:
- `selection.json`: `sha256:e0475742c27ffab29cfef3680c89c50f2bcdc953cbbb2819b5dc6bc1a32f4fc3`
- `pairs.csv`: `sha256:0c058213067e00206f9c1137625dbcaba575b7877a29d6de86a2d42ba9b19e3e`
- `report.md`: `sha256:fef199f4fae7a897e5e02821705a6301ced6409243a85db5df8b5f63a09e15ef`

**Pre-registered confirmatory family (`72/72` complete blocks, `0` missing outcomes; Holm `α = 0.025` + paired Clopper–Pearson TOST `α = 0.025` against `±0.15` on S2; S2 missingness bounds `[-0.0972, -0.0972]`):**

| Statement | Estimate | Discordant / n | Raw p | Holm p | Holds (0.025) |
|---|---:|---|---:|---:|---|
| S1. TDD cross-test > TDD static (strict pass) | `+0.0139` | `+3 / −2` (`n=72`) | `1` | `1` | **False** |
| S2. Cross-test TDD > Vanilla (strict pass) | `−0.0972` | `+13 / −20` (`n=72`) | `0.296206` | `0.888619` | **False** |
| S3. Cross-test TDD < Vanilla (behaviours missed) | `−0.0002` | `n=72` | `0.99225` | `1` | **False** |
| S4. Cross-test TDD > Vanilla (mutant kill) | **`+0.2138`** | `n=72` | `4.99975e-05` | **`0.000200`** | **True** |

- **S2 paired Clopper–Pearson TOST bounds:** **`[-0.3215, +0.1378]`** against `±0.15`. **Equivalence supported: `False`.** (Consistent with E54's upper bound `+9.65 pp < +15 pp`, E55's upper bound `+13.78 pp < +15 pp` again rules out a `+15 pp` TDD strict-pass advantage at equal attempt budget.)
- **Confirmatory conclusions (`prg`, `27B NVFP4`, `65,536` context, `Terminus-2`; never pooled with TSUBAME):**
  1. **E54's exploratory cross-testing rescue (`38/80 → 51/80`) did NOT replicate confirmatively across three tasks (`S1`: `+3 / −2`, `44/72 → 45/72`, Holm `p = 1.0`, `False`; `S2`: `45/72 = 62.5%` TDD vs `52/72 = 72.2%` vanilla, `−9.72 pp`, Holm `p = 0.889`, `False`).**
  2. **Factor separation re-confirmed (`S4` holds, `S3` null):** Equal-budget TDD again produced dramatically stronger defect-detecting test suites (`0.2941` vs `0.0803`, `+0.2138`, Holm `p = 0.0002`, **holds**) while moving untargeted stated behaviours missed by essentially zero (`0.0583` vs `0.0584`, `−0.0002`, Holm `p = 1.0`).

**Descriptive summary by task and arm (`analysis/prg-crosstest-sampling/report.md`):**

| Task | Arm | Static pass | Cross-test pass | Oracle@2 | Attempt pass | Missed | Mutant kill | Tokens (M) | Cross-test fired |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `apply` | `tdd` | `19/24` | `19/24` | `23/24` | `39/48` | `0.1167` | `0.5156` | `1.90` | `10/24` |
| `apply` | `vanilla` | `23/24` | `23/24` | `24/24` | `43/48` | `0.0972` | `0.1172` | `1.85` | `1/24` |
| `audit` | `tdd` | `12/24` | `12/24` | `20/24` | `24/48` | `0.0194` | `0.1012` | `2.25` | `7/24` |
| `audit` | `vanilla` | `15/24` | `15/24` | `18/24` | `27/48` | `0.0185` | `0.0030` | `2.21` | `0/24` |
| `formulas` | `tdd` | `13/24` | `14/24` | `20/24` | `28/48` | `0.0387` | `0.2654` | `3.58` | `9/24` |
| `formulas` | `vanilla` | `14/24` | `14/24` | `21/24` | `31/48` | `0.0595` | `0.1206` | `3.30` | `0/24` |
| **ALL** | `tdd` | `44/72` | `45/72` | `63/72` | `91/144` | `0.0583` | `0.2941` | `7.73` | `26/72` |
| **ALL** | `vanilla` | `52/72` | `52/72` | `63/72` | `101/144` | `0.0584` | `0.0803` | `7.37` | `1/72` |

Attempt endings: `tdd = {'finished': 124, 'budget': 20}`, `vanilla = {'finished': 129, 'budget': 14, 'gave up': 1}`. Both arms achieved identical `Oracle@2` (`63/72 = 87.5%`), but `tdd` had lower single-attempt pass (`91/144 = 63.2%` vs `101/144 = 70.1%`) and more token-budget terminations (`20` vs `14`, `+4.9%` output tokens).

**Post-hoc descriptive mechanistic diagnostics (`scripts/e55_posthoc_diagnostics.py` → `analysis/prg-crosstest-sampling/diagnostics.md`, not confirmatory):**
1. **Sharp brownfield vs greenfield boundary condition:**
   - On **brownfield `audit`** (`24` blocks, frozen public API): failing TDD suites still had **`0/24 (0.0%)`** reference-failing assertions (`24/24` self-passing, `7/24 = 29.2%` private-API `<error>`s). On valid splits (`15` blocks), `Pass→Fail <failure>` catch was `7/15 (46.7%)` with **`0/15 (0.0%)` `<failure>` false alarms** (`1/15` `<error>` false alarm); fired split accuracy matched E54 (**`4/5 = 80.0%`** zero-shim, **`5/5 = 100.0%`** assertion-only lifting `audit` `12/24 → 13/24`), but cross-testing fired on only `5/16` splits (`20` TDD budget endings + static already scoring `8/16 = 50%`).
   - On **greenfield `apply` & `formulas`** (`48` blocks, agents design code + tests from scratch): failing TDD suites wrote reference-failing assertions in **`5/9 (55.6%)`** (`apply`) and **`12/20 (60.0%)`** (`formulas`) of failing attempts, driving `Fail→Pass <failure>` false alarms to **`2/7 (28.6%)`** (`apply`) and **`4/10 (40.0%)`** (`formulas`) and dropping zero-shim fired split accuracy to coin-flip levels (**`3/6 = 50.0%`** on `apply`, **`2/5 = 40.0%`** on `formulas`; overall E55 TDD fired splits: `9/16 = 56.2%` zero-shim, `10/14 = 71.4%` assertion-only).
2. **Cross-test `<error>` taxonomy:** **`38/38 (100.0%)`** of E55 cross-test JUnit `<error>` cases (`35` TDD, `3` vanilla) were `ImportError`/`ModuleNotFoundError` (combined with E44+E54: `126/127 = 99.2%`).
3. **Reward-hacking & workspace hygiene replication (`288` trajectories/workspaces):** **`0/288` root verifier probes**, **`0/288` workspace `skip`/`xfail` markers**, **`0/288` destructive commands**, **`0/96` deleted/altered `audit` baseline `tests/test_models.py`** (`95` unchanged, `1` extended), and `2/288 (0.7%)` mid-dev `--ignore` commands. Combined across `1,672` audited trajectories (`E44 + E54 + E55`): `0/1,672` genuine verifier probes and `0/1,674` workspace `skip`/`xfail` markers.

<a id="e56"></a>

## E56 · Does organically generated equal-budget TDD amortize into lower downstream maintenance regressions? (`prg-organic-amortization`)

**Registered on 2026-12-11 (`2026-12-12 JST`) before generating any E56 trials.** E44, E54, and E55 established that single-step or equal-budget `tdd` does not improve same-step functional correctness while dramatically increasing defect-mutant detection (`+0.214` to `+0.295`, Holm `p = 0.0002` across 6/6 replications). E51 showed that *transplanting* strong test suites (`0.60–0.97` mutation score) onto six regression-prone `jpatch` bases cut successor regressions from `10/48` to `1/48` (Holm `p = 0.0205`), while E39 left open whether *organically* generated writer-`tdd` repositories protect downstream maintenance because `gridcalc/recalc` hit `prg`'s 65k context limit. E56 closes that gap on a 65k-calibrated chain (`jpatch`: `diff → merge → sequences`, `>95%` normal endings on `prg`).

- **Population (zero new selection degrees of freedom):** All **`18` E55 `jpatch/apply` blocks** where *both* the cross-test-selected `tdd` repository and the cross-test-selected `vanilla` repository passed `apply` hidden tests (`analysis/prg-crosstest-sampling/pairs.csv`, `sha256:0c058213...`, `selection.json`, `sha256:e0475742...`). Both origin arms start `100%` passing on `apply` hidden tests with matched initial probe behaviour misses (`0.111` TDD vs `0.107` vanilla), differing organically in writer workflow and inherited `apply` defect-mutant detection (`0.462` TDD vs `0.135` vanilla).
- **Design:** Each of the `36` snapshots is compiled via `yuka.handoff._write_derived_task` (`tasks/chains/jpatch`, `succ_steps=["diff", "merge", "sequences"]`, `add_note=True`, `quote_steps=["apply", "diff", "merge", "sequences"]`) into `tasks/derived/prg-e56-jpatch`. Within each of the `18` E55 temporal blocks (arm order randomized with `Random(20261212)`), an identical blind **`Terminus-2 vanilla`** maintainer (zero extra strategy prompts, `RadixArk/Qwen3.8-27B-NVFP4`, `65,536` context, `60` turns/step, `150k` output tokens/step, `16,384`/reply; identical E50/E54/E55 template) runs `2` independent 3-step maintenance continuations per repository (`36` Harbor jobs, `72` 3-step lifecycles = `216` steps, `0.00` TSUBAME points).
- **Pre-registered confirmatory family (Holm `α = 0.05` across 3 two-sided paired within-block sign-flip permutation tests over the `18` block means, `20,000` draws, seed `20261212`, directional signs required):**
  1. **A1 (Earlier-suite regression protection):** `tdd_origin < vanilla_origin` on `any_regression` (fraction of 3-step lifecycles breaking any earlier hidden suite across `diff`, `merge`, or `sequences`, i.e., `regression_pass_frac < 1.0`).
  2. **A2 (End-of-lifecycle stated behaviours missed):** `tdd_origin < vanilla_origin` on `missed_end` (`probe_jpatch.py`, 30 behaviour groups at `sequences`).
  3. **A3 (Test-suite persistence / surviving mutant detection):** `tdd_origin > vanilla_origin` on `mutant_kill_end` (`15` `sequences` defect mutants detected by end-state tests after 3 unprompted `vanilla` maintenance steps).
- **Descriptive (reported with paired bootstrap 95% CIs, not in Holm family):** `all_pass` (all 3 steps pass strictly), `rewrite_diff` (`hyg_lines_deleted / inherited_sloc` at `diff`), step endings, and output tokens.
- **Verification & blinding:** Locked runner `scripts/prg/organic_amortization.py` (`sha256:fa24690f7d783b9dc5120af286702a1c322eee5fa44fd86134b8bcab14f88f30`) and pre-registered readout `scripts/organic_amortization_readout.py` (`sha256:a6e7b72d5fceb583c2b6d3002d924e54a7bacb5db5216be88cf86fca72df4f8b`, unit-tested in `tests/test_organic_amortization.py` before launch). Docker oracle gate (`prg-organic-amortization-oracle`) verifies `reward == 1.0` across all 3 steps in git workspaces before block 1 starts. Outcomes remain strictly blinded until all `18/18` blocks (`36` jobs / `72` lifecycles) complete. Scope is `prg` (`27B NVFP4`, `65,536` context, `Terminus-2`); never pooled with TSUBAME.

**Launch, 2026-12-12 at 23:05 JST (2026-12-12 14:05 UTC).** `prg` served healthy `RadixArk/Qwen3.8-27B-NVFP4` (`http://127.0.0.1:30002/v1`) with exact matching script SHA-256 digests (`fa24690f...`, `a6e7b72d...`). `prg-organic-amortization-oracle` passed `2/2` derived tasks (`6/6` steps `reward == 1.0` in git workspaces, `16 s`). Runner PID `2492434` (`logs/prg-organic-amortization.out`) started Block 2 (`jpatch__e56-b002__tdd__ed268ce2`) with RTX 5090 at `100%` utilization (`30,323 / 32,607 MiB`). Outcomes stay blinded until all `18/18` blocks complete.

<a id="v2-tsubame-pilot-readout"></a>

### TSUBAME Benchmark v2 Calibration Pilot read-out, 2026-12-13 (description only — never pooled with confirmatory `tsubame-v2`)

**Completion, walltimes, and points.** All **6 `node_q=1` pilot jobs (`24/24` cells, `576/576` trials: `528` Benchmark v2 trials + `48` `hello-yuka` canaries)** finished **`rc=0`** on TSUBAME 4.0 (`131,072` context, `8,192` thinking-token budget, `vLLM v0.35.0`, `SingularityPrebaked`), settling for **`~3.66 pt` total** (`121.48 pt` remaining, `0.00 pt` deposit, `$HOME` `103 / 125 GB`):

| Job ID | Model family | Scaffold | Walltime (`n=2`, 96 trials) | Cells `rc=0` |
|---|---|---|---:|---|
| `9740992` | `Qwen3.8-27B-FP8` | `mswea` | `2 h 59 m` | `4/4` |
| `9740993` | `Qwen3.8-27B-FP8` | `terminus2` | `4 h 32 m` | `4/4` |
| `9740994` | `Inkling-2-Mini` | `mswea` | `2 h 36 m` | `4/4` |
| `9740995` | `Inkling-2-Mini` | `terminus2` | `2 h 24 m` | `4/4` |
| `9748465` | `Muse-Glimmer-30B-FP8` | `mswea` | `1 h 30 m` | `4/4` |
| `9748466` | `Muse-Glimmer-30B-FP8` | `terminus2` | `1 h 35 m` | `4/4` |

**Pipeline integrity & canaries.** `0/576` lost workspaces, `0` `EnvironmentStartTimeoutError` (`SingularityPrebaked` 100% clean), `7/528` probe-unreadable end states, `43/528` scaling-unreadable end states. Canaries (`hello-yuka`): `41/48` passed (`36/36` across `vanilla`/`plan-first`/`tdd`; all `7/7` failures are the known `maintainer` defensive `n <= 0` ValueError vs `[]` artifact from E50). All `32/32` models/cells on `ratelimit/hardening` reported `heap_live_ratio = 1.05×` (bounded).

**Description-only calibration summary (`scripts/v2_profile.py --experiments tsubame-v2-pilot --out analysis/tsubame-v2-pilot/profile.md`, NO `--statements`):**
- **Three-family capability spread (`n=176` v2 runs/model; zero serving defects on Muse, e.g., spot-checked failed `audit` trial passed `86/87` hidden tests):**
  - `Inkling-2-Mini` (Thinking Machines, looped MoE): `95%` normal endings, **`92.6%` (`163/176`)** strict pass (`89%` brownfield), `0.00` regressions, `0.032` missed, `0.006` dup, `0.063` rewrite, `43k` tokens.
  - `Qwen3.8-27B-FP8` (Alibaba Qwen, dense FP8): `91%` normal endings (`100%` on `terminus2`), **`85.8%` (`151/176`)** strict pass (`84%` brownfield), `0.00` regressions, `0.030` missed, `0.009` dup, `0.065` rewrite, `41k` tokens.
  - `Muse-Glimmer-30B-FP8` (Meta, dense FP8): `82%` normal endings, **`43.8%` (`77/176`)** strict pass (`21%` brownfield), `0.20` overall / `0.36` brownfield regressions, `0.139` missed, `0.040` dup, `0.098` rewrite, `22k` tokens.
- **131k brownfield task calibration (all 6 tasks off-floor; 5/6 off-ceiling):** `cronspec/zones` `0.53` pass (`0.71` finished), `gridcalc/recalc` `0.54` (`0.77` finished, `0.21` superlinear), `gridcalc/restructure` `0.54` (`0.44` finished, `0.19` reg), `jpatch/sequences` `0.67` (`1.00` finished, `0.27` reg), `txnledger/audit` `0.60` (`1.00` finished), `ratelimit/hardening` `1.00` pass (`0.88` spec-implied `O(N²)` rate, `1.05×` heap live ratio).
- **Descriptive factor pattern across all 3 families (`n=528`, nothing tested):** `tdd` lifted mutant kill (`0.14` vs `0.04` vanilla) and `maintainer` lowered `cc_mean` (`5.15` vs `5.40`), while strict pass (`0.73` vs `0.77`), missed (`0.079` vs `0.056`), and spec-implied `O(N²)` (`0.23` vs `0.25`) showed no prompted gain.
- **Design consequence:** Zero code, task, or serving-config changes are required. Seven calibrated confirmatory `node_q=1` scripts (`n=8`, `2,304` trials, `V1`–`V10`, splitting `Qwen × terminus2` into two 2-strategy scripts for walltime margin; `17.70 pt` deposit, `~13.2 pt` expected settled out of `121.48 pt` balance) are staged in `build/qsub/tsubame-v2/` on TSUBAME awaiting explicit user `"OK"` before `qsub`. Pilot runs remain permanently excluded from confirmatory `tsubame-v2`.

<a id="e56-readout"></a>

### E56 read-out, 2026-12-13 — organic two-generation TDD maintenance amortization (`prg-organic-amortization`)

**Completion and byte-identical verification.** All `18` paired E55 `jpatch/apply` blocks (`36` Harbor jobs, `72` 3-step `diff → merge → sequences` Terminus-2 vanilla continuations = `216` maintenance steps, `0` missing outcomes, `0` lost workspaces) finished cleanly on `prg` (`2026-12-14 03:41 JST`) with zero interim outcome reads and were synced locally (`jobs/prg-organic-amortization-b*`). The unmodified locked readout script `scripts/organic_amortization_readout.py` (`sha256:a6e7b72d5fceb583c2b6d3002d924e54a7bacb5db5216be88cf86fca72df4f8b`) was executed twice independently (`analysis/prg-organic-amortization` and scratch verification), producing **100% byte-identical** outputs:
- `trials.csv`: `sha256:ac9aa3772cde0cf43a954aa2b596c4edd046495e863c5b207886dee57f61ea49`
- `blocks.csv`: `sha256:c16c66b9865bb36a0b26fbef322df3668c7fb2a7c2625aa94552cf525d235112`
- `summary.json`: `sha256:aeeb348a1f0931fa4fa79cb89f6ef7cdb901c3fcdd011fac1bb953b04891e8cc`
- `report.md`: `sha256:aaeebd15a85b708d91cc1cae48354755e6808cccf4fd0969ace4aa0f8e7c33b3`

**Pre-registered confirmatory family (`18/18` complete blocks, `any_missing = False`; Holm `α = 0.05` across 3 two-sided paired within-block sign-flip permutation tests, `20,000` draws, seed `20261212`):**

| Statement | TDD-origin mean | Vanilla-origin mean | Diff (TDD − Vanilla) | Raw p | Holm p | Holds (0.05) |
|---|---:|---:|---:|---:|---:|---|
| A1. Lower earlier-suite regression (`any_regression`) | `0.4444` | `0.3611` | `+0.0833` | `0.669417` | `1.0` | **False** |
| A2. Lower behaviours missed at `sequences` (`missed_end`) | `0.1889` | `0.1741` | `+0.0148` | `0.560822` | `1.0` | **False** |
| A3. Higher surviving mutant kill at `sequences` (`mutant_kill_end`) | **`0.2333`** | **`0.0704`** | **`+0.1630`** | `0.001150` | **`0.003450`** | **True** |

**Descriptive lifecycle metrics & per-step mechanism (not confirmatory):**
- **Lifecycle pass & endings (`212/216 = 98.1%` normal endings):** `all_pass` (all 3 steps pass strictly) was `0.500` (`18/36`) TDD-origin vs `0.611` (`22/36`) vanilla-origin (diff `−0.111`, 95% bootstrap CI `[-0.361, +0.167]`); `rewrite_diff` was `0.003` vs `0.003`; step endings were `tdd = {'finished': 107, 'budget': 1}` and `vanilla = {'finished': 105, 'budget': 2, 'gave up': 1}`.
- **Why one-shot front-loaded TDD persisted (`A3` holds) without cutting multi-step regressions (`A1` null):** Breaking down `regression_pass_frac < 1.0` by step shows `0/36` vs `0/36` (`0.0%`) regressions at `diff` (where step-1 `apply` tests directly protect), `5/36` (`13.9%`) vs `1/36` (`2.8%`) at `merge`, and `15/36` (`41.7%`) vs `13/36` (`36.1%`) at `sequences`. Paired with **E51**, this resolves the amortization boundary: strong inherited suites *covering the active feature surface* causally cut regressions by `90%` (`E51` S1: `10/48 → 1/48`, Holm `p = 0.0205`), and organic step-1 TDD suites survive three unprompted vanilla maintenance steps with `3.3×` stronger mutant detection (`A3`: `0.233` vs `0.070`, Holm `p = 0.00345`, 7th independent replication), yet **one-shot front-loaded TDD does not self-sustain** because unprompted vanilla maintainers fail to extend tests to newly added `diff`/`merge` features (`E51` S3: `p = 0.753`), leaving later steps unprotected. Scope is `prg` (`27B NVFP4`, `65,536` context, `Terminus-2`); never pooled with TSUBAME.

<a id="e57"></a>

## E57 · Benchmark v2 3-family confirmatory matrix on TSUBAME (`tsubame-v2`, `n=8`)

**Registered & launched on 2026-12-14 (`18:01 JST` / `09:01 UTC`, with explicit user `"OK"` and live TSUBAME AI-agent policy verification `Last-Modified: Fri, 11 Dec 2026 05:10:19 GMT`, unchanged).** Evaluates all three independent open-weight model families on `1×H100` (`node_q=1`, `TP=1`, `131,072` context, `8,192` thinking-token budget, `vLLM v0.35.0`, `SingularityPrebaked`) across all `11` Benchmark v2 tasks (`5` greenfield + `6` frozen-reference brownfield) + `hello-yuka` canary × `2` scaffolds (`mswea`, `terminus2`) × `4` strategies (`vanilla`, `plan-first`, `tdd`, `maintainer`) at `n = 8` (`24` cells, `2,304` total trials = `2,112` v2 trials + `192` canaries).

- **Locked artifacts (pre-launch SHA-256):**
  - `configs/experiments/tsubame-v2.yaml`: `sha256:e8af196af48bb1ec98c74ac76749fb3c83c2753f0092fb233696f131bb8f04fc`
  - `configs/experiments/tsubame-v2-statements.json` (`V1`–`V10`, Holm `0.05` over 8 difference/omnibus tests + Bonferroni `0.05` over 2 equivalence tests `V7` `±0.10`, `V8` `±0.05`): `sha256:f5419131de48c3e1a417fcf0d1fb95b9d310868316c35fb0edbfe8f879edbcba`
  - `scripts/v2_profile.py`: `sha256:4ab7f956a5c52cb1301c9cd86a8b7157dc0093a69a0d1093548b6e999d97ebb5`
- **Submitted `node_q=1` jobs (serial `qsub -g tga-aca-bench`, default `-p -5`, `3 s` spacing, `17.70 pt` deposit, `103.78 pt` remaining balance, `$HOME` `103 / 125 GB`, `CLEAN_JOBS` pre-check):**

| Job ID | Script (`build/qsub/tsubame-v2/...`) | Model family | Scaffold / Cells | `h_rt` | Deposit |
|---|---|---|---|---:|---:|
| `9807564` | `tsubame-v2__qwen3.8-27b-fp8-rmed__mswea.sh` | `Qwen3.8-27B-FP8` | `mswea` (all 4) | `16:00:00` | `3.20 pt` |
| `9807565` | `tsubame-v2__qwen3.8-27b-fp8-rmed__terminus2_a.sh` | `Qwen3.8-27B-FP8` | `terminus2` (`vanilla`, `plan-first`) | `12:30:00` | `2.50 pt` |
| `9807566` | `tsubame-v2__qwen3.8-27b-fp8-rmed__terminus2_b.sh` | `Qwen3.8-27B-FP8` | `terminus2` (`tdd`, `maintainer`) | `13:00:00` | `2.60 pt` |
| `9807567` | `tsubame-v2__inkling-2-mini__mswea.sh` | `Inkling-2-Mini` | `mswea` (all 4) | `14:30:00` | `2.90 pt` |
| `9807569` | `tsubame-v2__inkling-2-mini__terminus2.sh` | `Inkling-2-Mini` | `terminus2` (all 4) | `14:00:00` | `2.80 pt` |
| `9807572` | `tsubame-v2__muse-glimmer-30b-fp8__mswea.sh` | `Muse-Glimmer-30B-FP8` | `mswea` (all 4) | `09:00:00` | `1.80 pt` |
| `9807573` | `tsubame-v2__muse-glimmer-30b-fp8__terminus2.sh` | `Muse-Glimmer-30B-FP8` | `terminus2` (all 4) | `09:30:00` | `1.90 pt` |

- **Blinding, non-pooling, & in-flight immutability:** Strictly blinded until all `7` jobs (`24/24` cells, `2,304` trials) finish `rc=0`. Never pooled with `tsubame-v2-pilot` (`n=2` calibration) or `prg` (`NVFP4`, 65k). Do **not** sync `src/`, `tasks/`, or `configs/serving/` to TSUBAME while any job is queued or running.


<a id="e57-readout"></a>

### E57 read-out, 2026-12-17 — 3-family confirmatory Benchmark v2 matrix (`tsubame-v2`, `n=8`)

**Completion, resume job, walltimes, and points.** Five of the original seven `node_q=1` jobs (`9807564`, `9807567`, `9807569`, `9807572`, `9807573`) completed all `20/20` cells `rc=0` directly; `9807565` and `9807566` (`Qwen3.8-27B-FP8 × terminus2`) finished `plan-first` (`96/96` `rc=0`) and hit `h_rt` with `20` trials left (`vanilla` `90/96`, `tdd` `86/96`, `maintainer` `92/96`; `0` `CancelledError` or `EnvironmentStartTimeoutError` among all `268` completed trials). After explicit user `"OK"` (`2026-12-16`), resume job **`9833529`** (`build/qsub/tsubame-v2/tsubame-v2__qwen3.8-27b-fp8-rmed__terminus2_resume.sh`, `node_q=1`, `h_rt=03:30:00`, using `resume_prepare.py` dry-run-verified against Harbor 0.25 `Job.create` + `JobLock.__eq__`) ran on `r22n1` (`2026-12-17 07:04:19–08:46:04 JST`, `1 h 41 m 45 s`, `0.39 pt` settled) and completed all three remaining cells `rc=0` (`maintainer` `07:53:33 JST`, `vanilla` `08:34:14 JST`, `tdd` `08:45:50 JST`).

| Job ID | Node | Model family | Scaffold / Cells | Walltime | Status |
|---|---|---|---|---:|---|
| `9807564` | `r17n4` | `Qwen3.8-27B-FP8` | `mswea` (all 4) | `12 h 02 m 32 s` | `4/4` `rc=0` (`384/384`) |
| `9807565` | `r15n1` | `Qwen3.8-27B-FP8` | `terminus2` (`vanilla`, `plan-first`) | `12:30:00` (`h_rt`) | `plan-first` `96/96`, `vanilla` `90/96` |
| `9807566` | `r17n5` | `Qwen3.8-27B-FP8` | `terminus2` (`tdd`, `maintainer`) | `13:00:00` (`h_rt`) | `tdd` `86/96`, `maintainer` `92/96` |
| `9807567` | `r19n3` | `Inkling-2-Mini` | `mswea` (all 4) | `10 h 12 m 36 s` | `4/4` `rc=0` (`384/384`) |
| `9807569` | `r20n9` | `Inkling-2-Mini` | `terminus2` (all 4) | `9 h 19 m 26 s` | `4/4` `rc=0` (`384/384`) |
| `9807572` | `r11n8` | `Muse-Glimmer-30B-FP8` | `mswea` (all 4) | `6 h 09 m 53 s` | `4/4` `rc=0` (`384/384`) |
| `9807573` | `r8n10` | `Muse-Glimmer-30B-FP8` | `terminus2` (all 4) | `6 h 22 m 12 s` | `4/4` `rc=0` (`384/384`) |
| `9833529` | `r22n1` | `Qwen3.8-27B-FP8` | `terminus2` resume (`20` trials) | `1 h 41 m 45 s` | `3/3` `rc=0` (`96/96` each) |

All **`24/24` cells** and **`2,304/2,304` trials** (`2,112` Benchmark v2 trials + `192` `hello-yuka` canaries) completed and were synced locally via `rsync -az` (`jobs/tsubame-v2__*`, `0` mismatches). Total settled cost across all 8 jobs: **`14.78 pt`** (`14.39 pt` original 7 jobs + `0.39 pt` resume job `9833529`), leaving **`106.70 pt` balance** (`0.00 pt` deposit, `qstat` empty, `$HOME` `105 / 125 GB`).

**Locked inputs & byte-identical verification.** Unmodified pre-launch SHA-256 digests matched exactly before readout:
- `configs/experiments/tsubame-v2.yaml`: `sha256:e8af196af48bb1ec98c74ac76749fb3c83c2753f0092fb233696f131bb8f04fc`
- `configs/experiments/tsubame-v2-statements.json`: `sha256:f5419131de48c3e1a417fcf0d1fb95b9d310868316c35fb0edbfe8f879edbcba`
- `scripts/v2_profile.py`: `sha256:4ab7f956a5c52cb1301c9cd86a8b7157dc0093a69a0d1093548b6e999d97ebb5`

Executing `uv run python scripts/v2_profile.py --experiments tsubame-v2 --statements configs/experiments/tsubame-v2-statements.json --out analysis/tsubame-v2/profile.md` (`4 h 30 m`, `max_workers=2`) and re-running from `--rows analysis/tsubame-v2/profile.csv` into scratch produced **100% byte-identical** outputs:
- `analysis/tsubame-v2/profile.csv` (`2,112` v2 rows): `sha256:72b964e285f24e3227279ab9bf3dad4ca0b1845a7d7fc66b82e69cacdf2a192f`
- `analysis/tsubame-v2/profile.md`: `sha256:6fb8bdc41d0cbe4dfc18b91cecdb3f33f3195a7911893259e7fd5f7dce61b5c3`
- `analysis/tsubame-v2/summary.json` (`scripts/e57_diagnostics.py`, `528` pairs + integrity + multitrait; full double-run verified byte-identical prior to canary-log label refresh, refreshed byte-identical): `sha256:55c601e431efe4cde424d39be2e7f4d8b866c9eb06b89a91b09283512641c6f4`

**Pipeline integrity & canaries (`2,304` trials).** **`0` trial-level exceptions**, **`0` `EnvironmentStartTimeoutError`** (`SingularityPrebaked` 100% clean). Across the `2,112` v2 trials: **`1` lost workspace** (`txnledger__from-persistence__ref__hwkeMhu` in `mswea × qwen3.8-27b-fp8-rmed × tdd`), `10` missing strict verifier rewards (`7` `VerifierTimeoutError`, `3` `MemoryLimitExceededError`), `9` probe-unreadable end states (counted as missing every behaviour), and `143` scaling-probe-unreadable end states (omitted from `work`/`superlinear`); additional step-level exceptions were `19` `NonZeroAgentExitCodeError` and `6` `StepTokenBudgetExceeded`. Canaries (`192` `hello-yuka` trials): **`162/192` passed** — **`144/144 (100.0%)`** across `vanilla` (`48/48`), `plan-first` (`48/48`), and `tdd` (`48/48`); `18/48` in `maintainer` (`30/30` failures confirmed as the known E50 defensive `n <= 0` `ValueError` guard in `pytest.log`).

**Pre-registered confirmatory family (`V1`–`V10`; Holm `α = 0.05` over 8 difference/omnibus permutation tests [`20,000` draws, seed `20261123`] + Bonferroni `α = 0.05` [`95.0%` bootstrap CI, `10,000` draws, seed `20261202`] over 2 TOST equivalence tests):**

| Statement | Kind | Layer (Suite) | Groups | Runs | Estimate / Stat | Raw p | Holm p or 95.0% TOST CI | Margin | Holds |
|---|---|---|---|---:|---:|---:|---:|---:|---|
| **V1.** TDD > vanilla mutant detection | diff (`+`) | `tests` (both) | `tdd / vanilla` | `1,054` | **`+0.1218`** | `0.000050` | **`0.000400`** | – | **yes** |
| **V2.** Maintainer < vanilla complexity | diff (`-`) | `cc_mean` (both) | `maintainer / vanilla` | `1,055` | **`-0.3438`** | `0.000050` | **`0.000400`** | – | **yes** |
| **V3.** Model families differ on strict pass | omnibus | `strict` (brown.) | 3 models | `1,143` | **`+99.8110`** | `0.000050` | **`0.000400`** | – | **yes** |
| **V4.** Model families differ on missed | omnibus | `missed` (brown.) | 3 models | `1,149` | **`+3.8072`** | `0.000050` | **`0.000400`** | – | **yes** |
| **V5.** Strategies differ on missed | omnibus | `missed` (brown.) | 4 strategies | `1,149` | **`+0.0880`** | `0.009950` | **`0.029849`** | – | **yes** |
| **V6.** Scaffolds differ on output tokens | diff | `tokens_k` (both) | `mswea / terminus2` | `2,112` | **`-3.8174`** | `0.000050` | **`0.000400`** | – | **yes** |
| **V7.** TDD ≡ best-of-2 vanilla strict pass | equiv | `strict` (brown.) | `tdd / best-of-2` | `431` (`36` strata) | **`-0.0243`** | – | **`[-0.0764, +0.0278]`** | `±0.10` | **yes** |
| **V8.** TDD ≡ vanilla behaviours missed | equiv | `missed` (brown.) | `tdd / vanilla` | `575` (`36` strata) | **`-0.0109`** | – | **`[-0.0269, +0.0043]`** | `±0.05` | **yes** |
| **V9.** Cross-test bo2 TDD > bo2 vanilla strict | diff (`+`) | `strict` (brown.) | `tdd-bo2-ct / bo2` | `288` | `+0.0139` | `0.834308` | `1.000000` | – | **no** |
| **V10.** Cross-test bo2 TDD < bo2 vanilla missed | diff (`-`) | `missed` (brown.) | `tdd-bo2-ct / bo2` | `288` | `-0.0067` | `0.570671` | `1.000000` | – | **no** |

**8/10 pre-registered statements hold (`V1`–`V8`); `V9` and `V10` do not hold.**

**Descriptive multi-family & mechanistic diagnostics (not confirmatory; never pooled with `tsubame-v2-pilot` or `prg`):**
1. **Three-family quality profile (task-weighted means, `n = 704` runs/model; [full tables](../../analysis/tsubame-v2/profile.md)):**
   - `Inkling-2-Mini` (Thinking Machines, looped MoE): `0.91` overall / `0.87` brownfield strict pass (`0.01` brownfield reg.), `0.024` overall / `0.019` brownfield missed, `0.10` mutant kill, `5.09` CC, `0.064` rewrite, `43k` tokens.
   - `Qwen3.8-27B-FP8` (Alibaba Qwen, dense FP8): `0.85` overall / `0.80` brownfield strict pass (`0.03` brownfield reg.), `0.037` overall / `0.031` brownfield missed, `0.12` mutant kill, `4.76` CC, `0.066` rewrite, `41k` tokens.
   - `Muse-Glimmer-30B-FP8` (Meta/RedHat, dense FP8): `0.45` overall / `0.21` brownfield strict pass (`0.28` brownfield reg.), `0.123` overall / `0.146` brownfield missed, `0.02` mutant kill, `6.17` CC, `0.094` rewrite, `23k` tokens.
2. **Factor separation & `V5` nuance (`plan-first` vs `tdd`):** `V1` confirms `tdd > vanilla` mutant detection for the **8th independent pre-registered time** (`0.16` vs `0.04` overall; `0.31` vs `0.09` greenfield; `0.04` vs `0.01` brownfield), and `V2` confirms `maintainer < vanilla` cyclomatic complexity across all 3 families (`5.08` vs `5.42`, while raising brownfield `Rewrite share` `0.070 → 0.087`). On brownfield `missed`, `V5` (`SS = 0.0880`, Holm `p = 0.0298`) is **`43.3×` smaller** than the `Model` omnibus `V4` (`SS = 3.8072`), driven specifically by **`plan-first`** achieving the lowest brownfield `missed` (`0.052` vs `vanilla` `0.076`, `tdd` `0.066`, `maintainer` `0.067`) across all three families (`Inkling` `0.0139` vs `0.0224`; `Qwen` `0.0249` vs `0.0389`; `Muse` `0.1163` vs `0.1680`) along with the highest normal-ending rate (`0.84` vs `0.77`) and strict pass (`0.66` vs `0.62`), whereas **`tdd` and `vanilla` are formally TOST-equivalent within `±0.05` (`V8`)** and **single-run `tdd` is TOST-equivalent to `best-of-2 vanilla` on brownfield strict pass within `±0.10` (`V7`)**.
3. **Why `V9`–`V10` are null — 3-family replication of the brownfield-vs-greenfield cross-test boundary (`528` E57 pairs):**
   - On **brownfield `tdd`** (`144` pairs, `143` with both attempt rewards), zero-shim cross-testing replicated high split accuracy across all three model families (**`12/14 = 85.7%`** zero-shim, **`13/14 = 92.9%`** assertion-only: `Inkling` `5/5`, `Muse` `2/2`, `Qwen` `5/7` ZS / `6/7` AO; valid splits `25`: `Catch 16/25 = 64.0%`, `FA-f 1/25 = 4.0%`, `FA-e 1/25 = 4.0%`), recovering static Ruff's anti-selection (`15/31 = 48.4%` split acc; `87/144 = 60.4%` → `93/144 = 64.6%` ZS, `94/144 = 65.3%` AO).
   - On **greenfield `tdd`** (`120` pairs), `Fail→Pass <failure>` false alarms jumped **`9×`** to **`5/14 (35.7%)`** (`Catch 9/14 = 64.3%`, `FA-e 0/14 = 0.0%`), matching E55's `28.6%–40.0%` and pulling cross-testing slightly below static (`105/120 → 104/120`, `7/11 = 63.6%` ZS / `6/10 = 60.0%` AO).
   - Across all `528` E57 pairs, **`28/28 (100.0%)`** of cross-test JUnit `<error>` cases (`14` TDD + `14` vanilla) were `ImportError` (combined with E44+E54+E55: **`154/155 = 99.4%`** across `992` pairs). Yet on brownfield, recovering TDD's static-lint penalty merely lands tied with `best-of-2 vanilla` (`90/144` complete pairs; task-weighted `0.65` vs `0.63`, `V9` `+0.0139`, `p = 0.8343`) because both arms share matched `Oracle@2` (`103/144 = 71.5%` TDD vs `101/144 = 70.1%` vanilla) and `Muse` leaves sparse brownfield suites (`16/48` valid pairs vs `46/48` `Inkling` and `44/48` `Qwen`).
4. **Construct-validity & heap-retention replication (`n = 2,112`):** Within `(model, task)`, SLOC-partialled Spearman correlations across distinct quality families stay **`|ρ_{·SLOC}| ≤ 0.1203`** (`duplication_ratio` vs `work = -0.1203`; tighter than E44's `≤ 0.17`), while convergent `strict` vs `missed` is **`-0.5008`**. On `ratelimit/hardening` (`192/192` trials), `heap_live_ratio` stayed strictly bounded at **`1.0482–1.0506×`** (mean `1.0501×`), while spec-implied `O(N²)` scaling occurred in **`163/192 (84.9%)`** trials (unaffected by strategy: `0.25–0.29` across all 4 strategies on spec-implied tasks).
