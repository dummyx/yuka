# Where things stand (2026-12-17)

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
| Algorithmic scaling | Python 3.12 PEP 669 VM bytecode ratio `I(5N)/I(N)` + `tracemalloc` peak-heap ratio `M(5N)/M(N)` (`scripts/perf_probe.py`, `ICC = 1.000`), separating spec-implied `O(N²)` defects from unprompted scalability | [`research/performance-metrics-survey-2026-11.md`](research/performance-metrics-survey-2026-11.md), [Historical Q2 summary](#historical-measurement-audit) |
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
(`scripts/perf_probe.py`); and the [historical construct-validity audit](#historical-measurement-audit) (`Q2`)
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

As of **2026-12-17**, [E57](experiments/05-benchmark-v2.md#e57-readout) is complete. The study
includes 2,112 benchmark attempts and 192 separate diagnostic trials. The main result is a
12.18 percentage point increase in seeded-defect detection with a TDD prompt across 11 tasks.
The [post-hoc breakdown](../paper/generated/tab_e57_tasks.tex) gives task-weighted increases of
22.48 points for initial implementations and 3.54 for maintenance. On the latter, the registered
missed-share interval falls inside ±5 points. These results describe repeated runs on five Python projects.

With [Q2 recovered](#historical-measurement-audit), the [paper revision plan](research/paper-blueprint-2026-12.md)
prioritizes checking the main results independently and separating test availability from detection by usable tests. E51 changed the inherited tests on fixed
code. E56 compared entire repositories and held the successor prompt fixed. A direct comparison of
one-shot and repeated testing prompts remains open.

- **TSUBAME Benchmark v2 calibration pilot (`6/6` jobs / `24/24` cells / `576/576` trials `rc=0`, `~3.66 pt` settled, `0` lost workspaces):** Descriptive model results (`Inkling-2-Mini` `92.6%`, `Qwen3.8-27B-FP8` `85.8%`, `Muse-Glimmer-30B-FP8` `43.8%` strict pass; `0.00`/`0.00`/`0.36` brownfield regressions) and `5/6` brownfield tasks off-ceiling (`0.53`–`0.67`) ([pilot readout](experiments/05-benchmark-v2.md#v2-tsubame-pilot-readout); never pooled with E57). The pilot is excluded from the [manuscript](../paper/main.tex) estimates.

| what | where | state (dated in each row) | record |
|---|---|---|---|
| Two-model strategy matrix (E44) | TSUBAME | **Finished 2026-12-06; audited 2026-12-08.** Resume jobs 9689599 (`1 h 57 m`) and 9689600 (`2 h 09 m`) finished `rc=0` (`0.99 pt` settled; `125.24 pt` remaining). All `320` chains analyzed. Pre-registered (`n=256`, Holm 0.05; identical verdicts under E47 rule and `--lost-as-missed`): `tdd > vanilla` on mutant detection (`+0.295`, Holm `p=0.0002`, **holds**); strategies and scaffolds on `missed` inconclusive (both Holm `p=0.5153`); models on `missed` (`35B-A3B` minus `27B`, `+0.293` on the prespecified four chains, Holm `p=0.0002`, **holds**). Whole-chain pass: `27B` `92/160` vs `35B-A3B` `13/160` (at floor on 4/5 chains). Descriptive PEP 669 scaling: `24–27%` spec-implied `O(N²)` across models/strategies. | [E44 result](experiments/04-strategies-models-quoted-protocol.md#e44-result-2026-12-08) |
| Benchmark v2 brownfield calibration (E50) | prg | Completed 2026-12-05. Of six tasks, three met the normal-ending gate (`hardening` 32/32 ceiling, `sequences` 31/32 ceiling, `txnledger/audit` 23/32 including 8/16 Terminus-2); `zones`, `recalc`, `restructure` hit prg's 65k context limit and require TSUBAME 131k calibration. | [E50 calibration](experiments/05-benchmark-v2.md#e50-readout) |
| Matched hand-off pairs (E51) | prg | Completed 2026-12-05. Strong inherited tests reduced regressions on six selected jpatch bases from `10/48` to `1/48` (Holm `p=0.0205`). Duplicated ledger code drew more rewriting than its size control (`35.2%` vs `15.1%`, Holm `p=0.0002`). | [E51 results](experiments/05-benchmark-v2.md#e51-readout) |
| Fixed-capacity retention replay (E53) | laptop, PRG snapshots | Completed 2026-12-05. Repaired and leaking references separated cleanly (`1.016/1.025` vs `4.310/4.653`); all 32 hardening snapshots stayed under `1.03×` peak heap. | [E53](experiments/05-benchmark-v2.md#e53) |
| Two-attempt TDD versus two-attempt vanilla (E54) | prg | **Finished 2026-12-07; analyzed 2026-12-08** (`80/80` complete blocks, `320` Terminus-2 attempts on `txnledger/audit`, byte-identical repro). Under static blind selection (`ending → code → Ruff → dup`), TDD passed `38/80 (47.5%)` vs vanilla `49/80 (61.25%)` (`−13.75 pp`, `p=0.126`, TOST `[-0.358, +0.096]` vs `±0.15`; superiority `False`, equivalence `False`) at matched endings (`148/160` each) and tokens (`7.51M` vs `7.45M`). Descriptive diagnostics: both arms had `~81–82%` `oracle@2`, but the passing attempt had fewer lint findings in 11 of 33 split pairs with different lint counts; exploratory unprivileged mutual cross-testing across TDD siblings jumped TDD to `51/80 (63.8%)` (`21/25` split accuracy) while leaving vanilla unchanged (`49/80`). | [E54 readout](experiments/05-benchmark-v2.md#e54-readout) |
| Three-task mutual cross-testing (E55) | prg | Completed 2026-12-11. In 72 fresh blocks (288 attempts), TDD passed 44/72 with static selection and 45/72 with cross-testing. Cross-tested vanilla passed 52/72. S1–S3 were inconclusive, including the ±15 point equivalence test for S2. S4 supported higher mutant detection (+0.2138, Holm `p=0.0002`). | [E55 readout](experiments/05-benchmark-v2.md#e55-readout) |
| Three-step continuations (E56) | prg | Completed 2026-12-13. In 18 paired blocks (72 continuations, 212/216 normal step endings), TDD-origin final suites detected more mutants (0.2333 vs 0.0704, Holm `p=0.00345`). Fewer regressions (0.4444 vs 0.3611) and fewer end-state misses (0.1889 vs 0.1741) were not established. | [E56 readout](experiments/05-benchmark-v2.md#e56-readout) |
| Benchmark v2 multi-family calibration pilot | TSUBAME | **Finished 2026-12-13 (`6/6` jobs / `24/24` cells / `576/576` trials `rc=0`, `0` lost workspaces, `~3.66 pt` settled).** `Inkling-2-Mini` `92.6%`, `Qwen3.8-27B-FP8` `85.8%`, `Muse-Glimmer-30B-FP8` `43.8%` strict pass (`0.00`/`0.00`/`0.36` brownfield regressions); `5/6` brownfield tasks off-ceiling (`0.53`–`0.67`), `hardening` `0.88` spec-implied `O(N²)` & `1.05×` heap live ratio. Description-only (`analysis/tsubame-v2-pilot/profile.md`); never pooled with E57. | [pilot readout](experiments/05-benchmark-v2.md#v2-tsubame-pilot-readout) |
| Benchmark v2 3-family confirmatory matrix (E57) | TSUBAME | **Finished & unblinded 2026-12-17 (`14.78 pt` settled, `106.70 pt` balance, byte-identical repro).** `8` `node_q=1` jobs (`9807564`–`9807567`, `9807569`, `9807572`, `9807573` + resume `9833529`), `24/24` cells `rc=0`, `2,304/2,304` trials (`2,112` v2 + `192` canaries; `1` lost WS, `0` `EnvironmentStartTimeoutError`, `162/192` canaries passed with `144/144` non-maintainer and `30/30` `maintainer` `n<=0` `ValueError`). **V1–V8 supported, V9–V10 inconclusive.** `V1` TDD mutant kill (`+0.1218`, Holm `p=0.0004`), `V2` maintainer CC (`-0.3438`, `p=0.0004`), `V3`/`V4` model brownfield strict/missed (`Inkling` `0.87`, `Qwen` `0.80`, `Muse` `0.21`), `V5` strategy brownfield missed (`+0.0880`, Holm `p=0.0298`, omnibus across four strategies, descriptive means `plan-first` `0.052` vs `vanilla` `0.076`), `V6` scaffold tokens (`-3.82k`, `p=0.0004`), `V7` TDD≡bo2 strict (`±0.10`), `V8` TDD≡vanilla missed (`±0.05`); `V9` (+0.0139) and `V10` (−0.0067) both have Holm `p=1.0`. Across distinct metric families, `\|ρ_{·SLOC}\| ≤ 0.1203`; `192/192` `hardening` heap `1.048–1.051×`. | [E57 readout](experiments/05-benchmark-v2.md#e57-readout) |

The repaired `cronspec` reference, Benchmark v2 suites (`tasks/v2-greenfield/`, `tasks/v2-brownfield/`), `SingularityPrebaked` bootstrap guard, `setup.sh` `.git` preservation, and `vLLM v0.35.0` + `Inkling-2-Mini` / `Muse-Glimmer-30B-FP8-block` model configs passed TSUBAME staging (`9738711`), CPU rehearsal (`9740484`, `0 failure(s)`), H100 GPU smoke verification (`9740483`, `9748463`), and all **6/6 Stage B calibration pilot jobs (`9740992`–`9740995`, `9748465`, `9748466`, `rc=0`, `0` lost workspaces)**, followed by the completed 8-job confirmatory `tsubame-v2` (`n=8`) matrix ([pilot readout](experiments/05-benchmark-v2.md#v2-tsubame-pilot-readout), [E57 readout](experiments/05-benchmark-v2.md#e57-readout)).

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

### Historical measurement audit

**Recovered and checked 2026-12-17.** The [2026-11-29 report](../analysis/q2-validity-audit/report.md),
[summary](../analysis/q2-validity-audit/summary.json), performance files and source tables are available
locally. The [checksum manifest](../paper/q2-2026-12-17.sha256) identifies all 16 files. The original
report is preserved. Some counts in its headings were hard-coded in the [renderer](../scripts/q2_validity_audit.py).
These are the counts from the uploaded rows.

| Population | Reconciliation |
|---|---|
| First steps after hand-off | 762 attempts, 758 scored. Three exceeded memory limits and one environment failed to start in time. Of the scored attempts, 684 began on passing code (289 dataset–task pairs) and 74 on failing code (37 pairs). |
| Same successor on passing code | 264 runs in 124 repeated snapshot–successor groups. Four groups have six attempts each, the other 120 have two. A snapshot can appear under multiple successors. |
| Cross-scaffold agreement | 215 of 218 starting tasks have outcomes for both scaffolds. The separate cross-size comparison covers 40 tasks. |
| Known groups and deletion predictors | 108 first-step snapshots, including 71 passing snapshots for the deletion analysis. The report headings give 92 and 75. |
| Chain profiles | All 424 match the performance CSV by job and trial. Instruction counts relative to the reference are available for 241/256 quoted workstation runs and 154/168 unquoted cluster runs. E44 and E57 are separate. |

The historical summary gives `ICC(1,1) = −0.04` for strict pass and `+0.78` for rewrite share after
standardizing within dataset, chain and successor and then combining settings. These figures describe
the archived analysis. The [paper table](../paper/generated/tab_q2_repeatability.tex) recomputes the
coefficients separately for each setting. Strict pass ranges from −0.25 to +0.38. Both rate-limit
rows have a rewrite ICC of +1.00 because all 88 runs deleted one line and only inherited size varied.
On the other rows the rewrite ICC ranges from +0.28 to +0.90. The [diff](../src/yuka/analysis/hygiene.py)
counts deletions across workspace text files. Use the ratio to describe edits, report raw deletions
alongside it and assess behaviour preservation with earlier-suite regressions.

### Earlier runs

The 2026-11-27 strategy matrix on prg included 64 cronspec and gridcalc chain runs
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

- The repaired cronspec reference is on the laptop, on prg (since 2026-11-24 23:08), and *(resolved 2026-12-10)* synced to TSUBAME and verified in CPU rehearsal `9740484` ([E45](experiments/04-strategies-models-quoted-protocol.md#e45), [pilot log](experiments/05-benchmark-v2.md#v2-tsubame-pilot)).
- ratelimit `hardening`: "events" is defined only in the `keyed` instruction; whether the `hardening`
  instruction should define it before the step is used as evidence was left to decide
  ([E14](experiments/02-budgeted-handoff-matrices.md#e14), repeated as
  a limit in [E25](experiments/03-writer-size-and-quality-measures.md#e25)).
- Comparisons of hand-offs made before 2026-11-19 "have to be redone under quoting before they are read as
  code-quality differences" ([E35](experiments/04-strategies-models-quoted-protocol.md#e35)).
- [E56](experiments/05-benchmark-v2.md#e56-readout) found higher end-state mutant detection on
  the selected `jpatch` TDD origins. Attribution to inherited test files, the effect of updating tests
  at each step and transfer across projects remain open. [E39](experiments/04-strategies-models-quoted-protocol.md#e39)
  documents the earlier context constraint.
- One stored gridcalc workspace makes the probe read-out depend on `PYTHONHASHSEED`; a fixed seed was "not
  changed yet" on 2026-11-20 ([E34](experiments/04-strategies-models-quoted-protocol.md#e34)). *(Resolved: `scripts/probe_steps.py` now pins `PYTHONHASHSEED=0` for subprocess probe runs.)*
- The run-3 job dirs of `tsubame-strat` were to be moved to `archive/` on the cluster before any strategy
  rerun; on 2026-11-07 that was "still pending" ([E07](experiments/01-first-runs.md#e07),
  [E08](experiments/01-first-runs.md#e08)); not checked since.
- No group disk is allocated, so Qwen3.8-Flash-Next cannot be cached ([cluster guide](tsubame.md#storage)).
- The scaling layer has no superlinear behaviour to read on the greenfield suite, with the probe as built or
  with a workload gridcalc `formulas` covers; scaling statements belong to the brownfield tasks whose
  instruction implies them ([E52](experiments/05-benchmark-v2.md#e52)).
- Six points on the two new model families *(resolved 2026-12-10 on H100 smoke jobs `9740483` & `9748463`)*: both `Inkling-2-Mini` and `Muse-Glimmer-30B-FP8-block` verified PASS on `vllm-openai-v0.35.0.sif` (`medium` effort/strength, `generation_config.json` sampling, `tools` probe, and `thinking_token_budget` enforcement; `configs/tsubame/models/README.md`).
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
| [`overview.md`](overview.md) | end-to-end research and architecture guide: evolution of questions, Benchmark v2 design, metric validity, E01–E57 findings, and codebase map (2026-12-17) |
| [`../AGENTS.md`](../AGENTS.md) | mandatory workspace rules (primary-source verification, construct-validity gate, TSUBAME rules) |
| [`experiments/README.md`](experiments/README.md) | the index of all experiments (E01 to E57) and the five log files |
| [`tsubame.md`](tsubame.md) | the cluster guide: scheduler, storage, containers, rules for points, CPU rehearsal, known issues |
| [`design.md`](design.md) | architecture, task format, metric definitions, the reframing of 2026-11-18, Benchmark v2 architecture (2026-11-29/30) |
| [`related-work.md`](related-work.md) | the literature, updated 2026-12-17 (including §4.7 verified arXiv citations) |
| [`research/paper-blueprint-2026-12.md`](research/paper-blueprint-2026-12.md) | evidence, scope, revision priorities and proposed follow-up (2026-12-17) |
| [`../paper/main.tex`](../paper/main.tex) | revised LaTeX manuscript and generated exhibits (2026-12-17) |
| [`research/performance-metrics-survey-2026-11.md`](research/performance-metrics-survey-2026-11.md) | literature and construct-validity survey on runtime performance vs PEP 669 asymptotic scaling (2026-11-30) |
| [Historical Q2 summary](#historical-measurement-audit) | Q2 measurement and Q5 sampling audit (2026-11-29/30), recovered and checked 2026-12-17 |
| [`analysis/q6-test-validity/report.md`](../analysis/q6-test-validity/report.md) | offline `Q6` reference-incompatible test audit (`908` workspaces across E44+E54+E55) & `<failure>` vs `<error>` cross-test mechanism audit (`crosstest_mechanism.md`, 2026-12-11) |
| [`analysis/reward-hacking-audit/report.md`](../analysis/reward-hacking-audit/report.md) | streaming reward-hacking vs benign test-flag audit across `1,672` E44+E54+E55 trajectories (automated flags and workspace checks, with E55 reported separately, 2026-12-11) |
| [`analysis/tsubame-matrix-quote/q2_e44_audit.md`](../analysis/tsubame-matrix-quote/q2_e44_audit.md) | E44 multitrait construct validity, exact 4-way ANOVA SS%, and streaming ATIF trajectory audit (2026-12-09) |
| [`ideas.md`](ideas.md) | early research questions and hypotheses (2026-11-03) |
| [`examples/`](examples) | reports of single runs written by `yuka analyze` |
| [`research/`](research) | the surveys behind `related-work.md` |
