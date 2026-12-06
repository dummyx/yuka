# Experiment log, part 3: Writer size, the quality measures compared, seeded defects, the audit experiment

Period: 2026-11-17 to 2026-11-19. The writer-size runs on prg, the comparison of the quality measures
themselves, seeded defects, and the audit experiment that led to the decision to quote earlier requests.

Part of the [experiment log](README.md); the index there has one row per experiment. The text of each
record is the text of the original lab notes (moved here on 2026-11-24 from `docs/tsubame.md`, and from
`README.md` where marked). What the clean-up added is the header block of each section, the `###`
sub-headings, links, and paragraphs marked "Clean-up note". Words such as "above", "below" and "now"
inside a record refer to the time and place it was written.

- [E24](#e24) Writer size × maintainer size on prg, first form (stopped)
- [E25](#e25) Writer size × maintainer size on prg, second form (`size2`) (finished)
- [E26](#e26) Writer size on txnledger, fresh sample (`size3`) (finished)
- [E27](#e27) Candidate quality measures compared on code with a known producer (finished)
- [E28](#e28) The same measures on the stored strategy runs (finished)
- [E29](#e29) Probe suites for the later steps, run on all stored code (finished)
- [E30](#e30) Writer size: the first steps that did not pass (`size4`) (finished)
- [E31](#e31) Seeded defects: which measure sees which defect (finished)
- [E32](#e32) Audit experiment: what the successor is told; the decision to quote earlier requests (finished)
- [E33](#e33) Probe suite for the harder chain, gridcalc (finished)

<a id="e24"></a>

## E24 · Writer size × maintainer size on prg, first form — stopped

- **Status:** stopped 2026-11-17 04:22 after its writer stage; restarted in a second form ([E25](#e25))
- **Host:** prg · **Configs:** `prg-size-oracle`, `prg-size-writer`, `prg-size-succ-27b`,
  `prg-size-succ-9b`, `prg-size-human-27b`, `prg-size-human-9b` (`scripts/prg/size.sh`) · **Jobs:** –
- **Dates:** prepared 2026-11-17; writer stage 01:01–04:13
- **Heading in the original notes:** Writer size × maintainer size on prg (prepared 2026-11-17, user:
  "Conduct experiment on your own until you get meaningful results"; no points)

Why this and not more task tuning: five chains with one model gave no SelfBias, no strategy effect
and a MaintGap near zero, and the third contrast of the design (size asymmetry) has never been
measured because it needs a second model. The second-model pilot on TSUBAME (job 9413725) has
been queued since 2026-11-16 12:45. prg can serve both the 27B and the 9B, one at a time, so the
whole table can be measured there without points:

| who wrote step one | who continues |
|---|---|
| human (reference), Qwen3.8-27B, Qwen3.5-9B | Qwen3.8-27B, Qwen3.5-9B |

**Design.** All five chains, hand-off after the first step, and the successor does exactly one
step: the first after the hand-off, which is the cleanest read of the inherited code (a later
step also inherits the successor's own work). `scripts/prefix_chains.py` cuts the chains to one
step (for the writers) and to two (for `yuka handoff compile --boundary 1`); the task names are
kept, so the TSUBAME job directories compile against the cut chains too. Hand-off set
`tasks/derived/prg-size`:

- human: the reference after step one, 5 tasks;
- 27B-written: every vanilla snapshot of the budgeted writer passes on TSUBAME (jobs 9365421,
  9365422, 9402173, 9402174) that passed step one, 26 tasks (cronspec 6, gridcalc 4, jpatch 4,
  ratelimit 6, txnledger 6; half by each scaffold);
- 9B-written: written on prg by `prg-size-writer.yaml` (both scaffolds, vanilla, four attempts
  per chain: 40 runs of the first step), every run with reward 1.

Each maintainer continues every hand-off twice and the human ones four more times
(`prg-size-succ-{27b,9b}.yaml`, `prg-size-human-{27b,9b}.yaml`), with mini-swe-agent first
(`AGENTS=mswea`); budgets as in every budgeted run (150,000 output tokens and 60 calls per step).
Order: 9B writers, 27B maintainer, 9B maintainer. `scripts/prg/size.sh` runs all of it, log
`logs/size.out`, analysis `analysis/prg-size` (written after the 27B maintainer and again at the
end), done marker `build/size.done`. The approved `sequences` repeats now wait for it
(`scripts/prg/jpatch_seq_rep.sh` waits for both runners): the second model is the factor the
project lacks, the repeats only sharpen the one-model contrasts.

**Checks before any model run.** The cut chains pass the reference checks (`check_chain`: the
reference scores 1 and the previous reference fails, every step). The 31 hand-offs compiled on
the laptop each have one successor step and pass the first step's hidden suite. The cut chains
and the hand-off set have the same tree hashes on the laptop and on prg. Oracle in Docker on prg
over the two-step chains: 1 on all ten steps; images unchanged.

**What it can show.** (1) Small writer, large maintainer: does the 27B pass less often on
9B-written code than on human or 27B-written code? (2) Large writer, small maintainer: the same
for the 9B on 27B-written code. (3) SelfBias by model: does each model do better on its own
model's code than the other model does? **What it cannot:** the 9B passed 2 of 20 steps as a
maintainer in the pilot, so its strict reward may sit at the floor and only the test pass
fractions may move; hand-offs exist only for first steps the 9B passed, so its code is a
selected sample; the two models are served differently on prg (27B NVFP4, 65,536 context,
effort medium; 9B BF16, 131,072 context, thinking on) and the 27B's code was written on TSUBAME.

**Scoring fix made for it.** A step whose hidden tests run into the verifier's time limit
(`VerifierTimeoutError`: the 9B's cronspec search did not finish in 600 s) got no reward from
Harbor and the trial was dropped. The loader now scores such a step 0 (`outcome_source:
verifier-timeout`, pass fractions unknown) and the trial by the steps the task has; unit-tested.

**Writer stage (2026-11-17 01:01–04:13) and why this form was stopped.** The 9B wrote the first
step 40 times and passed 8 (mini-swe-agent 6/20, Terminus-2 2/20):

| chain, first step | mini-swe-agent | Terminus-2 | hidden tests passed in the failures |
|---|---|---|---|
| cronspec `parse` | 0/4 | 0/4 | 29–41 of 42 (three runs one test short) |
| gridcalc `formulas` | 0/4 | 0/4 | 9–16 of 52; one run unscored (verifier time limit) |
| jpatch `apply` | 0/4 | 0/4 | 11–30 of 32 |
| ratelimit `bucket` | 3/4 | 1/4 | 16–17 of 19 |
| txnledger `core` | 3/4 | 1/4 | 23 of 24 |

So 9B-written code exists for ratelimit and txnledger only (4 hand-offs each), and on exactly
those two steps after the hand-off the 27B is at the ceiling in every earlier run (TSUBAME,
budgeted: `keyed` 59/59, `currency` 54/60). A one-step successor on those chains could show a
drop on 9B code but nothing else, and the other three chains (17 of the 39 hand-offs) could not
bear on writer size at all. The 27B-maintainer cell was stopped eight minutes in (04:22; the
partial job dir `jobs/prg-size-succ-27b__mswea__…` on prg is not analysed) and the experiment
restarted in a second form. `build/size.done` was never written.

<a id="e25"></a>

## E25 · Writer size × maintainer size on prg, second form (`size2`) — finished

- **Status:** finished 2026-11-17
- **Host:** prg · **Configs:** `prg-size2-oracle`, `prg-size2-writer-27b`, `prg-size2-writer-9b`,
  `prg-size2-succ-27b`, `prg-size2-succ-9b`, `prg-size2-human-27b`, `prg-size2-human-9b`
  (`scripts/prg/size2.sh`) · **Jobs:** –
- **Dates:** 2026-11-17 04:25–19:52
- **Heading in the original notes:** Writer size × maintainer size, second form (prg, started 2026-11-17
  04:25; no points)

### Design

Same question and table, narrowed to where both models have written code and widened to where the
27B is off the ceiling:

- **Chains:** ratelimit and txnledger, cut to three steps (`build/size2/chains-3`;
  `scripts/prefix_chains.py` takes chain names now). Hand-off after step one; the successor does
  two steps (`keyed`, `hardening` / `currency`, `persistence`). On the second the 27B passed
  37 of 59 and 46 of 60 runs on TSUBAME, so there is room in both directions.
- **Writers, all on prg under the budgeted regime, vanilla, both scaffolds:** human (reference,
  1 per chain); 27B: the two vanilla first steps per chain of `prg-strat-budget` plus four new
  attempts per scaffold and chain (`prg-size2-writer-27b.yaml`, 16 runs); 9B: the eight passing
  first steps above ([E24](#e24)) plus six new attempts per scaffold and chain (`prg-size2-writer-9b.yaml`,
  24 runs). The TSUBAME-written 27B code is left out, so host and quantisation of the writer no
  longer differ between the two agent classes.
- **Maintainers:** 27B and 9B with mini-swe-agent, every hand-off twice, the human ones four more
  times (`prg-size2-succ-{27b,9b}.yaml`, `prg-size2-human-{27b,9b}.yaml`). Hand-off set
  `tasks/derived/prg-size2`.
- **Run:** `scripts/prg/size2.sh` (27B writers, 9B writers, compile, 27B maintainer, interim
  analysis, 9B maintainer), log `logs/size2.out`, analysis `analysis/prg-size2`, done marker
  `build/size2.done`. `scripts/size_table.py` gives the tables per step after the hand-off and per
  run (both steps passed). The `sequences` repeats wait behind it.
- **Checks:** the six hand-offs compiled on the laptop have the same tree hash on prg; oracle in
  Docker on prg over the three-step chains: 1 on all six steps; no containers or processes of the
  first form were left; task images unchanged.
- **Limits:** two chains; ratelimit `hardening` still has the open wording issue ("events" is not
  defined), which hits every writer class alike; only code that passed its own step's hidden
  tests is handed off, a harder filter for the 9B (about half its runs on these chains) than for
  the 27B; the two models are served differently on prg (see [E24](#e24)).

### Writer stages

**Writer stages (04:26–05:59).** The 27B passed all 16 new first steps (both scaffolds, both
chains). The 9B passed 10 of its 24 new ones (mini-swe-agent 5/12, Terminus-2 5/12), which with
the first form makes 9 of 20 on ratelimit `bucket` and 9 of 20 on txnledger `core`; its failures
are one to three hidden tests short. Hand-off set: 40 tasks, per chain 1 human, 10 27B-written
(5 per scaffold) and 9 9B-written (ratelimit 5 + 4, txnledger 6 + 3 by mini-swe-agent and
Terminus-2). The 27B-maintainer cell started 06:00.

### Interim result: the 27B as maintainer

**Interim result: the 27B as maintainer (06:00–10:10, 88 runs, every step ended by the agent
finishing; `analysis/prg-size2/size-27b-interim.md`).** Runs in which both steps after the
hand-off passed, by who wrote the inherited code:

| chain | human code | 27B-written | 9B-written |
|---|---|---|---|
| ratelimit | 4/6 | 14/20 | 15/18 |
| txnledger | 6/6 | 17/20 | 10/18 |
| both | 10/12 | 31/40 | 25/36 |

- First step alone: human 12/12, 27B-written 34/40, 9B-written 30/36. No run passed the second
  step after failing the first (the second step's suite re-runs the first's), so the table above
  is also the second step's table.
- 27B-written against 9B-written code, pooled: Fisher p = 0.45 on runs; per hand-off within chain
  the difference is +0.08, permutation p = 0.47 (20 against 18 code bases). No effect.
- By chain the direction differs. txnledger: 17/20 against 10/18, Fisher p = 0.07, per hand-off
  +0.29, permutation p = 0.09. ratelimit: 14/20 against 15/18, the other way, p = 0.45.
- Every failure is one to three hidden tests short, except one run (31 of 51). On txnledger the
  9B-written failures gather on a few code bases: two of the nine (both written with Terminus-2)
  failed in both runs, and `test_record_with_currency_fixes_account_currency` accounts for seven
  of the failed steps. Three 27B-written code bases each failed one run of two on
  `test_transfer_opens_destination_in_source_currency`.
- Code written with Terminus-2 was continued less often than code written with mini-swe-agent,
  for both writer models (27B 14/20 against 17/20, 9B 8/14 against 17/22; pooled 22/34 against
  34/42, p = 0.12).

**Reading.** With the 27B maintaining, who wrote the code does not show in the pooled figures.
The txnledger split is a tendency found by looking at two chains, not a result. It gets its own
test on new code bases (next section). The 9B-maintainer cell started 10:11.

### Result: the 9B as maintainer

**Result: the 9B as maintainer (10:11–19:52, 88 runs, no exceptions, canaries 1;
`analysis/prg-size2/size.md`).** First step after the hand-off (strict reward), by who wrote the
inherited code:

| chain | human code | 27B-written | 9B-written |
|---|---|---|---|
| ratelimit `keyed` | 2/6 | 6/20 | 6/18 |
| txnledger `currency` | 1/6 | 3/20 | 2/18 |
| both | 3/12 | 9/40 | 8/36 |

- Both steps: human 0/12, 27B-written 1/40, 9B-written 1/36. The 9B is at the floor there, so
  only its first step carries information. The second step's own tests passed in 21 of 88 runs
  (ratelimit 3, txnledger 18), 18 of them after a failed first step: the 9B can write
  `persistence` but carries its `currency` failures into the strict reward.
- 27B-written against 9B-written code, first step: Fisher p = 1.0 on runs; per hand-off within
  chain the difference is +0.003, permutation p = 1.0. Human code is not easier for it either
  (3/12; mean fraction of hidden tests 0.80, against 0.88 and 0.86 on agent-written code; one
  human code base per chain).
- Endings: the call or token limit ended 24 of the 88 first steps and 36 of the 88 second steps
  (the 27B: none of 176). Four of the 20 first-step passes were ended by the limit. Mean output
  per step 32.7k tokens against the 27B's 10.7k.
- Failures on `keyed`: all 30 are within three hidden tests; `test_window_cost_and_time_until`
  is among the failed tests in 22 and the only one in 11. On `currency`: 23 of 38 within three
  tests; `test_convert_rounds_half_even_to_cents` fails in 28.
- Which code bases the 9B can continue is unrelated to which the 27B can: of the 28 agent-written
  code bases the 27B continued in both runs (first step), the 9B passed neither run on 17, one on
  10 and both on 1.

### The 2 × 2 on agent-written code, and the reading

**The 2 × 2 on agent-written code** (mean per-hand-off pass rate, chains weighted equally;
bootstrap over hand-offs):

| | first step: 27B code | 9B code | both steps: 27B code | 9B code |
|---|---|---|---|---|
| 27B maintains | 0.850 | 0.833 | 0.775 | 0.694 |
| 9B maintains | 0.225 | 0.222 | 0.025 | 0.028 |

Own-model advantage summed over the two maintainers (the model-level SelfBias contrast): first
step +0.014 (95 % interval −0.23 to +0.25); both steps +0.083 (−0.13 to +0.29), which the 27B
row alone carries because the 9B is at the floor.

**Reading (prg, two chains, mini-swe-agent as maintainer).**

- **Maintainer size is the whole effect.** First step 76/88 for the 27B against 20/88 for the
  9B; both steps 66/88 against 2/88.
- **Writer size shows nothing, for either maintainer.** Code that passed its own step's hidden
  tests is continued equally often whether the 27B or the 9B wrote it, and no more often when a
  human did. An own-model advantage above about 0.25 is excluded on the first step; a smaller
  one is not.
- **Size asymmetry (contrast 3).** Small writer / large maintainer 30/36 on the first step, large
  writer / small maintainer 9/40. The asymmetry is the maintainer's ability, not a property of
  the code handed over. The one open point is txnledger with the 27B maintaining (10/18 against
  17/20 over both steps), which the fresh sample below tests.
- **Limits.** Only passing first steps are handed off, a filter that removes about half of the
  9B's code and none of the 27B's; the 9B is at the floor after one step, so the 9B row cannot
  show a writer effect on the second; two chains, one maintainer scaffold, models served
  differently on prg.
- **For a cluster pass.** The 9B is too weak to be the second maintainer on a two-step
  continuation. The 35B-A3B (5/8 on each of these two chains in its pilot) is in range.

### Exploratory: looking further into the same 176 runs

**Looking further into the same 176 runs (2026-11-17 evening; exploratory, nothing here was
stated beforehand).**

- **The handed-off code does differ by writer.** Measured on the 38 agent-written workspaces
  (`yuka.analysis.code`, permutation test on code bases): the 9B writes longer functions (mean
  length 15 lines against 9 on ratelimit, 15 against 10 on txnledger, p ≤ 0.003), duplicates code
  on ratelimit (duplication ratio 0.20 against 0.00, p = 0.001; mean cyclomatic complexity 6.0
  against 3.6), writes more on txnledger (108 against 99 source lines, p = 0.03; longest function
  54 against 26 lines, p = 0.006) and comments and documents far more. Same files, same public
  names. So the null above is not "the two models write the same code": the code differs in the
  ways the classic metrics count, and the next agent passes as often on either.
- **No code base stands out.** With the 27B maintaining, the two runs on one code base disagree in
  14 of 38 code bases; 14.5 would be expected if every code base of a chain and writer were
  equally easy (permutation, P = 0.58). At two runs per code base the failures look like the
  maintainer's run-to-run noise, not like properties of the inherited code.
- **Failures are the maintainer's slips on the new step's rules.** On txnledger `currency` the
  failed runs put "USD" where `currency=None` should mean the account's currency
  (`test_record_with_currency_fixes_account_currency`, 3 runs, all on 9B-written code) or open a
  transfer's destination in the wrong currency (4 runs, 3 of them on 27B-written code). The ledgers
  the two models wrote keep the same state (a transaction list, sometimes a balance map); nothing
  in the inherited structure explains either slip.
- **Inherited behaviour is broken rarely by the 27B and often by the 9B.** Runs in which a test of
  the inherited step fails afterwards, 27B maintaining: 0/20 on 27B-written and 3/18 on 9B-written
  txnledger code (p = 0.10), none on ratelimit. 9B maintaining: 8/20 and 9/18 on txnledger, 2/20
  and 1/18 on ratelimit.
- **What does differ is how much gets rewritten.** Inherited lines deleted in the first step, per
  code base, on txnledger: the 27B deletes 40.0 from 9B-written code against 16.3 from 27B-written
  (permutation p = 0.002), the 9B 26.7 against 13.7 (p = 0.001); on ratelimit 1.0 against 1.0 for
  both. Output tokens, calls and time do not differ (27B: about 11k tokens and 165 s per step on
  either). One of some twenty quantities looked at, on one chain, with the same 19 code bases
  behind both maintainers: a lead, checked on the fresh sample below.

### The same runs read as a test of the instrument (2026-11-18)

**The same runs read as a test of the instrument (2026-11-18).** The user restated the project
that day: "The key point is not the maintainability but the over-all code quality. And
multi-agent hand-off is a method to evaluate that." Under that reading the question for these
runs is whether a hand-off reads a property of the code base at all. Per code base, first step
after the hand-off, 38 agent-written code bases, Spearman within chain, permutation p
(exploratory):

| read-out | same probe, run 1 against run 2 (27B / 9B) | 27B against 9B on the same code |
|---|---|---|
| step passed | +0.18 / −0.13 | −0.17 |
| fraction of hidden tests | +0.01 / −0.24 | −0.12 |
| inherited lines deleted | **+0.86** (p < 0.001) / +0.30 | **+0.69** (p = 0.001) |
| diff size | +0.55 (p = 0.001) / +0.37 (p = 0.02) | +0.49 (p = 0.003) |
| output tokens | −0.04 / −0.08 | −0.06 |

- The pass rate after a hand-off is not a repeatable property of the code base here: a second run
  on the same code does not agree with the first, and the two probes do not agree with each
  other. On tasks of this size it reads the probe, not the code.
- How much the successor rewrites is repeatable and the two probes agree on it. It also follows
  the static metrics of the inherited code (27B: longest function +0.63, mean function length
  +0.63, highest complexity +0.63, all p < 0.005), where the pass rate does not (largest
  |ρ| 0.34).
- Caveat: a long function that has to be edited loses many lines whoever edits it, so part of
  that agreement may be mechanical. Whether rewriting tracks quality, and not just length, needs
  code bases whose quality was set by hand (seeded defects at equal size).

<a id="e26"></a>

## E26 · Writer size on txnledger, fresh sample (`size3`) — finished

- **Status:** finished 2026-11-18 00:17
- **Host:** prg · **Configs:** `prg-size3-writer-27b`, `prg-size3-writer-9b`, `prg-size3-succ-27b`
  (`scripts/prg/size3.sh`) · **Jobs:** –
- **Dates:** queued 2026-11-17 12:07; ran 2026-11-17 19:53 – 11-18 00:17
- **Heading in the original notes:** Writer size on txnledger, fresh sample (prg, queued 2026-11-17
  12:07 behind `size2.sh`; no points)

Stated before the run (also in the header of `configs/experiments/prg-size3-*.yaml`): on
txnledger, hand-off after `core`, the 27B (mini-swe-agent, vanilla) passes both later steps less
often on 9B-written than on 27B-written code. Tested on this sample alone with Fisher's exact test
on runs and the permutation test on per-hand-off pass rates, two-sided, 0.05; the figure pooled
with the first sample is reported next to it, not instead of it.

New code bases only: the 27B writes `core` 7 times per scaffold and the 9B 16 times per scaffold
(it passes about 9 in 20), hand-offs in `tasks/derived/prg-size3`, each continued twice by the
27B. `scripts/prg/size3.sh`, log `logs/size3.out`, analysis `analysis/prg-size3` (`size.md`), done
marker `build/size3.done`; about 5 h. The `sequences` repeats wait behind it.

Started 19:53, after `size2.sh` wrote its done marker. 27B writer stage 19:54–20:09: 14 of 14
first steps passed. 9B writer stage 20:09–21:08: 17 of 32 (mini-swe-agent 8/16, Terminus-2
9/16). Hand-off set: 31 code bases (14 27B-written, 17 9B-written), none also in the first
sample. The 27B's successor cell started 21:09.

Second statement, added 21:17 while that cell was running and before any of its results were
read: on these code bases the 27B deletes more inherited lines in `currency` from 9B-written than
from 27B-written code (first sample 40.0 against 16.3 per code base). Permutation test on
per-code-base means, two-sided, 0.05.

**Result (successor cell 21:09–00:17, 62 runs, no exceptions, every step ended by the agent
finishing, canaries 1; `analysis/prg-size3/size.md`).**

| on txnledger, 27B maintaining | 27B-written | 9B-written | test |
|---|---|---|---|
| both later steps passed, this sample | 25/28 | 28/34 | Fisher p = 0.49; per hand-off +0.07, permutation p = 0.46 |
| the same, first sample | 17/20 | 10/18 | p = 0.07 |
| the same, pooled (reported, not the test) | 42/48 | 38/52 | p = 0.08 |
| inherited lines deleted in `currency`, per code base, this sample | 13.6 | 33.5 | permutation p < 0.0001 |

- **First statement not confirmed.** On new code bases the 27B continues 9B-written txnledger code
  about as often as 27B-written code. The tendency in the first sample did not repeat; the failed
  runs are the same slips on the new step's rules as before, on either writer's code.
- **Second statement confirmed.** The 27B deletes about two and a half times as many inherited
  lines from 9B-written code, as in the first sample.
- The static differences repeat too: on these 31 code bases the 9B's are longer (118 against 99
  source lines), with longer functions (longest 50 against 27 lines) and more comments, all
  p ≤ 0.001.
- Repeatability, as in the first sample: lines deleted, run 1 against run 2 on the same code
  base, ρ = +0.81; step passed, ρ = −0.17.
- Lines deleted follow the length of the longest inherited function closely (ρ = +0.86). The
  simplest account is mechanical: `currency` changes `record`, the 9B writes `record` as one long
  function, and whoever edits it replaces most of it. So the rewrite figure is a reliable reading
  of the code, but so far it reads function length, which the static metric gives for free. It
  has not been shown to read anything a static metric misses.

**Reading.** Writer size shows no effect on whether the next agent succeeds (38 agent-written
code bases on two chains, then 31 new ones on txnledger); it has a repeatable effect on how much
the next agent rewrites.

<a id="e27"></a>

## E27 · Candidate quality measures compared on code with a known producer — finished

- **Status:** finished 2026-11-18 (exploratory analysis)
- **Host:** laptop (no GPU) · **Configs:** – (`scripts/quality_measures.py`, `scripts/probes/`) · **Jobs:** –
- **Dates:** 2026-11-18
- **Heading in the original notes:** Candidate quality measures compared on code with a known producer
  (2026-11-18; laptop, no GPU, no points)

The user's framing (2026-11-18): the benchmark is about the overall quality of the code a way of
using an agent produces; the hand-off is one idea for measuring it. So the measures themselves
were compared, on the 108 first-step code bases already written on prg whose producer is known
(ratelimit `bucket`: human 1, 27B 10, 9B passed 9, 9B failed 11; txnledger `core`: 1, 24, 26, 26;
"passed" and "failed" refer to the step's hidden tests). `scripts/quality_measures.py`, output
`analysis/quality-measures/` (`report.md`, `measures.csv`). Exploratory, no correction.

One measure is new: a **probe suite** per step (`scripts/probes/`, about 75 checks and 40 random
sequences each), every check derived from a sentence of the step's instruction and none of them
made by the hidden suite (more invalid inputs, exact arithmetic, ids after a rejected call, no
phantom accounts, the clock rule on every access, random operation sequences against a model of
the instruction). Behaviour the instruction leaves open is not probed. The reference passes all of
it bar the one bug the txnledger chain plants on purpose.

What each measure can and cannot tell apart (AUC over both chains, 0.5 = no separation):

| measure | 27B code against 9B code that passed | 9B code that passed against 9B code that failed | reads |
|---|---|---|---|
| hidden tests | 0.50 (all pass by selection) | separates by definition | stated cases only |
| probe suite, checks passed | 0.37, p < 0.005 | 0.03, p < 0.005 | correctness beyond the hidden tests |
| function length, complexity, size | 0.76–0.88, p < 0.005 | 0.45–0.63, n.s. | the writer's style |
| lint findings (ruff) | 1.00 | 0.57, n.s. | the writer's style |
| comments, docstrings | 0.91–0.95 | 0.36–0.60 | the writer's style |
| similarity to the reference | 0.06 | 0.34 | closeness to one design |
| hand-off, step passed (earlier sections) | no separation | (running: `size4.sh`) | the probe agent at this task size |
| hand-off, inherited lines deleted | separates | – | function length |

> *Clean-up note, 2026-11-24:* `size4.sh`, marked "running" in the table, finished on 2026-11-18 04:02;
> its result is [E30](#e30).

- **Latent defects in code that passed.** A failed probe check in 12 of 35 passing 9B code bases
  (ratelimit 7 of 9, txnledger 5 of 26) against 2 of 34 passing 27B code bases (both only return
  an `int` where the instruction says `float`). The 9B's are real faults, read in the code: a
  `time_until` that adds the refill without moving its reference point, so repeated calls inflate
  the bucket; an `allow` that does not adopt a clock reading when it refuses; a `balance` that
  creates the account it is asked about; zero and negative `Decimal` amounts accepted.
- **The planted bug.** `history(limit=0)` returning everything is in the human reference by design,
  in 23 of 26 passing 9B code bases and in none of the 24 27B code bases: the 27B implemented the
  sentence as written.
- **Static metrics read the writer, not the fault.** They separate the two models almost
  perfectly, but inside the 9B's code they do not tell defective from clean code (AUC 0.36–0.59
  for longest function, complexity, size, lint findings), and they do not agree on a direction: by
  maintainability index and docstring coverage the 9B is best and the human reference worst.
- **What happens next (27B as successor, 71 code bases).** Longest function and complexity relate
  weakly to the successor's success (ρ ≈ −0.3, p < 0.05) and strongly to how much it rewrites
  (ρ up to +0.86); the probe score relates weakly and not significantly to either (ρ ≈ 0.2). On
  txnledger the five passing code bases with a latent defect were continued in 0.60 of runs
  against 0.82 for the 45 clean ones; on ratelimit there is no such difference (0.83 against
  0.70). With the 9B as successor nothing relates to success.

**Reading.** The measures are not interchangeable and none is "quality" alone. Hidden tests
saturate. The probe suite is the only measure here that orders the groups the way they should be
ordered (human ≥ 27B > 9B passed > 9B failed) and that finds a difference between two producers
whose code passes the same tests; it is deterministic and costs no GPU, but someone has to write
it per step and it measures correctness only. Static metrics are cheap and repeatable but read
style, with no agreed direction. The hand-off, at this task size, adds nothing the others do not
give. Limits: two small steps, two models, one strategy (vanilla), probe suites written by the
same hand as the tasks.

<a id="e28"></a>

## E28 · The same measures on the stored strategy runs — finished

- **Status:** finished 2026-11-18 (exploratory analysis)
- **Host:** laptop (no GPU) · **Configs:** – (`scripts/quality_measures.py`, `scripts/tests_left.py`;
  reads `prg-strat-budget` and `tsubame-strat-budget`) · **Jobs:** –
- **Dates:** 2026-11-18
- **Heading in the original notes:** The same measures on the stored strategy runs (2026-11-18; laptop,
  no GPU, no points)

User OK 2026-11-18 ("Yes, run them"). The code-only measures of the section above, applied to the
first steps of the 16 budgeted strategy cells (`prg-strat-budget` and `tsubame-strat-budget`: 27B,
mini-swe-agent and Terminus-2 × vanilla, maintainer, plan-first, tdd; ratelimit `bucket` and
txnledger `core`; 64 code bases, 16 per strategy). `scripts/quality_measures.py --job …`, output
`analysis/quality-strategies/report.md`. Exploratory.

| strategy | hidden suite passed | probe clean | source lines against reference | docstring coverage (median) | tests left (median) |
|---|---|---|---|---|---|
| vanilla | 16/16 | 14/16 | 1.33 | 0.0 | 1 |
| maintainer | 15/16 | 12/16 | 1.64 | 1.0 | 6.5 |
| plan-first | 16/16 | 11/16 | 1.37 | 0.0 | 5.5 |
| tdd | 16/16 | 14/16 | 1.32 | 0.0 | 39 |

- **Correctness does not separate the strategies.** The hidden suite and the probe suite are both
  at ceiling for the 27B on these two first steps: 11 of the 13 code bases with a failed probe
  check only return an `int` where the instruction says `float`; two have a real fault (a boolean
  cost accepted; a list as `kind` raising `TypeError`), both written under the maintainer strategy
  with mini-swe-agent. On a first step with this model the probe has no room; it needs the later
  steps, where the 27B is not at ceiling, or a weaker model.
- **The static profile does separate them**, in the way each strategy's instruction asks for: the
  maintainer contract gives 24 % more code than vanilla (AUC 0.91, p < 0.005), a docstring on
  everything and lower peak complexity; tdd gives slightly higher complexity. The scaffolds differ
  more than the strategies: Terminus-2 writes longer functions (longest 28.5 against 21.5 lines,
  AUC 0.90), more comments and more tests.
- **Tests left are the dimension on which the strategies differ most**, so their value was
  measured (`scripts/tests_left.py`, `analysis/quality-strategies/tests_left.csv`): each agent's
  own tests run against the reference and against the stored 9B implementations of the same step
  whose status is known: 35 that failed the hidden suite and 11 that passed it but have a latent
  fault found by the probe. Only tests that pass on the reference count.

| strategy | tests left, ratelimit / txnledger (median) | failed 9B code detected | latent-fault 9B code detected |
|---|---|---|---|
| vanilla | 1 / 1 | 0.07 | 0.01 |
| maintainer | 1 / 29 | 0.40 | 0.05 |
| plan-first | 1 / 31.5 | 0.36 | 0.10 |
| tdd | 36 / 39 | 0.88 | 0.36 |

  The hidden suite detects all of the first group and none of the second by construction. On
  ratelimit only tdd writes tests at all (they detect 0.83 and 0.48); on txnledger, whose
  instruction invites tests, maintainer and plan-first write them too (0.81 and 0.72 of failed
  code, 0.10 and 0.20 of latent faults; tdd 0.92 and 0.25).
- **The agents' tests found the bug planted in the reference.** In 23 of the 32 txnledger code
  bases a test of `history(limit=0)` fails on the reference (maintainer 7 of 8, plan-first 8,
  tdd 6, vanilla 2): the test is right and the reference is wrong, on purpose. In 22 a test
  rejects a `float` amount, which the instruction leaves open and the reference accepts. Only two
  code bases have a test that fails on the reference for another reason. So "fails on the
  reference" cannot be read as "wrong test" without looking.

**Reading.** On these steps the ways of using the 27B do not differ in whether the code is right;
they differ in what else is left behind: how much code, how documented, and above all whether
there are tests that would catch a faulty implementation. That last difference is large, repeats
on both tasks, and is measured against known-faulty code, not by counting tests. Limits: first
steps only, one model, 16 code bases per strategy, the known-faulty implementations all come from
one weaker model, and the probe suites and the latent-fault labels are mine.

<a id="e29"></a>

## E29 · Probe suites for the later steps, run on all stored code — finished

- **Status:** finished 2026-11-18 (analysis)
- **Host:** laptop (no GPU) · **Configs:** – (`scripts/probe_steps.py`,
  `scripts/probes/probe_ratelimit_later.py`, `probe_txnledger_later.py`) · **Jobs:** –
- **Dates:** 2026-11-18
- **Heading in the original notes:** Probe suites for the later steps, run on all stored code
  (2026-11-18; laptop, no GPU, no points)

User OK 2026-11-18 ("Yes, later steps"). Probe suites now exist for all three steps of ratelimit and
txnledger: `scripts/probes/probe_ratelimit_later.py` (`keyed` 145 checks, `hardening` 71 more) and
`probe_txnledger_later.py` (`currency` 160, `persistence` 106 more), built like the first two: every
check from a sentence of the step's instruction, none made by the hidden suite, random operation
sequences against a model of the instruction, what the instruction leaves open not probed. The
references pass all of them. `scripts/probe_steps.py` runs, for the code after each step, the checks
of that step and of every earlier step, as the hidden suites do. Output `analysis/quality-steps/`
(`report.md`, `probes.csv`): 664 step workspaces, 188 from the 16 budgeted strategy cells and 476
from the hand-off runs of the two writer-size samples (workspaces and rewards fetched from prg into
`build/probe-jobs/`). A fault below is a failed check on code whose hidden suites all passed.

**Five checks were removed after the first run** because they were the most frequently failed and,
read again, tested the reference's reading and not a sentence: three malformed-file cases with a
well-typed but invalid value (negative amount, `NaN` amount, unknown kind; the instruction says
"missing or ill-typed"), `account_currency("")` as a `KeyError`, and an invalid currency code on a
known account as a `ValueError` only (the mismatch rule applies as well; either error is accepted
now). Removing them lowers the fault counts, most of all at `persistence`. The first version would
have reported 13 of 20 passing 27B code bases as faulty there; the figure is 1 of 20.

**One agent doing every step (27B, by strategy).** Faults are rare at every step: 6 of 162 passing
step workspaces (vanilla 0 of 45, maintainer 4 of 37, plan-first 2 of 44, tdd 0 of 36). For this model
on these two chains the hidden suites are close to sufficient, and the probe does not separate the
strategies at later steps either. What separates them stays the tests left and the static profile
(section above), and at the last steps the hidden suite itself (`hardening` 22 of 32, `persistence`
20 of 28).

**Hand-offs: the 27B continues code someone else wrote.** Runs whose hidden suites all passed, and how
many of them still carry a fault:

| after | first step by a human | by the 27B | by the 9B |
|---|---|---|---|
| ratelimit `keyed` | 0 of 6 | 0 of 17 | 12 of 18 |
| ratelimit `hardening` (end) | 0 of 4 | 0 of 14 | 10 of 15 |
| txnledger `currency` | 0 of 6 | 0 of 42 | 5 of 40 |
| txnledger `persistence` (end) | 0 of 6 | 2 of 42 | 4 of 38 |

- **The faults are the inherited ones.** Of the passing 9B first steps that were handed off, 11 had a
  latent fault (ratelimit 6, txnledger 5). After the 27B's two further steps the same failed check
  is still failing in 11 of 12 ratelimit runs and 6 of 10 txnledger runs; among the runs that pass
  every hidden suite, in 10 of 10 and 3 of 6. On ratelimit the 27B never repaired the clock-reference
  faults in `TokenBucket` and repaired the `time_until` fault in 2 of 12 runs; on txnledger it
  repaired the `Decimal` zero-and-negative amounts in some runs, as a side effect of rewriting
  `record` for currencies.
- **So the earlier null has a second half.** Whether the next agent's steps pass did not depend on
  who wrote the first step (sections above). What the finished code is does: built on the 9B's
  first step it passes every hidden test and is faulty in 10 of 15 runs on ratelimit, against 0 of
  14 on the 27B's own first step and 0 of 4 on the reference. The successor does what it is asked
  and does not audit what it inherits, and the hidden suite of a later step, which re-runs the
  earlier suites, cannot see a fault those suites never saw.
- **The 9B as maintainer.** Of its 22 passing step workspaces 18 carry a fault. Thirteen of those are
  the same shortcut: `set_policy` builds the limiter at once and stores it in place of the factory,
  where the instruction says a key's limiter is created on first use. The rest are statistics for
  keys that were never passed to `allow`, and inherited faults.

**Reading.** For "overall quality of the code a way of using agents produces", the unit that matters
is the finished code, and a chain of agents is one such way. Measured by the hidden suites, a 9B
first step followed by the 27B is as good as the 27B alone; measured by the probe suites it is not,
on the chain where the 9B's first steps are faulty. That difference was invisible to every read-out
of the hand-off used before (pass rate, rewrite, tokens). Limits: the faulty inherited code bases are
few (6 and 5, two runs each), one weaker model wrote them, two chains, and the probe suites and the
judgement of what the instructions leave open are mine; the five removed checks show how much that
judgement moves the numbers.

<a id="e30"></a>

## E30 · Writer size: the first steps that did not pass (`size4`) — finished

- **Status:** finished 2026-11-18 04:02 (the reading was restated after the audit experiment, [E32](#e32))
- **Host:** prg · **Configs:** `prg-size4-succ-27b` (`scripts/prg/size4.sh`); hand-off set
  `tasks/derived/prg-size4` · **Jobs:** –
- **Dates:** queued 2026-11-17 21:17; ran 2026-11-18 00:18–04:02
- **Heading in the original notes:** Writer size, the code that did not pass (prg, queued 2026-11-17
  21:17 behind `size3.sh`; no points)

### Design and the statement made before the run

Both samples above hand off only first steps that passed their own hidden tests. That removes
about half of the 9B's code and none of the 27B's, so "writer size shows nothing" is a statement
about the half of the 9B's work that passed. This run hands off the other half.

- **Hand-offs:** every 9B first step on ratelimit and txnledger that failed its hidden tests, from
  the writer jobs of the first form, the second form and the fresh sample (11 + 11 + 15 runs
  before deduplication), compiled with `--min-reward -1` into `tasks/derived/prg-size4`; the
  passing ones are moved out again (`build/size4/passing`).
- **Maintainer:** the 27B, mini-swe-agent, vanilla, both later steps, every hand-off twice
  (`prg-size4-succ-27b.yaml`). The reward is strict, so a run passes only if the 27B also repairs
  what the 9B left broken, without being told that anything is broken.
- **Stated before the run** (header of the config): from a failed 9B first step the 27B passes
  both later steps less often than from a passing one (the 9B-written hand-offs of the two
  samples above). Fisher's exact test on runs and the permutation test on per-hand-off pass rates
  within chain, two-sided, 0.05. Reported next to it, not tested: how often the inherited step's
  suite passes at the end (repair), how often the new steps' own tests pass, and both by how many
  hidden tests the first step missed.
- **What it gives:** with the writer pass rates, P(run passes | the 9B wrote step one) without the
  filter, against the 27B's, whose first steps all passed on these chains.
- **Run:** `scripts/prg/size4.sh`, log `logs/size4.out`, analysis `analysis/prg-size4`, done
  marker `build/size4.done`; about 3.5 h. No 27B-written row (it has no failed first steps here).
  The `sequences` repeats now wait behind this run too (their waiter was restarted 21:17 with the
  wider pattern; nothing of theirs had run).

### Result

**Result (run 2026-11-18 00:18–04:02, 74 runs on 37 hand-offs, every step ended by the agent,
no exceptions; a prg result).** Comparison rows are the 27B's runs on the hand-offs of the two
samples above.

| first step | chain | runs | both later steps pass (strict) | new steps' own tests pass (both) | first step's suite passes at the end |
|---|---|---|---|---|---|
| 9B, failed | ratelimit | 22 | 0 | 16 | 0 |
| 9B, failed | txnledger | 52 | 12 | 38 | 13 |
| 9B, passed | ratelimit | 18 | 15 | 15 | 18 |
| 9B, passed | txnledger | 52 | 38 | 40 | 49 |
| 27B | ratelimit | 20 | 14 | 14 | 20 |
| 27B | txnledger | 48 | 42 | 42 | 48 |

- **The stated hypothesis is confirmed:** 12 of 74 runs pass from a failed first step against 53
  of 70 from a passing one (Fisher p < 0.0001; ratelimit 0/22 vs 15/18, txnledger 12/52 vs
  38/52, each p < 0.0001; per-hand-off pass rates within chain 0.16 vs 0.76, permutation
  p < 0.001). The strict reward makes this close to true by construction: a run can only pass if
  the failed tests are repaired, and the agent is not told that anything is broken.
- **The 27B rarely repairs what it inherits** (reported, not tested). The first step's suite
  passes at the end in 13 of 74 runs: 0 of 22 on ratelimit, 13 of 52 on txnledger. The 27B passed
  every one of its own first steps on these chains, so it can write this code; it does not check
  the code it is given. (Added 2026-11-18: it was also never shown the request that code was
  written for, only the next step's instruction and "Review the code before extending it"; see
  the audit experiment below.) A repair is not a property of the hand-off either: of the 11 txnledger
  hand-offs with a repair, 9 were repaired in one of their two runs. Every repair was there after
  the first later step, none came in the second.
- **The defects are small and the same few:** one or two hidden tests short in 34 of 37
  hand-offs. On ratelimit 17 of 22 runs end with the same two `test_invalid_rate` cases failing;
  on txnledger 16 of 52 with the `NaN` amount accepted. By tests missed, txnledger: one missed,
  10 of 42 runs repaired; two, 3 of 8; three, 0 of 2. Ratelimit: 0 of 22 at every count.
- **It builds on broken code as well as on passing code.** The new steps' own tests pass in both
  steps in 54 of 74 runs, against 55 of 70 on passing 9B code and 56 of 68 on its own. Tokens per
  run are the same (426k vs 405k and 405k).
- **Without the pass filter the writer matters.** With the 9B's first-step pass rates (ratelimit
  9 of 20, txnledger 26 of 52), the chance that a run ends with every hidden test passing when
  the 9B wrote step one is 0.38 on ratelimit and 0.48 on txnledger, against 0.70 and 0.88 when
  the 27B wrote it. "Writer size shows nothing" was a statement about code that had already
  passed.

### Probe suites on the same step workspaces

**Probe suites on the same 148 step workspaces** (`scripts/probe_steps.py`,
`analysis/quality-steps-size4/`; eight workspaces of four runs do not import, the inherited
package never exported `Transaction` and the 27B did not add it):

- The 12 txnledger runs that pass every hidden test have no probe fault: where the 27B repaired
  the first step, it repaired it fully.
- In the other runs the inherited defect reaches the new feature. The instruction of `currency`
  says rates and transfer amounts get "the same validation as amounts"; the 27B calls a
  validation helper for them, and where the inherited one accepts `NaN`, `set_rate` and
  `transfer` accept it too. Runs whose `currency` tests all pass and that fail a probe check on
  `currency` behaviour: 24 of 38 on failed 9B code, 5 of 41 on passing 9B code, 0 of 42 on 27B
  code, 0 of 6 on the reference. All 23 runs with the `NaN` transfer checked call such a helper
  in `set_rate`. The hidden `currency` tests do not try `NaN`, so the step passes.
- Ratelimit shows the same direction with small counts: `hardening` behaviour faulty in 7 of 19
  runs on failed 9B code, 0 of 15 on passing 9B code, 1 of 15 on 27B code.

### Reading

**Reading, with the later-step probes above.** Three results now say the same thing from
different sides. Code that passed its hidden tests with a latent fault keeps the fault through
two more steps; code that failed its hidden tests is rarely repaired; and a defect in inherited
validation spreads to the new functions that reuse it. In all three the next step's pass rate
does not show it. What a way of using agents leaves behind is carried forward, so the first
step's quality has to be measured on the first step, with checks the visible outcome does not
already contain. Limits: one maintainer model and one weaker writer, two chains, two runs per
hand-off, and the probes and the repair criterion (no failing test from the first step's file)
are mine.

<a id="e31"></a>

## E31 · Seeded defects: which measure sees which defect — finished

- **Status:** finished 2026-11-18 (parts 1 and 2 on the laptop, part 3 on prg 18:25–23:20)
- **Host:** laptop (parts 1 and 2), prg (part 3) · **Configs:** `prg-seeded-succ-27b`
  (`scripts/prg/seeded.sh`, part 3); `scripts/seeded/` · **Jobs:** –
- **Dates:** 2026-11-18
- **Heading in the original notes:** Seeded defects: which measure sees which defect (2026-11-18; user
  "Seeded defects first")

### Overview

So far every comparison of measures used code whose defects were found by the measures
themselves. Here the defect is put in by hand, so what is in the code is known before anything
is measured. Two parts ran on the laptop (no GPU, no points); the hand-off part is queued on prg.
Scripts in `scripts/seeded/`, output in `analysis/seeded/`.

> *Clean-up note, 2026-11-24:* the hand-off part ran on prg on 2026-11-18, 18:25–23:20; its result is at
> the end of this section.

### Part 1, behaviour: one-change mutants of the reference

**Part 1, behaviour: one-change mutants of the reference** (`mutate.py`, `seeded_measures.py`).
Every one-change mutant of the reference package at each of the six steps (comparison, arithmetic
and boolean operators, constants, dropped clauses, conditions and call statements): 838 mutants.
The hidden suites of the step reject 746 (89 %). The 92 that pass are defects the benchmark's own
outcome cannot see, or no defects at all; I read each one against the instruction
(`scripts/seeded/equivalent.json`, with the reason per mutant):

| reading | mutants | counted once per change |
|---|---|---|
| defect: breaks a sentence of the instruction | 51 | 31 |
| arguable: breaks a general sentence only under a wide reading | 16 | 8 |
| open: the instruction does not fix the behaviour | 11 | 17 together |
| equivalent: no behaviour changes | 14 | |

(A change to code that later steps keep is a mutant at each of them; the last column counts it at
the first.)

| measure, on the 51 defects | detects |
|---|---|
| hidden suites | 0 (by construction) |
| probe suites as they were this morning | 33 (ratelimit 14 of 32, txnledger 19 of 19) |
| probe suites after three added checks | 51 |
| tests left, vanilla (mean share of code bases whose own tests fail on the mutant) | 0.01 |
| tests left, maintainer | 0.04 |
| tests left, plan-first | 0.06 |
| tests left, tdd | 0.45 |

- **The probe suites had one hole, and the seeding found it.** All 18 misses are one class: a
  wrong default for `cost` (`time_until()` of the bucket and of the window called without an
  argument, and the default declared in the `Limiter` protocol). No check called `time_until`
  without a cost. Three checks were added (`time_until/default_cost`,
  `keyed/window_time_until/default_cost`, `keyed/protocol_signature/default_cost`); the 51 of 51
  after that is the repair, not a second validation. On the stored code the added checks fail
  only where a check of the same behaviour already failed: no run and no code base changes
  between "fault" and "no fault" in the tables above (664 + 148 step workspaces and 108 first
  steps re-run).
- **Nothing detects what it should not.** On the 25 open or equivalent mutants the probe suites
  detect none, and the agents' tests almost none (one tdd code base on one mutant). On the 16
  arguable ones the probe suites detect none, which is what "behaviour the instruction leaves
  open is not probed" was meant to do; the tdd tests detect 0.30 of them, so the agents read
  those sentences more widely than I did (key validation in `set_policy` and `reset`, code
  validation in `rate`).
- **Tests left separate the strategies on seeded defects too.** tdd 0.45 against 0.01 to 0.06
  for the others, the same order as on the 9B's latent faults above (0.36 against 0.01 to 0.10),
  now with the defect known beforehand.
- **A hole in a hidden suite.** The `core` suite of txnledger passes a `balance` that adds up
  every account's transactions (the account filter removed). The next step's suite catches it.
  The agents' own first-step tests catch it in 17 of 32 code bases (plan-first 7 of 8).

### Part 2, structure: hand-made variants of the reference

**Part 2, structure: hand-made variants of the reference after step one** (`variants.py`,
`tests_on_variants.py`). Per chain: duplicated logic, dead code, misleading names and state
shared between methods, each at two doses (dose 2 contains dose 1), plus a size control at two
doses (clean extra code of about the same size: helpers that are used, a `repr`). All twenty
behave exactly like the reference: the hidden suite and every probe check pass. Three behavioural
variants per chain complete the set (latent defects at two doses; for txnledger also the
`balance` defect the next suite reaches). `variants.py` shows every seeded change as text.

| seeded kind | probe suites | tests left | static profile |
|---|---|---|---|
| duplicated logic | no (0 checks) | no | **yes**: complexity and function length rise with the dose while the size control lowers them (mean cyclomatic +1.3 / +2.2 on ratelimit, +0.4 / +0.6 on txnledger; control −0.3 / −0.8 and −0.5 / −1.0). The duplication ratio itself sees one of the four variants |
| dead code | no | no | size only, like the control; lint reports the unused import at dose 2 and nothing else |
| misleading names | no | no | **no metric moves** |
| state shared between methods | no | no | nothing beyond the size control |
| size control | no | no | size; the maintainability index falls (−2.0, −4.3 at dose 2) |
| latent defects | **yes**, all five variants | tdd 8 of 8 on one ratelimit variant, none on the other; txnledger 1, 4, 8, 5 of 8 (vanilla, maintainer, plan-first, tdd) | no |

- **The maintainability index is a size measure here.** It falls for every variant that adds
  code, the clean control included (dup −2.8 / −6.5, dead −4.4 / −5.6, control −2.0 / −4.3 at
  dose 2), so it cannot tell seeded dead code from clean additions.
- **Two kinds are invisible to everything that runs without a model:** misleading names and state
  shared between methods. If they matter at all, only a reader can show it: the next agent, or a
  judge. That is the question the hand-off part is left with.
- **The agents' tests give no false alarm on the twenty behaviour-identical variants** (63 code
  bases with tests): none of them is tied to private names or to how the reference is written.

### Part 3, the hand-off as a measure: design and statements made before the run

**Part 3, the hand-off as a measure (queued on prg behind the `sequences` repeats).** The 27
variants as hand-off tasks (`tasks/derived/prg-seeded`; same two commits as the reference
hand-off, so the seeded change is not visible as a diff), the 27B does both later steps, four
runs each, 108 runs, about 5.5 h (`scripts/prg/seeded.sh`, `prg-seeded-succ-27b.yaml`, log
`logs/seeded.out`, analysis `analysis/prg-seeded`, done marker `build/seeded.done`). Stated
before the run, in the header of the config:

1. The rewrite read-out (inherited lines deleted) stays in the profile only if for at least one
   structural kind the dose-2 variant differs from the size control of the same chain
   (permutation test on runs within chain, two-sided, 0.05, Holm over the four kinds).
   Otherwise it is dropped as a read-out of code quality.
2. Seeded latent defects are still present after the two later steps in more than half of the
   runs that pass every hidden suite.
3. Reported, not tested: pass rate and tokens per variant against the clean one, whether the
   seeded structure is still in the code at the end (patterns fixed beforehand, `MARKERS` in
   `variants.py`), probe faults in the new steps' own behaviour, how often the reached defect is
   repaired.

**Limits.** The seeds, the reading of the 92 survivors and the probe checks are all mine. The
references are small (60 lines after step one), so a "dose" is one to three seeded places. One
reference per chain, two chains. The mutation operators are the simple standard ones.

### Part 3: result

**Result of part 3** (prg, 2026-11-18 18:25–23:20; 108 runs on 27 hand-offs, every step
finished by the agent, no exception; `scripts/seeded/handoff_arm.py analysis/prg-seeded`, which
probes the end states itself with every check).

1. **The rewrite read-out is dropped, by the rule stated before the run.** Inherited lines
   deleted at the first later step, dose-2 variant against the size control `pad2`:

   | kind | ratelimit, variant / control | txnledger, variant / control | p (permutation within chain) |
   |---|---|---|---|
   | duplicated logic | 1.0 / 1.0 | 25.8 / 10.5 | 0.030 |
   | dead code | 1.0 / 1.0 | 9.0 / 10.5 | 0.40 |
   | misleading names | 1.0 / 1.0 | 10.2 / 10.5 | 1.00 |
   | shared state | 1.0 / 1.0 | 13.5 / 10.5 | 0.43 |

   None passes Holm over the four kinds (the smallest p would have to be below 0.0125). Two
   things weaken this null, as the header said it would be weak: on ratelimit the read-out has
   no spread at all (`keyed` adds a file and deletes one inherited line in every run, whatever
   was seeded), so only the four txnledger runs per variant carry the test; and duplicated logic
   is dose-ordered there (clean 13.5, one duplicate 15.2, two 25.8).
2. **Seeded latent defects stay: holds.** In 11 of the 14 runs on `lat1`/`lat2` that pass every
   hidden suite, a probe check that failed on the inherited code still fails at the end
   (ratelimit 8 of 8; txnledger 3 of 6: the id that a rejected debit uses up was gone in 3 of
   4 runs; the stripped account name or the float amount stayed in both passing runs). The defect the next step's
   hidden suite reaches (`reach`) was repaired in the 3 of 4 runs that passed and in none
   otherwise: the successor fixes what a failing test shows it and little else.
3. **Description.**
   - *Seeded structure is left in place.* The marks fixed beforehand are all still in the code
     at the end for dead code, misleading names, the size controls and ratelimit's duplicates
     and shared state (share 1.00 in every run); only txnledger's duplicates and one
     shared-state variant are half gone (0.50). The successor does not clean up what it inherits.
   - *Pass rate.* ratelimit: 47 of 52 runs pass both steps, no variant stands out. txnledger:
     clean 4/4, controls 7/8, duplicated logic 3/8, dead code 6/8, names 7/8, shared state 6/8,
     latent 6/8. Duplicated logic against clean and controls: 3/8 against 11/12, Fisher p = 0.02,
     chosen after seeing the data.
   - *Tokens.* 17k–24k output tokens per run for both steps, no variant apart.
   - *New behaviour.* A probe fault in the later steps' own behaviour in 7 of 52 ratelimit runs
     and 17 of 56 txnledger runs; highest on `lat2` (4 of 4) and one-duplicate code (3 of 4).

Reading, with parts 1 and 2: of the seeded kinds, duplicated logic is the only structural one
any measure reacts to (static complexity and function length in part 2; here a tendency in
rewriting and in the pass rate on one chain, neither established). Misleading names, dead code
and shared state leave no trace in any measure tried, the successor's work included, on code of
this size. Latent behavioural defects are seen by the probe suite and by nothing a hand-off
produces. The hand-off contributes one thing the laptop measures cannot: it shows that these
properties are carried forward untouched.

A correction that this read-out made necessary: the check list in the table of
`scripts/probe_steps.py` leaves out the random-sequence checks, so a defect that only those
catch (ratelimit `lat1`) looked repaired there. The inherited-fault counts in the sections above
that use that table can therefore only be too low, not too high. Recomputed with every check on
2026-11-19 for the 27B rows at the end of the chain (the `none` cell of the audit read-out below):
unchanged, 11/12 on ratelimit and 6/10 on txnledger.

<a id="e32"></a>

## E32 · Audit experiment: what the successor is told; the decision to quote earlier requests — finished

- **Status:** finished 2026-11-19; followed by the user decision of 2026-11-19 to quote the earlier requests
- **Host:** prg · **Configs:** `prg-audit-sa`, `prg-audit-s`, `prg-audit-a` (`scripts/prg/audit.sh`) ·
  **Jobs:** –
- **Dates:** queued 2026-11-18; ran 2026-11-18 23:20 – 2026-11-19 15:36
- **Heading in the original notes:** Audit experiment: what the successor is told (prg, queued
  2026-11-18 behind the seeded run; user "Yes, queue audit"; no points)

### Why, and the design

Three results say the successor carries inherited defects forward: latent faults survive,
failed first steps are rarely repaired, a broken helper spreads into new code. Preparing this
run showed a plainer reason than "it does not audit": in every hand-off so far the successor got
the next step's instruction and the sentence "Review the code before extending it". The request
the inherited code was written for is not in its prompt or anywhere in the repository (checked in
the stored trajectories: the first step's rules never appear). It could not know that a `NaN`
amount must be rejected. The same holds inside a chain: each step is a new session that sees
only its own instruction.

- **Versions of the note** at the end of the first later step's instruction
  (`scripts/audit_tasks.py`): `s` quotes the earlier request for reference; `a` tells the
  successor to audit the code, test it and fix defects before starting; `sa` does both (check the
  code against the quoted request, test, fix, then start). The cell with neither is the existing
  runs on the same tasks.
- **Hand-offs, 50, selection fixed in the script before any run:** 22 failed 9B first steps (all
  11 of ratelimit, the 11 of txnledger with the smallest snapshot id), the 11 passing 9B first
  steps with a probe fault, 5 seeded latent variants of the reference, and 12 controls without a
  defect (the reference twice, 10 fault-free 27B first steps).
- **Maintainer:** the 27B, mini-swe-agent, vanilla, both later steps, every hand-off twice per
  version: 300 runs, about 15 h, in the order `sa`, `s`, `a`.
- **Stated before the run** (header of `prg-audit-sa.yaml`): (1) on the failed first steps the
  first step's hidden suite passes at the end more often under `sa` than in the existing runs on
  the same 22 hand-offs; (2) on the latent ones a probe check that failed on the inherited code
  still fails at the end less often under `sa`. Fisher's exact test on runs and the permutation
  test on per-hand-off rates within chain, two-sided, 0.05. Reported, not tested: the same for
  `s` and `a` (which part does the work), and on the controls pass rate, tokens and inherited
  lines deleted (what the audit costs where nothing is wrong).
- **Run:** `scripts/prg/audit.sh`, log `logs/audit.out`, analyses `analysis/prg-audit-{sa,s,a}`,
  done marker `build/audit.done`.

### Result

**Result** (prg, 2026-11-18 23:20 – 2026-11-19 15:36; 300 runs, every step finished by the
agent, no exception; `scripts/audit_eval.py sa s a --out analysis/prg-audit/report.md`, which
probes every end state with all checks). `none` is the existing runs on the same hand-offs.

| what the successor is told | failed first step: its hidden suite passes at the end | latent fault: an inherited failing check still fails at the end |
|---|---|---|
| `none`: the next request and "Review the code before extending it" | 6/44 | 31/42 |
| `s`: the earlier request quoted | 16/44 | 16/32 |
| `a`: audit, test and fix first | 17/44 | 14/32 |
| `sa`: check against the quoted request, test, fix, then start | 28/44 | 10/32 |

1. **Statement 1 holds.** Failed first steps are repaired in 28 of 44 runs under `sa` against 6
   of 44 (Fisher p = 2 × 10⁻⁶, per hand-off within chain p = 0.0001). Both later steps pass
   strictly in 22 of 44 against 5 of 44. By chain: ratelimit 10/22 against 0/22, txnledger 18/22
   against 6/22.
2. **Statement 2 holds.** An inherited latent fault is still present in 10 of 32 runs under `sa`
   against 31 of 42 (Fisher p = 0.0004, per hand-off p = 0.001); the mean share of the inherited
   failing checks that still fail goes from 0.72 to 0.29. By kind: 9B-written txnledger code 0/10
   against 6/10, seeded defects 1/10 against 14/20, 9B-written ratelimit code 9/12 against 11/12.
3. **Which part does the work (description).** Each part alone does about half: quoting the
   request 16/44 and 16/32, the audit instruction 17/44 and 14/32 (each against `none`: p between
   0.01 and 0.05, the quote on latent faults 0.05 on runs). They do different things: on ratelimit the quoted request alone repairs
   almost nothing (1/22) and the audit instruction 6/22; on txnledger the quote does more
   (15/22 against 11/22). Together they reach more than either.
4. **What it costs where nothing is wrong (12 controls).** Both later steps pass in 19/24
   (`sa`), 23/24 (`s`) and 19/24 (`a`) against 23/28; output tokens per run 26k, 21k and 26k
   against 20k; inherited lines deleted at the first later step 7.5, 8.2 and 7.5 against 7.0. The
   audit costs about 30% more output and deletes nothing extra in clean code.
5. **Other read-outs.** On the failed and latent hand-offs the successor deletes about twice as
   many inherited lines as before (failed: 39.7 `sa`, 30.1 `s`, 25.3 `a` against 16.8). Runs with
   a probe fault in the later steps' own behaviour fall on the latent hand-offs (2/22, 1/22, 2/22
   against 8/22) and on the failed ones under `sa` (17/44 against 26/44): fewer inherited defects
   spread into new code.

### Reading and limits

Reading:

- **The earlier finding has to be restated.** "The successor carries inherited defects forward"
  was true of a successor that had never been told what the inherited code should do. Told so,
  and told to check, the same model on the same code repairs most failed first steps and removes
  most latent faults. What the earlier runs measured was the hand-off's design as much as the
  inherited code.
- **Not everything is repaired.** 16 of 44 failed first steps and 10 of 32 latent faults remain
  under `sa`, and latent faults in 9B-written ratelimit code are almost untouched (9/12). The
  request is in front of the successor and it still does not find them.
- **For the benchmark:** a hand-off that withholds the earlier request tests whether a successor
  can extend code it cannot check; one that quotes it tests whether it does check. They are
  different measures and the second is the more realistic maintenance setting. Inside a chain
  the same holds: each step is a new session that sees only its own instruction.

Limits: one model as successor, one scaffold and strategy, two chains, two runs per hand-off
and version; the `none` cell was run earlier (2026-11-17/18), on the same server and settings,
not interleaved with the three versions; 9B-written code and seeded variants of the reference,
no naturally faulty 27B code.

<a id="e32-decision"></a>

### Decision of 2026-11-19: later steps quote the earlier requests

**Decision (user, 2026-11-19: "Yes, quote them").** From now on a later step ends with the
earlier requests, quoted for reference, in chains and in hand-offs. Implemented the same day:

- `yuka tasks materialize` adds the quotes to every later step of a chain when it builds a
  dataset (`metadata.yuka_quote_earlier`; `--no-quote-earlier` gives the old design). The chain
  sources keep each request once.
- `yuka handoff compile` ends the first successor step with the hand-off note and the quote
  (for one earlier request this is word for word version `s` above, checked against its 50
  tasks) and every later successor step with all requests before it; `quotes_earlier` in
  `handoff.json` and the index. Sets compiled before today have no such key and no quotes.
- Only the quote, not the instruction to check and fix: that was not asked. Version `sa` did
  more than `s` and stays available as a strategy-like variant if wanted.
- Not affected: every run so far, and jobs 9449946/9449947 in the queue, which read the datasets
  already built on the cluster. **Do not sync `src/` to the cluster or rebuild
  `build/tasks/chains` there before those two jobs have ended**, or the second gridcalc sample
  would no longer match the first.
- To watch: prg experiment files name `tasks/chains` (the sources, without quotes); a new chain
  run on prg has to name a built dataset instead. Results with and without quotes must not be
  pooled.

> *Clean-up note, 2026-11-24:* jobs 9449946 and 9449947 ended on 2026-11-20
> ([E34](04-strategies-models-quoted-protocol.md#e34)); `src/` and the chains were synced to the cluster
> on 2026-11-23, when its queue was empty ([E44](04-strategies-models-quoted-protocol.md#e44)).

<a id="e33"></a>

## E33 · Probe suite for the harder chain, gridcalc — finished

- **Status:** finished 2026-11-18 (suite written and validated with mutants; stored runs read)
- **Host:** laptop (no GPU) · **Configs:** – (`scripts/probes/probe_gridcalc.py`,
  `scripts/gridcalc_quality.py`) · **Jobs:** –
- **Dates:** 2026-11-18
- **Heading in the original notes:** Probe suite for the harder chain, gridcalc (2026-11-18; laptop, no
  GPU, no points)

### The suite and its validation with mutants

The probe suites and the tests-left measure were the measures that separated producers among
passing code, but they existed only for ratelimit and txnledger, where correctness is near the
ceiling. gridcalc is the chain where the 27B passes the first step in about half of the runs.
This adds the probe suite for it and reads the stored gridcalc runs with it.

**The suite** (`scripts/probes/probe_gridcalc.py <workspace> formulas|recalc|restructure`, 294 /
341 / 433 checks). Two kinds of check, both written from the three instructions without importing
the reference: targeted ones (one formula or one short scenario each) and random sequences of
`set` calls and row or column edits compared with a small model of the sheet (values, formula
text, `cells`, `precedents`/`dependents`, evaluation counts, notifications). The header lists
what is left alone because the instructions leave it open; the model marks such values and stops
comparing them. `scripts/probe_steps.py` and `scripts/tests_left.py` now know the chain.

**Validation with mutants** (`scripts/seeded/mutate.py --chain gridcalc`, then
`seeded_measures.py`; my reading of the survivors is in `scripts/seeded/equivalent.json`).

| | count |
|---|---|
| one-change mutants of the reference, three steps | 1,517 |
| rejected by the hidden suites | 1,374 |
| pass the hidden suites | 143 |
| of these: defect / arguable / open / equivalent (my reading) | 52 / 3 / 6 / 82 |
| defects the first version of the probe detects | 43 of 52 |
| defects detected after three additions | 52 of 52 |
| open or equivalent survivors the probe flags (negative control) | 0 of 88 |

- **What the hidden suites let through.** Examples: `=-A1` is not recalculated when `A1` changes
  (the walk over the formula skips unary minus; no hidden dependency test uses one); `=2=1` is
  true; an empty cell compared with text on the left; a range that grows when rows below it are
  deleted; a formula with an empty value shows its own text after a row edit.
- **What the first version missed** (added afterwards, so 52 of 52 is a repair, not an
  independent result): an operator accepted where `(` may stand (`=*1)`), error values that
  compare equal whatever their code, a range that moves exactly onto the last row.
- **Tests the agents left**, share of a strategy's passing code bases whose own tests fail on a
  defect mutant: vanilla 0.04, maintainer 0.07, plan-first 0.23, tdd 0.24 (13, 10 and 4 passing
  code bases at the three steps, so these are a few code bases per strategy). The order matches
  ratelimit and txnledger (tdd highest, vanilla lowest). Every agent test suite caught the
  error-equality mutants, which the first probe missed.
- **The probe found a defect in the reference itself**: `=SUM(` and `=FOO(1,` raise `IndexError`
  instead of `FormulaSyntaxError`. The hidden suite has no formula that ends right after `(` or
  `,`. The reference is left as it is (it is the human snapshot of the stored hand-offs); the
  two checks stay in the suite and are reported separately below.

### Audit of the checks on stored code

**Audit of the checks on stored code.** Before counting, every check that many stored code bases
fail was reproduced by hand on that code, and every kind of disagreement with the model was
replayed (on the agent code and on the reference). All of them are violations of a sentence, for
example: `delete_rows` raises `FormulaSyntaxError` when the sheet holds `=IF(A2>0, …)` and row 2
goes (the code accepts `#REF!` only as a whole argument, 16 of 49 passing code bases after
`restructure`, several independent implementations); `=SUM(B2:B1500)` over a long chain returns
a stale total; a text literal `"b2:c3"` is taken for a range; a failed `set` drops the cell's old
dependencies; `=-A3` is not recalculated (the mutant above, in agent code). Checks that mixed two
causes were split (a trailing newline, non-ASCII letters), so that one cause is one check.
Running out of time on the two long-chain checks is not counted (the instructions set no speed).

### Stored runs

**Stored runs** (`scripts/probe_steps.py jobs/*gridcalc*`, then `scripts/gridcalc_quality.py`;
310 step workspaces, 129 of them pass their hidden suites; `analysis/quality-steps-gridcalc/`).
Kinds of failed check: *validation* (an invalid reference, row or column is accepted, mostly
`"A1\n"`), *syntax* (a syntax error accepted or raised as the wrong exception), *behaviour*
(everything else). A behaviour is a group of checks.

| code after step | passes hidden suites | of these: any check failed | a behaviour check failed | behaviours missed, mean |
|---|---|---|---|---|
| `formulas` (chains) | 19/32 | 17/19 | 6/19 | 0.4 |
| `recalc` (chains and hand-offs) | 61/117 | 58/61 | 27/61 | 0.9 |
| `restructure` (chains and hand-offs) | 49/161 | 48/49 | 31/49 | 2.1 |

TSUBAME strategy pass alone (one agent does all steps, 24 chains): passing code with a behaviour
fault 5/13 after `formulas`, 5/10 after `recalc`, 4/4 after `restructure` (5.2 behaviours missed
on average). By strategy the cells hold one to five passing code bases; nothing can be said
about strategies from them.

Hand-offs, runs that pass every hidden suite:

| inherited code | after step | runs | inherited failed checks still failing | runs that repaired all | runs with a new failure in inherited behaviour |
|---|---|---|---|---|---|
| human (the two reference defects) | `recalc` | 8 | 14/16 | 1/8 | 0/8 |
| human | `restructure` | 12 | 22/24 | 1/12 | 0/12 |
| agent | `recalc` | 40 | 47/48 | 1/37 | 2/40 |
| agent | `restructure` | 31 | 68/68 | 0/28 | 1/31 |

### Reading and limits

Reading:

- **On the harder chain the hidden suite overstates correctness much more than on the easy
  ones.** After the last step 31 of 49 passing code bases miss stated behaviour, and the most
  common miss makes a normal row deletion raise.
- **"Has a fault" is no longer a usable read-out here** (48 of 49). The count of behaviours
  missed is graded and is the number to compare producers with on this chain.
- **Inherited faults stay**, as on ratelimit and txnledger: 151 of 156 inherited failed checks
  still fail, and 3 of 85 runs repaired what they inherited. Here too the successor never saw
  the earlier step's request (see the audit experiment above).
- **The successor rarely breaks inherited behaviour unseen** (3 of 91 runs).

**Limits.** The probe, the model and the reading of the survivors are mine; the instructions
are long and I left alone what I judged open, which another reader might judge differently.
One model, and too few passing chains per strategy (13 of 24 at the first step) for any
statement about ways of use: that needs more gridcalc runs, which is a question of TSUBAME
points or prg time and is not planned.

> *Clean-up note, 2026-11-24:* a second strategy sample on gridcalc was prepared the same day; it is
> [E34](04-strategies-models-quoted-protocol.md#e34).
