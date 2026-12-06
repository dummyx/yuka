# Experiment log, part 5: Benchmark v2, the one-step suites

Period: 2026-12-01 onward. Runs on the Benchmark v2 suites
([design](../design.md#benchmark-v2-architecture-approved-2026-11-29-updated-2026-11-30)): one-step
greenfield tasks and one-step brownfield tasks from a frozen reference snapshot. Whole-chain runs stay
in [part 4](04-strategies-models-quoted-protocol.md).

Part of the [experiment log](README.md); the index there has one row per experiment. Records are
appended and dated; a record is not rewritten after its run has been read.

- [E50](#e50) Benchmark v2 brownfield suite: calibration on prg (`prg-v2-brown`) (running)
- [E51](#e51) Matched hand-off pairs on prg (`prg-q3`) (queued behind E50)
- [E52](#e52) Benchmark v2 greenfield suite: the stored first steps (no new run; finished 2026-12-02)
- [Towards the TSUBAME run of the v2 suites](#v2-tsubame-prep) (notes, 2026-12-02; no experiment yet)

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
