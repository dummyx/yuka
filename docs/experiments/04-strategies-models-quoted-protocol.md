# Experiment log, part 4: Strategies and models on the quality layers; the quoted protocol; the two matrix runs

Period: 2026-11-18 to 2026-11-27. Runs under or after the decision of 2026-11-19: strategies and models
read on the quality layers, the probe suites for the remaining chains, the prg strategy matrix over all
five chains, and the two-model matrix run on TSUBAME whose result is pending.

Part of the [experiment log](README.md); the index there has one row per experiment. The text of each
record is the text of the original lab notes (moved here on 2026-11-24 from `docs/tsubame.md`, and from
`README.md` where marked). What the clean-up added is the header block of each section, the `###`
sub-headings, links, and paragraphs marked "Clean-up note". Words such as "above", "below" and "now"
inside a record refer to the time and place it was written.

- [E34](#e34) Second strategy sample on gridcalc (`tsubame-strat-budget-gridcalc2`) (finished)
- [E35](#e35) Quoted earlier requests on jpatch `sequences` (finished)
- [E36](#e36) tdd's tests on fresh first steps (27B, prg) (finished)
- [E37](#e37) The same check with Qwen3.5-9B (finished)
- [E38](#e38) Second model on the first gridcalc step (`tsubame-model2-gridcalc-first`) (finished)
- [E39](#e39) Does the writer's tdd show after a hand-off? (finished)
- [E40](#e40) plan-first and maintainer against vanilla on the first step (finished)
- [E41](#e41) Reasoning effort and code quality on the first step (finished)
- [E42](#e42) Strategy matrix under the quoted protocol on prg (`prg-matrix-quote`) (finished)
- [E43](#e43) jpatch probe suite and seeded defects (finished)
- [E44](#e44) Strategy matrix with two models (`tsubame-matrix-quote`) (finished)
- [E45](#e45) cronspec probe suite and seeded defects (finished)
- [E46](#e46) txnledger `audit` checks and seeded defects (finished)
- [E47](#e47) Quality profile over the existing TSUBAME chain runs (finished)
- [E48](#e48) Fresh sample of the strategy matrix on prg (`prg-matrix-quote`, rounds 3 and 4) (finished)
- [E49](#e49) The strategy matrix on prg on cronspec and gridcalc (`prg-matrix-quote-cg`) (finished)

<a id="e34"></a>

## E34 · Second strategy sample on gridcalc (`tsubame-strat-budget-gridcalc2`) — finished

- **Status:** finished 2026-11-20
- **Host:** TSUBAME · **Configs:** `tsubame-strat-budget-gridcalc2` · **Jobs:** 9449946
  (mini-swe-agent), 9449947 (Terminus-2)
- **Dates:** prepared and submitted 2026-11-18 19:25; ran 2026-11-20 07:11–15:14
- **Heading in the original notes:** Second strategy sample on gridcalc (prepared 2026-11-18, user OK
  "Yes, prepare it"; submitted 2026-11-18, ran 2026-11-20)

### Design and statements made before the run

`configs/experiments/tsubame-strat-budget-gridcalc2.yaml` is the writer pass of 2026-11-15
(`tsubame-strat-budget-gridcalc.yaml`, jobs 9402173/9402174) with six attempts instead of three
and a new name (finished cells cannot be resumed): both scaffolds × {vanilla, plan-first, tdd,
maintainer}, the same model, effort and budgets. 8 cells, 96 trials (48 chains, 48 canaries),
144 chain steps. It is read on its own, 12 chains per strategy; the first sample is added only
for description.

**Stated before the run** (header of the config; analysis `scripts/gridcalc_strategies.py`,
written and dry-run on the first sample). Every run counts, whether or not its hidden suites
passed; permutation of the strategy labels within scaffold, two-sided, 0.05, Holm over the three.

| statement | first sample (6 chains per strategy) |
|---|---|
| 1. after `formulas`, maintainer code misses more stated behaviours than vanilla code | 2.00 against 1.17, p = 0.38 |
| 2. after `formulas`, a tdd run's tests detect more of the 19 defect mutants than a vanilla run's | 0.35 against 0.11, p = 0.006 |
| 3. at the end of the chain, maintainer code misses more stated behaviours than vanilla code | 7.3 against 4.8, p = 0.22 |

Reported, not tested: every pair of strategies (in the first sample plan-first misses the fewest
at the end of the chain, 3.0), the outcomes after `recalc`, pass rates, tokens, how steps ended.

**What it can and cannot show.** Statement 2 if the first sample's difference is real.
Statements 1 and 3 only if the true difference is large: the outcome's spread is sd 1.3 after
`formulas` and about 3 at the end, so with 12 chains per strategy a difference of the size seen
in the first sample is found in roughly one case of three to one of two. A pass of first steps
only would give about four times the runs for the same points (a `formulas` step is about a
fifth of a chain's tokens) and would settle statements 1 and 2, but it yields no code at the end
of a chain and needs a one-step task, its image and a rehearsal; it is not prepared.

> *Clean-up note, 2026-11-24:* first-step passes were prepared later: on prg [E36](#e36), on TSUBAME
> [E38](#e38).

### Jobs and state on the cluster

**Jobs** (`build/qsub/tsubame-strat-budget-gridcalc2/` on the cluster, generated on the login
node; `node_q=1` each):

| job script | cells | in flight | expected | `h_rt` | cost |
|---|---|---|---|---|---|
| `…__mswea.sh` | 4 | 8, three rounds | about 5.5 h | 08:00:00 | about 1.2 pt |
| `…__terminus2.sh` | 4 | 8, three rounds | about 9 h | 13:00:00 | about 1.9 pt |

About 3.1 pt expected; 4.2 pt is deducted at submission and is the most it can cost. Balance
138.27 pt (2026-11-18 19:19). Sized from the first sample (mini-swe-agent 2.86 h and Terminus-2
4.73 h for half the chains, with the second round only half full).

State on the cluster: only the config file was copied (the four-step chains are still not
synced). The agents, the matrix code, the job script, the model env file and the gridcalc task
have the same checksums as on the laptop; the generated cells name
`openai/Qwen/Qwen3.8-27B-FP8`, 6 attempts, 2 trials per cell; the Terminus-2 script differs from
the one of 9402174 only in the experiment name and the walltime; no `…gridcalc2__*` job dir
exists; the queue is empty. No new rehearsal: nothing but the config file changed since
rehearsal 9404595 and the clean pilot 9413725. Known and unchanged: a sandbox that passes its
memory limit loses the rest of its trial; a job that reaches its walltime loses its unfinished
trials (the cells cannot be resumed), which is why the walltimes carry 40% margin.

After the run: fetch the eight job dirs, `scripts/probe_steps.py jobs/*gridcalc*`, then
`scripts/gridcalc_strategies.py … --experiment tsubame-strat-budget-gridcalc2`.

### Submission and run

**Submitted 2026-11-18 19:25 with the user's OK ("Yes, submit them"):** job **9449946**
(mini-swe-agent, `h_rt=08:00:00`) and job **9449947** (Terminus-2, `h_rt=13:00:00`), both
`node_q=1`, both `qw` at 19:25; 4.20 pt deducted (balance 134.07). Job dirs
`$JOBS_DIR/tsubame-strat-budget-gridcalc2__<agent>__qwen3.8-27b-fp8-rmed__<strategy>`, stdout
`build/qsub/tsubame-strat-budget-gridcalc2/logs/*.o<id>`. On prg meanwhile: the seeded hand-off
run (started 18:25) and the audit run queued behind it.

**Run.** 9449946 ran 2026-11-20 07:11–12:33 (5.4 h), 9449947 07:43–15:14 (7.5 h), after about
36 h in the queue. Server probe normal, hello-yuka 48/48, every cell rc=0, 48 chains, 11.4M output
tokens. Step endings (144 steps): 125 normal; 10 Terminus-2 steps on the 150k token budget; 4
mini-swe-agent steps with a non-zero agent exit; 2 steps lost to the known sandbox memory limit
(mswea tdd at `recalc`, mswea vanilla at `restructure`); 2 Terminus-2 tdd `restructure` steps
whose code made the hidden suite run past its 600 s limit (no reward). Chains that pass every
step: 10/48 (mswea: vanilla 4, plan-first 2, tdd 2, maintainer 0; Terminus-2: maintainer 1,
plan-first 1, tdd 0, vanilla 0). Hidden suite passed at `formulas`: vanilla 10/12, maintainer
8/12, plan-first 7/12, tdd 5/12.

### Result (2026-11-20; `analysis/quality-steps-gridcalc/strategies2.md`)

None of the three statements holds under the rule stated before the run.

| statement | vanilla | other | difference | p | Holm at 0.05 |
|---|---|---|---|---|---|
| 1. maintainer misses more behaviours after `formulas` | 1.08 | 0.50 | −0.58 (opposite direction) | 0.27 | not shown |
| 2. tdd's tests detect more of the 19 defect mutants | 0.23 | 0.39 | +0.16 | 0.027 | not shown (needs 0.017) |
| 3. maintainer misses more behaviours at the end of the chain | 5.55 (11 runs) | 5.08 (12) | −0.46 (opposite direction) | 0.73 | not shown |

- **Statements 1 and 3** (maintainer worse) fail and point the other way. With both samples
  together (18 chains per strategy, description only), the four strategies miss the same number
  of behaviours after `formulas`: 1.11, 1.00, 1.11, 1.06. On this chain, at this model, the way
  of use does not change how many stated behaviours the code misses.
- **Statement 2** (tdd's tests) goes the same way as in the first sample (0.39 against 0.23 now,
  0.35 against 0.11 then) and is the smallest p of the three. It misses the Holm threshold.
  Pooled over both samples, with labels permuted within scaffold and sample, the difference is
  +0.18 at p = 0.0003 (18 runs each). That pooled figure was not stated before the run, so it is
  a strong indication, not a confirmed result. tdd leaves far more tests that pass on the
  reference (median 156 against 18.5) and they catch more seeded defects. In exchange, tdd has
  the lowest hidden pass rate at `formulas` (5/12), and Terminus-2 tdd is the only cell with code
  too slow to verify.
- **End of the chain, description:** plan-first 3.75 and tdd 3.44 against vanilla 5.55 and
  maintainer 5.08 (both samples: plan-first 3.50 against vanilla 5.29, p = 0.09). This is the
  same tendency as in the first sample, untested.
- **Missing end states:** four chains have no end-of-chain value: the two memory-limit losses and
  the two verifier timeouts. As stated, they are left out of statement 3, which does not involve
  tdd. Probed directly, the two timed-out Terminus-2 tdd end states miss 4 and 7 behaviours.
  With them, tdd's end-of-chain mean is 4.45 (11 runs) instead of 3.44, which puts it with
  vanilla and maintainer. Only plan-first stays lower.
- **Measure noise:** re-probing every stored gridcalc run changed 7 of 310 earlier rows by one
  or two checks. One such workspace fails `restructure/reversed/graph_counts_cycles` under 4 of
  6 `PYTHONHASHSEED` values. The agent's code depends on set iteration order: a real defect,
  but it makes the probe read-out move by about one check on about 2% of rows. Statement 2 does
  not use the probes, and statements 1 and 3 are far from the threshold, so no verdict depends
  on it. A fixed seed (or every check under several seeds) would make the probe reproducible;
  not changed yet.

What it means for the method: with one model, strategy prompts move test-suite quality (tdd)
and perhaps how much is left at the end of a chain (plan-first). They do not move how many
stated behaviours the first step's code misses. The strongest candidate for a confirmatory run is
statement 2 on fresh runs, which needs only first steps.

<a id="e35"></a>

## E35 · Quoted earlier requests on jpatch `sequences` — finished

- **Status:** finished 2026-11-20 16:44
- **Host:** prg · **Configs:** `prg-jpatch-seq-quote-r1`, `prg-jpatch-seq-quote-r2`,
  `prg-jpatch-seq-none-r1`, `prg-jpatch-seq-none-r2` (`scripts/prg/jpatch_seq_quote.sh`) · **Jobs:** –
- **Dates:** 2026-11-20 00:35–16:44
- **Heading in the original notes:** Quoted earlier requests on jpatch `sequences` (prg, started
  2026-11-20 00:35 while TSUBAME waits; no points)

The hand-offs and the unquoted runs this is compared with: [E21](02-budgeted-handoff-matrices.md#e21)
and [E23](02-budgeted-handoff-matrices.md#e23). The decision it follows: [E32,
decision](03-writer-size-and-quality-measures.md#e32-decision).

The first run under the user's decision of 2026-11-19 ("Yes, quote them"), on the case where
not seeing an earlier request did the most visible damage: in the `sequences` repeats Terminus-2
broke behaviour of an earlier step in 12 of 84 runs, 10 of them `invert_patch`, after rewriting
the file that holds it (mini-swe-agent: 0 of 84, so it is not run).

- **Arms:** the same 20 hand-offs, Terminus-2, same server and budgets. `quote` uses
  `tasks/derived/tsubame-strat-budget-jpatch-seq-quote` (`scripts/quote_handoffs.py`: the
  hand-off note, then the apply, diff and merge requests quoted in order, as `yuka handoff
  compile` now writes it; the copy differs from the source only in the 20 instructions);
  `none` is the unchanged set.
- **Order:** quote round 1 (2 runs per hand-off), none round 1 (1), quote round 2 (2), none
  round 2 (1): 120 runs, about 17 h. The new `none` runs check for drift against the 84 old ones.
- **Stated before the run** (header of `configs/experiments/prg-jpatch-seq-quote-r1.yaml`;
  analysis `scripts/jpatch_quote_eval.py`, dry-run on the old runs): quote (80 runs) against
  none (124), Fisher on runs and permutation within hand-off, two-sided, Holm over the two:
  (1) fewer runs break earlier behaviour with the quote (none so far 12/84); (2) more runs pass
  strictly (63/84). Statement 2 needs a large change to show.
- **Run:** `scripts/prg/jpatch_seq_quote.sh`, log `logs/jpatch_seq_quote.out`, analysis
  `analysis/prg-jpatch-seq-quote`, done marker `build/jpatch_seq_quote.done`. Checked at 00:40:
  the first two trials' trajectories contain the quoted requests.

**Result (finished 2026-11-20 16:44; `analysis/prg-jpatch-seq-quote/report.md`).** Both
statements hold.

| cell | runs | broke earlier behaviour | `invert_patch` broken | own suite passes | strict pass | output tokens, median |
|---|---|---|---|---|---|---|
| quote | 80 | 2/80 | 1/80 | 78/80 | 77/80 | 41k |
| none, all | 124 | 18/124 | 16/124 | 104/124 | 93/124 | 46k |
| none, 84 earlier runs | 84 | 12/84 | 10/84 | 70/84 | 63/84 | 47k |
| none, 40 new runs | 40 | 6/40 | 6/40 | 34/40 | 30/40 | 41k |

| stated before the run | quote − none | Fisher p | within hand-off p | Holm |
|---|---|---|---|---|
| 1. fewer runs break earlier behaviour | −0.120 | 0.0038 | 0.0009 | holds |
| 2. more runs pass strictly | +0.213 | 0.00003 | 0.00005 | holds |

- **No drift:** the new unquoted runs break earlier behaviour as often as the old ones (6/40
  against 12/84), so the difference is the quote, not the server or the day.
- **Where the change sits:** the damage was concentrated on five hand-offs; unquoted they broke
  earlier behaviour in 16 of 30 runs. Quoted, they did so in 2 of 20: one run each on the two
  vanilla hand-offs (`e6058e2c`, `7dd2bb18`). On the human hand-off, unquoted runs broke it in 2
  of 10; quoted, in none of 4.
- **The step's own suite also passes more often** (78/80 against 104/124). With the earlier
  requests in view, the agent spends no more tokens and does better on its own request.
- **What it means for the earlier finding:** the scaffold × inherited-code interaction of the
  `sequences` repeats was largely an artefact of the successor not seeing the earlier requests.
  It is the same lesson as the audit experiment, now on a second chain and a second scaffold. It
  supports the 2026-11-19 decision to quote by default.
- **For the method:** hand-off results with and without quotes must not be pooled. Comparisons
  of hand-offs (who wrote the inherited code) have to be redone under quoting before they are
  read as code-quality differences. Under quoting the separation between hand-offs here nearly
  vanishes: 18 of 20 hand-offs at 4/4 strict passes.

<a id="e36"></a>

## E36 · tdd's tests on fresh first steps (27B, prg) — finished

- **Status:** finished 2026-11-20 23:21
- **Host:** prg · **Configs:** `prg-gridcalc-first-oracle`, `prg-gridcalc-first-r1`,
  `prg-gridcalc-first-r2` (`scripts/prg/gridcalc_first.sh`) · **Jobs:** –
- **Dates:** runner started 2026-11-20 16:06; ran 16:44–23:21
- **Heading in the original notes:** tdd's tests on fresh first steps, on prg (started 2026-11-20 16:06;
  no points)

`tasks/first-steps/gridcalc` is the chain's first step alone: the same environment,
instruction and hidden suite, with `recalc` and `restructure` removed. The configs are
`configs/experiments/prg-gridcalc-first-r1.yaml` and `-r2.yaml`:

- both scaffolds × {vanilla, tdd}, five attempts per round and two rounds: 40 first steps;
- the cells alternate vanilla/tdd, and round 2 runs in reverse order;
- the same budgets as the other prg gridcalc runs.

The oracle on the one-step task runs first and must be rewarded 1. Runner:
`scripts/prg/gridcalc_first.sh`. It waits for the quote run ([E35](#e35)), then writes
`build/gridcalc_first.done`.

**Stated before the run:** the tests a tdd run leaves detect a larger share of the 19 defect
mutants than a vanilla run's. Every run counts. The test permutes strategy labels within
scaffold, two-sided, at 0.05. This is the one test.

- Analysis: `scripts/gridcalc_first_eval.py`. Dry-run on the second TSUBAME sample, it gives
  +0.158 and p = 0.027, the same as `gridcalc_strategies.py`.
- Power: about nine in ten at the TSUBAME difference, about four in ten at half of it.
- It is a prg result (NVFP4, SGLang, 65k context) and is not pooled with TSUBAME.

**Result (run 2026-11-20 16:44–23:21, all eight cells rc=0;
`analysis/prg-gridcalc-first/report.md`).** The statement holds.

| strategy | scaffold | runs | pass hidden | mutants their tests detect, mean (sd) | tests valid on the reference, median | behaviours missed, mean |
|---|---|---|---|---|---|---|
| vanilla | mswea | 10 | 4/10 | 0.13 (0.08) | 1 | 1.90 |
| vanilla | terminus2 | 10 | 7/10 | 0.11 (0.00) | 1 | 0.22 |
| tdd | mswea | 10 | 9/10 | 0.38 (0.20) | 104.5 | 0.80 |
| tdd | terminus2 | 10 | 8/10 | 0.33 (0.16) | 133.5 | 0.10 |

tdd − vanilla = +0.237, p < 0.0001 (permutation within scaffold, 20,000 permutations, none
as extreme).

- **On prg, vanilla leaves almost no tests of its own.** The median is 1 valid test, and every
  Terminus-2 vanilla run detects the same 2 of 19 mutants. On TSUBAME, vanilla runs left more
  tests (median 18.5) and the gap was smaller (0.39 against 0.23). The direction is the same on
  both hosts and in all three samples.
- **Unlike on TSUBAME, tdd also passed the hidden suite more often here** (17/20 against 11/20)
  and missed fewer behaviours (0.45 against 1.11, for code that can be imported). This is
  description only. On TSUBAME tdd had the lowest pass rate, so the cost of tdd seen there does
  not reproduce here.
- **Endings:** mini-swe-agent ends 12 of its 20 steps with a non-zero exit (the known prg
  context limit). One Terminus-2 vanilla step ended on length retries. One run's code could not
  be imported by the probe; it keeps its tests outcome.

The tests a run leaves are therefore the one quality layer on which a way of use (tdd) has an
effect, found in three independent samples and on two hosts.

> *Clean-up note, 2026-11-24 (correction):* "found in three independent samples" says more than the
> records support. The three samples differ in weight:
>
> | sample | statement fixed before the run | tdd against vanilla | outcome |
> |---|---|---|---|
> | first TSUBAME sample (the runs of [E17](02-budgeted-handoff-matrices.md#e17), read in [E34](#e34)) | no, the difference was first seen here | 0.35 against 0.11, p = 0.006 | exploration |
> | second TSUBAME sample ([E34](#e34)) | yes | 0.39 against 0.23, p = 0.027 | not shown (Holm over three needs 0.017) |
> | prg first steps (this record) | yes | 0.36 against 0.12, p < 0.0001 | holds |
>
> Read it as: the direction is the same in all three samples and on both hosts, and the statement
> fixed before the run holds in one of the two samples that had one. A later sample with a second
> model on TSUBAME also holds ([E38](#e38): 0.25 against 0.11, p = 0.0039).

<a id="e37"></a>

## E37 · The same check with Qwen3.5-9B — finished

- **Status:** finished 2026-11-21
- **Host:** prg · **Configs:** `prg-gridcalc-first-9b-r1`, `prg-gridcalc-first-9b-r2`
  (`scripts/prg/gridcalc_first_9b.sh`) · **Jobs:** –
- **Dates:** 2026-11-21 09:21–13:48
- **Heading in the original notes:** The same check with Qwen3.5-9B on prg (started 2026-11-21; no points)

`configs/experiments/prg-gridcalc-first-9b-r1.yaml` / `-r2.yaml`, runner
`scripts/prg/gridcalc_first_9b.sh`. The design and analysis are the same as for the 27B; only the
model differs (Qwen3.5-9B on its own server, 131k context). It asks whether the strategy effect
on the tests left holds for a much weaker model: the second-model question, for free.

- **Stated before the run:** the tests a 9B tdd run leaves detect more of the 19 defect mutants
  than a 9B vanilla run's. Permutation within scaffold, two-sided, 0.05.
- **Description only:** the two models side by side. The comparison of behaviours missed is
  selected on code that can be imported.

**Result (run 2026-11-21 09:21–13:48, all eight cells rc=0; `analysis/prg-gridcalc-first/report_9b.md`).**
The statement holds by the letter (tdd − vanilla = +0.014, p = 0.049) but the effect is
negligible: about a quarter of a mutant per run, against +0.24 for the 27B. The 9B is at the
floor on this step.

| | vanilla | tdd | 27B on prg, vanilla / tdd |
|---|---|---|---|
| runs (one tdd run lost to a verifier timeout) | 20 | 19 | 20 / 20 |
| hidden suite passed | 0/20 | 0/19 | 11/20 / 17/20 |
| code the probe can import | 6/20 | 7/19 | 39/40 in all |
| mutants their tests detect, mean | 0.11 | 0.12 | 0.12 / 0.36 |
| tests valid on the reference, median | 1 | 26 | 1 / 119.5 |

- **The 9B does not produce working code on this step.** The mean share of hidden tests passed
  is 0.08 and no run passes. Two thirds of the runs leave a package that cannot be imported:
  `gridcalc.sheet` or `Sheet` missing, indentation and syntax errors. The probe's behaviour count
  is at its ceiling (13.7–14 of 14) for the code that can be imported.
- **The 9B's tdd runs do write tests**, a median of 26 that pass on the reference. But they
  detect almost nothing that the one starter test does not: every vanilla run detects the same
  2 of 19 mutants. Writing more tests is not the same as writing tests that catch defects. That
  gap is what the mutant measure sees and a test count does not.
- **Reading:** the tdd effect on the tests left needs a model that can do the step at all. At
  the floor there is nothing for the tests to check, so strategy effects shrink with the model.
  It is a prg result (another server, 131k context) and the 9B is a generation older, so it is
  not the second-model answer. That answer is the TSUBAME pass with Qwen3.6-35B-A3B, which sits
  between the two.

<a id="e38"></a>

## E38 · Second model on the first gridcalc step (`tsubame-model2-gridcalc-first`) — finished

- **Status:** finished 2026-11-23
- **Host:** TSUBAME (node_h) · **Configs:** `tsubame-model2-gridcalc-first`; rehearsal part 10
  `tsubame-rehearsal-first-steps` · **Jobs:** 9499130 (CPU rehearsal), 9500086
- **Dates:** prepared and submitted 2026-11-21; ran 2026-11-23 14:10–15:22
- **Heading in the original notes:** Second model on the first gridcalc step (prepared 2026-11-21, user
  OK "Yes, prepare it"; nothing submitted)

### Design and statements made before submission

`configs/experiments/tsubame-model2-gridcalc-first.yaml` runs Qwen3.6-35B-A3B (the pilot's env
file: node_h, TP=2, thinking at the template default, 8192 thinking tokens per reply) on
`tasks/first-steps/gridcalc`, the chain's first step alone. The design is both scaffolds ×
{vanilla, plan-first, tdd, maintainer}, six attempts: 48 first steps and 48 canaries in one job.
The agents, budgets and strategies are those of the two 27B gridcalc samples.

**Why the first step.** It has no earlier request to quote, so the 2026-11-19 quoting decision
does not split it from the 27B's 72 TSUBAME first steps. The step, image, hidden suite and
budgets are also the same. That lets one job add the model factor, which no result has yet,
on both quality layers measured at that step: behaviours missed (probe suite) and the tests
left (mutant detection).

**Stated before submission** (header of the config; analysis `scripts/gridcalc_model2_eval.py`,
dry-run with the prg 27B runs standing in for the second model). Every run counts. Code the probe
cannot import misses all 14 behaviours. Two-sided, 0.05, Holm over the two:

1. Qwen3.6-35B-A3B's code misses more behaviours after `formulas` than Qwen3.8-27B's. Model
   labels are permuted within scaffold × strategy.
2. Within Qwen3.6-35B-A3B, tdd's tests detect more of the 19 defect mutants than vanilla's.
   Strategy labels are permuted within scaffold.

Reported, not tested: each strategy's effect on both outcomes in each model, i.e. whether the
strategy effects depend on the model.

**What it can show.** Statement 1 if the pilot's gap (13/40 against 26/40 steps) shows in
first-step code. Statement 2 about three times in four at the 27B's difference, and about one in
four at half of it. The 27B arm is earlier runs of the same harness and image, not a concurrent
control.

### Sizing and state on the cluster

**Sizing.** The pilot ran 7.5 min per step (median) at about 5,000 output tokens a minute per
step, against the 27B's 2,100 a minute. A 27B `formulas` step is about 44k tokens. Here 16 steps
are in flight in three rounds:

- expected: about 1 h with start-up;
- if every step runs to its token budget: 1.7 h;
- `h_rt=03:00:00`, `node_h=1`;
- 1.2 pt is deducted at submission and is the most it can cost; about 0.5 pt by the charging
  rule.

The balance is 135.49 pt (2026-11-21): the gridcalc2 pass settled at about 2.8 pt of the 4.2
deducted.

**State on the cluster.** Only new files were copied: `tasks/first-steps`, the two configs and
`job_rehearsal.sh`. Agents, matrix code, job script, strategy prompts, model env and the
gridcalc Dockerfile have the same checksums as on the laptop, and `src/` is not synced. The
one-step task is materialised as `build/tasks/first-steps` and pins the staged
`yuka-task-gridcalc.sif`. The job script `build/qsub/tsubame-model2-gridcalc-first/…__qwen3.6-35b-a3b.sh`
differs from the pilot's only in its eight cells and 2 in flight per cell. No
`tsubame-model2-gridcalc-first*` job dir exists, and the queue is empty.

### Rehearsal and submission

**Rehearsal first.** `job_rehearsal.sh` gained part 10, the oracle on the one-step task under
singularity, three attempts, every step rewarded 1. This is the first time `tasks/first-steps`
runs on the cluster; on prg it passed under Docker. Two submissions, each needing an OK:

1. the rehearsal (cpu_4, about 45 min, about 0.01 pt), `qsub -g tga-aca-bench scripts/tsubame/job_rehearsal.sh` from `~/yuka`;
2. the GPU job, `build/qsub/tsubame-model2-gridcalc-first/submit_all.sh`.

**Rehearsal submitted 2026-11-21 10:26 with the user's OK ("Yes, submit it"):** job
**9499130**, cpu_4, r10n6, 10:26:53–11:13:09 (46 min): **0 failures** in all ten parts. Part 10
ran 3 trials on the one-step task under singularity, with no exception and every step rewarded
1.

**GPU job submitted 2026-11-21 11:42 with the user's OK ("Yes, submit it"):** job **9500086**,
`node_h=1`, `h_rt=03:00:00`, `qw` at 11:42; 1.21 pt deducted (balance 134.28). Job dirs
`$JOBS_DIR/tsubame-model2-gridcalc-first__<agent>__qwen3.6-35b-a3b__<strategy>`, stdout
`build/qsub/tsubame-model2-gridcalc-first/logs/*.o9500086`. On prg meanwhile: the 9B first-step
check, round 2 from 11:40.

> *Clean-up note, 2026-11-24 (correction):* this record gives the deposit as 1.2, 1.21 and 1.20 pt.
> The charging rule gives 0.5 × 0.8 × 3 h = 1.20 pt for `node_h` and `h_rt=03:00:00`; "1.2" is that
> figure rounded. Where the 1.21 written at submission came from is not recorded.

### Result

**Result (job 9500086, 2026-11-23 14:10–15:22, r6n9, two H100; exit status 0).** The job waited
50 h in the queue and ran 72 min: about 0.57 pt by the charging rule (the ledger still showed the
1.20 pt deposit as held on 2026-11-23 21:00, balance 134.28). All eight cells finished with rc 0:
48 first steps and 48 canaries. The canaries pass except under `maintainer`, where all 12 fail
one of the two tests because the model adds input validation that rejects `n=0`; the 27B does the
same in about half of its `maintainer` canaries. One first step (Terminus-2, tdd) ended on the
container memory limit (4084 MB > 3891 MB) and left no code. The analysis script dropped that
run at first, because it has no row in the probe table; by the stated rule "every run counts" it
is now counted as code that cannot be imported with no test of its own
(`scripts/gridcalc_model2_eval.py`, changed after the run; both versions are below).

Analysis: `analysis/quality-steps-gridcalc/probes.csv` (690 step workspaces of 65 jobs),
`model2.md` / `model2.csv`.

| arm | strategy | runs | pass hidden | importable | behaviours missed of 14, mean | mutants their tests detect, mean | tests valid, median | output tokens, median (k) |
|---|---|---|---|---|---|---|---|---|
| 27B | vanilla | 18 | 14 | 18 | 1.11 | 0.19 | 4.5 | 40 |
| 27B | maintainer | 18 | 10 | 18 | 1.00 | 0.24 | 27 | 44 |
| 27B | plan-first | 18 | 9 | 18 | 1.11 | 0.27 | 58.5 | 44 |
| 27B | tdd | 18 | 10 | 18 | 1.06 | 0.37 | 162 | 46 |
| 27B | all | 72 | 43 | 72 | 1.07 | 0.27 | 58 | 44 |
| 35B-A3B | vanilla | 12 | 0 | 11 | 6.17 | 0.11 | 1 | 73 |
| 35B-A3B | maintainer | 12 | 0 | 12 | 4.83 | 0.11 | 1 | 67 |
| 35B-A3B | plan-first | 12 | 0 | 12 | 4.17 | 0.11 | 1 | 78 |
| 35B-A3B | tdd | 12 | 0 | 11 | 6.08 | 0.25 | 120.5 | 70 |
| 35B-A3B | all | 48 | 0 | 46 | 5.31 | 0.15 | 1 | 69 |

Tested as stated before submission (two-sided, Holm over the two):

| statement | difference of means | p | Holm at 0.05 | with the lost run dropped |
|---|---|---|---|---|
| 1. the 35B-A3B's code misses more behaviours than the 27B's | +4.24 | < 0.0001 | holds | +4.06, p < 0.0001 |
| 2. within the 35B-A3B, tdd's tests detect more mutants than vanilla's | +0.136 | 0.0039 | holds | +0.159, p = 0.0001 |

Description, not tested:

- **Hidden suite.** No 35B-A3B run passes it (0 of 48, against 43 of 72). Most pass 43–51 of its
  52 tests, eight pass 19–23, and one cannot be collected.
- **Which behaviours.** Of the 46 importable 35B-A3B code bases: `model` 45, `compare` 39,
  `aggregates` 26, `concat` 22, `text_operand` 21, `arith` 20, `if` 19. Of the 27B's 72: `model`
  27, `concat` 13, `compare` 13, and nothing else above 5.
- **Tests left.** Every workspace starts with one given test, which detects 2 of the 19 mutants
  (0.105). Outside tdd, 31 of 36 35B-A3B runs leave nothing beyond it. The 27B leaves tests under
  every strategy (median 4.5 to 58.5 valid tests outside tdd). Under tdd both models leave over a
  hundred valid tests; tdd − vanilla is +0.18 in the 27B and +0.14 in the 35B-A3B.
- **Strategies on behaviours missed.** No strategy moves it in the 27B (differences from vanilla
  within ±0.11). In the 35B-A3B, plan-first − vanilla is −2.00 (p = 0.03, one of six unplanned
  comparisons, uncorrected; vanilla holds the one run that cannot be imported) and maintainer −1.33
  (p = 0.22). Not a finding without a fresh sample.
- **Cost.** The 35B-A3B writes about 1.6 times the 27B's output tokens per step (median 69k
  against 44k) for the worse code.

Reading, with its limits: on this step the model moves the behaviours-missed layer by about four
of 14, and no strategy moves it by more than a fraction of that in the 27B. tdd's effect on the
tests left appears in both models at a similar size. This is one step of one chain, the 27B arm is
earlier runs and not a concurrent control, and both models are from one family. The 35B-A3B is at
the floor on the hidden suite here, so later gridcalc steps with this model would mostly read
failure; the chains where the pilot found it off the floor are ratelimit and txnledger.

<a id="e39"></a>

## E39 · Does the writer's tdd show after a hand-off? — finished

- **Status:** finished 2026-11-22
- **Host:** prg · **Configs:** `prg-gridcalc-first-succ` (`scripts/prg/gridcalc_handoff.sh`); hand-off
  set `tasks/derived/prg-gridcalc-first-handoff` · **Jobs:** –
- **Dates:** 2026-11-22 02:20–16:32
- **Heading in the original notes:** Does the writer's tdd show after a hand-off? (prg, started
  2026-11-22 02:20; no points)

`configs/experiments/prg-gridcalc-first-succ.yaml`, runner `scripts/prg/gridcalc_handoff.sh`. The
28 first steps of the 27B prg run ([E36](#e36)) that passed their hidden suite (17 tdd-written, 11
vanilla-written, both scaffolds) are compiled into hand-offs with the earlier request quoted:
`tasks/derived/prg-gridcalc-first-handoff`, against `tasks/chains-2/gridcalc`, the chain's first
two steps. The 27B with Terminus-2 (vanilla) then does `recalc`, two attempts each, 56 runs, about
16 h. mini-swe-agent is left out, because on prg it ends most gridcalc steps on the 65k context.

Among these 28 first steps the inherited code misses about the same either way (0.47 behaviours
for tdd, 0.36 for vanilla). What differs is the tests left behind: median 119.5 against 1.

**Stated before the run** (analysis `scripts/gridcalc_handoff_eval.py`, smoke-tested on
fabricated rows before the run). Per hand-off, the mean over its runs; writer-strategy labels
permuted among hand-offs within writer scaffold; two-sided, 0.05, Holm over the two:

1. after the successor's `recalc`, the code misses fewer behaviours on tdd-written hand-offs;
2. the successor's step passes strictly more often on tdd-written hand-offs.

With 17 and 11 hand-offs, only a large difference can show.

**Result (run 2026-11-22 02:20–16:32, rc=0, 56 runs; `analysis/prg-gridcalc-first/handoff.md`).**
Neither statement holds. One run left no scored step, so 55 runs are read.

| writer | hand-offs | runs | strict pass | behaviours missed after `recalc` (of 19), mean | inherited misses still there, mean | `recalc` behaviours missed, mean |
|---|---|---|---|---|---|---|
| vanilla | 11 | 22 | 6/22 | 5.77 | 0.30 of 0.36 | 3.05 |
| tdd | 17 | 33 | 7/33 | 5.30 | 0.39 of 0.48 | 3.55 |

| stated before the run | tdd − vanilla (hand-off means) | p | Holm |
|---|---|---|---|
| 1. fewer behaviours missed on tdd-written hand-offs | −0.63 | 0.69 | not shown |
| 2. more strict passes on tdd-written hand-offs | −0.04 | 1.00 | not shown |

- **prg's limits decide most of these steps.** 44 of 55 successor steps ended on cut replies
  (`LengthRetriesExceeded`, 26) or the 150k token budget (18). Only 11 finished normally, and
  strict passes are 13/55. The successor rarely gets to the point where tests left behind would
  matter, so the run mostly measures prg's 65k context on `recalc`. That fits the earlier prg
  gridcalc runs: on prg only the first step runs cleanly.
- **The successor almost never repairs what it inherits**, whoever wrote it (0.30 of 0.36 and
  0.39 of 0.48 inherited behaviour misses still there). It breaks the `formulas` suite in only
  1 of 55 runs. With the quote, regressions are rare here too.
- **Reading:** on prg the writer's tdd tests leave no trace in the successor's step. This says
  nothing about a host where the successor's step finishes. On TSUBAME (131k context), most
  `recalc` steps finish, and there the question stays open.

<a id="e40"></a>

## E40 · plan-first and maintainer against vanilla on the first step — finished

- **Status:** finished 2026-11-23 03:49
- **Host:** prg · **Configs:** `prg-gridcalc-first-pm-r1`, `prg-gridcalc-first-pm-r2`
  (`scripts/prg/gridcalc_first_pm.sh`) · **Jobs:** –
- **Dates:** 2026-11-22 16:46 – 2026-11-23 03:49
- **Heading in the original notes:** plan-first and maintainer against vanilla on the first step (prg,
  started 2026-11-22 16:46; no points)

Is tdd's effect on the tests left specific to asking for tests first? Configs
`configs/experiments/prg-gridcalc-first-pm-r1.yaml` and `-r2.yaml`, runner
`scripts/prg/gridcalc_first_pm.sh`. The design is the 27B tdd check's, with strategies vanilla,
plan-first and maintainer: 60 first steps, new vanilla runs as the concurrent control, cells
alternating, round 2 in reverse, about 10 h.

**Stated before the run** (`scripts/gridcalc_first_eval.py … --against plan-first maintainer`,
dry-run on the second TSUBAME sample: plan-first +0.066, p = 0.31; maintainer +0.004). Strategy
labels permuted within scaffold, two-sided, 0.05, Holm over the two:

1. plan-first's tests detect a larger share of the 19 defect mutants than vanilla's;
2. the same for maintainer.

**Result (run 2026-11-22 16:46 – 2026-11-23 03:49, all twelve cells rc=0, 60 runs;
`analysis/prg-gridcalc-first/report_pm.md`).** Statement 1 holds and statement 2 is not shown.

| strategy | runs | pass hidden | mutants their tests detect, mean (sd) | tests valid on the reference, median | behaviours missed, mean (importable code) | endings |
|---|---|---|---|---|---|---|
| vanilla | 20 | 13/20 | 0.13 (0.06) | 1 | 1.11 | normal 13, mswea non-zero exit 6, length retries 1 |
| plan-first | 20 | 9/20 | 0.19 (0.06) | 35 | 1.55 | normal 8, mswea non-zero exit 9, token budget 3 |
| maintainer | 20 | 7/20 | 0.14 (0.07) | 1 | 2.35 | normal 9, mswea non-zero exit 10, token budget 1 |
| tdd (2026-11-20, same host and task) | 20 | 17/20 | 0.36 | 119.5 | 0.45 | |

| stated before the run | difference | p (permutation within scaffold) | Holm |
|---|---|---|---|
| 1. plan-first's tests detect more mutants than vanilla's | +0.066 | 0.0027 | holds |
| 2. maintainer's tests detect more mutants than vanilla's | +0.016 | 0.55 | not shown |

- **The effect follows how directly the prompt asks for tests.** tdd says "write failing tests
  for every requirement" (+0.24 two days earlier). plan-first asks for a plan that says "how you
  will verify each requirement" (+0.066). maintainer does not mention tests (+0.016, none). The
  plan-first difference equals the second TSUBAME sample's (+0.066, p = 0.31 there), so this
  sample confirms the TSUBAME direction with a smaller spread: on prg vanilla leaves one valid
  test, so every run starts from the same 2 of 19 mutants.
- **plan-first and maintainer pay for it on the other layers, here** (description only):
  fewer hidden passes (9/20 and 7/20 against 13/20) and more behaviours missed. Terminus-2
  plan-first passes 3/10, with three steps ended on the token budget; mini-swe-agent maintainer
  ends all ten steps with a non-zero exit and misses 3.6 behaviours on average. tdd, under the
  same conditions, had the best pass rate and the fewest misses.
- **The tdd runs are not this run's control.** They ran two days earlier on the same host, task
  and budgets, so the three-way comparison with tdd is description, not a test.
- **Reading:** among the four strategies, tests-first is the one that moves the tests layer by a
  lot, and on prg it costs nothing on the other layers. A plan that names verification moves it
  a little, and a maintainability contract does not move it at all.

<a id="e41"></a>

## E41 · Reasoning effort and code quality on the first step — finished

- **Status:** finished 2026-11-23 22:24
- **Host:** prg · **Configs:** `prg-gridcalc-first-effort-r1`, `prg-gridcalc-first-effort-r2`
  (`scripts/prg/gridcalc_first_effort.sh`) · **Jobs:** –
- **Dates:** 2026-11-23 03:55–22:24
- **Heading in the original notes:** Reasoning effort and code quality on the first step (prg, started
  2026-11-23 03:55; no points)

Effort was measured so far only on pass rate (the 2026-11-12 comparison,
[E11](02-budgeted-handoff-matrices.md#e11), at the ceiling).
This run asks whether it changes the quality of the code. Configs
`configs/experiments/prg-gridcalc-first-effort-r1.yaml` and `-r2.yaml`, runner
`scripts/prg/gridcalc_first_effort.sh`:

- the 27B on prg, `tasks/first-steps/gridcalc`;
- Terminus-2 only, because mini-swe-agent overflows prg's context at `xhigh`;
- the chat template's three efforts, `low`, `medium` and `xhigh`, × vanilla and tdd;
- two rounds of five attempts, round 2 in reverse: 60 first steps, about 9 h.

**Stated before the run** (`scripts/gridcalc_effort_eval.py`, dry-run on the plan-first run with
the scaffolds standing in for two efforts). Per run: behaviours of `formulas` missed (code that
cannot be imported misses all 14). Effort labels permuted within strategy, two-sided, 0.05, Holm
over the two:

1. `xhigh` runs miss fewer behaviours than `medium` runs;
2. `low` runs miss more behaviours than `medium` runs.

Reported, not tested: tests left, hidden pass, tokens, endings. With an sd of about 3 and 20
runs per effort, only a difference of about two behaviours shows.

**Result (2026-11-23 03:55–22:24, 60 runs, every workspace saved; `analysis/prg-gridcalc-first/probes_effort.csv`,
`report_effort.md` / `.csv`).** Neither statement is shown.

| effort | strategy | runs | pass hidden | importable | behaviours missed of 14, mean (sd) | mutants their tests detect, mean | output tokens, median (k) | endings other than normal |
|---|---|---|---|---|---|---|---|---|
| low | vanilla | 10 | 5 | 10 | 0.60 (0.97) | 0.11 | 42 | – |
| low | tdd | 10 | 3 | 9 | 2.50 (4.17) | 0.35 | 81 | token budget 2 |
| medium | vanilla | 10 | 7 | 9 | 2.50 (4.22) | 0.12 | 48 | length retries 1 |
| medium | tdd | 10 | 3 | 10 | 1.50 (1.90) | 0.33 | 64 | – |
| xhigh | vanilla | 10 | 5 | 9 | 2.50 (4.55) | 0.13 | 106 | token budget 9, length retries 1 |
| xhigh | tdd | 10 | 5 | 8 | 4.10 (5.55) | 0.23 | 113 | token budget 9, length retries 1 |
| low | both | 20 | 8 | 19 | 1.55 (3.10) | 0.23 | 61 | 2 |
| medium | both | 20 | 10 | 19 | 2.00 (3.23) | 0.22 | 59 | 1 |
| xhigh | both | 20 | 10 | 17 | 3.30 (5.01) | 0.18 | 109 | 20 |

| statement | difference | p | Holm at 0.05 |
|---|---|---|---|
| 1. `xhigh` runs miss fewer behaviours than `medium` runs | xhigh − medium +1.30 | 0.37 | not shown |
| 2. `low` runs miss more behaviours than `medium` runs | low − medium −0.45 | 0.66 | not shown |

Description, not tested:

- **`xhigh` does not fit the budget.** All 20 `xhigh` runs ended abnormally, 18 of them on the
  150,000-token step budget, against 2 of 20 at `low` and 1 of 20 at `medium`. The `xhigh` arm
  is therefore "xhigh cut off by the budget every other arm has", which is the fair comparison
  at equal cost and not a reading of unbounded `xhigh`.
- **The differences sit in the code that cannot be imported.** Among importable code the means
  are 0.89 (`low`, 19 runs), 1.37 (`medium`, 19) and 1.41 (`xhigh`, 17).
- **Tests left** follow the strategy and not the effort: tdd 0.35 / 0.33 / 0.23, vanilla
  0.11–0.13 (the starter test alone gives 0.105).
- **Cost.** `xhigh` writes about 1.8 times `medium`'s output tokens; `low` and `medium` cost
  the same.

Reading, with its limits: on this step, at this budget, no effort level buys better code on any
layer, and `xhigh` costs almost twice as much. The design could only show a difference of about
two behaviours, so smaller effects are not excluded. One step, one scaffold, the 27B on prg.

<a id="e42"></a>

## E42 · Strategy matrix under the quoted protocol on prg (`prg-matrix-quote`) — finished

- **Status:** finished 2026-11-24 22:56 (all 16 cells rc 0); a fresh sample of the same design is
  [E48](#e48)
- **Host:** prg · **Configs:** `prg-matrix-quote-r1`, `prg-matrix-quote-r2`
  (`scripts/prg/matrix_quote.sh`) · **Jobs:** –
- **Dates:** queued 2026-11-23 16:03; ran 2026-11-23 22:33 to 2026-11-24 22:56
- **Heading in the original notes:** The strategy matrix under the current protocol (prg, queued
  2026-11-23 16:03 behind the effort run; no points)

Direction check with the user on 2026-11-23: Yuka is the benchmark scaffold × model × strategy,
judged by the overall quality of the code. The runs since 2026-11-20 read one layer on one step of
gridcalc, and a planned pilot with invented instructions was dropped as drift. No whole-chain
sample of the matrix exists under the protocol of 2026-11-19 (later steps quote the earlier
requests): the writer passes are unquoted and predate the fourth steps. This run fills that.

Configs `configs/experiments/prg-matrix-quote-r1.yaml` and `-r2.yaml`, runner
`scripts/prg/matrix_quote.sh` (user: "Yes, queue it"):

- the 27B on prg, both scaffolds × vanilla, plan-first, tdd and maintainer;
- the whole chains ratelimit (3 steps), txnledger (4) and jpatch (4), one agent per chain, built
  with `yuka tasks materialize` into `build/tasks/chains-quoted`;
- two rounds of two attempts, cells alternating, round 2 in reverse: 96 chains, 352 steps, about
  a day;
- cronspec and gridcalc are left out because of prg's 65,536-token context, not because of any
  result. They belong to the TSUBAME matrix.

**What is read** (`scripts/matrix_profile.py`, dry-run on `prg-strat-budget`): one profile per
scaffold × strategy cell, every layer side by side at the end of the chain. The layers are steps
passed, behaviours missed, mutants the run's own tests detect, the static profile, tokens and
endings. Behaviours and mutants are read at ratelimit `hardening`, txnledger `persistence` and
jpatch `sequences`. jpatch's probe suite and mutants were written while this run waited, before its
first cell (next section), and the config headers were updated then.

**Stated before the run** (two-sided, 0.05, Holm over the three; every run counts):

1. tdd's tests detect a larger share of the mutants than vanilla's (permuted within scaffold ×
   chain);
2. the four strategies differ in the share of behaviours missed (permuted within scaffold ×
   chain);
3. the two scaffolds differ in the share of behaviours missed (permuted within strategy × chain).

The rest is the profile, described and not tested. With eight chains per cell and chain,
single cells do not separate; the tests are on the two factors' main effects.

### Result

**Result (run 2026-11-23 22:33 to 2026-11-24 22:56; `analysis/prg-matrix-quote/profile.md`).** All
16 cells ended with rc 0: 96 chain runs, 352 steps, every step with a reward. No workspace was lost
by the harness, so the two readings of a lost workspace ([E47](#e47)) are identical here. One probe
error, at jpatch `merge` of a run whose code has no `merge`; it is not a probed step.

**The statements:**

| statement | statistic | value | p | Holm at 0.05 |
|---|---|---|---|---|
| 1. tdd's tests detect more mutants than vanilla's | tdd − vanilla | +0.421 | < 0.0001 | holds |
| 2. the strategies differ in behaviours missed | between-strategy sum of squares | +0.002 | 0.9402 | not shown |
| 3. the scaffolds differ in behaviours missed | mswea − terminus2 | -0.002 | 0.8911 | not shown |

Statement 1 holds: tdd runs leave tests that detect 0.46 of the seeded defects, vanilla runs 0.04.
Statements 2 and 3 are not shown: every strategy misses 0.07 to 0.08 of the behaviours and both
scaffolds 0.08. That layer has little room on two of the three chains here (ratelimit 0.01,
txnledger 0.02 at `persistence`; jpatch 0.20), so "not shown" is not evidence that the
configurations are equal on it.

**Every cell** (12 chain runs each, 4 per chain):

| configuration | chains | every step passed | steps passed | behaviours missed, share (sd) | mutants their tests detect, share (sd) | SLOC | function length | complexity | duplication | lint findings | output tokens per chain (k) | steps not ended normally |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mswea × maintainer | 12 | 7/12 | 35/44 | 0.06 (0.10) | 0.12 (0.16) | 582 | 14.2 | 4.1 | 0.009 | 9.4 | 74 | 8 |
| mswea × plan-first | 12 | 7/12 | 31/44 | 0.08 (0.06) | 0.11 (0.18) | 580 | 15.5 | 5.2 | 0.016 | 24.0 | 65 | 3 |
| mswea × tdd | 12 | 8/12 | 33/44 | 0.10 (0.15) | 0.50 (0.12) | 493 | 14.3 | 4.7 | 0.002 | 8.0 | 69 | 10 |
| mswea × vanilla | 12 | 10/12 | 38/44 | 0.07 (0.10) | 0.07 (0.12) | 502 | 16.1 | 5.4 | 0.018 | 7.9 | 62 | 3 |
| terminus2 × maintainer | 12 | 6/12 | 35/44 | 0.10 (0.16) | 0.02 (0.08) | 630 | 20.6 | 5.0 | 0.013 | 10.5 | 121 | 0 |
| terminus2 × plan-first | 12 | 8/12 | 36/44 | 0.06 (0.10) | 0.04 (0.15) | 529 | 17.7 | 5.7 | 0.037 | 18.9 | 106 | 0 |
| terminus2 × tdd | 12 | 8/12 | 34/44 | 0.07 (0.12) | 0.41 (0.16) | 512 | 17.0 | 5.4 | 0.024 | 18.6 | 129 | 0 |
| terminus2 × vanilla | 12 | 3/12 | 30/44 | 0.08 (0.11) | 0.00 (0.00) | 526 | 17.2 | 5.4 | 0.022 | 15.8 | 117 | 0 |

**By factor:**

| configuration | chains | every step passed | steps passed | behaviours missed, share (sd) | mutants their tests detect, share (sd) | SLOC | function length | complexity | duplication | lint findings | output tokens per chain (k) | steps not ended normally |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mswea | 48 | 32/48 | 137/176 | 0.08 (0.10) | 0.20 (0.22) | 539 | 15.0 | 4.9 | 0.011 | 12.3 | 68 | 24 |
| terminus2 | 48 | 25/48 | 135/176 | 0.08 (0.12) | 0.12 (0.21) | 549 | 18.1 | 5.4 | 0.024 | 15.9 | 118 | 0 |
| maintainer | 24 | 13/24 | 70/88 | 0.08 (0.13) | 0.07 (0.13) | 606 | 17.4 | 4.6 | 0.011 | 10.0 | 98 | 8 |
| plan-first | 24 | 15/24 | 67/88 | 0.07 (0.08) | 0.08 (0.17) | 554 | 16.6 | 5.5 | 0.026 | 21.5 | 86 | 3 |
| tdd | 24 | 16/24 | 67/88 | 0.08 (0.14) | 0.46 (0.14) | 502 | 15.7 | 5.1 | 0.013 | 13.3 | 99 | 10 |
| vanilla | 24 | 13/24 | 68/88 | 0.08 (0.10) | 0.04 (0.09) | 514 | 16.7 | 5.4 | 0.020 | 11.8 | 89 | 3 |

**By chain:**

| configuration | chains | every step passed | steps passed | behaviours missed, share (sd) | mutants their tests detect, share (sd) | SLOC | function length | complexity | duplication | lint findings | output tokens per chain (k) | steps not ended normally |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| jpatch | 32 | 15/32 | 80/128 | 0.20 (0.11) | 0.23 (0.23) | 694 | 19.0 | 6.4 | 0.026 | 18.2 | 145 | 17 |
| ratelimit | 32 | 26/32 | 86/96 | 0.01 (0.03) | 0.12 (0.19) | 318 | 8.6 | 2.6 | 0.011 | 3.4 | 43 | 0 |
| txnledger | 32 | 16/32 | 106/128 | 0.02 (0.04) | 0.13 (0.23) | 621 | 22.1 | 6.4 | 0.015 | 20.8 | 91 | 7 |

**txnledger read again at `audit`** (description; the statements name `persistence`):

| configuration | chains | behaviours missed, share (sd) | mutants their tests detect, share (sd) |
|---|---|---|---|
| mswea × maintainer | 4 | 0.03 (0.01) | 0.00 (0.00) |
| mswea × plan-first | 4 | 0.06 (0.08) | 0.09 (0.11) |
| mswea × tdd | 4 | 0.04 (0.06) | 0.45 (0.04) |
| mswea × vanilla | 4 | 0.03 (0.04) | 0.00 (0.00) |
| terminus2 × maintainer | 4 | 0.03 (0.02) | 0.00 (0.00) |
| terminus2 × plan-first | 4 | 0.06 (0.08) | 0.00 (0.00) |
| terminus2 × tdd | 4 | 0.01 (0.01) | 0.43 (0.21) |
| terminus2 × vanilla | 4 | 0.03 (0.01) | 0.00 (0.00) |

**The profile, as description (nothing here is tested).**

- **Hidden suites.** Every step passed in 32 of 48 mini-swe-agent chains and 25 of 48 Terminus-2
  chains. The cells range from 3 of 12 (Terminus-2 × vanilla) to 10 of 12 (mini-swe-agent ×
  vanilla); the strategies lie between 13 and 16 of 24. Both differences were seen by looking and
  are stated for the fresh sample ([E48](#e48)).
- **Tests left.** Only tdd leaves tests that detect many seeded defects (0.50 and 0.41 by
  scaffold); the other cells are between 0.00 and 0.12. At txnledger `audit` the picture is the same
  (0.45 and 0.43 against 0.00 to 0.09).
- **Static profile.** mini-swe-agent code has shorter functions (15.0 against 18.1 lines) and less
  duplication (0.011 against 0.024). maintainer code is the largest (606 lines) and has the lowest
  complexity (4.6). plan-first has the most lint findings (mean 21.5, median 17 against 10 to 11),
  with three runs above 39.
- **Cost and endings.** Terminus-2 uses 118k output tokens per chain, mini-swe-agent 68k. 24
  mini-swe-agent steps ended with a non-zero agent exit (the known prg context limit), 17 on jpatch
  and 7 on txnledger; no Terminus-2 step did. By strategy: tdd 10, maintainer 8, plan-first 3,
  vanilla 3.
- **The last txnledger step is not easy in whole chains.** 15 of 32 chains fail the hidden suite at
  `audit`. 11 of the 15 miss exactly one of 87 tests, and 10 of those the same one: a file in which
  an entry names itself as the transaction it reverses must be refused (the instruction says "the id
  of *another* transaction in the file"). On the probe layer 19 of 32 runs miss the same behaviour
  group. The calibration of 2026-11-16 ([E19](02-budgeted-handoff-matrices.md#e19)) called this "one
  gotcha test"; it is a stated behaviour, and it decides "every step passed" for about a third of the
  txnledger chains.
- **Rounds.** Round 1 and round 2 agree: every step passed 27 and 30 of 48, behaviours missed 0.07
  and 0.08, tdd's tests 0.51 and 0.41.

**Against the unquoted TSUBAME runs ([E47](#e47); other host, other protocol, not pooled).** The same
on both: tdd's tests, the scaffolds' static profile and token cost. Not the same: there
mini-swe-agent code missed fewer behaviours (0.08 against 0.14) and tdd had the fewest chains with
every step passed; here the scaffolds are equal on behaviours missed and tdd has the most.

**Limits.** One model, three chains, prg (NVFP4, SGLang, 65,536-token context; a quarter of
mini-swe-agent's jpatch steps end on that limit). Four runs per cell and chain: single cells do not
separate, and the two tests that were not shown had little room to show anything. The probe suites,
the seeded defects and the references come from one author
([`status.md`](../status.md#open-points-the-records-name)).

> *Note, 2026-11-24 (analysis rule changed before any cell was read):* a run whose workspace download
> failed after the verifier had run is left out of behaviours missed and tests and is counted in the
> report, instead of being read as missing every behaviour; `--lost-as-missed` gives the reading stated
> here. The reason and the four runs that showed it are in [E47](#e47). Both readings are to be
> reported for the statements.

<a id="e43"></a>

## E43 · jpatch probe suite and seeded defects — finished

- **Status:** finished 2026-11-23 (suite written, three reference defects repaired, mutants read)
- **Host:** laptop (no GPU) · **Configs:** – (`scripts/probes/probe_jpatch.py`,
  `scripts/seeded/read_jpatch.py`) · **Jobs:** –
- **Dates:** 2026-11-23
- **Heading in the original notes:** jpatch probe suite and seeded defects (laptop, 2026-11-23; no points)

Until now only ratelimit, txnledger and gridcalc had the full instrument. `scripts/probes/probe_jpatch.py`
adds jpatch (user: "Yes, write them"):

- 147 checks in 30 behaviour groups over `apply`, `diff`, `merge` and `sequences`;
- a model of the package written from the four step instructions (apply, `make_patch` in both array
  modes, `invert_patch`, `merge` in both array modes), compared on random documents, patches and
  merges, plus targeted checks of sentences the hidden suites do not test;
- the exact comparisons of the `lcs` and `diff3` modes use only arrays whose alignment is unique at
  every level, because the instruction allows any longest common subsequence;
- what the instructions leave open is listed in the module text and not checked.

It is wired into `scripts/probe_steps.py`, `scripts/tests_left.py`, `scripts/seeded/mutate.py` and
`scripts/matrix_profile.py` (jpatch is read at `sequences`).

**The reference solution failed three checks**, each kept in a behaviour group of its own. They
were defects of the reference, not of the checks:

| check | what the reference did |
|---|---|
| `apply/unhashable_op` | an `op` that is a list or an object raised `TypeError`, not `InvalidPatch` |
| `diff/invert_dash_member` | `invert_patch` turned the member name `-` of an object into an array index, so the inverse could not be applied |
| `diff/invert_shifted_move` | `invert_patch` looked up a `move` target before removing `from`, and raised where `apply_patch` succeeds |

Repaired the same day (user: "Yes, repair them") in every step's copy of `ops.py` and `diff.py`
under `tasks/chains/jpatch/steps/*/solution/files/jpatch/`. `validate_patch` now rejects an `op`
that is not a string. `invert_patch` looks a target up in the document the operation is applied to
(for a `move`, the one without `from`) and turns `-` into an index only inside an array. The
reference passes its four hidden suites and all 147 checks. The hidden suites, the instructions
and the task image are unchanged, so no agent run is affected; oracle runs of jpatch before this
date used the old reference. Synced to prg before the matrix run's first cell; not synced to
TSUBAME (a job is queued there).

> *Clean-up note, 2026-11-24:* the repaired jpatch reference was synced to the cluster on 2026-11-23
> 23:56 and passed the CPU rehearsal there (job 9541482, [E44](#e44)).

**Seeded defects** (`scripts/seeded/mutate.py --chain jpatch`, `analysis/seeded/mutants_jpatch.csv`,
`analysis/seeded/survivors_jpatch.csv`, `analysis/seeded/report_jpatch.md`; my readings by change
in `scripts/seeded/read_jpatch.py`, which writes the jpatch entries of `equivalent.json`). On the
repaired reference:

| step | mutants | pass the hidden suites | read as equivalent or open | defects | the probe suite detects |
|---|---|---|---|---|---|
| `apply` | 206 | 24 | 8 | 16 | 16 |
| `diff` | 296 | 25 | 10 | 15 | 15 |
| `merge` | 327 | 28 | 14 | 14 | 14 |
| `sequences` | 487 | 36 | 21 | 15 | 15 |
| all | 1316 | 113 | 53 | 60 | 60 |

- **First draft, on the reference before the repair** (1306 mutants, 101 survivors): the suite
  detected 45. I read the 56 it missed: 41 are equivalent to the reference, 9 change something the
  instruction leaves open (exception messages, Unicode digits as indices, which longest common
  subsequence), and 6 were holes in the suite, three distinct changes.
- **The three holes are closed:** `json_equal(True, False)` returning true, `invert_patch` on an
  array that holds strings looking like index tokens, and positions in a same-length gap of three
  or more elements that follows removals.
- **After the repair** the mutants were regenerated, because the reference's code changed. 12 more
  survive; 9 are defects in the repaired lines and all are detected, and 3 are one open change (the
  inverse of a `move` with `from == path`). None of the 53 excluded survivors is detected (the
  negative control).
- The 60/60 is after closing the holes on these mutants, so it is a fit, not a test of the suite.
  The first draft's 45 of 51 defects is the honest detection rate.

**On stored agent code:**

- After `merge` (TSUBAME writer pass, unquoted): 18 of 19 code bases that pass the hidden suites
  miss at least one behaviour, 12 of them one outside the three the reference misses; the mean is
  2.95 of 25 behaviour groups. I read four by hand and all are faults against stated behaviour:
  `MISSING` left in merged documents as a value, errors without `index`, a self-move raising
  `PointerError`, and `invert_patch` losing the document after a root replace.
- After `sequences` (`prg-jpatch-seq-quote-r1`, 39 hidden-passing hand-off runs): the checks of
  `sequences` itself find nothing new: the one that fails, in six runs, is the defaults check, and
  it fails on the `merge` fault those runs inherited. The faults are in the earlier steps' behaviour.
- Two of the reference's own defects are common in agent code too: `diff/invert_shifted_move` in 25
  of 39 and `apply/unhashable_op` in 22 of 39 after `sequences`.

Limits: the tests-left measure needs a run's tests to import on the reference, so tests that
import an agent's own module names do not count (as for the other chains). cronspec and txnledger
`audit` still have no probe suite.

> *Clean-up note, 2026-11-24:* both were written on 2026-11-24: [E45](#e45), [E46](#e46).

<a id="e44"></a>

## E44 · Strategy matrix with two models (`tsubame-matrix-quote`) — finished

- **Status:** **finished** 2026-12-06 (27B half finished 2026-11-25; 35B-A3B TP=1 half finished 2026-12-01, 51 outage trials resumed and finished 2026-12-06); read and audited 2026-12-07/08
- **Host:** TSUBAME (`node_q` for both models after `node_h` 9542393 was retired on 2026-11-29) · **Configs:** `tsubame-matrix-quote` ·
  **Jobs:** 9541482 (CPU rehearsal, passed), 9542390, 9542392 (27B, ended 2026-11-25), 9542393 (35B-A3B `node_h`, cancelled after 128 h `qw`), 9618209/9618210 (fast-fail on `VLLM_PORT`), 9624345/9624346 (35B-A3B `node_q`, ended 2026-12-01), 9637259/9637261 (swapped before start), 9640495/9640496 (`resume2`, lock check), 9652166 (rehearsal), 9652438/9652439 (`resume3`, task-tree preflight), **9689599/9689600** (`resume3`, completed 2026-12-06)
- **Dates:** prepared 2026-11-23 23:56; rehearsal 2026-11-24; 27B ran 2026-11-25; 35B-A3B completed 2026-12-06; analyzed 2026-12-07/08
- **Heading in the original notes:** The strategy matrix with two models (prepared 2026-11-23, user OK
  "Yes, prepare it"; nothing submitted)

### Design and statements made before submission

Direction check with the user on 2026-11-23 (second time that day): the project is the matrix
scaffold × model × strategy read as one quality profile per configuration. The two results before
this section (second model on one step, [E38](#e38); effort on one step, [E41](#e41)) are one-layer
reads and feed cells
of the profile; they are not the story. This pass is the matrix itself with the model factor.

Config `configs/experiments/tsubame-matrix-quote.yaml`, run once per model env:

- Qwen3.8-27B-FP8 at effort medium (node_q) and Qwen3.6-35B-A3B (node_h), side by side;
- both scaffolds × vanilla, plan-first, tdd, maintainer: 16 configurations;
- all five chains whole under the protocol of 2026-11-19 (`build/tasks/chains-quoted`): ratelimit
  3 steps, txnledger 4, jpatch 4, cronspec 3, gridcalc 3; one agent does every step;
- four attempts: 320 chains, 1,088 chain steps, plus the canary;
- no chain is left out for a model. The 35B-A3B is at the floor on gridcalc's hidden suite, and
  its profile there is still that configuration's profile.

**Read** (`scripts/matrix_profile.py`, extended for the model factor and for gridcalc at
`restructure`; the prg read-out is unchanged by it): one profile per configuration with every layer
side by side at the end of the chain: hidden steps passed, share of behaviours missed, share of
seeded defects the run's own tests detect, static profile, tokens and endings. Behaviours and tests
are read on the four chains with a suite on 2026-11-23: ratelimit `hardening`, txnledger
`persistence`, jpatch `sequences`, gridcalc `restructure`. cronspec has no suite and txnledger's
stops before `audit`; both enter hidden, static and cost. A suite written later adds to the
description and does not enter the statements.

**Stated before submission** (header of the config; two-sided, 0.05, Holm over the four; every run
counts):

1. tdd's tests detect a larger share of the mutants than vanilla's (within model × scaffold × chain);
2. the four strategies differ in the share of behaviours missed (within model × scaffold × chain);
3. the two scaffolds differ in it (within model × strategy × chain);
4. the two models differ in it (within scaffold × strategy × chain).

Everything else is the profile, described and not tested. With 4 chains per configuration and
chain, single configurations cannot be told apart; the statements are on main effects.

Dry runs of the read-out before submission (2026-11-24, stored unquoted runs, the numbers mean
nothing): the 48 gridcalc chains of `tsubame-strat-budget-gridcalc2` (gridcalc at `restructure`,
25 behaviours, 19 mutants), and `tsubame-strat-budget` + `prg-strat-budget` with the two hosts
standing in for two models (120 chains; all four statements and the per-model tables are
produced). The second one first crashed on a model × chain group with no runs; the per-model
tables now skip empty groups.

### Sizing and state on the cluster

**Sizing** from the step times of the stored TSUBAME runs per chain and scaffold (fourth steps
taken as the chain's mean):

| job | resource | in flight | expected | walltime | points |
|---|---|---|---|---|---|
| 27B, mini-swe-agent | node_q | 8 | 8.5 h | 11:00:00 | about 1.8 |
| 27B, Terminus-2 | node_q | 8 | 12.5 h | 16:00:00 | about 2.6 |
| 35B-A3B, both scaffolds | node_h | 16 | 6.5 h | 09:00:00 | about 2.7 |

About 7.1 pt expected; 9.0 pt deducted at submission, which is the most it can cost. With three
attempts it is about 5.4 pt. The balance is 134.28 pt with job 9500086's deposit not yet settled.

**State on the cluster (2026-11-23 23:56).** The queue was empty, so the repo was synced:
`src/` (four files were older: `tasks.py`, `cli.py`, `handoff.py`, `analysis/loader.py`),
`tasks/chains` with txnledger `audit`, jpatch `sequences` and the repaired jpatch reference, the
configs and `job_rehearsal.sh`. `tasks/derived` was left as it is there. No image changed: the five
staged chain SIFs are used. `build/tasks/chains-quoted` is materialised against them (12 later
steps quote, no first step does). Job scripts:

- `build/qsub/tsubame-matrix-quote-qwen3.8-27b-fp8-rmed/` (`…__mswea.sh`, `…__terminus2.sh`);
- `build/qsub/tsubame-matrix-quote-qwen3.6-35b-a3b/` (one script).

They differ from the last scripts that ran clean (gridcalc2 and job 9500086) only in the
experiment name and walltime. No `tsubame-matrix-quote*` job dir exists.

### Rehearsal and submission

**Rehearsal first.** `src/` and the tasks changed on the cluster, so the CPU rehearsal comes
before any GPU job. `job_rehearsal.sh` now also builds `chains-quoted`, checks the quoting step by
step and that it is the tree its oracle part runs; that part is the first run of `audit`,
`sequences` and the repaired jpatch reference under singularity. `h_rt` is 01:30:00 (about
0.02 pt). Three submissions, each needing an OK:

1. the rehearsal, `qsub -g tga-aca-bench scripts/tsubame/job_rehearsal.sh` from `~/yuka`;
2. the 27B jobs, `build/qsub/tsubame-matrix-quote-qwen3.8-27b-fp8-rmed/submit_all.sh`;
3. the 35B-A3B job, `build/qsub/tsubame-matrix-quote-qwen3.6-35b-a3b/submit_all.sh`.

**Rehearsal submitted 2026-11-24 11:54 with the user's OK ("Yes, submit it"):** job **9541482**,
cpu_4, running on r20n10 from 11:54:44; 0.02 pt deducted (balance 134.89; job 9500086 had settled
at 0.57 pt). Log `~/yuka/logs/yuka-rehearsal.o9541482`.

**Rehearsal result (job 9541482, 11:54:57–12:42:29, 48 min, exit status 0): 0 failures** in all
parts. The two new checks pass: 12 later steps of `chains-quoted` quote the earlier requests and no
first step does, and it is the tree the oracle part runs. That part ran 30 trials (5 attempts ×
canary and five chains), every one of the 17 chain steps five times, with no exception and every
step rewarded 1, including txnledger `audit` (87 of 87 hidden tests) and jpatch `sequences` (104
of 104) with the repaired reference.

**GPU jobs submitted 2026-11-24 13:01 with the user's OK ("Yes, submit all"):**

| job | cells | resource | h_rt |
|---|---|---|---|
| **9542390** | 27B, mini-swe-agent × 4 strategies | node_q | 11:00:00 |
| **9542392** | 27B, Terminus-2 × 4 strategies | node_q | 16:00:00 |
| **9542393** | 35B-A3B, both scaffolds × 4 strategies | node_h | 09:00:00 |

All `qw` at 13:01; 9.00 pt deducted (balance 125.89). Before submission: queue empty, no
`tsubame-matrix-quote*` job dir, 8 cells per model at 4 attempts, agents and job script with the
laptop's checksums. Job dirs `$JOBS_DIR/tsubame-matrix-quote__<agent>__<model>__<strategy>`, stdout
`build/qsub/tsubame-matrix-quote-<model>/logs/*.o<job id>`. Nothing in `src/` or `tasks/` is to be
synced to the cluster while these wait or run.

> *Note, 2026-11-25 05:46 (start of the 27B jobs):* 9542390 started 05:24 on r3n2 and 9542392
> started 05:25 on r22n10, after 16 h 23 min in the queue; 9542393 (35B-A3B, node_h) is still `qw`.
> Both servers were ready within seven minutes (probe: `finish_reason` stop, thinking budget kept,
> reasoning effort medium). Canaries: 7 of 8 rewarded 1; the Terminus-2 × maintainer canary passed
> 1 of 2 tests, the known `n=0` validation. The four strategy cells of a job run side by side. Of
> the 11 step manifests written by 05:46, none records a failed workspace download. The walltime
> ends 16:24 (9542390) and 21:25 (9542392).
>
> *Note, 2026-11-25 21:58 (end of the 27B jobs):* 9542390 ended 13:48 (8 h 24 min of 11 h) and
> 9542392 ended 18:22 (12 h 57 min of 16 h), both inside the walltime, all eight cells rc 0 with 20
> chain runs each. 9542393 (35B-A3B, node_h) is still `qw` after 33 h; the scheduler names full
> and temporarily unavailable nodes. Nothing is read yet. Counted on the cluster before the fetch:
> 3 chain runs have a step without a reward (gridcalc: mini-swe-agent × tdd `recalc`,
> mini-swe-agent × vanilla `restructure`, Terminus-2 × vanilla `recalc`), and 11 steps have a
> reward but a failed workspace download, all on txnledger (`audit` 7, `persistence` 4; tdd 7,
> maintainer 3, plan-first 1; mini-swe-agent 7, Terminus-2 4). The fault again falls mostly on
> tdd, so the tdd statement is to be given under both readings (E47's rule and
> `--lost-as-missed`). The fetch of the eight job dirs started 21:58.
>
> *Note, 2026-11-26 13:16 (points):* the deposits of the two 27B jobs are settled: the group shows
> a deposit of 3.60 pt (the hold of 9542393, 0.5 × 0.8 × 9 h) and a balance of 126.89, against 9.00
> and 125.90 while all three were held. The 27B half therefore cost 5.40 − 0.99 = 4.41 pt.
> *(Corrected 2026-11-26 23:40: this is the charging rule of the cluster guide, 0.25 × (0.7 × actual +
> 0.1 × requested hours): 1.745 pt for 8.40 h of 11 h and 2.666 pt for 12.95 h of 16 h; the first
> wording, "9 and 13 started hours at 0.2 pt/h", gave the same sum by coincidence.)* 9542393 is still `qw`, 48 h after submission; the last `node_h` job
> (9500086, [E38](#e38)) waited about as long.
>
> *Note, 2026-11-29 21:46 (35B-A3B moved from `node_h` TP=2 to two `node_q` TP=1 jobs with the user's OK):*
> after 128 h in `qw` on `node_h` (`0.55256` priority had dropped from rank 21/66 to 52/82 behind higher-priority
> jobs), unused 9B/4B weights and tarballs were removed from `$HOME/yuka-gs` (`42 / 125 GB` used),
> `Qwen/Qwen3.6-35B-A3B` (`67 GB`) was staged persistently on `cpu_16` (job **9617868**, 55 s, ~0.005 pt), and
> free 3-min trials **9618006** / **9618033** (`gpu_1=1`, 0.00 pt) verified that the model loads cleanly onto one
> `95,830 MiB` H100 (`65.45 GiB` in 44.8 s, entering piecewise CUDA graph capture with zero OOM). Job **9542393**
> was deleted (`3.60 pt` hold released) and replaced on the unchanged `chains-quoted` build by two `node_q=1`
> (`TP=1`, `VLLM_PORT=auto`, label `qwen3.6-35b-a3b-tp1`) jobs via `--bundle-by agent`: **9618209**
> (`mini-swe-agent` × 4 strategies, `h_rt=10:00:00`, 2.00 pt deposit) and **9618210** (`Terminus-2` × 4
> strategies, `h_rt=15:00:00`, 3.00 pt deposit).
>
> *Note, 2026-11-30 03:27 / 08:38 (start and fast-fail of 9618209 and 9618210):* both `node_q` jobs started after
> 4 h 57 min in `qw` (02:42:59 on r4n6 and r21n8), loaded `Qwen3.6-35B-A3B` in 46.6 s (`65.45 GiB`), captured CUDA
> graphs, and allocated **`15.95 GiB` (`791,434` KV cache tokens, `6.04×` at 131k)** on one H100 — proving `TP=1`
> capacity end to end — then exited at 02:46:10 before any cell ran (`0.65 pt` settled total; balance `126.23` with
> `9542393`'s `3.60 pt` hold still settling) because `export VLLM_PORT=auto` in `configs/tsubame.env` leaked into
> Apptainer, where vLLM's own `vllm/envs.py:get_vllm_port` parses `$VLLM_PORT` as an integer distributed port
> (`ValueError: VLLM_PORT 'auto' must be a valid integer`). Fixed by changing `configs/tsubame.env` (and
> `.example`) to `unset VLLM_PORT` so `tsubame-vllm.yaml`'s `port: ${VLLM_PORT:-auto}` still selects a free port in
> `yuka serve` without setting `$VLLM_PORT` in the container. No `tsubame-matrix-quote__*__qwen3.6-35b-a3b-tp1*`
> job dir was created; awaiting user OK to re-submit `submit_all.sh`.
>
> *Note, 2026-11-30 11:24 (re-submitted with the user's OK, "OK."):* **9624345** (`mini-swe-agent` × 4 strategies,
> `node_q=1`, `h_rt=10:00:00`, 2.00 pt deposit) and **9624346** (`Terminus-2` × 4 strategies, `node_q=1`,
> `h_rt=15:00:00`, 3.00 pt deposit) are `qw` (`deposit = 8.60` including `9542393`'s settling `3.60 pt` hold,
> `balance = 121.23`).
>
> *Note, 2026-11-30 20:31 (both `node_q` jobs running):* **9624345** started `20:16:06` on `r13n10` (`8 h 52 min`
> `qw`, server ready `20:19:50` at `:40327`) and **9624346** started `20:18:17` on `r4n6` (`8 h 54 min` `qw`,
> server ready `20:21:59` at `:56219`). Both passed `/health`, `tools` probe (`1.1 s`), and `thinking_budget`
> enforcement (`budget: 64`, `finish_reason: stop`), and all eight `tsubame-matrix-quote__*__qwen3.6-35b-a3b-tp1__*`
> cell directories are running in parallel. Walltimes end `06:16` (`9624345`) and `11:18` (`9624346`).
>
> *Note, 2026-12-01 09:39 (end of 9624345 and 9624346; pre-analysis operational gate, results kept unread):*
> **9624345** ended `01:44:11` (`5 h 28 min` of `10 h`, ~`1.21 pt` expected) and **9624346** ended `04:17:59`
> (`8 h 00 min` of `15 h`, ~`1.78 pt` expected), all eight cells `rc=0`, job dirs fetched locally (`51 MB` tar).
> Pre-read integrity check found that during a single **77-minute cluster-wide outbound-NAT window**
> (`2026-11-30 21:43:55 – 23:00:33 JST`, hitting both `r13n10` and `r4n6` simultaneously), Harbor's
> `singularity/bootstrap.sh` hung in `apt-get update -qq` and blocked at `singularity.py:462`
> (`EnvironmentStartTimeoutError` after `900.0 s`, `agent_execution: null`, `step_results: null`, `0` tokens) on
> **51 trials** (`41/160` chain trials + `10/32` canaries: `mswea` `21` chains + `4` canaries; `terminus2` `20`
> chains + `6` canaries; `0/192` in the 27B jobs). Outside `21:43–23:00 JST`, `141/141` trials started cleanly;
> workspace-download failures on completed steps were only `3` (`mswea`: `maintainer` cronspec `zones` ×1, `tdd`
> txnledger `audit` ×2). Outcome scores and `matrix_profile.py` are kept unread pending user decision on resuming
> the `51` unstarted `EnvironmentStartTimeoutError` trials (`harbor jobs resume -f EnvironmentStartTimeoutError`).
>
> *Note, 2026-12-01 09:49 (resume of the 51 unstarted trials submitted with the user's OK, "OK."):* local incomplete
> `qwen3.6-35b-a3b-tp1` dirs and unread `probes.csv` were deleted first; **9637259** (`mswea-resume`, `node_q=1`,
> `h_rt=03:00:00`, `0.60 pt` deposit) and **9637261** (`terminus2-resume`, `node_q=1`, `h_rt=04:30:00`, `0.90 pt`
> deposit) are `qw` (`deposit = 4.50` including `9624346`'s settling `3.00 pt` hold; `9624345` settled at `1.21 pt`,
> `balance = 124.12`). Each script rewrites `agents[*].base_url` in the cell's `config.json` to `$YUKA_BASE_URL`,
> removes top-level `result.json`, and runs `harbor job resume -p <cell_dir> -f EnvironmentStartTimeoutError -f CancelledError`.
>
> *Note, 2026-12-01 14:00 (the queued resume scripts would fail on start; a second form is prepared, nothing
> submitted or deleted):* written by the session that took over from the one above. 9637259 and 9637261 are
> still `qw`. Checked in Harbor 0.25.0, the version on the laptop and on the cluster (`harbor/job.py`,
> `_init_remaining_trial_configs`): a resume matches the planned trials against the stored `config.json` of
> every existing trial, and the comparison includes `base_url`. The queued scripts rewrite the address only
> in the cell's `config.json`, so every finished trial is unmatched and Harbor stops with
> `ValueError: Existing trial config does not match planned job config.` unless the new port happens to be
> the old one (40327 and 56219). Reproduced on a copy of a finished 27B cell on the laptop: stored address,
> 20 of 20 trials matched; rewritten address, the ValueError. If the queued jobs start, each costs about four
> minutes of GPU, removes the cells' `result.json` and the 51 unstarted trial dirs and rewrites the cell
> `base_url`; no finished trial is touched. Their walltimes are also short: by the chain times of 9624345 and
> 9624346 the slowest cells need up to about 3 h (mini-swe-agent × tdd, 8 trials) and about 5 h
> (Terminus-2 × maintainer, 7 trials) at two in flight, against 3 h and 4.5 h requested.
>
> Prepared in `scripts/tsubame/e44_resume/` and copied to
> `build/qsub/tsubame-matrix-quote-qwen3.6-35b-a3b-tp1/` on the cluster: `resume_prepare.py`,
> `…__mswea-resume2.sh` (`node_q=1`, `h_rt=04:00:00`), `…__terminus2-resume2.sh` (`node_q=1`,
> `h_rt=07:00:00`), `submit_resume2.sh`. `resume_prepare.py` rewrites the address in the cell config and in
> every trial config (originals kept under `$JOBS_DIR/pre-resume-e44/`; each trial's `result.json` keeps the
> address it ran with), refuses to remove a trial that has agent output, and has Harbor confirm the cell
> before anything is removed. The cell's `result.json` stays, so the job id is kept. Concurrency, server
> profile and task build are those of 9624345 and 9624346. Dry check on the eight real cells on the login
> node with the stored address, changing nothing: 24 of 24 trials matched in every cell; 25 + 26 = 51 trials
> to run (mini-swe-agent 5/6/8/6 and Terminus-2 6/7/6/7 for vanilla/plan-first/tdd/maintainer). The eight job
> dirs as they were are in `~/yuka-gs/e44_35b_tp1_jobs.pre-resume.tar.gz` (53 MB).
>
> Checked by exception type and time only: none of the 22 step-level exceptions of the 35B-A3B half
> (verifier timeout 14, of which gridcalc `recalc` 9; memory limit 4; token budget 3; agent timeout 1) falls
> in the outage window, so the 51 unstarted trials are all the outage took. What had been seen of the
> 35B-A3B half before the resume was decided: canary rewards, exception types and times, and which steps
> have no reward. No chain reward, probe result or profile was read; `probes.csv` was deleted unread.
> Waiting for the user's OK to delete 9637259 and 9637261 and submit the second form (deposit
> 0.80 + 1.40 pt; about 1.5 pt expected by the charging rule).
>
> *Note, 2026-12-01 14:07 (the two queued jobs deleted and the second form submitted with the user's OK, "Yes,
> swap them"):* 9637259 and 9637261 were still `qw` at 14:06 and were deleted; neither had started, the eight
> cells were as backed up. With the scripts' checksums on the cluster equal to the laptop's, **9640495**
> (`…__mswea-resume2`, `node_q=1`, `h_rt=04:00:00`) and **9640496** (`…__terminus2-resume2`, `node_q=1`,
> `h_rt=07:00:00`) were submitted at 14:06:34, both `qw`. Group points after submission: deposit 3.70 (2.20
> for these two, 1.50 of the deleted jobs not yet returned), balance 123.15.
>
> *Note, 2026-12-02 02:14 (both `resume2` jobs running):* **9640495** started `02:09:55` on `r3n8` (`12 h 03 min` `qw`,
> server ready `02:13:32` at `:54611`) and **9640496** started `02:10:16` on `r23n1` (`12 h 04 min` `qw`, server ready
> `02:13:47` at `:40785`). Both passed `/health`, `tools` probe (`1.1 s`), and `thinking_budget` enforcement
> (`finish_reason: stop`), `resume_prepare` verified `24/24` trial matches after rewriting stored `base_url`, and
> `harbor job resume` removed and started only the `51` `EnvironmentStartTimeoutError` trials (`25` + `26`). Walltimes
> end `06:10` (`9640495`) and `09:10` (`9640496`).
>
> *Correction, 2026-12-02 02:30 (from the job stdout and the cell logs in `~/yuka/logs/`):* the second form
> **ran none of the 51 trials**. Both jobs ended after about 5 min (`9640495` at `02:15:18`, `9640496` at `02:15:31`).
> All eight cells ended `rc=1` within seconds of the server becoming ready. In every cell `harbor job resume` raised
> `FileExistsError: Job directory … already has a lock.json that does not match the resolved job lock`
> (`harbor/job.py:975`, `_write_job_lock`). `resume_prepare.py` rewrites the stored server address in the cell's
> config, but Harbor 0.25 also compares the job dir's `lock.json`, which still holds the old address.
> The cells now hold 19/18/16/18 (mswea vanilla/plan-first/tdd/maintainer) and 18/17/18/17 (Terminus-2) trials with
> a result. The 51 trials are still to run. The two jobs cost about 2 × 5 min of `node_q`; the deposit settles later.
> Nothing was resubmitted. A third form needs the `lock.json` handled and the user's OK. Separately, the laptop repo was
> synced to `~/yuka` at `02:18`, after both jobs had ended. That sync carried the TSUBAME AI-agent policy fixes
> (`docs/tsubame.md`, "AI-agent policy"), so the CPU rehearsal is due before the next GPU job.
>
> *Note, 2026-12-02 03:00 (third form prepared, not submitted).*
> - **Cause.** `scripts/tsubame/e44_resume/lock_diff.py` (new, read-only) builds the job lock the way `job.run()`
>   does and compares it field by field. On copies of all eight cells, the only differing field was `agent.base_url`,
>   in 24/24 trial entries. Task digests, `n_concurrent_trials` (2) and the retry config matched, after the 02:18 sync.
> - **Fix.** `resume_prepare.py` now also rewrites the address in the cell's `lock.json`, which is backed up first.
>   Its preflight now also requires the resolved lock to equal `lock.json`, and restores every file if not.
> - **Tested on the copies.** All eight cells pass with the resolved lock equal to the stored one. They would run
>   25 (mswea: 5/6/8/6) and 26 (Terminus-2: 7/7/6/6) trials: the 51. A copy whose lock differed in
>   `n_concurrent_trials` was refused, and its files were left byte-identical.
> - **Same serving setup.** The vLLM command line equals that of jobs 9624345/9624346. The sync changed only
>   comments in `qwen3.6-35b-a3b-tp1.env`, and added three serving flags whose variables are unset. The
>   agent code (`src/yuka/harbor/agents.py`) is unchanged, so the 51 trials remain poolable with the rest of the half.
> - **Scripts.** `…__mswea-resume3.sh` (`node_q=1`, `h_rt=04:00:00`) and `…__terminus2-resume3.sh` (`node_q=1`,
>   `h_rt=07:00:00`) are the second form with new job names. They and the fixed `resume_prepare.py` are staged in
>   `~/yuka/build/qsub/tsubame-matrix-quote-qwen3.6-35b-a3b-tp1/`, with matching checksums; the second-form helper
>   is kept there as `resume_prepare.resume2.py`.
> - **Cost.** Deposit 2.20 pt; about 1.7 pt expected if the worst cells take 3 h and 5 h, as in 9624345/9624346.
> - **Before submission.** The CPU rehearsal must pass first, and the user's OK is needed.
>
> *Note, 2026-12-02 13:24 (user's OK, "Yes, submit both": the rehearsal now, the GPU pair once it passes).*
> The queue was empty at 13:23. CPU rehearsal **9652166** (`scripts/tsubame/job_rehearsal.sh`, `cpu_4=1`,
> `h_rt=01:30:00`) was submitted at 13:24 from `~/yuka`, `qsub -g tga-aca-bench`.
>
> *Note, 2026-12-02 14:11 (third form submitted).* Rehearsal 9652166 ran 13:24–14:08 on `r3n8` with **0 failures**.
> It covered all ten parts, including the job scripts' new `${T4TMPDIR:?}` line. Then, from
> `~/yuka/build/qsub/tsubame-matrix-quote-qwen3.6-35b-a3b-tp1/` with `submit_resume3.sh`, **9652438**
> (`…__mswea-resume3`, `node_q=1`, `h_rt=04:00:00`) was submitted at 14:10:51 and **9652439**
> (`…__terminus2-resume3`, `node_q=1`, `h_rt=07:00:00`) at 14:10:56. Both were `qw`. Group points
> after submission: deposit 2.22, balance 124.33.
>
> *Note, 2026-12-03 06:00 (third form refused by its own preflight; cause found and repaired).*
> - **What happened.** 9652438 (`r6n6`) and 9652439 (`r19n2`) started at about 05:11, after 15 h `qw`. The servers
>   were ready at 05:14, and both jobs ended at 05:15. In all eight cells `resume_prepare` refused with "resolved
>   job lock DIFFERS FROM lock.json" and put the files back, so no trial ran and nothing in the cells changed.
> - **Cause.** `lock_diff.py` showed a different `task.digest` for the 20 chain trials of each cell; the 4
>   `hello-yuka` canaries were unchanged. CPU rehearsal 9652166 re-materializes `build/tasks/chains-quoted`, the
>   dataset of this experiment, from `tasks/chains` (`job_rehearsal.sh` lines 63–65). The 2026-12-02 sync had just
>   updated `tasks/chains`: the five chain READMEs and the repaired cronspec `zones` reference solution. So the
>   rehearsal replaced the task tree the 35B-A3B half ran on. The changed files are not shown to agents and are not
>   hidden tests, but Harbor requires the exact tree. Without the lock check the 51 trials would have run on a
>   different task version from the rest of the half.
> - **Repair.** The tree was rebuilt in a scratch directory with `yuka tasks materialize`, from the cluster's
>   `tasks/chains` with the six files as they were before the sync. That rebuild reproduced the lock's digest for
>   all five chains. It was then moved into `build/tasks/chains-quoted`; the rehearsal's tree is kept at
>   `~/yuka-gs/tmp/e44-restore/chains-quoted.from-rehearsal-9652166`.
> - **Checked after the repair.** The task digests equal the lock (`digest_check.py`). `resume_prepare` on fresh
>   copies of all eight cells is `ok` with the resolved lock equal: 25 + 26 = 51 trials planned.
> - **Cost and next step.** The two jobs cost about 2 × 5 min of `node_q`. The staged `…-resume3.sh` scripts are
>   unchanged and can be submitted again with the user's OK. Run no rehearsal before then, because it would rewrite
>   the tree again.

### After the runs

After the runs: check each job's stdout (probe line, canaries, no step without a reward), fetch
the 16 job dirs, then

    uv run python scripts/probe_steps.py jobs/tsubame-matrix-quote__* --out analysis/tsubame-matrix-quote/probes.csv
    uv run python scripts/matrix_profile.py analysis/tsubame-matrix-quote/probes.csv \
        --experiment tsubame-matrix-quote --stated-chains ratelimit txnledger jpatch gridcalc \
        --out analysis/tsubame-matrix-quote/profile.md

(`--stated-chains`: cronspec got its suite on 2026-11-24, after submission; it is shown in the
tables and stays out of the four statements.)

**Result recorded below** in the [2026-12-08 E44 completion and result addendum](#e44-result-2026-12-08).

> *Note, 2026-11-24 (analysis rule changed before any cell was read):* a run whose workspace download
> failed after the verifier had run is left out of behaviours missed and tests and is counted in the
> report, instead of being read as missing every behaviour; `--lost-as-missed` gives the reading stated
> here. The reason and the four runs that showed it are in [E47](#e47). Both readings are to be
> reported for the statements.

<a id="e45"></a>

## E45 · cronspec probe suite and seeded defects — finished

- **Status:** finished 2026-11-24 (the repaired reference is on the laptop only; its sync to TSUBAME and
  prg waits for the running jobs)
- **Host:** laptop (no GPU) · **Configs:** – (`scripts/probes/probe_cronspec.py`,
  `scripts/seeded/read_cronspec.py`) · **Jobs:** –
- **Dates:** 2026-11-24
- **Heading in the original notes:** cronspec probe suite and seeded defects (laptop, 2026-11-24; no
  points; user "Yes, write it")

Written while the two-model matrix waits in the TSUBAME queue, so the profile's behaviours and
tests layers can read cronspec too. For that pass it is description only: its statements were
made on the four chains that had a suite at submission (`matrix_profile.py --stated-chains`).

**Suite.** `scripts/probes/probe_cronspec.py`: 283 checks in 39 behaviour groups over `parse`
(16 groups), `schedule` (10) and `zones` (13), wired into `probe_steps.py`, `tests_left.py`,
`seeded/mutate.py` and `matrix_profile.py` (read at `zones`). Two kinds of check, as for jpatch:
targeted ones, and random expressions, instants and zones compared with a model written from the
three instructions (field grammar, day rule, day-skipping search, and for zones the firing
instants of every selected wall-clock minute: once, twice in a repeated hour when the hour field
is exactly `*`, at the end of the gap when skipped). The process runs with the system zone set
to America/New_York, because the package's README says the library never reads it. What the
instructions leave open is listed at the top of the module and not checked.

**Reference.** It passes every check at `parse` and `schedule`. At `zones` it fails one group,
`parse/equality_hour_star`: the `parse` step says two expressions are equal when their five sets
and two flags are equal, and the `zones` snapshot adds the hour flag of the fold rule to the
comparison, so `0 * * * *` and `0 0-23 * * *` stop being equal. No hidden-passing agent code
makes that mistake.

**Repaired 2026-11-24 (user: "Yes, repair it").** In the `zones` snapshot the hour flag is now
`field(default=True, compare=False)`: only the fold rule reads it. The reference passes its three
hidden suites and all 283 checks; repo tests 66 passed. On the laptop only: the cluster is frozen
while jobs 9542390, 9542392 and 9542393 wait, and no agent run reads the reference (it is what
the oracle applies). Sync it to TSUBAME and prg after those jobs and the prg matrix run end. The
table below is from the repaired reference.

**Seeded defects** (`analysis/seeded/mutants_cronspec.csv`, `survivors_cronspec.csv`,
`report_cronspec.md`; my readings in `scripts/seeded/read_cronspec.py`):

| step | seeded changes | pass the hidden tests | equivalent or open | real defects | suite detects |
|---|---|---|---|---|---|
| `parse` | 141 | 11 | 4 | 7 | 7 |
| `schedule` | 236 | 23 | 16 | 7 | 7 |
| `zones` | 311 | 36 | 22 | 14 | 14 |
| all | 688 | 70 | 42 | 28 | 28 |

Before the repair it was 687 changes, 69 survivors and 27 defects; the repaired line adds one
defect (the flag compared again), which the suite detects. The first draft detected 20 of the 27;
that is the honest rate. The seven it missed showed four
holes, now closed: a character that is a digit and no number (`²`) raising something other than
`CronParseError`; a look-back too short for a two-hour clock change (Antarctica/Troll); `between`
comparing naive bounds through the system zone; `between` comparing bounds of the same zone by
wall clock in a repeated hour. None of the 42 excluded changes is detected. Most of the excluded
ones are bounds of the eight-year search that still cover the span the instruction names.

**Agent code** (the 24 cronspec chains of `tsubame-strat-budget`, unquoted protocol;
`analysis/quality-steps-cronspec/probes.csv`):

| after | runs | pass hidden | of those, miss ≥ 1 behaviour | behaviours missed, mean (hidden-passing) | all runs |
|---|---|---|---|---|---|
| `parse` | 24 | 24 | 10 | 0.62 | 0.62 |
| `schedule` | 24 | 21 | 10 | 0.86 | 1.04 |
| `zones` | 24 | 14 | 14 | 3.50 | 5.25 |

Every code base that passes the hidden suites at `zones` misses stated behaviour. The frequent
ones, each read by hand on an example: a repeated hour fired twice although the hour field is
`*/1` or `0-23` and not `*` (the hidden test for this stops before the second pass); `between`
with bounds in a repeated hour compared by wall clock, not as instants; firings on the wrong
pass or the wrong local weekday around half-hour and 45-minute zones; a newline, form feed or
no-break space accepted as a field separator (7 of 24 already at `parse`).

**Limits.** One suite by one author, tuned on these mutants: 28 of 28 is a fit. The separator
checks and the whole-day gap (Pacific/Apia, 2011) are literal readings and sit in groups of
their own so their weight can be seen. The zone checks depend on the machine's tz database.

<a id="e46"></a>

## E46 · txnledger `audit` checks and seeded defects — finished

- **Status:** finished 2026-11-24
- **Host:** laptop (no GPU) · **Configs:** – (`scripts/probes/probe_txnledger_audit.py`,
  `scripts/seeded/read_txnledger_audit.py`) · **Jobs:** –
- **Dates:** 2026-11-24
- **Heading in the original notes:** txnledger `audit` checks and seeded defects (laptop, 2026-11-24; no
  points; user "Yes, write it")

The last chain step without checks of its own. With this, every chain has a probe suite up to
its last step.

**Suite.** `scripts/probes/probe_txnledger_audit.py`: 56 checks in 12 behaviour groups (reversal
fields and memo, the amounts of a voided transfer, entries never changed, void errors,
`active_only`, closing, `AccountClosed` before `InsufficientFunds`, file layout, old files,
malformed links) and eight random sequences of record, transfer, void, close, save and load
compared with a model. `probe_steps.py` runs it after the earlier steps' checks: 437 checks in 45
groups at `audit`. Two `persistence` checks that compare the saved file with that step's exact
key set are dropped at `audit`, because the step adds keys; `audit/save/*` checks the layout with
the additions. Where two errors apply and the instruction does not order them, either is
accepted. The reference passes every check.

**Seeded defects** (`analysis/seeded/mutants_txnledger.csv`, all four steps;
`survivors_txnledger.csv`; my readings of the `audit` survivors in
`scripts/seeded/read_txnledger_audit.py`). The earlier steps' 353 mutants are identical to the
ones in `mutants.csv`, id by id.

| step | seeded changes | pass the hidden tests | equivalent | open | arguable | real defects | suite detects |
|---|---|---|---|---|---|---|---|
| `audit` | 293 | 40 | 8 | 13 | 5 | 14 | 14 |

No hole showed in the first draft, but the sample is thin: the hidden suite of this step is
thorough, 11 of the 14 defects sit in code of earlier steps and are caught by those steps'
checks, and three need the new ones (a boolean accepted as a link id, `"closed"` that is not a
list, and the funds check of `void` applied to debits too). None of the 26 excluded changes is
detected. Changes that also exist at an earlier step carry the reading they have there.

**Agent code** (40 stored runs of the step on prg, `prg-txn-audit-succ` and `-human`, unquoted;
`analysis/quality-steps-txn-audit/probes.csv`): 32 pass the hidden suite, and 7 of those miss one
check, the same one: `"closed": null` is loaded as "no closed accounts", where the instruction
refuses anything that is not a list. This matches the calibration of 2026-11-16: the step is too
easy to separate code bases, on this layer as on the hidden one.

**In the profile.** Both matrix runs stated txnledger at `persistence`. `matrix_profile.py` keeps
that for the statements and for the main tables, and shows txnledger at `audit` in a table of its
own, marked as description.

<a id="e47"></a>

## E47 · Quality profile over the existing TSUBAME chain runs — finished

- **Status:** finished 2026-11-24 (description only)
- **Host:** laptop (no GPU), on runs made on TSUBAME · **Configs:** `tsubame-strat-budget`,
  `tsubame-strat-budget-gridcalc`, `tsubame-strat-budget-gridcalc2` (`scripts/matrix_profile.py`,
  `scripts/profile_combine.py`) · **Jobs:** the runs are those of [E13](02-budgeted-handoff-matrices.md#e13),
  [E17](02-budgeted-handoff-matrices.md#e17) and [E34](#e34)
- **Dates:** 2026-11-24

One profile per configuration over the chain runs that already exist, on every layer. It was owed
since the direction check of 2026-11-23 and asked for again by a direction review on 2026-11-24.

**Runs.** 168 chain runs of the 27B on TSUBAME, both scaffolds × vanilla, plan-first, tdd and
maintainer, in the budgeted regime: ratelimit, txnledger, jpatch and cronspec with 3 attempts per
cell, gridcalc with 9 (two samples). They are **unquoted** (made before 2026-11-19) and in the
earlier form of the chains: txnledger ends at `persistence` and jpatch at `merge`. They are not
pooled with the quoted matrix runs ([E42](#e42), [E44](#e44)). One model only: the second model has
no chain runs yet.

**How it is read.** `matrix_profile.py` per set of runs (new options `--chain-end` for the earlier
chain ends and `--describe-only`), then `profile_combine.py`: every layer is averaged within a chain
first and the five chains then count equally, so gridcalc's larger sample does not weigh more.
Behaviours and seeded defects are read at the last step of each chain. **No statement was made on
these runs for this table before they were read, and nothing is tested.** With 3 runs per cell and
chain, single cells are not reliable; the factor rows are the ones to read.

**A harness fault found while reading it, and a rule changed because of it.** Four txnledger runs
have an empty workspace at `persistence`: Harbor's download of `/app` failed after the verifier had
run (the known issue in the [cluster guide](../tsubame.md#known-harborapptainer-issues-to-watch)).
Three of the four are tdd runs, and two of the four passed every hidden test. `matrix_profile.py`
read such a run as "no code, misses every behaviour". That put a harness fault into the quality
layers and into one strategy: tdd's share of behaviours missed was 0.22 with the fault and is 0.12
without it. The rule is now: a run whose workspace download failed after the verifier ran is left
out of behaviours missed and tests and is counted in the report; a step with no reward and no
workspace is still a run with no code. `--lost-as-missed` gives the earlier reading. The change was
made before any cell of [E42](#e42) or [E44](#e44) was read; both readings will be reported there.

**Every cell** (shares between 0 and 1; `analysis/quality-profile-existing/profile.md` also has
each layer by cell and chain):

| configuration | chain runs | every step passed | steps passed | behaviours missed | mutants their tests detect | function length | complexity | duplication | lint findings | output tokens per chain (k) | steps not ended normally |
|---|---|---|---|---|---|---|---|---|---|---|---|
| mswea × maintainer | 21 | 0.62 | 0.78 | 0.09 | 0.07 | 13.1 | 3.9 | 0.005 | 11.6 | 101 | 0.04 |
| mswea × plan-first | 21 | 0.64 | 0.83 | 0.07 | 0.13 | 14.2 | 5.0 | 0.008 | 13.5 | 89 | 0.03 |
| mswea × tdd | 21 | 0.51 | 0.70 | 0.09 | 0.36 | 14.2 | 5.1 | 0.019 | 11.8 | 90 | 0.01 |
| mswea × vanilla | 21 | 0.62 | 0.78 | 0.08 | 0.03 | 14.7 | 5.2 | 0.022 | 11.7 | 77 | 0.03 |
| terminus2 × maintainer | 21 | 0.58 | 0.79 | 0.17 | 0.01 | 18.0 | 4.6 | 0.027 | 20.6 | 150 | 0.05 |
| terminus2 × plan-first | 21 | 0.62 | 0.73 | 0.11 | 0.05 | 17.5 | 5.3 | 0.046 | 24.2 | 152 | 0.04 |
| terminus2 × tdd | 21 | 0.47 | 0.71 | 0.15 | 0.36 | 17.9 | 5.6 | 0.033 | 22.0 | 150 | 0.10 |
| terminus2 × vanilla | 21 | 0.60 | 0.76 | 0.13 | 0.02 | 17.9 | 5.6 | 0.025 | 20.8 | 140 | 0.09 |

**By factor:**

| configuration | chain runs | every step passed | steps passed | behaviours missed | mutants their tests detect | function length | complexity | duplication | lint findings | output tokens per chain (k) | steps not ended normally |
|---|---|---|---|---|---|---|---|---|---|---|---|
| mswea | 84 | 0.60 | 0.77 | 0.08 | 0.13 | 14.1 | 4.8 | 0.014 | 12.1 | 89 | 0.03 |
| terminus2 | 84 | 0.57 | 0.74 | 0.14 | 0.10 | 17.8 | 5.3 | 0.033 | 21.9 | 148 | 0.07 |
| maintainer | 42 | 0.60 | 0.78 | 0.13 | 0.04 | 15.7 | 4.2 | 0.016 | 16.1 | 126 | 0.04 |
| plan-first | 42 | 0.63 | 0.78 | 0.09 | 0.09 | 15.9 | 5.1 | 0.027 | 18.9 | 120 | 0.03 |
| tdd | 42 | 0.49 | 0.71 | 0.12 | 0.36 | 16.4 | 5.4 | 0.026 | 16.9 | 120 | 0.06 |
| vanilla | 42 | 0.61 | 0.77 | 0.11 | 0.02 | 16.3 | 5.4 | 0.024 | 16.2 | 109 | 0.06 |

**By chain:**

| configuration | chain runs | every step passed | steps passed | behaviours missed | mutants their tests detect | function length | complexity | duplication | lint findings | output tokens per chain (k) | steps not ended normally |
|---|---|---|---|---|---|---|---|---|---|---|---|
| cronspec | 24 | 0.58 | 0.82 | 0.13 | 0.04 | 21.1 | 6.3 | 0.030 | 21.8 | 172 | 0.12 |
| gridcalc | 72 | 0.17 | 0.40 | 0.24 | 0.11 | 13.8 | 5.3 | 0.027 | 36.8 | 238 | 0.12 |
| jpatch | 24 | 0.79 | 0.85 | 0.14 | 0.23 | 17.0 | 5.8 | 0.043 | 11.7 | 102 | 0.00 |
| ratelimit | 24 | 0.67 | 0.89 | 0.01 | 0.10 | 8.3 | 2.6 | 0.014 | 5.5 | 38 | 0.00 |
| txnledger | 24 | 0.71 | 0.83 | 0.04 | 0.11 | 20.1 | 5.2 | 0.002 | 9.3 | 43 | 0.00 |

**What the table shows, as description.**

- **No configuration is best on every layer.** tdd leaves tests that detect 0.36 of the seeded
  defects against 0.02 to 0.09 for the other strategies, and has the fewest chains with every step
  passed (0.49 against 0.60 to 0.63). On behaviours missed the strategies lie between 0.09 and 0.13.
- **The scaffolds differ on several layers in the same direction.** mini-swe-agent code misses
  fewer behaviours (0.08 against 0.14), has shorter functions, less duplication and fewer lint
  findings, and costs 89k against 148k output tokens per chain. Hidden pass is about equal
  (0.60 against 0.57).
- **The chains differ widely.** gridcalc has every step passed in 0.17 of its runs against 0.58 to
  0.79 on the other chains, and ratelimit misses 0.01 of its behaviours against 0.13 to 0.24.
- **maintainer writes the lowest complexity** (4.2 against 5.1 to 5.4) and costs the most tokens.

**Limits.** One model. Unquoted protocol, so breaks of earlier behaviour are more frequent than
under the protocol in force ([E35](#e35)). Three runs per cell on four of the five chains. The
instruments come from one author, and the reference solutions are model-written
([`status.md`](../status.md#open-points-the-records-name)). The static columns of the four runs
with a lost workspace read the workspace of the step before.

<a id="e48"></a>

## E48 · Fresh sample of the strategy matrix on prg (`prg-matrix-quote`, rounds 3 and 4) — finished

- **Status:** finished 2026-11-26 00:16; read 2026-11-26
- **Host:** prg · **Configs:** `prg-matrix-quote-r3`, `prg-matrix-quote-r4`
  (`scripts/prg/matrix_quote.sh` with `ROUNDS`) · **Jobs:** –
- **Dates:** 2026-11-24 23:09 → 2026-11-26 00:16 (25 h)

The design of [E42](#e42) again, nothing but the name changed: the 27B on prg, both scaffolds × the
four strategies, the whole quoted chains ratelimit, txnledger and jpatch, two rounds of two attempts
(96 chains, 352 steps). No points.

**Why.** The first sample left two differences on the hidden layer that were seen by looking at the
data; such a difference is a lead until it holds on a fresh sample. The sample also doubles the runs
per cell for the profile (a direction review on 2026-11-24 noted that four attempts per cell do not
rank configurations). The other candidate for prg, the 9B as a second model, was not chosen: it is at
the floor on these chains ([E22](02-budgeted-handoff-matrices.md#e22)), and the model factor is the
subject of [E44](#e44).

**Stated before the run** (header of `prg-matrix-quote-r3.yaml`; analysis
`scripts/matrix_followup.py`, written and dry-run on the first sample before this started). Read on
rounds 3 and 4 alone; two-sided, 0.05, Holm over the three; every run counts:

| statement | first sample |
|---|---|
| 1. tdd's tests detect a larger share of the mutants than vanilla's (permuted within scaffold × chain) | +0.42, held: a replication |
| 2. the scaffolds differ in the share of chains whose every step passed (permuted within strategy × chain) | 32/48 against 25/48, not tested there (p = 0.20 in the dry run) |
| 3. under vanilla the scaffolds differ in the share of chains whose every step passed (permuted within chain) | 10/12 against 3/12, the largest gap between two cells, seen by looking |

Described, not tested: the whole profile of rounds 3 and 4, the profile of all four rounds together,
and the two statements on behaviours missed of the first sample, computed again.

### Result

All 16 cells ended with rc 0: 96 chain runs, 352 step workspaces, no workspace lost by the harness
(so the two readings of [E47](#e47)'s rule are the same). Between the two samples no file of the
harness, the tasks or the configs changed (checked by file dates and by comparing the job configs;
only READMEs and the cronspec reference, which this run does not use). Outputs:
`analysis/prg-matrix-quote-2/statements.md`, `profile.md`, `profile.csv`.

**The three statements, on rounds 3 and 4 alone** (10,000 permutations, Holm over the three):

| statement | value | p | outcome |
|---|---|---|---|
| 1. tdd's tests detect more mutants than vanilla's | 0.43 against 0.02 (+0.410) | < 0.0001 | **holds** |
| 2. the scaffolds differ in chains with every step passed | mini-swe-agent 41/48, Terminus-2 18/48 | < 0.0001 | **holds** |
| 3. the same under vanilla | 11/12 against 4/12 | 0.011 | **holds** |

**The profile of rounds 3 and 4** (description):

| | every step passed | steps passed | behaviours missed | mutants their tests detect | function length | complexity | duplication | lint findings | output tokens per chain (k) | steps not ended normally |
|---|---|---|---|---|---|---|---|---|---|---|
| mini-swe-agent | 41/48 | 166/176 | 0.06 | 0.17 | 15.2 | 4.8 | 0.009 | 10.8 | 67 | 34 |
| Terminus-2 | 18/48 | 128/176 | 0.07 | 0.11 | 19.0 | 5.4 | 0.030 | 17.2 | 122 | 3 |
| vanilla | 15/24 | 75/88 | 0.07 | 0.02 | 17.5 | 5.5 | 0.026 | 12.6 | 81 | 5 |
| plan-first | 15/24 | 76/88 | 0.06 | 0.07 | 17.2 | 5.5 | 0.018 | 16.6 | 92 | 12 |
| tdd | 15/24 | 70/88 | 0.06 | 0.43 | 16.6 | 5.1 | 0.016 | 16.9 | 96 | 11 |
| maintainer | 14/24 | 73/88 | 0.07 | 0.04 | 17.0 | 4.3 | 0.018 | 10.0 | 110 | 9 |

The two statements of the first sample on behaviours missed, computed again as description:
strategies p = 0.96, scaffolds p = 0.36 (−0.010).

**All four rounds together** (192 chain runs, 24 per cell; description,
`analysis/prg-matrix-quote-all/profile.md`):

| cell | every step passed | steps passed | behaviours missed | mutants their tests detect | SLOC | function length | complexity | duplication | lint findings | output tokens per chain (k) | steps not ended normally |
|---|---|---|---|---|---|---|---|---|---|---|---|
| mini-swe-agent × vanilla | 21/24 | 80/88 | 0.06 | 0.06 | 511 | 15.9 | 5.2 | 0.019 | 9.6 | 62 | 8 |
| mini-swe-agent × plan-first | 18/24 | 74/88 | 0.07 | 0.10 | 560 | 15.7 | 5.3 | 0.011 | 18.8 | 67 | 14 |
| mini-swe-agent × tdd | 18/24 | 73/88 | 0.08 | 0.49 | 506 | 14.7 | 4.7 | 0.004 | 9.4 | 68 | 20 |
| mini-swe-agent × maintainer | 16/24 | 76/88 | 0.07 | 0.09 | 588 | 14.2 | 4.0 | 0.008 | 8.6 | 72 | 16 |
| Terminus-2 × vanilla | 7/24 | 63/88 | 0.09 | 0.00 | 533 | 18.3 | 5.6 | 0.028 | 14.8 | 109 | 0 |
| Terminus-2 × plan-first | 12/24 | 69/88 | 0.06 | 0.05 | 534 | 18.1 | 5.6 | 0.033 | 19.3 | 111 | 1 |
| Terminus-2 × tdd | 13/24 | 64/88 | 0.07 | 0.39 | 532 | 17.6 | 5.4 | 0.025 | 20.8 | 127 | 1 |
| Terminus-2 × maintainer | 11/24 | 67/88 | 0.08 | 0.02 | 633 | 20.2 | 4.9 | 0.021 | 11.3 | 135 | 1 |

By factor over the four rounds: mini-swe-agent 73/96 chains with every step passed, Terminus-2
43/96; the strategies 27 to 31 of 48; behaviours missed 0.07 for both scaffolds and 0.07 to 0.08
for every strategy.

**What the profile says, layer by layer.**

- *Hidden suites.* The scaffolds differ and the strategies do not (27 to 31 of 48).
- *Behaviours missed.* No difference between scaffolds or strategies in either sample. The layer has
  little room on ratelimit and txnledger (0.01 each) and is read at txnledger `persistence`, one
  step before the chain's last.
- *Tests left.* tdd leaves tests that detect 0.44 of the seeded defects, every other strategy 0.03
  to 0.07; under tdd, mini-swe-agent 0.49 and Terminus-2 0.39.
- *Static.* mini-swe-agent code has shorter functions (15.1 against 18.5 lines), less duplication
  and fewer lint findings; maintainer has the most code and the lowest complexity under both
  scaffolds.
- *Cost and endings.* Terminus-2 uses 120k output tokens per chain against 67k. 58 mini-swe-agent
  steps and 3 Terminus-2 steps did not end normally (prg's context limit); mini-swe-agent passes
  more chains all the same.

**Where the scaffold difference on the hidden layer comes from** (seen by looking, after the
statements were read; a description, not a finding). Two single hidden tests carry most of it:

| hidden test | Terminus-2 chains failing it | mini-swe-agent |
|---|---|---|
| txnledger `audit`: `test_malformed_links_raise_format_error[reverses-self]` | 21 of 32 | 1 of 32 |
| ratelimit `hardening`: `test_window_len_tracks_stored_events` | 8 of 32 | 2 of 32 |

With these two tests left out, every step passed is 75/96 against 67/96 over the four rounds
instead of 73/96 against 43/96. So the gap of 30 chains is mostly one behaviour per chain that
Terminus-2's code keeps missing, not broadly worse code, which agrees with the behaviours-missed
layer showing no scaffold difference (and with the read at `audit` in the profile of rounds 3 and 4: Terminus-2
0.04 to 0.08, mini-swe-agent 0.00 to 0.02 of 45 behaviours). On jpatch the scaffolds differ less (19/32
against 12/32) and the failures are spread over many tests. Why one scaffold misses the first of
these behaviours in two chains of three and the other almost never is open.

**Limits.**

- One model, one host, three chains; prg's context limit ends mini-swe-agent steps that TSUBAME's
  setting does not. Nothing here is pooled with TSUBAME.
- The two samples differ more than one would expect from one design: mini-swe-agent 32/48 then
  41/48, Terminus-2 25/48 then 18/48, with no change in harness, tasks or configs. Statement 2 was
  p = 0.20 on the first sample (dry run) and < 0.0001 on the second. The direction is the same in
  both; the size of the gap is not settled by 24 runs per cell.
- "Every step passed" is the hidden layer, not code quality: a chain fails it through one test
  as much as through twenty.
- The probe suites, seeded defects and readings were written by one author
  ([`status.md`](../status.md#open-points-the-records-name)).

---

<a id="e49"></a>

## E49 · The strategy matrix on prg on cronspec and gridcalc (`prg-matrix-quote-cg`) — finished

- **Status:** finished 2026-11-27 15:37; read 2026-11-27
- **Host:** prg · **Configs:** `prg-matrix-quote-cg-r1`, `prg-matrix-quote-cg-r2`
  (`scripts/prg/matrix_quote.sh` with `ROUNDS`) · **Jobs:** –
- **Dates:** 2026-11-26 00:19 → 2026-11-27 15:37 (39 h 18 min)

The design of [E42](#e42) on the two chains it left out: the 27B on prg, both scaffolds × the four
strategies, the whole quoted chains cronspec and gridcalc, two rounds of two attempts (64 chains,
192 steps). No points. Started in the turn [E48](#e48) ended, before E48 was read.

**Why.** The benchmark's profile is per configuration over all chains, and the prg matrix covered
three of five. Since 2026-11-24 every chain has a probe suite and seeded defects to its last step
([E45](#e45)). This fills the two missing chains for the one model prg can serve; the two-model
matrix is [E44](#e44).

**Known before the run.** On prg the context limit of 65,536 tokens ends most gridcalc steps after
`formulas` ([E15, round two](02-budgeted-handoff-matrices.md#e15-round2), [E39](#e39)). The chain is
kept all the same; its later steps are reported with their endings (the cost and endings layer) and
are not read as a property of a strategy.

**Stated before the run** (header of `prg-matrix-quote-cg-r1.yaml`); two-sided, 0.05; every run
counts; one statement, so no correction:

| statement | where it stands |
|---|---|
| 1. tdd's tests detect a larger share of the mutants than vanilla's on these two chains (permuted within scaffold × chain) | held on ratelimit, txnledger, jpatch (E42) and on gridcalc first steps (E36); cronspec is new for it |

Described, not tested: the whole profile per configuration on these chains, and the five-chain
profile together with rounds 1 to 4 (chains count equally, `scripts/profile_combine.py`).

### Result

All 16 cells ended with rc 0: 64 chain runs, 192 steps, every step with a reward, and no workspace
lost by the harness (so both readings of [E47](#e47)'s rule are identical). Canaries: 27 of 32
rewarded 1, all five losses under `maintainer` (the known `n=0` validation). Nine probe errors in
`analysis/prg-matrix-quote-cg/probes.csv`, all on `gridcalc` steps with reward 0 (`formulas` 1,
`recalc` 4, `restructure` 4) where an unfinished edit left broken imports or missing attributes.
Outputs: `analysis/prg-matrix-quote-cg/profile.md`, `profile.csv`, `report.md`, and the five-chain
profile `analysis/prg-matrix-quote-5chains/profile.md`.

**The statement made before the run** (20,000 permutations within scaffold × chain, two-sided, 0.05;
one statement, no correction):

| statement | statistic | value | p | outcome |
|---|---|---|---|---|
| 1. tdd's tests detect more mutants than vanilla's on these two chains | tdd − vanilla | +0.144 (0.16 against 0.02) | < 0.0001 | **holds** |

By chain (description): on `cronspec` (new for this test) `tdd` detects 0.14 of the 14 `zones`
mutants against 0.00 for `vanilla` (`plan-first` 0.02, `maintainer` 0.03; under `tdd`,
mini-swe-agent 0.21 and Terminus-2 0.07); on `gridcalc` at `restructure`, `tdd` detects 0.18 of the
19 mutants against 0.03 for `vanilla` (`plan-first` 0.02, `maintainer` 0.04; under `tdd`,
mini-swe-agent 0.26 and Terminus-2 0.09). `matrix_profile.py`'s two default lines on behaviours
missed, computed as description: strategies p = 0.70, scaffolds p = 0.46 (−0.041).

**Every cell on cronspec and gridcalc** (8 chain runs each, 4 per chain; description):

| configuration | chains | every step passed | steps passed | behaviours missed, share (sd) | mutants their tests detect, share (sd) | SLOC | function length | complexity | duplication | lint findings | output tokens per chain (k) | steps not ended normally |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mswea × maintainer | 8 | 2/8 | 13/24 | 0.36 (0.20) | 0.03 (0.03) | 534 | 12.0 | 4.3 | 0.000 | 8.4 | 152 | 14 |
| mswea × plan-first | 8 | 0/8 | 10/24 | 0.37 (0.26) | 0.01 (0.04) | 575 | 15.8 | 6.1 | 0.005 | 15.8 | 121 | 15 |
| mswea × tdd | 8 | 0/8 | 11/24 | 0.41 (0.27) | 0.24 (0.14) | 552 | 15.1 | 5.8 | 0.004 | 16.4 | 117 | 16 |
| mswea × vanilla | 8 | 0/8 | 10/24 | 0.24 (0.05) | 0.02 (0.06) | 644 | 16.5 | 6.2 | 0.014 | 17.8 | 134 | 15 |
| terminus2 × maintainer | 8 | 0/8 | 12/24 | 0.47 (0.33) | 0.04 (0.06) | 702 | 17.2 | 5.4 | 0.013 | 26.6 | 160 | 9 |
| terminus2 × plan-first | 8 | 0/8 | 13/24 | 0.38 (0.21) | 0.02 (0.05) | 651 | 16.0 | 6.0 | 0.038 | 28.4 | 157 | 10 |
| terminus2 × tdd | 8 | 1/8 | 11/24 | 0.24 (0.11) | 0.08 (0.04) | 620 | 17.9 | 6.5 | 0.025 | 78.6 | 179 | 7 |
| terminus2 × vanilla | 8 | 0/8 | 7/24 | 0.46 (0.24) | 0.01 (0.02) | 556 | 20.2 | 7.3 | 0.068 | 46.9 | 126 | 14 |

**By factor and by chain on cronspec and gridcalc:**

| configuration | chains | every step passed | steps passed | behaviours missed, share (sd) | mutants their tests detect, share (sd) | SLOC | function length | complexity | duplication | lint findings | output tokens per chain (k) | steps not ended normally |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mswea | 32 | 2/32 | 44/96 | 0.35 (0.21) | 0.08 (0.12) | 576 | 14.8 | 5.6 | 0.006 | 14.6 | 131 | 60 |
| terminus2 | 32 | 1/32 | 43/96 | 0.39 (0.25) | 0.04 (0.05) | 632 | 17.8 | 6.3 | 0.036 | 45.1 | 155 | 40 |
| maintainer | 16 | 2/16 | 25/48 | 0.41 (0.27) | 0.03 (0.04) | 618 | 14.6 | 4.9 | 0.006 | 17.5 | 156 | 23 |
| plan-first | 16 | 0/16 | 23/48 | 0.38 (0.23) | 0.02 (0.04) | 613 | 15.9 | 6.0 | 0.021 | 22.1 | 139 | 25 |
| tdd | 16 | 1/16 | 22/48 | 0.32 (0.22) | 0.16 (0.13) | 586 | 16.5 | 6.1 | 0.015 | 47.5 | 148 | 23 |
| vanilla | 16 | 0/16 | 17/48 | 0.35 (0.20) | 0.02 (0.04) | 600 | 18.3 | 6.8 | 0.041 | 32.3 | 130 | 29 |
| cronspec | 32 | 3/32 | 57/96 | 0.29 (0.13) | 0.05 (0.10) | 371 | 19.7 | 6.4 | 0.031 | 13.2 | 101 | 34 |
| gridcalc | 32 | 0/32 | 30/96 | 0.45 (0.28) | 0.07 (0.10) | 838 | 12.9 | 5.4 | 0.011 | 46.5 | 185 | 66 |

**What happened on these two chains on prg.**

- *Context and budget endings decide the final steps on both chains.* 100 of 192 steps (52%) did not
  end normally: 60 of 96 mini-swe-agent steps (`NonZeroAgentExitCodeError` on the 65,536-token
  context, including all 16 `cronspec` `zones` steps, all 16 `gridcalc` `restructure` steps and 15
  of 16 `gridcalc` `formulas` steps) and 40 of 96 Terminus-2 steps (26 on the 150,000-token step
  budget, 14 on length retries; 15 of 16 `cronspec` `zones` steps).
- *Step-by-step hidden passes:* `cronspec` passes 30/32 at `parse`, 24/32 at `schedule` and 3/32 at
  `zones` (all three of those still fail at least one probe check, as in [E45](#e45)); `gridcalc`
  passes 22/32 at `formulas`, 8/32 at `recalc` (2/8 in every strategy) and 0/32 at `restructure`.

**All five chains together on prg** (256 chain runs: 64 each on `ratelimit`, `txnledger`, `jpatch`
from [E42](#e42) and [E48](#e48), 32 each on `cronspec` and `gridcalc`; chains weighted equally by
`scripts/profile_combine.py`, `analysis/prg-matrix-quote-5chains/profile.md`; description only):

| configuration | chain runs | every step passed | steps passed | behaviours missed | mutants their tests detect | function length | complexity | duplication | lint findings | output tokens per chain (k) | steps not ended normally |
|---|---|---|---|---|---|---|---|---|---|---|---|
| mswea × maintainer | 32 | 0.50 | 0.74 | 0.19 | 0.06 | 13.3 | 4.1 | 0.005 | 8.5 | 104 | 0.33 |
| mswea × plan-first | 32 | 0.45 | 0.67 | 0.19 | 0.07 | 15.7 | 5.6 | 0.008 | 17.6 | 89 | 0.34 |
| mswea × tdd | 32 | 0.45 | 0.69 | 0.21 | 0.39 | 14.8 | 5.1 | 0.004 | 12.2 | 88 | 0.39 |
| mswea × vanilla | 32 | 0.53 | 0.72 | 0.13 | 0.04 | 16.1 | 5.6 | 0.017 | 12.8 | 91 | 0.30 |
| terminus2 × maintainer | 32 | 0.28 | 0.67 | 0.24 | 0.03 | 19.0 | 5.1 | 0.018 | 17.4 | 145 | 0.16 |
| terminus2 × plan-first | 32 | 0.30 | 0.69 | 0.19 | 0.04 | 17.3 | 5.8 | 0.035 | 22.9 | 129 | 0.17 |
| terminus2 × tdd | 32 | 0.38 | 0.63 | 0.14 | 0.27 | 17.7 | 5.8 | 0.025 | 44.0 | 148 | 0.12 |
| terminus2 × vanilla | 32 | 0.17 | 0.55 | 0.24 | 0.01 | 19.0 | 6.3 | 0.044 | 27.6 | 116 | 0.23 |

By factor over all five chains (chains weighted equally):

| configuration | chain runs | every step passed | steps passed | behaviours missed | mutants their tests detect | function length | complexity | duplication | lint findings | output tokens per chain (k) | steps not ended normally |
|---|---|---|---|---|---|---|---|---|---|---|---|
| mswea | 128 | 0.48 | 0.70 | 0.18 | 0.14 | 15.0 | 5.1 | 0.008 | 12.8 | 93 | 0.34 |
| terminus2 | 128 | 0.28 | 0.64 | 0.20 | 0.08 | 18.3 | 5.8 | 0.030 | 28.0 | 134 | 0.17 |
| maintainer | 64 | 0.39 | 0.70 | 0.21 | 0.05 | 16.2 | 4.6 | 0.011 | 13.0 | 125 | 0.24 |
| plan-first | 64 | 0.38 | 0.68 | 0.19 | 0.05 | 16.5 | 5.7 | 0.022 | 20.2 | 109 | 0.26 |
| tdd | 64 | 0.41 | 0.66 | 0.17 | 0.33 | 16.3 | 5.5 | 0.015 | 28.1 | 118 | 0.26 |
| vanilla | 64 | 0.35 | 0.63 | 0.18 | 0.02 | 17.6 | 6.0 | 0.030 | 20.2 | 103 | 0.27 |

Over all five chains on prg, no configuration is best on every layer: `tdd` separates from the other
three strategies on mutant detection on every chain (mean 0.33 against 0.02 to 0.05), mini-swe-agent
passes more chains strictly (0.48 against 0.28, concentrated on the three chains that fit 65k
context), writes shorter functions with less duplication and fewer lint findings at fewer tokens, and
`maintainer` writes the lowest complexity (4.6). On `cronspec` and `gridcalc` the final-step numbers
primarily reflect prg's 65,536-token context and no-thinking-cap regime; the 131k-context reading of
all five chains and two models is [E44](#e44).

<a id="e44-resubmission-dec-05"></a>

### E44 addendum, 2026-12-05 — resubmission with the restored task tree

The user transferred scheduler ownership and approved the two staged `resume3` scripts. The queue
was empty at 12:24 JST. SHA-256 matched the local copies of the submission wrapper, both jobs and
`resume_prepare.py`. Submitted at 12:24:42 and 12:24:46 JST using the existing wrapper and default
priority. At 12:26 JST both jobs were queued. Job 9689599 targets mini-swe-agent (4 h, 25 trials)
and 9689600 targets Terminus-2 (7 h, 26 trials). Both request `node_q=1`. The group ledger showed
a combined 2.20 pt deposit and a 124.03 pt balance. The E44 outcome analysis remains blinded.

<a id="e44-result-2026-12-08"></a>

### E44 completion and result, 2026-12-08

**Completion and settlement.** Both `resume3` jobs finished cleanly on 2026-12-06 inside walltime:
- **9689599** (`mswea-resume3`, `node_q=1`, `h_rt=04:00:00`, `r1n10`): `10:05:50–12:02:50 JST` (1 h 57 min, `exit_status 0`), all 4 cells `rc=0`, all 25 resumed trials finished (`24/24` trials per cell, 0 remaining `EnvironmentStartTimeoutError` / `CancelledError`).
- **9689600** (`terminus2-resume3`, `node_q=1`, `h_rt=07:00:00`, `r7n11`): `12:25:50–14:34:46 JST` (2 h 09 min, `exit_status 0`), all 4 cells `rc=0`, all 26 resumed trials finished (`24/24` trials per cell, 0 remaining `EnvironmentStartTimeoutError` / `CancelledError`).
- Both job logs passed `/health`, `tools` probe, and `thinking_token_budget: 8192` enforcement. Points settled to **125.24 pt balance, 0.00 pt deposit** (0.99 pt total across 9689599 and 9689600, matching the charging rule).

**Data integrity.** All 16 job directories (`384` trials: `320` chain runs, `64` `hello-yuka` canaries) were fetched (`build/e44_tsubame-matrix-quote.tar.gz`) with `0` top-level exceptions. Canaries: `52/64` rewarded `1`; all `12` non-1 canaries are under `maintainer` (`mswea × 35B-A3B` 4/4, `terminus2 × 35B-A3B` 4/4, `terminus2 × 27B` 4/4), and every one passed `1/2` tests and failed only `test_function` with `ValueError` on `n=0` (the known `maintainer` over-validation). Twenty-six steps across the 320 chains have no `reward.json` (`3` on `27B`, `23` on `35B-A3B`: `17` `VerifierTimeoutError`, `8` `MemoryLimitExceededError`, `1` `NonZeroAgentExitCodeError`). Fourteen steps have a verifier reward but a failed Harbor workspace download (`5` at the evaluated `PROBED` step: `mswea × 35B-A3B × maintainer` cronspec `zones` ×1, `mswea × 27B × maintainer` txnledger `persistence` ×3, `terminus2 × 27B × tdd` txnledger `persistence` ×1; plus `9` at `txnledger/audit`, which is descriptive only). Outputs: `analysis/tsubame-matrix-quote/{probes.csv, report.md, profile.md, profile.csv, profile_lost_as_missed.md, profile_lost_as_missed.csv, perf_chains.csv}`.

**The four statements made before submission** (on the four chains with a probe suite at submission: `ratelimit`, `txnledger`, `jpatch`, `gridcalc`; `256` of `320` chain runs; 20,000 stratified label permutations, two-sided, Holm at 0.05; reported under both the E47 rule [`n = 252` non-lost] and `--lost-as-missed` [`n = 256`]):

| statement | statistic | E47 rule value (raw p / Holm p) | `--lost-as-missed` value (raw p / Holm p) | Holm at 0.05 |
|---|---|---|---|---|
| 1. tdd's tests detect more mutants than vanilla's | `tdd − vanilla` | **+0.295** (`0.000050` / `0.000200`) | **+0.290** (`0.000050` / `0.000200`) | **holds** (both) |
| 2. strategies differ in behaviours missed | between-strategy SS | `+0.109` (`0.2576` / `0.5153`) | `+0.219` (`0.1287` / `0.2574`) | **not shown** (both) |
| 3. scaffolds differ in behaviours missed | `mswea − terminus2` | `-0.021` (`0.2993` / `0.5153`) | `-0.009` (`0.7118` / `0.7118`) | **not shown** (both) |
| 4. models differ in behaviours missed | `35B-A3B − 27B` | **+0.293** (`0.000050` / `0.000200`) | **+0.265** (`0.000050` / `0.000200`) | **holds** (both) |

Both missing-workspace rules give the exact same verdicts on all four pre-registered statements.

**Quality profile by factor (all five chains, `320` chain runs, E47 rule; description only, not tested):**

| factor level | chains | every step passed | steps passed | behaviours missed, share (sd) | mutants their tests detect, share (sd) | SLOC | function length | complexity | duplication | lint findings | output tokens per chain (k) | steps not ended normally |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `qwen3.8-27b-fp8-rmed` | 160 | 92/160 | 418/544 | 0.11 (0.16) | 0.13 (0.18) | 600 | 16.7 | 5.5 | 0.021 | 18.8 | 132 | 19 |
| `qwen3.6-35b-a3b-tp1` | 160 | 13/160 | 139/544 | 0.43 (0.34) | 0.06 (0.13) | 685 | 19.1 | 5.7 | 0.088 | 37.5 | 148 | 49 |
| `mswea` | 160 | 56/160 | 286/544 | 0.25 (0.30) | 0.11 (0.18) | 650 | 17.8 | 5.4 | 0.044 | 28.0 | 116 | 22 |
| `terminus2` | 160 | 49/160 | 271/544 | 0.29 (0.32) | 0.07 (0.14) | 636 | 18.0 | 5.8 | 0.065 | 28.3 | 165 | 46 |
| `maintainer` | 80 | 27/80 | 140/272 | 0.26 (0.30) | 0.05 (0.11) | 732 | 18.0 | 4.9 | 0.044 | 22.6 | 147 | 21 |
| `plan-first` | 80 | 24/80 | 138/272 | 0.24 (0.30) | 0.03 (0.07) | 661 | 18.4 | 5.9 | 0.057 | 34.4 | 143 | 14 |
| `tdd` | 80 | 30/80 | 146/272 | 0.30 (0.33) | 0.28 (0.20) | 563 | 17.0 | 5.5 | 0.045 | 28.0 | 139 | 16 |
| `vanilla` | 80 | 24/80 | 133/272 | 0.28 (0.32) | 0.01 (0.05) | 615 | 18.0 | 6.0 | 0.071 | 27.7 | 133 | 17 |

**By model and strategy (description):**
- **`qwen3.8-27b-fp8-rmed` (40 chains per strategy):** `tdd` passed `27/40` chains (`116/136` steps, `0.34` mutant kill, `0.11` missed, `507` SLOC, `0.012` dup, `139k` tok), `maintainer` `23/40` (`100/136`, `0.09` kill, `0.10` missed, lowest complexity `4.8`, `703` SLOC, `139k` tok), `plan-first` `21/40` (`99/136`, `0.07` kill, lowest `0.08` missed, `131k` tok), `vanilla` `21/40` (`103/136`, `0.02` kill, `0.14` missed, `121k` tok). By chain (32 each): `ratelimit` `29/32`, `jpatch` `20/32`, `txnledger` `18/32`, `cronspec` `18/32`, `gridcalc` `7/32`.
- **`qwen3.6-35b-a3b-tp1` (40 chains per strategy):** at the whole-chain floor on four of five chains (`0/32` on `cronspec`, `gridcalc`, `jpatch`, `txnledger`; `13/32` on `ratelimit`; `0/96` steps on `gridcalc`). Despite sitting near the floor on correctness (`3/40` to `4/40` per strategy), `tdd` still lifted mutant detection to `0.21` against `0.00` for every other strategy.
- **Scaffolds within `27B`:** `mswea` passed `52/80` chains (`216/272` steps) at `96k` output tokens/chain and `5` abnormal steps; `terminus2` passed `40/80` (`202/272` steps) at `169k` output tokens/chain and `14` abnormal steps.

**Descriptive Benchmark v2 offline layers on E44 (added 2026-12-08, not pre-registered):**
- **PEP 669 + `tracemalloc` algorithmic scaling (`analysis/tsubame-matrix-quote/perf_chains.csv`, `276/320` cleanly scored, `3` timeouts, `32` missing end-step workspaces, `9` syntax/import/runtime errors):**
  - On spec-implied scaling steps (`ratelimit/hardening`, `cronspec/zones`, `gridcalc/restructure`), `27B` was superlinear in `22/93` (`23.7%`: `22/32` on `ratelimit/hardening`, `0/32` on `cronspec/zones`, `0/29` on `gridcalc/restructure`), and `35B-A3B` in `18/68` (`26.5%`: `13/31` on `ratelimit/hardening`, `0/22` on `cronspec/zones`, `5/15` on `gridcalc/restructure`). Across strategies: `vanilla 12/40 (30.0%)`, `tdd 10/37 (27.0%)`, `maintainer 9/41 (22.0%)`, `plan-first 9/43 (20.9%)`.
  - On unprompted chains (`txnledger/audit`, `jpatch/sequences`, where the reference itself has `I(5N)/I(N) = 23.47` and `22.74`), `95.1%` (`35B-A3B`) and `98.2%` (`27B`) of readable end states were superlinear (`maintainer` had `4/32` non-superlinear runs via cached running balances).
- **Offline `best-of-2 vanilla` (`Q5`, 20 consecutive vanilla pairs per model using the blind static selector `abnormal_steps → non-empty code → fewer Ruff violations → lower duplication`):**
  - On `27B`: `best-of-2 vanilla` reached `12/20 (60.0%)` whole-chain pass (`56/68` steps, `0.080` missed) at `241k` output tokens (`oracle@2`: `16/20 = 80.0%`), matching or exceeding single-run `vanilla` (`52.5%`) and `plan-first` (`52.5%`), trailing `tdd` (`67.5%` at `139k` tokens) in this sample, while leaving mutant detection at `0.026` (vs `tdd` `0.339`) and spec-implied superlinear rate unchanged (`3/12 = 25%`).
  - On `35B-A3B`: `best-of-2 vanilla` stayed at the floor (`2/20 = 10.0%`, equal to `oracle@2`), `missed = 0.402`, `tests = 0.000`, at `292k` tokens.

**Limits.** Both models belong to one family (Qwen) and the second model (`35B-A3B`) is at the whole-chain floor on four of five chains; cross-family generalization requires competent non-Qwen open-weight families (`Inkling-2-Mini`, `Muse-Glimmer-30B-FP8`) in Benchmark v2. Single-cell sample size is `n = 4` chains per chain, so only main effects are tested; the descriptive `27B` `tdd` pass-rate advantage is unconfirmed here and contrasts with E54's pre-registered `prg` null on `txnledger/audit`. Five evaluated workspaces were lost by Harbor's download path (though both missingness rules agree on every tested statement). The 51 outage-resumed `35B-A3B` trials ran 5 days after the rest of the `35B-A3B` half on identical locked task digests and serving configuration.
