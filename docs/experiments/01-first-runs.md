# Experiment log, part 1: First runs: pilots, first model runs, strategy pass, first hand-off matrix

Period: 2026-10-28 to 2026-11-09. Bring-up on prg and on the cluster, the first model runs, the strategy
pass that took three runs to get a valid result, and the first hand-off set with its successor pass.

Part of the [experiment log](README.md); the index there has one row per experiment. The text of each
record is the text of the original lab notes (moved here on 2026-11-24 from `docs/tsubame.md`, and from
`README.md` where marked). What the clean-up added is the header block of each section, the `###`
sub-headings, links, and paragraphs marked "Clean-up note". Words such as "above", "below" and "now"
inside a record refer to the time and place it was written.

- [E01](#e01) Pipeline bring-up on prg: oracle smoke and model smoke (finished)
- [E02](#e02) Pilot 1 on prg (finished)
- [E03](#e03) Pilot 2 on prg (corrected instructions) (finished)
- [E04](#e04) First model runs on TSUBAME (`tsubame-smoke`) (finished)
- [E05](#e05) Repeat pass (`tsubame-rep`) (finished)
- [E06](#e06) Harbor Hub slice on prg (`prg-hub-tb`) (finished)
- [E07](#e07) Strategy pass, runs 1 to 3 (`tsubame-strat`) (finished)
- [E08](#e08) Hand-off set from run 3 and the first successor pass (`tsubame-succ`) (finished)

<a id="e01"></a>

## E01 · Pipeline bring-up on prg: oracle smoke and model smoke — finished

- **Status:** finished 2026-10-28
- **Host:** prg (and the laptop for the local checks) · **Configs:** `prg-oracle`
  (`scripts/prg/smoke.sh`), `prg-sglang-smoke` (`scripts/prg/model_smoke.sh`) · **Jobs:** –
- **Dates:** 2026-10-28
- **Heading in the original notes:** Status (2026-10-28) (in `README.md`)

*Moved from `README.md`, section "Status (2026-10-28)", where this text stood until the 2026-11-24
clean-up.* *It describes the state at the end of October 2026; for the chains and runs that exist now
see [the status page](../status.md).*

Task sets: four 3-step Python chains (`txnledger`, `ratelimit`, `cronspec`, `jpatch`) plus two smoke
tasks. The pilot and TSUBAME results below predate `cronspec` and `jpatch` (added 2026-11-01); every
chain's reference solutions are checked against its hidden suites by `tests/test_chains.py`.

Verified:
* reference solutions pass their hidden suites and fail without them (local simulation, `tests/`);
* `prg` (Docker): oracle on dev + chains → `yuka handoff compile` (4 derived tasks from the human
  baseline) → oracle on the derived tasks → `yuka analyze` report (`docs/examples/`);
* TSUBAME 4.0 (Harbor `singularity` backend): a CPU rehearsal (`scripts/tsubame/job_rehearsal.sh`:
  oracle on both chains × 5 attempts, a 660 s exec, sandbox/filesystem checks) gates every GPU
  run; the first real-model matrix and a three-attempt repeat pass (below) ran inside qsub
  allocations;
* every generated model config (`mini-swe-agent`, `terminus-2` on an OpenAI-compatible server)
  passes `harbor run --dry-run`.

Model serving is self-contained (`yuka serve`: SGLang/vLLM, native venv or Apptainer, own API
key). First real-model runs on `prg` against Yuka's own SGLang server (Qwen3.8-27B-NVFP4):
Terminus-2 and mini-swe-agent (via `yuka.harbor.agents:MiniSweAgentMcpFix`) both solve
`hello-yuka` with full trajectory and code metrics (`docs/examples/prg-model-smoke-report.md`).

Reports: [`prg-oracle-smoke-report.md`](../examples/prg-oracle-smoke-report.md),
[`prg-model-smoke-report.md`](../examples/prg-model-smoke-report.md).

<a id="e02"></a>

## E02 · Pilot 1 on prg — finished

- **Status:** finished 2026-10-28; its chain numbers measure the instructions before they were corrected
  (see [E03](#e03))
- **Host:** prg · **Configs:** `prg-oracle`, `prg-sglang`, `prg-sglang-successors`
  (`scripts/prg/pilot.sh`) · **Jobs:** –
- **Dates:** 2026-10-28
- **Heading in the original notes:** Status (2026-10-28) (in `README.md`), paragraph "Pilot 1 on `prg`"

*Moved from `README.md`, section "Status (2026-10-28)", where this text stood until the 2026-11-24 clean-up.*

Pilot 1 on `prg` (2026-10-28, `scripts/prg/pilot.sh`: 2 agents × {vanilla, plan-first} on both
chains, then hand-off compile and successor runs) completed end to end, 24 trials / 48 steps
(`docs/examples/prg-pilot1-report.md`). It found four defects in the benchmark itself rather
than in the agents: every cell failed exactly the same hidden test on step 1 of each chain
(whitespace-only account names; clock-going-backwards semantics), plus two more on later
steps (`stats()` keys; the persistence file layout). The step instructions were tightened, and
`yuka analyze` now prints a near-miss table (`step_pass_frac`, `regression_pass_frac`) and a
"most frequently failed hidden tests" table that flags tests failed by every cell. Because no
agent trial reached reward 1.0 on a chain, the pilot-1 maintainability matrix only has the human
row: on human-written predecessor code mini-swe-agent passed 4/4 successor tasks and Terminus-2
2/4.

Report: [`prg-pilot1-report.md`](../examples/prg-pilot1-report.md).

<a id="e03"></a>

## E03 · Pilot 2 on prg (corrected instructions) — finished

- **Status:** finished 2026-10-29
- **Host:** prg · **Configs:** `prg-oracle`, `prg-sglang`, `prg-sglang-successors`
  (`scripts/prg/pilot.sh`) · **Jobs:** –
- **Dates:** 2026-10-29
- **Heading in the original notes:** Status (2026-10-28) (in `README.md`), paragraph "Pilot 2"

*Moved from `README.md`, section "Status (2026-10-28)", where this text stood until the 2026-11-24 clean-up.*

Pilot 2 (corrected specs, same matrix; 2026-10-29, 56 trials / 96 steps,
`docs/examples/prg-pilot2-report.md`): mini-swe-agent solved both chains under both
strategies, Terminus-2 solved both under plan-first and one of two under vanilla. Hand-off
compile produced 20 derived tasks (human + 4 agent predecessors × 4 boundaries); both
successors ran all 20. First full `Maint(P→S)` matrix: human- and mini-swe-agent-written code
was continued successfully by both successors in every case (MaintGap 0); Terminus-2-written
code had MaintGap 0.125 (plan-first) and 0.25 (vanilla). All three hand-off failures are the
same `ratelimit` test: Terminus-2 stores sliding-window events as `(timestamp, cost)` pairs,
so successors inheriting that representation return the wrong `len(window)`. Successors also
spent 1.04–2.18× the tokens on agent-written code compared with the human baseline (CostTax).
With 20 hand-offs and 3 failures the Spearman predictors are not yet meaningful.

Report: [`prg-pilot2-report.md`](../examples/prg-pilot2-report.md).

<a id="e04"></a>

## E04 · First model runs on TSUBAME (`tsubame-smoke`) — finished

- **Status:** finished 2026-10-30 (the first passes were invalidated by three failure modes; the numbers
  are from the valid pass)
- **Host:** TSUBAME · **Configs:** `tsubame-smoke` · **Jobs:** not recorded in the notes
- **Dates:** 2026-10-29/30
- **Heading in the original notes:** Results of the first model runs (2026-10-29/30)

How a model run is planned and what the job does (the text that stood above this section): [cluster
guide, "Model runs"](../tsubame.md#model-runs-one-model-per-allocation).

Full write-up with per-cell numbers: `docs/examples/tsubame-smoke-report.md`. Step rewards
(strict), chains as three steps in order:

| model | allocation | mswea hello / ratelimit / txnledger | Terminus-2 hello / ratelimit / txnledger |
|---|---|---|---|
| Qwen3.8-Flash-Next-FP8 | node_f, TP 4 | 1 / 1 1 1 / 1 1 1 | 1 / 1 1 1 / 1 1 1 |
| Qwen3.8-27B-FP8 | node_q | 1 / 0 0 0 / 1 1 1 | 1 / 1 1 1 / 1 1 1 |
| Qwen3.5-9B | node_q | 1 / 1 1 0 / 1 0 0 | 1 / 0 0 0 / 1 0 0 |
| Qwen3.5-4B | node_q | 1 / 0 0 0 / 1 0 0 | 1 / 0 0 0 / 0 0 0 |

Measured durations: server ready in 2.5 (4B), 3 (9B), 5.5–6 (27B) and 4.5 min (Flash-Next,
after the download); both cells of a model, 4 concurrent trials each, finish in 12–31 min on
node_q and 24 min on node_f. A valid pass of this matrix costs ≈2 points. The three failure
modes that invalidated the first passes (shared port, vLLM tool calling, XFS inode reuse under
fakeroot) are described under [*Containers*](../tsubame.md#containers) in the cluster guide. After any
job, check first that every
mini-swe-agent `hello-yuka` reward is 1 and that no `steps/*/` directory lacks
`verifier/reward.json`.

### Summary as it stood in `README.md`

*Moved from `README.md`, section "Status (2026-10-28)", where this text stood until the 2026-11-24 clean-up.*

TSUBAME 4.0 first model runs (2026-10-29/30, `configs/experiments/tsubame-smoke.yaml`,
`docs/examples/tsubame-smoke-report.md`): vLLM v0.32.0 in Apptainer via `yuka serve`, Harbor
sandboxes from SIFs, 2 scaffolds × 4 models (Qwen3.8-Flash-Next-FP8 on 4×H100, Qwen3.8-27B-FP8,
Qwen3.5-9B and 4B on one H100 each) on `hello-yuka` and both chains, 24 trials / 56 steps, all
verified. Both Qwen3.8 models solve both chains with Terminus-2 (Flash-Next also with
mini-swe-agent); the 9B/4B are near misses on validation edge cases, and the strongest cell
spends 10× the tokens of an equally successful one. Getting valid numbers took three fixes
(shared-node port collision, vLLM tool calling for mini-swe-agent, Harbor staging on XFS under
fakeroot), all in the repo and documented in `docs/tsubame.md`.

<a id="e05"></a>

## E05 · Repeat pass (`tsubame-rep`) — finished

- **Status:** finished 2026-10-30
- **Host:** TSUBAME · **Configs:** `tsubame-rep` · **Jobs:** five node_q jobs, ids not recorded in the notes
- **Dates:** 2026-10-30 (the README dates it 2026-10-30/31)
- **Heading in the original notes:** Repeat pass (2026-10-30, `configs/experiments/tsubame-rep.yaml`)

The same cells with `n_attempts: 3` for the three node_q models (Flash-Next parked until the
group has disk), a separate experiment name so the first pass stays an independent sample, the
first jobs with the serve probe (passed on all servers), and, after the 600 s exec cap was found
and fixed, the two mini-swe-agent cells it had truncated rerun. 54 trials, no exception, no
staging failure, no step without a reward, every `hello-yuka` 1. Steps passed over three
attempts, then chain reward mean ± sd:

| cell | ratelimit b/h/k | txnledger c/c/p | ratelimit | txnledger | tokens/step | agent s/step |
|---|---|---|---|---|---|---|
| Terminus-2 · 27B | 3/3 2/3 3/3 | 3/3 3/3 3/3 | 0.89 ± 0.19 | 1.00 ± 0 | 146 k | 594 |
| mini-swe-agent · 27B | 2/3 2/3 2/3 | 3/3 3/3 3/3 | 0.67 ± 0.58 | 1.00 ± 0 | 449 k | 430 |
| mini-swe-agent · 9B | 2/3 0/3 0/3 | 2/3 0/3 0/3 | 0.22 ± 0.19 | 0.22 ± 0.19 | 1160 k | 323 |
| Terminus-2 · 9B | 0/3 0/3 0/3 | 2/3 0/3 0/3 | 0.00 | 0.22 ± 0.19 | 677 k | 321 |
| mini-swe-agent · 4B | 1/3 0/3 0/3 | 1/3 0/3 0/3 | 0.11 ± 0.19 | 0.11 ± 0.19 | 1094 k | 237 |
| Terminus-2 · 4B | 0/3 0/3 0/3 | 2/3 0/3 0/3 | 0.00 | 0.22 ± 0.19 | 1222 k | 341 |

Reading: the 27B solves both chains with either scaffold, Terminus-2 with a third of the
tokens; the first pass's single 0 for mini-swe-agent·27B on ratelimit was one unlucky draw of
three (and partly truncation). The 9B and 4B get the first step of a chain sometimes and the
later steps never, under either scaffold, so "near miss" in the first pass was the optimistic
reading of one sample. Cost: five node_q jobs, 4.35 h wall-clock (≈1.1 pt by the charging rule).

### Summary as it stood in `README.md`

*Moved from `README.md`, section "Status (2026-10-28)", where this text stood until the 2026-11-24 clean-up.*

A repeat pass with three attempts per cell (2026-10-30/31, `tsubame-rep.yaml`,
node_q models only) confirms the 27B as a solver of both chains under both scaffolds
(Terminus-2 with a third of the tokens) and shows the 9B/4B passing only a chain's first step,
in 1–2 of 3 attempts. Getting there cost five cluster-specific lessons, each now a guard in the
code (free port + identity check, tool-call probe, Lustre staging, exec budget, CPU rehearsal).

> *Clean-up note, 2026-11-24 (correction):* the notes date this pass 2026-10-30 and this summary
> 2026-10-30/31. Which is right could not be settled: the notes hold no job ids for the five jobs
> and their job dirs are not on the laptop. A pass of 4.35 h wall-clock submitted on the 30th may
> have ended after midnight.

<a id="e06"></a>

## E06 · Harbor Hub slice on prg (`prg-hub-tb`) — finished

- **Status:** finished 2026-11-01
- **Host:** prg · **Configs:** `prg-hub-tb` · **Jobs:** –
- **Dates:** 2026-11-01
- **Heading in the original notes:** (none: this run had no entry in the notes)

*No entry for this run existed in the notes. It is recorded only in its report,
[`prg-hub-tb-report.md`](../examples/prg-hub-tb-report.md) (2026-11-01), from which the lines below are
taken.*

Purpose, as the report states it: check that Yuka's scaffold setup and single-step analysis work on
external Harbor Hub tasks, at zero cluster cost. Config `configs/experiments/prg-hub-tb.yaml`:
mini-swe-agent 2.4.6 on six tasks of `terminal-bench/terminal-bench-cpu-only`, Qwen3.8-27B-NVFP4 on prg,
wall time 1 h 15 min. All six trials scored reward 0, four of them ending on
`ContextWindowExceededError`. The report's second reading: every prg experiment config had declared
`max_tokens: 131072 / max_input_tokens: 120000` while prg serves a context of 65,536; the configs now
declare 65536 / 57344.

<a id="e07"></a>

## E07 · Strategy pass, runs 1 to 3 (`tsubame-strat`) — finished

- **Status:** finished 2026-11-04 (run 1 only partly valid, one rerun attempt wasted, run 2 valid with a
  reply-cap artefact, run 3 without a harness artefact)
- **Host:** TSUBAME · **Configs:** `tsubame-strat` · **Jobs:** 9229517 (run 1), 9249332 (rerun attempt,
  wasted), 9252093 (run 2), 9254295 (run 3); CPU rehearsals 9224483, 9248500
- **Dates:** planned 2026-11-01; ran 2026-11-02, 2026-11-04 (three times)
- **Heading in the original notes:** Strategy pass (planned 2026-11-01,
  `configs/experiments/tsubame-strat.yaml`)

### Plan and submission

The first run of the benchmark's own axis: mini-swe-agent × {vanilla, plan-first, tdd,
maintainer} × all four chains (ratelimit, txnledger, cronspec, jpatch) + the hello-yuka canary,
Qwen3.8-27B-FP8 only, one attempt. 4 cells × 5 tasks = 20 trials in one node_q allocation; the
cells run concurrently against the shared server, so `--n-concurrent 2` keeps 8 trials in flight
as in the repeat pass. Plan generated on the login node (paths in the generated configs are the
cluster's):

```bash
YUKA_MODEL_LABEL=qwen3.8-27b-fp8 uv run yuka matrix configs/experiments/tsubame-strat.yaml \
    --out configs/harbor/generated/tsubame-strat-qwen3.8-27b-fp8
uv run yuka tsubame plan configs/harbor/generated/tsubame-strat-qwen3.8-27b-fp8/manifest.json \
    --out build/qsub/tsubame-strat --model-env configs/tsubame/models/qwen3.8-27b-fp8.env \
    --walltime 02:30:00 --n-concurrent 2
```

Estimate from the repeat pass (≈23 min per 9-trial cell at 4 concurrent, 6 min server start):
≈1.5 h wall-clock, 0.25 × (0.7 × 1.5 + 0.1 × 2.5) ≈ 0.33 pt; a full 2.5 h costs 0.5 pt. Gate:
`job_rehearsal.sh` rerun after the two new SIFs landed (2026-11-01, job 9224483, cpu_4, 15 min,
≈0.01 pt): all checks PASS; the oracle part now covers all four chains, 25 trials, 65 step
rewards all 1 (15 per chain, 5 hello-yuka), no exception, and the 660 s exec survived. The
strategy pass was submitted on 2026-11-02 as job 9229517 (node_q, `h_rt=02:30:00`). It ran
10:15–12:44 on r19n8 (2 h 29 min of the 2 h 30 min request; 0.53 pt deducted, ≈0.50 pt by the
charging rule); the login nodes went into emergency maintenance at 12:00 the same day (≈75 min,
compute jobs unaffected), so the post-job check waited for them to return.

### Run 1, job 9229517: only partly valid

**Result: the run is only partly valid** (full write-up: `docs/examples/tsubame-strat-run1-report.md`).
All 20 trials finished, no step lacks a reward, but 13 of the 48 chain steps hit the 1800 s agent
timeout (zones of cronspec in all four cells; jpatch steps in all four; ratelimit/keyed twice), and
the post-mortem found that **a timed-out step's agent keeps running into the next step**: Harbor's
`asyncio.wait_for` cancels the awaiting coroutine only, while the exec server inside the sandbox
keeps `timeout 7200 bash -c "mini-swe-agent …"` alive, so the zombie kept editing `/app` during
the next step of the same chain and overwrote that step's trajectory file (plan-first cronspec:
the zones directory holds the schedule agent's trajectory, running until 02:20 UTC inside the
zones window 02:06–02:36). Eight later steps ran with a zombie predecessor and are invalid:

| strategy | chain steps | timed out | ran with a zombie predecessor | clean steps passed | clean and not timed out | hello-yuka |
|---|---|---|---|---|---|---|
| vanilla | 12 | 2 | 2 (jpatch diff, merge) | 9/10 | 8/8 | 1 |
| plan-first | 12 | 4 | 2 (cronspec zones, jpatch merge) | 8/10 | 7/8 | 1 |
| tdd | 12 | 3 | 2 (jpatch merge, ratelimit hardening) | 7/10 | 6/7 | 1 |
| maintainer | 12 | 4 | 2 (jpatch merge, ratelimit hardening) | 9/10 | 7/7 | 0 |

Why the steps timed out: the 27B is a reasoning model and the harder chains make it think
longer. Mean 55 s and 1655 output tokens per model call (repeat pass: 22 s, 1164) with prompts
twice as long; cronspec/zones 116 s and 3439 output tokens per call, one vanilla reply of 33,338
tokens took 16 min of the 30-min step. The server was decode-bound at 280–320 output tok/s with
8–13 running requests (KV cache up to 88 %, no preemption), i.e. ≈30 tok/s per stream.

Fixes in
the repo: `MiniSweAgentMcpFix.run` kills the agent's processes in the sandbox when Harbor
cancels the step (python3 `/proc` scan: the processes whose command line carries the agent mark
plus their descendants, TERM then KILL by pid; verified in the yuka-base image on prg through
the same `timeout … bash -c` wrapper the exec server uses: 3 found, 0 left, killer's wrapper
intact), and the mini-swe-agent cells carry `max_tokens: 16384` (one reply, reasoning
included).

The oracle rehearsal cannot catch the zombie (the oracle never times out), so the
rehearsal gained a third part: `configs/experiments/tsubame-rehearsal-zombie.yaml` runs
`yuka.harbor.agents:ZombieRehearsalAgent` on the ratelimit chain with `agent_timeout_multiplier:
0.1` (180 s steps). The agent starts a stand-in on every step (a bash whose argv[0] is the
agent's command-line mark, with a sleeping child that carries no mark, like the agent's own
commands) and waits until the agent timeout cancels it; the next step counts the survivors into
`steps/<step>/agent/zombies_left.txt`. Every step records an `AgentTimeoutError` by design; the
check is every count 0. On prg (docker backend, 2026-11-03, 9.5 min) the three steps timed out
at 180 s, each kill reported `found 2, left 0` in trial.log, and every count was 0. On TSUBAME
(job 9248500, cpu_4, 2026-11-03 20:42–21:07, 25 min, ≈0.01 pt) the whole rehearsal passed its
substantive checks: oracle 25 trials all rewarded 1, the 660 s exec, and the zombie part with
`found 3, left 0` per step (the `timeout` wrapper, the stand-in bash and its sleep) and every
count 0, 3 min 6 s per step. The script itself reported one FAIL: its generic no-exception check
ran on the cell whose steps raise `AgentTimeoutError` by design, and its exception printer
crashed on an f-string with a backslash (python < 3.12 on the nodes; never reached before because
no rehearsal trial had carried an exception). Both fixed and the check re-run offline against the
downloaded job (`JOBS_DIR=jobs`), so the script change needs no second paid run.

Readings that
survive on the clean steps: the maintainer prompt made the
agent add input validation to hello-yuka (`fizzbuzz(0)` raises instead of returning `[]`), the
only canary miss so far; tdd lost ratelimit/bucket and keyed on one hidden test each; plan-first
lost cronspec/parse on `test_invalid_fields[*/]`.

A rerun with the two fixes is needed before any
strategy comparison; with 1800 s steps and 8 trials in flight it would time out again on cronspec
and jpatch (median agent step 1340 s, 27 of 48 above 1200 s, jpatch 1400–1800 s even when it
passed), so the config now sets `agent_timeout_multiplier: 2.0` (3600 s chain steps, verifier
and build timeouts unchanged) with `--walltime 04:00:00` and still `--n-concurrent 2`: worst case
0.25 × (0.7 × 4 + 0.1 × 4) = 0.8 pt, ≈0.7 pt if it ends in 3.5 h (the ledger deducts 0.8 at
submission). Halving the trials in flight instead would double the wall-clock for the same work.

### First rerun attempt, job 9249332: wasted

First rerun attempt (job 9249332, node_q, submitted 2026-11-03 23:08, queued 1 h 53 min, ran
01:01–01:09 on r1n5, ≈0.12 pt by the charging rule): wasted. The experiment name and therefore
the four job-dir names were unchanged, the 2026-11-02 job dirs were still under `$JOBS_DIR`, and
the script's "resume if the dir exists" branch ran `harbor job resume` on four *finished* jobs:
Harbor skipped all 20 trials, rewrote the job-level `config.json`/`lock.json`/`result.json`
(with the stored config, `agent_timeout_multiplier` absent), and `yuka analyze` re-reported the
invalid 2026-11-02 numbers as if new; every cell ended `rc=0` 40 s after the server came up.
Fixes: the old dirs and their analyses now live in `$JOBS_DIR/invalid/zombie-agents/` (with a
README), the generated job script refuses a cell whose job dir has a final `result.json`
(`YUKA_RESUME_FINISHED=1` overrides), and `yuka tsubame plan` warns on the login node when a
cell's job dir is already finished. Lesson for [the
rules](../tsubame.md#rules-for-spending-points-agreed-2026-10-31): before any rerun, `ls
$JOBS_DIR | grep <experiment>` and move what is there.

### Run 2, job 9252093

**Rerun (job 9252093, node_q, submitted 2026-11-04 07:46, queued 17 min, ran 08:03–10:17 on
r8n6, 2 h 14 min, ≈0.49 pt by the charging rule; 0.8 deducted at submission).** Full write-up:
`docs/examples/tsubame-strat-run2-report.md`. All 20 trials finished, 52 of 52 steps have a verifier
result, no agent timeout (longest step 3313 s, 10 of 48 above 1200 s, 2 above the old 1800 s cap),
so the kill path was never exercised; the maintainer canary passed. Strict passes on the 12 chain
steps: vanilla 11, plan-first 9, tdd 9, maintainer 8; the two old chains were solved by every
strategy on every step. The new artefact: the 16k reply cap. The 27B's reasoning filled the cap in
32 replies across 22 steps, and when three capped replies follow each other mini-swe-agent exits
with `RepeatedFormatError`: 5 steps died that way after ≈20 min of reading code and writing none
(cronspec/zones ×2, cronspec/schedule, jpatch/diff ×2), and the steps after them inherit the
failing tests. The whole pass was 15 min faster than run 1 despite the doubled step budget: no
zombie traffic (server 274 output tok/s averaged over busy minutes, 6.4 running requests). Before
the next pass: raise `max_tokens` (32k) and mini-swe-agent's format-error limit, or add a
no-thinking cell; surface the agent exit status in `steps.csv`; look at cronspec/zones once
more (eight cells over two runs, zero passes, each surviving cell missing a different test).

### Run 3, job 9254295

**Third run (job 9254295, node_q, submitted 2026-11-04 11:06, queued 6 h 22 min, ran
17:28–20:10 on r6n2, 2 h 42 min, ≈0.57 pt by the charging rule; 0.8 deducted at submission).**
Full write-up: `docs/examples/tsubame-strat-report.md`. Configuration as prepared: `max_tokens:
32768`, `config.agent.max_consecutive_format_errors: 6`, 3600 s steps, 2 trials per cell. For the
first time no step was ended by an artefact of the harness: 52 of 52 steps have a verifier
result, the reply cap was hit 7 times (run 2: 32) and never ended a step, and the only three
timeouts are the three cronspec/zones steps that ran to 3600 s (vanilla, tdd, maintainer); each
kill reported `found 4, left 0`, so the kill path has now worked under a real run. Strict passes on
the 12 chain steps: vanilla 11, plan-first 12, tdd 10, maintainer 12; every loss is on cronspec.
Two zones passes came from agents that did not finish: maintainer's was killed at 3600 s while
re-verifying with its own tests green, plan-first's ended at 2841 s on
`ContextWindowExceededError` (122k prompt tokens + 32k reserved > 131,072) with its tests green
since message 50 of 78; both workspaces pass all hidden tests, which is what a step scores.
Totals: 1241 model calls, 49 s and 1830 output tokens per call, 17.1 agent-hours (run 2: 13.6),
19 of 48 steps above 1200 s and 10 above 1800 s; server 252 output tok/s over busy minutes, 6.6
running requests. The new `agent_exit` column recorded its first non-mini-swe-agent-native
status (`ContextWindowExceededError`, the run's only "agent gave up" step). The job dirs are
still under `$JOBS_DIR/tsubame-strat__*` (move them to `archive/tsubame-strat-2026-11-04-cap32k/`
before any resubmission; `yuka tsubame plan` will refuse the cells until then); local copies in
`jobs/`, analysis in `analysis/tsubame-strat/`, the run-2 copies under
`jobs/archive/tsubame-strat-2026-11-04-cap16k/` and `analysis/tsubame-strat-2026-11-04-cap16k/`.
What the next spend should buy is attempts (three per cell, ≈8 h node_q, ≈1.7 pt), since at one
attempt the ranking is decided by cronspec/zones and one tdd miss; see the report. Any
submission needs a go-ahead.

> *Clean-up note, 2026-11-24:* whether the run-3 job dirs were later moved to `archive/` on the cluster
> is not recorded in the notes and was not checked.

### Summary of the three runs as it stood in `README.md`

*Moved from `README.md`, section "Status (2026-10-28)", where this text stood until the 2026-11-24 clean-up.*

The strategy pass (`tsubame-strat.yaml`: mini-swe-agent × four prompting strategies × four
chains, 27B) took two runs. The first (2026-11-02, `docs/examples/tsubame-strat-run1-report.md`)
was only partly valid: 13 of 48 chain steps hit the 30-min agent timeout on the two new chains,
and a timed-out step's agent turned out to survive into the next step of its chain (Harbor
cancels the coroutine, not the sandboxed process), invalidating 8 later steps. The wrapper now
kills the agent on cancellation (a rehearsal cell with deliberate timeouts exercises that path;
Terminus-2 gets the same treatment for its tmux session, with its own rehearsal cell)
and caps one reply at 16k tokens. The rerun with 60-min steps (2026-11-04,
`docs/examples/tsubame-strat-run2-report.md`) had no timeout and no zombie: strict passes on 12
chain steps were vanilla 11, plan-first 9, tdd 9, maintainer 8, with both old chains solved by
every strategy. Its artefact was the cap: 5 steps died with mini-swe-agent's
`RepeatedFormatError` after three 16k-token reasoning replies in a row produced no tool call. The
third run (same day, `docs/examples/tsubame-strat-report.md`: 32k cap, six strikes, and the
agent's own exit status per step as `agent_exit`) is the first with no harness artefact: the cap
was hit 7 times and ended nothing, the only timeouts are three cronspec/zones steps that ran to
60 min and were killed cleanly, and strict passes were vanilla 11, plan-first 12, tdd 10,
maintainer 12, every loss on cronspec. At one attempt the ranking hangs on that one step; the
next spend should buy attempts, not configuration.

<a id="e08"></a>

## E08 · Hand-off set from run 3 and the first successor pass (`tsubame-succ`) — finished

- **Status:** finished 2026-11-09 (the mini-swe-agent cell is valid; the Terminus-2 cell ran twice
  clock-bound and its third run started no trial; the pass was repeated under the budgeted regime,
  [E09](02-budgeted-handoff-matrices.md#e09))
- **Host:** laptop (compile), TSUBAME · **Configs:** `tsubame-succ`; hand-off set
  `tasks/derived/tsubame-strat-run3` · **Jobs:** 9295448 (CPU rehearsal), 9295576 (first successor run),
  9305854 (wasted), 9306569 (Terminus-2 with the cap), 9323815 (no trial ran)
- **Dates:** compiled 2026-11-07; ran 2026-11-07 to 2026-11-09
- **Heading in the original notes:** Hand-off set from run 3 (compiled 2026-11-07, no points spent)

### Compiling the set

The cross-agent matrix has so far only been measured on prg (pilot 2). As a dry run for the
TSUBAME version, the derived set was compiled on the laptop from the run-3 job dirs (`jobs/`
copies) plus the oracle rehearsal job (`tsubame-rehearsal-oracle__oracle__none__vanilla`,
fetched from `$JOBS_DIR`, 16 MB) and materialised against `$SIF_DIR`:

```bash
uv run yuka handoff compile --job jobs/tsubame-rehearsal-oracle__oracle__none__vanilla \
    --job jobs/tsubame-strat__mswea__qwen3.8-27b-fp8__{vanilla,plan-first,tdd,maintainer} \
    --manifest configs/harbor/generated/tsubame-strat-qwen3.8-27b-fp8/manifest.json \
    --out tasks/derived/tsubame-strat-run3
uv run yuka tasks materialize tasks/derived/tsubame-strat-run3 \
    --out build/tasks/derived-tsubame-strat-run3 --sif-dir $SIF_DIR
```

First compile: 71 derived tasks, 31 from the agents (8 per strategy, 7 for tdd because its
cronspec/schedule step failed and the default `--min-reward 1` drops that boundary) and 40 from
the oracle, which were five byte-identical copies (the rehearsal ran five attempts; the copies
differed only in `.git` commit timestamps) of 8 human snapshots. The compiler now hashes each
snapshot (paths + bytes, `.git` and caches ignored) and keeps one derived task per chain ×
boundary × predecessor label × hash, listing the skipped trials under the kept entry's
`duplicate_trials` in `index.json` (`--no-dedupe` restores the old behaviour); the set is **39
tasks (13 MB): 31 agent-row + 8 human-row**. Every task carries its snapshot under
`steps/<first>/workdir/.yuka_handoff/workspace` with `setup.sh`, the step's hidden tests and the
hand-off note; materialisation pins `docker_image` to `$SIF_DIR/yuka-task-<chain>.sif`, all of
which exist on the cluster. The snapshot includes the predecessor's `.git`, but no `.git`
reached any derived-task workspace artifact in the rehearsal (job 9295448), so under the
singularity backend successors see the code, not the commit history; the hand-off note is
accurate as written. Worth re-checking on the first successor job before relying on it.

### Preparation of the successor run

Prepared for the successor run (2026-11-07, nothing submitted): the set is synced and
materialised on the cluster (`~/yuka/build/tasks/derived-tsubame-strat-run3`);
`configs/experiments/tsubame-succ.yaml` continues all 39 tasks (+ hello-yuka) with mini-swe-agent
and Terminus-2, vanilla, 27B, same reply cap and 3600 s steps as run 3: 2 cells × 40 trials,
59 agent steps per cell (47 agent-row + 12 human-row), both cells concurrent at 4 trials each;
at run 3's ≈21 min per step that is ≈5–6 h node_q, ≈1.3–1.5 pt, so the plan in
`build/qsub/tsubame-succ/` requests 08:00:00 (generated on the login node too). Order of
operations, each needing a go-ahead: (1) the CPU rehearsal with the new part 8: done
2026-11-07, job 9295448, swap proven on three tasks, the fourth was a check artefact ([rehearsal
runs](../tsubame.md#rehearsal-runs));
(2) move the run-3 job dirs to
`$JOBS_DIR/archive/tsubame-strat-2026-11-04-cap32k/` (the successor experiment has its own
name, so this is not a blocker for it, only for a strategy rerun; still pending); (3)
`bash build/qsub/tsubame-succ/submit_all.sh`. After the job: the hello-yuka rewards, the probe
line, no `steps/*/` without `verifier/reward.json`, then `yuka analyze` over the two successor
jobs **together with** the four run-3 jobs and the oracle job (the matrix joins predecessors by
`task.toml [metadata].yuka_handoff`).

### First successor run, job 9295576

**First successor run (job 9295576, node_q, submitted 2026-11-07 16:35, queued 2 h 38 min, ran
19:13–02:32, 7 h 19 min against 08:00:00, ≈1.48 pt).** Full write-up:
`docs/examples/tsubame-succ-report.md`. Harness-clean: 118 of 118 successor steps scored, both
canaries 1, no staging failure. Strict passes mini-swe-agent 50/59, Terminus-2 42/59; the first
`Maint(P → S)` matrix on the cluster: human → mswea 1.000, agent code → mswea 0.857–0.875,
`MaintGap` 0.00–0.125 (one task each at n = 1), every mswea loss outside cronspec/zones is a
single test. Two findings for the harness: (a) **Harbor's Terminus-2 sends no `max_tokens`**, so
its replies can run to the end of the 131k context; at least 4 of its 14 timeouts are stalls
(3–5 turns in <35 s, then one reply generating until the 3600 s kill), two of them on human
code, so its column is a lower bound. Fixed in `tsubame-succ.yaml` via Terminus-2's
`llm_call_kwargs: {max_tokens: 32768}`; its cell needs a rerun (move
`$JOBS_DIR/tsubame-succ__terminus2__*` and its analysis dir to `archive/` first). (b) The
Terminus-2 cell took 7 h 12 min at 4 concurrent trials and set the walltime margin to 41 min;
the mswea cell took 5 h 45 min. cronspec/zones failed for mswea on human, vanilla, plan-first and
tdd code alike (passed only on maintainer code) and for Terminus-2 on everything: it is the
step this model finishes within an hour about a third of the time, so it measures the clock.
Also confirmed from a successor's own `git log`: no `.git` in the swapped workspace. Local copies
of both job dirs in `jobs/`, logs in `logs/tsubame-succ/`, analysis in `analysis/tsubame-succ/`.

### Terminus-2 rerun, first attempt, job 9305854: wasted

**Terminus-2 rerun, first attempt (job 9305854, 2026-11-08 08:18–08:31, 13.5 min, ≈0.19 pt
wasted):** every call failed with `The model 'unset-model' does not exist`. Cause: after
regenerating the matrix on the laptop I rsynced the repo including `configs/harbor/generated/`,
whose manifest carried the laptop's absolute `experiment_path`; on the node `yuka matrix` failed
with `FileNotFoundError`, the script fell through to the synced cell YAML, and that one had been
expanded on the laptop where `VLLM_SERVED_NAME` is unset. The uncapped cell had already been
moved to `archive/tsubame-succ-2026-11-07-nocap/`; the failed one is in `invalid/unset-model/`.
Fixes: the rsync command ([One-time setup](../tsubame.md#one-time-setup)) now excludes
`configs/harbor/generated`; after any sync run
`yuka matrix` and `yuka tsubame plan` on the login node (their output is what the job uses), and
the job script (`job_harbor.sh`, the template behind `yuka tsubame plan`) now exits if the
`yuka matrix` step fails or if a cell YAML does not name the served model. Resubmitted as the Terminus-2 cell alone (`--no-bundle`, 8 trials in
flight, 06:00:00).

### Terminus-2 rerun with the reply cap, job 9306569

**Terminus-2 rerun with the cap (job 9306569, 2026-11-08 08:35–12:47, 4 h 12 min, ≈0.89 pt):**
clean (59/59 scored, canary 1) but **the cap did not remove the stalls**: 40 strict passes
(uncapped 42), 17 timeouts (14), five of them again 3–7 turns in 12–80 s and then silence to the
kill. Cause, read from Harbor's source: on a reply with `finish_reason: length` Terminus-2 appends
the truncated reply and recursively re-queries the model with a "re-issue in chunks" prompt
**without recording a turn** (`terminus_2.py`, `OutputLengthExceededError` handler); uncapped, the
same reply ends in `ContextLengthExceededError` and the summarisation path, also hidden. Each
hidden retry is another 12–14 min reasoning reply at 8 trials in flight, so three or four fill a
3600 s step. mini-swe-agent shows the same event as a format error and strikes out after six. So
Terminus-2's row of the matrix currently measures the scaffold's recovery path, not the inherited
code (details and options in `docs/examples/tsubame-succ-report.md`). The capped cell is the one
in `$JOBS_DIR` and `analysis/tsubame-succ/`; the uncapped one is `archive/tsubame-succ-2026-11-07-nocap/`
(local analysis `analysis/tsubame-succ-2026-11-07-nocap/`). Note for local copies: rsyncing a
rerun cell into `jobs/` merges trial dirs with the previous copy under the same job name; delete
the local dir first (bitten once, 2026-11-08).

### Patch: a bound on Terminus-2's hidden re-queries

Patch (2026-11-08, `src/yuka/harbor/agents.py`): `Terminus2KillOnCancel._query_llm` now counts
Harbor's nested re-queries per turn, logs each (`reply cut at max_tokens; Terminus-2 re-query k/N`),
raises `LengthRetriesExceeded` past `max_length_retries` (default 2: three capped replies in a row,
mini-swe-agent's default strike count; set in `tsubame-succ.yaml`), and writes
`terminus2.exit.json` (`exit_status`, `length_retries`, `turns_with_retries`) into the step's agent
dir, which the analysis reads as `agent_exit` / `length_retries` (new "hidden length-retries"
column in the near-miss table). The step ends with the exception and the workspace is scored, as
for a timeout. Unit-tested against a fake recursive base; not yet exercised on the cluster. A
third Terminus-2 cell run (archive the capped one first) is what makes its matrix row usable.

### Third Terminus-2 run, job 9323815: no trial ran

**Third Terminus-2 run, job 9323815 (2026-11-09): no trial ran.** Queued 12:25, started 19:45 after
7 h 20 min, ended after 459 s (≈0.17 pt at `h_rt=06:00:00`): vLLM came up, then `harbor run`
stopped in its preflight with `Invalid kwargs for agent 'terminus-2': Unknown option
'max_length_retries'`. Harbor validates a cell's `kwargs` against the agent class's `options_model`
(pydantic, `extra="forbid"`) before queueing trials; the subclass took the option in its
constructor only, which is all the unit tests exercised. Log and server log are in
`$JOBS_DIR/invalid/unknown-option/`. Two fixes: the option is declared in
`Terminus2KillOnCancelOptions(Terminus2Options)`, and **`yuka matrix` now runs Harbor's agent
preflight on every cell it writes** (`matrix.preflight_cells`), so an unknown or invalid kwarg
fails on the laptop and on the login node, naming the cell, rather than seven minutes into an
allocation.

Reading that path again turned up a second defect, in the bound itself (found 2026-11-10 before it
ever ran): Harbor wraps `_query_llm` in a three-attempt tenacity retry on any `Exception`, at
every nesting level. `LengthRetriesExceeded` raised at depth 3 was therefore re-issued by each
level: nine capped replies before the step ended instead of three, which at 12 min a reply is
past the clock anyway. The give-up now leaves the nested calls as a `BaseException` (which tenacity
and Harbor's catch-all pass through, as they do `CancelledError`) and becomes
`LengthRetriesExceeded` at the outermost call. A test drives Harbor's real `_query_llm` with a
chat that always answers `finish_reason: length` and counts the requests (3).
