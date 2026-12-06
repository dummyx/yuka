# Where things stand (2026-12-05)

A short page for finding one's way: what the benchmark is, how the quality of the code is read, which task
chains exist, what is running now, and where the records are. It describes; the results and their limits are
in the [experiment log](experiments/README.md), and nothing here is a conclusion beyond what a record there
states. Update the date in the title when this page is edited.

## What Yuka is

Yuka benchmarks **ways of using coding agents**: a configuration is a scaffold × a model × a usage strategy
([`design.md`](design.md)). A configuration is judged by the **overall quality of the code it produces**,
read as one profile over several layers, per configuration. The hand-off of one agent's code to another
agent is one candidate measure of that quality among the others, not the goal of the project and not the
only method (the user's wording, 2026-11-18, is quoted in [`design.md`, "Reframing"](design.md#reframing-2026-11-18);
the direction checks of 2026-11-23 are recorded in
[E42](experiments/04-strategies-models-quoted-protocol.md#e42) and
[E44](experiments/04-strategies-models-quoted-protocol.md#e44)).

| axis | in use in the records |
|---|---|
| scaffold | mini-swe-agent (`mswea`), Terminus-2 (`terminus2`) |
| model | Qwen3.8-27B (FP8 on TSUBAME, an NVFP4 build on prg); Qwen3.6-35B-A3B (TSUBAME, since [E20](experiments/02-budgeted-handoff-matrices.md#e20)); prepared for Benchmark v2 on TSUBAME `node_q` (`configs/tsubame/models/`): `thinkingmachines/Inkling-2-Mini` (2026-11-20, Apache-2.0) and `RedHatAI/Muse-Glimmer-30B-FP8-block` / `meta-models/Muse-Glimmer-30B` (2026-08-10, Apache-2.0); Qwen3.5-9B (TSUBAME in the first runs, prg since [E22](experiments/02-budgeted-handoff-matrices.md#e22)); Qwen3.5-4B and Qwen3.8-Flash-Next only in the first runs ([E04](experiments/01-first-runs.md#e04), [E05](experiments/01-first-runs.md#e05); Flash-Next is parked, see [the cluster guide](tsubame.md#storage)) |
| strategy | `vanilla`, `plan-first`, `tdd`, `maintainer` (+ unprivileged `best-of-2 vanilla` baseline, `Q5`) |

## The quality layers

The layers the current matrix read-out (`scripts/matrix_profile.py`, described in
[E42](experiments/04-strategies-models-quoted-protocol.md#e42) and
[E44](experiments/04-strategies-models-quoted-protocol.md#e44)) puts
side by side for each configuration, at the end of a chain:

| layer | how it is read | where it was introduced or checked |
|---|---|---|
| Hidden-suite pass | the hidden tests of each step; the reward is strict (the step's tests and all earlier ones) | [`design.md`](design.md#task-sets) |
| Stated behaviours missed | probe suites: checks derived from the sentences of a step's instruction that the hidden suite does not make (`scripts/probes/`, `scripts/probe_steps.py`) | [E27](experiments/03-writer-size-and-quality-measures.md#e27), [E29](experiments/03-writer-size-and-quality-measures.md#e29), [E33](experiments/03-writer-size-and-quality-measures.md#e33), [E43](experiments/04-strategies-models-quoted-protocol.md#e43), [E45](experiments/04-strategies-models-quoted-protocol.md#e45), [E46](experiments/04-strategies-models-quoted-protocol.md#e46) |
| Tests the run leaves | the run's own tests, scored by the share of seeded defects (mutants of the reference) they detect (`scripts/tests_left.py`, `scripts/seeded/`) | [E28](experiments/03-writer-size-and-quality-measures.md#e28), [E31](experiments/03-writer-size-and-quality-measures.md#e31), [E34](experiments/04-strategies-models-quoted-protocol.md#e34), [E36](experiments/04-strategies-models-quoted-protocol.md#e36), [E37](experiments/04-strategies-models-quoted-protocol.md#e37), [E38](experiments/04-strategies-models-quoted-protocol.md#e38), [E40](experiments/04-strategies-models-quoted-protocol.md#e40) |
| Algorithmic scaling | Python 3.12 PEP 669 VM bytecode ratio `I(5N)/I(N)` + `tracemalloc` peak-heap ratio `M(5N)/M(N)` (`scripts/perf_probe.py`, `ICC = 1.000`), separating spec-implied `O(N²)` defects from unprompted scalability | [`research/performance-metrics-survey-2026-11.md`](research/performance-metrics-survey-2026-11.md), [`analysis/q2-validity-audit/report.md`](../analysis/q2-validity-audit/report.md) |
| Static profile | size against the reference, complexity, duplication, documentation and the other `code_*` columns of `yuka analyze` | [`design.md`](design.md#analysis-outputs-yuka-analyze); read in [E25](experiments/03-writer-size-and-quality-measures.md#e25), [E27](experiments/03-writer-size-and-quality-measures.md#e27), [E28](experiments/03-writer-size-and-quality-measures.md#e28), [E31](experiments/03-writer-size-and-quality-measures.md#e31) |
| Cost and endings | output tokens, and what ended each step (finished, budget, gave up, clock) | [E09](experiments/02-budgeted-handoff-matrices.md#e09), [E11](experiments/02-budgeted-handoff-matrices.md#e11), [E41](experiments/04-strategies-models-quoted-protocol.md#e41) |

The hand-off as a measure (`yuka handoff compile`, [`design.md`](design.md#hand-off-protocol-one-of-the-measures)):
its records are [E03](experiments/01-first-runs.md#e03), [E08](experiments/01-first-runs.md#e08),
[E09](experiments/02-budgeted-handoff-matrices.md#e09),
[E12](experiments/02-budgeted-handoff-matrices.md#e12),
[E14](experiments/02-budgeted-handoff-matrices.md#e14),
[E16](experiments/02-budgeted-handoff-matrices.md#e16),
[E18](experiments/02-budgeted-handoff-matrices.md#e18),
[E19](experiments/02-budgeted-handoff-matrices.md#e19),
[E21](experiments/02-budgeted-handoff-matrices.md#e21) to
[E26](experiments/03-writer-size-and-quality-measures.md#e26),
[E30](experiments/03-writer-size-and-quality-measures.md#e30) to
[E32](experiments/03-writer-size-and-quality-measures.md#e32),
[E35](experiments/04-strategies-models-quoted-protocol.md#e35) and
[E39](experiments/04-strategies-models-quoted-protocol.md#e39). What those records say about its
read-outs (the pass rate after a
hand-off, the lines rewritten, what a successor repairs) is in the sections themselves; the comparison of the
measures with each other is [E27](experiments/03-writer-size-and-quality-measures.md#e27) and
[E31](experiments/03-writer-size-and-quality-measures.md#e31).

Proposals for the measure set and for the hand-off (Q1 to Q6 and H1 to H7 in
[`design.md`](design.md#proposed-method-changes-2026-11-18)) led to the **Benchmark v2 architecture approved on
2026-11-29 and updated on 2026-11-30** ([`design.md`](design.md#benchmark-v2-architecture-approved-2026-11-29-updated-2026-11-30)):
controlled 11-task 1-step greenfield (`tasks/v2-greenfield/`, 5 tasks) + frozen-reference brownfield
(`tasks/v2-brownfield/`, 6 tasks; built and verified by `scripts/build_v2_suite.py`) as the primary benchmark
(`n = 8–10`, TOST bounds) with whole chains kept as the sequential-compounding anchor; three open-weight model
families on TSUBAME `node_q=1` (`TP=1`) (`Qwen`, `thinkingmachines/Inkling-2-Mini`, and `Muse-Glimmer-30B`);
an unprivileged `best-of-2 vanilla` baseline (`Q5`); deterministic PEP 669 + `tracemalloc` algorithmic scaling
(`scripts/perf_probe.py`); and the offline construct-validity audit (`Q2`, `analysis/q2-validity-audit/report.md`)
plus controlled minimal-pair `Q3` hand-offs.

## Chains

Five chains, 17 steps. Every chain has a probe suite up to its last step and seeded defects that the suite
was validated on (as of 2026-11-24, [E46](experiments/04-strategies-models-quoted-protocol.md#e46)).

| chain | steps | probe suite (`scripts/probes/`) | seeded defects: validation of the suite | reference notes | records |
|---|---|---|---|---|---|
| `ratelimit` | `bucket`, `keyed`, `hardening` | `probe_ratelimit_bucket.py`; `probe_ratelimit_later.py` (`keyed` 145 checks, `hardening` 71 more) | with txnledger: 838 one-change mutants over six steps, 51 read as defects among those the hidden suites pass; the suites caught 33 (ratelimit 14 of 32), 51 after three added checks | – | [E27](experiments/03-writer-size-and-quality-measures.md#e27), [E29](experiments/03-writer-size-and-quality-measures.md#e29), [E31](experiments/03-writer-size-and-quality-measures.md#e31) |
| `txnledger` | `core`, `currency`, `persistence`, `audit` | `probe_txnledger_core.py`; `probe_txnledger_later.py` (`currency` 160, `persistence` 106 more); `probe_txnledger_audit.py` (56 checks; 437 in 45 groups at `audit`) | as above (txnledger 19 of 19); `audit`: 293 changes, 14 real defects, 14 detected | `history(limit=0)` is wrong in the reference on purpose until `persistence`; `audit` (appended 2026-11-15) was found too easy as a hand-off step | [E19](experiments/02-budgeted-handoff-matrices.md#e19), [E27](experiments/03-writer-size-and-quality-measures.md#e27), [E29](experiments/03-writer-size-and-quality-measures.md#e29), [E31](experiments/03-writer-size-and-quality-measures.md#e31), [E46](experiments/04-strategies-models-quoted-protocol.md#e46) |
| `jpatch` | `apply`, `diff`, `merge`, `sequences` | `probe_jpatch.py` (147 checks in 30 behaviour groups) | 1316 mutants, 60 defects, 60 detected after closing three holes (first draft 45 of 51) | three defects of the reference repaired 2026-11-23; `sequences` appended 2026-11-16 | [E21](experiments/02-budgeted-handoff-matrices.md#e21), [E23](experiments/02-budgeted-handoff-matrices.md#e23), [E35](experiments/04-strategies-models-quoted-protocol.md#e35), [E43](experiments/04-strategies-models-quoted-protocol.md#e43) |
| `gridcalc` | `formulas`, `recalc`, `restructure` | `probe_gridcalc.py` (294 / 341 / 433 checks) | 1,517 mutants, 52 defects, 52 detected after three additions (first version 43) | `=SUM(` and `=FOO(1,` raise `IndexError` in the reference; left as it is | [E15](experiments/02-budgeted-handoff-matrices.md#e15) to [E18](experiments/02-budgeted-handoff-matrices.md#e18), [E33](experiments/03-writer-size-and-quality-measures.md#e33), [E34](experiments/04-strategies-models-quoted-protocol.md#e34) |
| `cronspec` | `parse`, `schedule`, `zones` | `probe_cronspec.py` (283 checks in 39 behaviour groups) | 688 seeded changes, 28 defects, 28 detected after closing four holes (first draft 20 of 27) | `zones` equality defect repaired 2026-11-24, **on the laptop and prg; not yet on TSUBAME** | [E45](experiments/04-strategies-models-quoted-protocol.md#e45) |

The chains themselves are described in `tasks/chains/<chain>/README.md`; `tasks/first-steps/gridcalc` is
gridcalc's first step alone ([E36](experiments/04-strategies-models-quoted-protocol.md#e36)).

## Protocol in force

- **Budgeted regime** (TSUBAME, since 2026-11-10,
  [E09](experiments/02-budgeted-handoff-matrices.md#e09)): reasoning effort `medium`, 8,192 thinking
  tokens
  per reply, reply cap 16,384, a step ends at 150,000 output tokens or 60 calls, the 7200 s clock is a
  backstop. prg has no thinking budget and serves a 65,536-token context.
- **Earlier requests quoted** (since 2026-11-19, [E32,
  decision](experiments/03-writer-size-and-quality-measures.md#e32-decision)): a later step of a chain
  and the first step after a hand-off end with the earlier requests, quoted for reference. Results with and
  without quotes are not pooled.
- **Statements before runs**: a run's statements and their tests are written down before any result is read
  (in the config header and in the record); what is found by looking at the data is reported as description.
- **Points**: no `qsub` without the user's explicit OK for that submission, and a CPU rehearsal before GPU
  runs ([cluster guide](tsubame.md#rules-for-spending-points-agreed-2026-10-31)).

## Current experiments and compute use

On 2026-12-05 the user transferred TSUBAME scheduler ownership to the session running the E50 and E51
analyses. This session serializes scheduler calls for the account.

| what | where | state (dated in each row) | record |
|---|---|---|---|
| Two-model strategy matrix (E44) | TSUBAME | The 27B model finished all 160 chains. The 35B-A3B model has 41 chains and 10 canaries left. On 2026-12-05 at 12:26 JST, the approved resume jobs 9689599 (4 h) and 9689600 (7 h) were queued on one `node_q` each. The ledger showed 2.20 pt on deposit and 124.03 pt remaining. Outcomes stay blinded until the matrix is complete. | [E44 submission](experiments/04-strategies-models-quoted-protocol.md#e44-resubmission-dec-05) |
| Benchmark v2 brownfield calibration (E50) | prg | Analysis completed 2026-12-05. Of six tasks, three met the normal-ending gate. Strict pass reached the ceiling on hardening and sequences. Ledger audit passed 23/32, including 8/16 for Terminus-2. | [E50 calibration](experiments/05-benchmark-v2.md#e50-readout) |
| Matched hand-off pairs (E51) | prg | Analysis completed 2026-12-05. On six selected jpatch bases, strong inherited tests reduced regressions from 10/48 to 1/48. Duplicated ledger code drew more rewriting than its size control (35.2% vs 15.1%). Both differences survived Holm correction. | [E51 results](experiments/05-benchmark-v2.md#e51-readout) |
| Fixed-capacity retention replay (E53) | laptop, PRG snapshots | Completed 2026-12-05. The repaired and leaking references separated on both repeats. All 32 hardening snapshots stayed under 1.03× peak heap across a fivefold increase in expired bursts. | [E53](experiments/05-benchmark-v2.md#e53) |
| Two-attempt TDD versus two-attempt vanilla (E54) | prg | Started 2026-12-05 at 12:34 JST. 80 temporal blocks, 320 fresh Terminus-2 attempts on txnledger audit. The primary endpoint is strict correctness after selection using only observable signals. | [E54 registration](experiments/05-benchmark-v2.md#e54) |

On 2026-12-05 at 12:40 JST, TSUBAME still listed both E44 jobs as queued. At 12:42 JST,
PRG had created both attempts of E54's first arm and the RTX 5090 sampled at 100% utilization.

Until E44's `35B-A3B` `node_q` jobs finish (replacing `node_h` job 9542393, cancelled on 2026-11-29 after 128 h
`qw`), nothing in `src/`, `tasks/` or `configs/serving/` is synced to TSUBAME
([E44](experiments/04-strategies-models-quoted-protocol.md#e44)); the repaired cronspec reference (already on prg),
the Benchmark v2 suite (`tasks/v2-greenfield/`, `tasks/v2-brownfield/`), and the Inkling/Muse serving additions are
synced to TSUBAME after E44 finishes ([E45](experiments/04-strategies-models-quoted-protocol.md#e45)).

Earlier offline read-out (2026-12-02): the greenfield half of the v2 calibration from stored first steps, no new
run ([E52](experiments/05-benchmark-v2.md#e52), `analysis/v2-green-stored/report.md`; description only). For the
27B on TSUBAME three of the five greenfield tasks are at the hidden-suite ceiling (`bucket`, `core`, `parse`:
24/24 each; `apply` 21/24; `formulas` 43/72) and miss almost no stated behaviour, and the 35B-A3B is at the floor
on `formulas` (0/23). The tests layer has 3 and 2 mutants on `bucket` and `core`. The scaling probe does not work
as a layer on these tasks: it does not vary on three, the reference itself is read as superlinear on `core`, and
on `formulas` it reads 28 of 72 end states (the others stop on `RecursionError`, 27 of them passing the hidden
suite). The same day the two new model families were re-checked against their model cards, chat templates and
vLLM recipes: Muse-Glimmer's template reads `reasoning_strength`, so the `reasoning_effort` the two Muse files
set would have been ignored; corrected, nothing had run with it
(`configs/tsubame/models/README.md`). Sizing of the TSUBAME run of the v2 suites from stored step times: about
7.5 pt a model at eight repeats ([notes](experiments/05-benchmark-v2.md#v2-tsubame-prep)).

Earlier offline audit (2026-11-29/30): the **`Q2 + Q5` construct-validity, PEP 669 scaling, and `best-of-2 vanilla`
audit** over `424` completed whole-chain profiles (`395` importable for runtime scaling) and `762` derived step-0
hand-off runs (`scripts/perf_probe.py`, `scripts/q2_validity_audit.py`, `analysis/q2-validity-audit/report.md`,
excluding unread `tsubame-matrix-quote`). Hand-off strict pass on passing code has zero repeatability (`ICC = -0.04`,
run-1 vs run-2 `ρ = -0.07`), whereas `Rewrite share` repeats across runs (`ICC = +0.78`, `ρ = +0.76`), scaffolds
(`ρ = +0.77`, `n = 218`), and model sizes (`ρ = +0.82`) and tracks inherited function length even with SLOC
partialled out (`ρ_{·sloc} = +0.82`). Across all surviving layers (`missed`, `tests`, `perf_ins`, and static
structure), SLOC-partialled correlations satisfy `|ρ_{·sloc}| <= 0.13` (`perf_ins` vs `cc_mean = -0.00`, vs
`tests = -0.06`); Strategy explains `67.2%` of `tests` variance (`tdd`) and `35.5%` of `cc_mean` (`maintainer`),
Scaffold explains `58.4%` of `tokens` and `36.8%` of `fn_len`, and `78.5–79.9%` of whole-chain `all_pass`,
`missed`, and `perf_log_ins` variance is within-cell cascade noise. Unprivileged `best-of-2 vanilla` (`48` pairs)
beats single-run `vanilla` and matches/beats prompted strategies on `all_pass` (`0.53` vs `0.45–0.50`) and `missed`
(`0.14` vs `0.14–0.17`), while staying at `0.02–0.03` against `tdd`'s `0.33–0.36` on mutant-killing tests and leaving
superlinear `O(N²)` rate unchanged (`0.39` vs `0.38`).

Latest finished GPU run (2026-11-27 15:37): the strategy matrix on prg on cronspec and gridcalc, 64 chain runs
([E49](experiments/04-strategies-models-quoted-protocol.md#e49)). Its one statement holds: tdd's tests
detect more seeded defects than vanilla's (0.16 against 0.02, p < 0.0001; cronspec 0.14 against 0.00,
gridcalc 0.18 against 0.03). 100 of 192 steps ended on prg's 65,536-token context, token budget or
length retries (31/32 at cronspec `zones`, 25/32 at gridcalc `restructure`; every step passed 3/32 and
0/32). Together with rounds 1 to 4, the five-chain prg profile over 256 chain runs is in
`analysis/prg-matrix-quote-5chains/profile.md`.

Before that (2026-11-26 00:16): a fresh sample of the strategy matrix on prg, 96 chain runs
([E48](experiments/04-strategies-models-quoted-protocol.md#e48)). Its three statements hold on the new
rounds alone: tdd's tests detect more seeded defects than vanilla's (0.43 against 0.02), and the scaffolds
differ in chains with every step passed (mini-swe-agent 41/48, Terminus-2 18/48; under vanilla 11/12
against 4/12). Behaviours missed again show no scaffold or strategy difference. As description: two
single hidden tests carry most of the scaffold gap, and the two samples differ in its size. The profile
over all four rounds (24 runs per cell) is in the record.

Before that (2026-11-24 22:56): the strategy matrix under the quoted protocol on prg, 96 chain runs
([E42](experiments/04-strategies-models-quoted-protocol.md#e42)). Of its three statements, tdd's tests
detect more seeded defects than vanilla's holds; the strategies and the scaffolds on behaviours missed are
not shown. No cell is best on every layer.

Before that: a quality profile per configuration over the 168 chain runs that already existed on
TSUBAME, on every layer, as description
([E47](experiments/04-strategies-models-quoted-protocol.md#e47)). While reading it, four runs whose
workspace download had failed turned out to be read as missing every behaviour; the profile script now
leaves such runs out of the two code layers, and the two matrix runs above will report both readings.

Prepared, not run (2026-11-26): a load test of the model server and a once-a-minute GPU log in the
TSUBAME job script ([cluster guide](tsubame.md), "Measuring the load"). The two 27B jobs of E44 kept about
7 of the server's 32 request slots busy; the test measures what more requests at once cost a single
request, to size the concurrency of a later experiment. On the laptop only until E44's `35B-A3B` jobs finish.

## Open points the records name

Each is a sentence some record states as open; none is a finding.

- The repaired cronspec reference is on the laptop and, since 2026-11-24 23:08, on prg; not yet on TSUBAME
  ([E45](experiments/04-strategies-models-quoted-protocol.md#e45)).
- ratelimit `hardening`: "events" is defined only in the `keyed` instruction; whether the `hardening`
  instruction should define it before the step is used as evidence was left to decide
  ([E14](experiments/02-budgeted-handoff-matrices.md#e14), repeated as
  a limit in [E25](experiments/03-writer-size-and-quality-measures.md#e25)).
- Comparisons of hand-offs made before 2026-11-19 "have to be redone under quoting before they are read as
  code-quality differences" ([E35](experiments/04-strategies-models-quoted-protocol.md#e35)).
- Whether the writer's tdd shows after a hand-off stays open for TSUBAME, where the successor's step
  finishes ([E39](experiments/04-strategies-models-quoted-protocol.md#e39)).
- One stored gridcalc workspace makes the probe read-out depend on `PYTHONHASHSEED`; a fixed seed was "not
  changed yet" on 2026-11-20 ([E34](experiments/04-strategies-models-quoted-protocol.md#e34)).
- The run-3 job dirs of `tsubame-strat` were to be moved to `archive/` on the cluster before any strategy
  rerun; on 2026-11-07 that was "still pending" ([E07](experiments/01-first-runs.md#e07),
  [E08](experiments/01-first-runs.md#e08)); not checked since.
- No group disk is allocated, so Qwen3.8-Flash-Next cannot be cached ([cluster guide](tsubame.md#storage)).
- The scaling layer has no superlinear behaviour to read on the greenfield suite, with the probe as built or
  with a workload gridcalc `formulas` covers; scaling statements belong to the brownfield tasks whose
  instruction implies them ([E52](experiments/05-benchmark-v2.md#e52)).
- Six points on the two new model families wait for the free trial job, among them the effort level per model
  and whether the thinking budget is enforced (`configs/tsubame/models/README.md`).
- The proposals in `design.md` *(resolved 2026-11-29/30)*: superseded by the approved
  [`Benchmark v2 architecture`](design.md#benchmark-v2-architecture-approved-2026-11-29-updated-2026-11-30).

Added on 2026-11-24 after a direction review by another session (its points, checked against the records):

- **The "human" row is a model-written reference** (settled by the user on 2026-11-24: a model wrote the
  reference solutions of every chain). `design.md`, `README.md` and the chain READMEs now say
  "reference"; the experiment records keep the word "human" as written, and the terms table of the log
  says how to read it. Yuka has no human-written code, so no run supports a human-against-agent
  statement, and results worded that way in the records (for example "human code 8/8 against agent
  12/20" in the gridcalc pilot) compare a model-written reference with agent code.
- **One author wrote every instrument.** The probe suites, the seeded mutants, the readings of the
  surviving mutants and the repairs of the references all come from the same session. Three of five
  references had defects the suites found (gridcalc, jpatch, cronspec). No chain has a suite or a
  reference from a second author.
- **The statements of the two matrix runs sit on two layers.** All four statements of
  `tsubame-matrix-quote` are on behaviours missed and tests left; hidden pass, the static profile and
  cost are description. What the matrix can show about "overall quality" therefore rests on the probe
  suites and the mutants.
- **Four attempts per cell do not rank configurations.** The config header says only main effects can
  show; a ranking of the sixteen cells needs more attempts or chains.
- **The literature moved after 2026-11-18** *(updated 2026-11-29)*. All 32 `yuka/not-yet-in-docs` items
  from the 2026-11-24 Zotero survey are now integrated into [`related-work.md`](related-work.md) (§1, §2,
  §4 and §4.6), and the novelty statements in §4.4 were checked against them.

## Where things are

| document | holds |
|---|---|
| [`../AGENTS.md`](../AGENTS.md) | mandatory workspace rules (primary-source verification, construct-validity gate, TSUBAME rules) |
| [`experiments/README.md`](experiments/README.md) | the index of all experiments (E01 to E52) and the five log files |
| [`tsubame.md`](tsubame.md) | the cluster guide: scheduler, storage, containers, rules for points, CPU rehearsal, known issues |
| [`design.md`](design.md) | architecture, task format, metric definitions, the reframing of 2026-11-18, Benchmark v2 architecture (2026-11-29/30) |
| [`related-work.md`](related-work.md) | the literature, updated 2026-11-30 |
| [`research/performance-metrics-survey-2026-11.md`](research/performance-metrics-survey-2026-11.md) | literature and construct-validity survey on runtime performance vs PEP 669 asymptotic scaling (2026-11-30) |
| [`analysis/q2-validity-audit/report.md`](../analysis/q2-validity-audit/report.md) | offline `Q2` construct-validity + PEP 669 scaling + `Q5` `best-of-2 vanilla` audit (2026-11-29/30) |
| [`ideas.md`](ideas.md) | early research questions and hypotheses (2026-11-03) |
| [`examples/`](examples) | reports of single runs written by `yuka analyze` |
| [`research/`](research) | the surveys behind `related-work.md` |
