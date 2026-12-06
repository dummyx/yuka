# Experiment log, part 2: The budgeted regime, hand-off matrices with one model, harder chain and steps, other models as pilots

Period: 2026-11-10 to 2026-11-17. The budgeted regime (what ends a step), the hand-off matrices built
with one model on both sides, the harder chain gridcalc and the two appended steps, and the first runs
of two other models.

Part of the [experiment log](README.md); the index there has one row per experiment. The text of each
record is the text of the original lab notes (moved here on 2026-11-24 from `docs/tsubame.md`, and from
`README.md` where marked). What the clean-up added is the header block of each section, the `###`
sub-headings, links, and paragraphs marked "Clean-up note". Words such as "above", "below" and "now"
inside a record refer to the time and place it was written.

- [E09](#e09) Budgeted successor pass: the regime, its pilot and the full pass (finished)
- [E10](#e10) Budget-ending rehearsal on prg (finished)
- [E11](#e11) Reasoning-effort comparison on prg (`prg-effort`) (finished)
- [E12](#e12) Budgeted hand-off matrix on prg (finished)
- [E13](#e13) Budgeted writer pass (`tsubame-strat-budget`) (finished)
- [E14](#e14) Second hand-off set and its successor pass (`tsubame-succ2-*`) (finished)
- [E15](#e15) gridcalc, the harder chain: draft and two calibration rounds on prg (finished)
- [E16](#e16) gridcalc pilot on TSUBAME (`tsubame-gridcalc-pilot`) (finished)
- [E17](#e17) Writer pass on gridcalc (`tsubame-strat-budget-gridcalc`) (finished)
- [E18](#e18) Hand-off set and successor pass on gridcalc; five chains pooled (finished)
- [E19](#e19) txnledger `audit`, a harder final step: calibration on prg (finished)
- [E20](#e20) Second model pilot: Qwen3.6-35B-A3B (`tsubame-model2-pilot`) (finished)
- [E21](#e21) jpatch `sequences`, a harder final step: calibration on prg (finished)
- [E22](#e22) Qwen3.5-9B as maintainer on prg (finished)
- [E23](#e23) jpatch `sequences` repeats on prg (`prg-jpatch-seq-rep`) (finished)

<a id="e09"></a>

## E09 · Budgeted successor pass: the regime, its pilot and the full pass — finished

- **Status:** finished 2026-11-13 (pilot 2026-11-11, full pass 2026-11-13)
- **Host:** TSUBAME · **Configs:** `tsubame-succ-budget-pilot`, `tsubame-succ-budget` · **Jobs:**
  9338685 (pilot), 9349130 (full pass)
- **Dates:** prepared 2026-11-10; pilot submitted 2026-11-10, ran 2026-11-11; full pass submitted
  2026-11-11, ran 2026-11-13
- **Heading in the original notes:** Budgeted successor pass (prepared 2026-11-10, pilot run 2026-11-11)

### Why the earlier runs were clock-bound

Why the earlier runs were clock-bound, from their own data and the model's files:

* **The chat template defaults `reasoning_effort` to `xhigh`.** `chat_template.jinja` of
  Qwen3.8-27B-FP8 adds "think carefully through the task, validate key assumptions, consider
  plausible alternatives" to every prompt unless told otherwise (`medium` adds nothing, `low` asks
  for brief thinking, `enable_thinking: false` closes the think block). Neither scaffold sets it, so
  every run up to 2026-11-09 was at the maximum.
* **Terminus-2's output is mostly reasoning.** In the capped cell 79% of recorded reply characters
  are reasoning; the 9% of replies that reasoned for more than about 8k tokens hold 56% of its
  output tokens (14% over 4k hold 69%). mini-swe-agent's replies are mostly tool calls (largest
  reply 32,068 tokens, the cap).
* **The clock was a token budget that moves with load.** Output over a step's wall time was
  40–44 tok/s for both agents at 8 trials in flight, so 3600 s ≈ 150k output tokens. Passing steps
  used 35–38k at the median, 90–101k at p95, 133k at most; the six mini-swe-agent steps the clock
  ended had used 132–147k. Terminus-2's seventeen had 1–90k on record: the replies cut at the cap
  and re-queried are generated and paid for in time but never counted.

### The budgeted regime

`configs/experiments/tsubame-succ-budget.yaml` keeps hand-off set, agents and weights and changes
what ends a step:

| | before (`tsubame-succ`) | budgeted |
|---|---|---|
| reasoning effort | template default `xhigh` | `medium`, server-side (`--default-chat-template-kwargs`) |
| reasoning per reply | unbounded | `thinking_token_budget: 8192` per request (vLLM closes the think block) |
| reply cap | 32768 | 16384 |
| step limit, tokens | none | 150,000 output tokens (both agents) |
| step limit, calls | mini-swe-agent 60, Terminus-2 none | 60 (both) |
| clock | 3600 s, ended 6 and 14–17 of 59 steps | 7200 s, backstop |
| model label | `qwen3.8-27b-fp8` | `qwen3.8-27b-fp8-rmed` |

How each piece is carried:

* **Reasoning effort**: `configs/tsubame/models/qwen3.8-27b-fp8-rmed.env` sets
  `VLLM_CHAT_TEMPLATE_KWARGS`, which `configs/serving/tsubame-vllm.yaml` passes as
  `--default-chat-template-kwargs` (vLLM merges it under each request; a request's unset
  `reasoning_effort` does not override it, `renderers/params.py`). The job script exits if the
  variable is set and the server's argument dump does not show it.
* **Thinking budget**: per request only (vLLM 0.32 has no server default), so both agents send it in
  `extra_body` (Terminus-2 `llm_call_kwargs`, mini-swe-agent `config.model.model_kwargs`); checked
  against a local stand-in server that both request bodies carry `thinking_token_budget` at the top
  level. vLLM accepts the field whenever a reasoning parser is set, so `yuka serve`'s probe sends it
  too (`VLLM_PROBE_EXTRA_BODY`) and then **checks enforcement** with a second request (budget 64,
  512 tokens, a prompt that invites long reasoning): still reasoning at the end = job fails at start.
* **Step token budget**: mini-swe-agent only has a cost limit, so the model is priced at $1 per
  million output tokens (input free) and `cost_limit: "0.15"` is 150k output tokens
  (`LimitsExceeded`); `cost_usd` in these runs reads as millions of output tokens. Terminus-2:
  `max_step_output_tokens` in `Terminus2KillOnCancel` (checked before each turn, a reply cut at
  `max_tokens` is charged the cap; `StepTokenBudgetExceeded`) and Harbor's `max_turns`
  (`MaxTurnsReached`). `terminus2.exit.json` carries turns and tokens.
* **Analysis**: steps get an `ending` column (`finished`, `budget`, `gave up`, `clock`, `error`) and
  the report a "How steps ended" table with the largest reply per cell. **A valid budgeted pass
  shows no `clock` endings.** On the capped run the table reads mini-swe-agent 6 clock (0 passed),
  Terminus-2 17 clock (2 passed).

None of these settings had met the model when they were chosen: the reply-size numbers above are
from `xhigh` runs. So the first submission was the pilot,
`configs/experiments/tsubame-succ-budget-pilot.yaml` (six tasks, both agents, 8 agent steps per
cell: two cronspec/zones hand-offs where Terminus-2 recorded 1k and 7k tokens before the kill, one
cronspec and one jpatch two-step task that hit the clock, two controls).

<a id="e09-pilot"></a>

### Pilot, job 9338685

**Pilot (job 9338685, node_q, submitted 2026-11-10 15:39, queued 12 h 18 min, ran 64 min 56 s,
≈0.26 pt by the charging rule, exit 0).** Read in the order set beforehand:

* **Start-up**: probe block `thinking_budget: {budget: 64, finish_reason: stop, reasoning_chars: 320,
  content_chars: 796}` (the budget is enforced) and
  `'default_chat_template_kwargs': {'reasoning_effort': 'medium'}` in the server's argument dump.
* **Canary** 1 for both agents; all 16 step dirs scored; no exceptions, no retries.
* **How steps ended**: no `clock` ending. mini-swe-agent 7 finished + 1 on budget
  (`LimitsExceeded` at 60 calls with 107,669 of 150,000 tokens, tests already passing);
  Terminus-2 8 finished. **All 16 steps pass.**
* **Largest reply** 9,063 (mini-swe-agent) and 13,306 (Terminus-2) recorded tokens. One Terminus-2
  reply was cut at 16,384 and re-queried once (`cronspec__from-schedule__human`/zones,
  `length_retries: 1`; the step counter charged it: 82,141 against 65,757 recorded). No
  mini-swe-agent reply was cut and it made no format errors (every reply ended in a tool call).
* **Largest step** 137,103 output tokens in 3,388 s (Terminus-2,
  `cronspec__from-schedule__mswea-…-maintainer`/zones, 38 turns): 9% under the token budget and
  under half the clock. Output rate over step wall time was 38–39 tok/s with both cells running.

Same eight steps per agent, before (`tsubame-succ`, `xhigh`, 3600 s clock) and in the pilot:

| agent | passed before | passed pilot | agent seconds before | pilot | output tokens before | pilot |
|---|---|---|---|---|---|---|
| mini-swe-agent | 7 of 8 | 8 of 8 | 15,229 | 9,038 | 603,345 | 352,043 |
| Terminus-2 | 2 of 8 | 8 of 8 | 23,756 | 12,559 | 175,949 (cut replies uncounted) | 476,127 |

This is not a clean measure of reasoning effort: effort, thinking budget, reply cap and clock all
changed together, on six tasks chosen because they had failed, one attempt each. What it does show
is that the settings work as designed and that the earlier Terminus-2 failures on these tasks were
the serving configuration, not the tasks. Two things to expect in the full pass: the cronspec/zones
steps sit close to both limits (48, 52 and 60 of 60 calls for mini-swe-agent; 108k and 137k of 150k
tokens for Terminus-2), so some steps there will end on `budget`; and mini-swe-agent's binding
limit is the call count, not the tokens.

Analysis: `analysis/tsubame-succ-budget-pilot/` (pilot cells with the four run-3 jobs and the oracle
job).

<a id="e09-full"></a>

### Full pass, job 9349130

**Full pass submitted 2026-11-11 11:22 as job 9349130** (`configs/experiments/tsubame-succ-budget.yaml`,
`build/qsub/tsubame-succ-budget/`, `node_q=1`, `h_rt=08:00:00`, 4 trials per cell in flight,
≈4 h expected, ≈0.9 pt; balance before submission 150.59). Matrix regenerated on the login node
with the Harbor preflight; no earlier `tsubame-succ-budget__*` job dir or analysis existed.

**Full pass, job 9349130 (queued 44 h 34 min, ran 2026-11-13 07:56–12:16, 4 h 20 min, ≈0.96 pt).**
Exit 0. Start-up as designed: the thinking-budget probe answered with content
(`finish_reason: stop`), the server log shows `default_chat_template_kwargs: {'reasoning_effort':
'medium'}`, server ready 08:02. Both cells rc 0 (mini-swe-agent 3 h 03 min, Terminus-2 4 h 11 min
at 4 trials in flight), 40 of 40 trials each, 59 of 59 steps scored, both canaries 1, no hidden
re-query in the job log. Analysis with the four run-3 writer jobs and the oracle job:
`analysis/tsubame-succ-budget/`; job dirs in `jobs/`, logs in `logs/`.

How steps ended (59 hand-off steps per successor): **no step ended on the clock.**

| successor | finished | budget | context overflow | clock | strict passes |
|---|---|---|---|---|---|
| mini-swe-agent | 53 (49 passed) | 4 (2 passed), all 60 calls | 2 (2 passed) | 0 | 53 of 59 |
| Terminus-2 | 56 (42 passed) | 3 (0 passed), all 150,000 tokens | 0 | 0 | 42 of 59 |

All nine budget and context endings are on cronspec/zones. For comparison, the clock-bound passes
of 2026-11-07/08 gave mini-swe-agent 50 of 59 and Terminus-2 42 and 40 of 59 with 14 and 17
timeouts; Terminus-2 passes the same number of steps, but 14 of its 17 failures are now steps it
finished and got wrong, so its column measures the agent on the code and no longer the clock.

First step after the hand-off, by chain (`Maint`; passed of tasks):

| successor | cronspec | jpatch | ratelimit | txnledger | all |
|---|---|---|---|---|---|
| mini-swe-agent | 8 of 9 | 10 of 10 | 10 of 10 | 10 of 10 | 38 of 39 |
| Terminus-2 | 5 of 9 | 10 of 10 | 8 of 10 | 9 of 10 | 32 of 39 |

| predecessor | mini-swe-agent successor | Terminus-2 successor | `MaintGap` |
|---|---|---|---|
| human | 1.000 (n=8) | 0.750 (n=8) | – |
| mswea vanilla | 1.000 (n=8) | 0.875 (n=8) | −0.062 |
| mswea plan-first | 1.000 (n=8) | 0.875 (n=8) | −0.062 |
| mswea tdd | 1.000 (n=7) | 0.714 (n=7) | 0.018 |
| mswea maintainer | 0.875 (n=8) | 0.875 (n=8) | 0.000 |

Reading: (1) the regime works on the full set, which was the purpose of this pass; (2) **the
matrix does not separate the predecessors**: every cell is within one or two tasks of every other,
the gaps are −0.06 to 0.02, and human code is not easier to continue than agent code (for
Terminus-2 it scored lowest but one); (3) outside cronspec the first-step measure is at its
ceiling, 30 of 30 for mini-swe-agent and 27 of 30 for Terminus-2, as on prg (86 of 90); (4) the
headroom is one chain, cronspec (13 of 18 first steps, 17 of 28 steps over both successors), and
within it the zones step, which has every budget ending. With eight tasks per predecessor a difference of one task is 0.125, so
effects of the size seen cannot be told from noise; the writer pass (jobs 9365421/9365422, three
attempts, both scaffolds) triples the tasks per cell but adds no difficulty. `SelfBias` is not
defined here (the writers ran under the old regime with one scaffold).

Cost side: mini-swe-agent used 1.58M output and 50.0M input tokens in 11.8 agent-hours,
Terminus-2 2.36M and 18.4M in 16.3 agent-hours. `CostTax` 0.36–0.97 (mini-swe-agent) and 0.72–1.31
(Terminus-2): agent-written code did not cost a successor more than the human code did.

<a id="e10"></a>

## E10 · Budget-ending rehearsal on prg — finished

- **Status:** finished 2026-11-12
- **Host:** prg · **Configs:** `prg-rehearsal-budget` · **Jobs:** –
- **Dates:** 2026-11-12 (9 min)
- **Heading in the original notes:** On prg while job 9349130 waited (2026-11-12, no points)

Rule since 2026-11-12: while a TSUBAME job is queued or running, the work that can be done on prg
is done there. Two things the queued pass cannot show were run on prg's own server
(Qwen3.8-27B-NVFP4 on SGLang 0.5.20, context 65,536; `reasoning_effort` is accepted per request,
there is no thinking budget). prg numbers are not cells of the TSUBAME matrix.

**Budget-ending rehearsal** (`configs/experiments/prg-rehearsal-budget.yaml`, 9 min). The pilot
produced one budget ending, mini-swe-agent's call limit, and none for Terminus-2, whose two
endings had only unit tests. Here the budgets are set so low that every step ends on one, on a
two-step hand-off (`jpatch__from-apply__…plan-first`). All six steps behaved as designed:

| cell | step exception | `exit_status` | verifier | counter at the second step |
|---|---|---|---|---|
| Terminus-2, 3,000 tokens | `StepTokenBudgetExceeded` | `StepTokenBudgetExceeded` | scored both steps | starts at zero (9,482, then 8,315) |
| Terminus-2, 2 turns | none | `MaxTurnsReached` | scored both steps | 2 turns each |
| mini-swe-agent, 3,000 tokens | none | `LimitsExceeded` | scored both steps | cost restarts per step |

Harbor records the agent's exception on the step, runs the verifier anyway and goes on to the
next step (`multi_step.py`: only a step with an exception *and* no verifier result stops the
trial); `yuka analyze` lists all six under `budget`. A budget is checked before each request, so a
step can overshoot by one reply and its re-queries: 9,482 against 3,000 here, at most about 10% of
150,000 with a 16,384 cap. Both agents charge replies that were cut at the cap (mini-swe-agent's
cost counted two calls that left no message in its trajectory).

<a id="e11"></a>

## E11 · Reasoning-effort comparison on prg (`prg-effort`) — finished

- **Status:** finished 2026-11-12
- **Host:** prg · **Configs:** `prg-effort` (`scripts/prg/effort.sh`) · **Jobs:** –
- **Dates:** 2026-11-12 01:08–08:55
- **Heading in the original notes:** On prg while job 9349130 waited (2026-11-12, no points), second
  part: "Reasoning-effort comparison"

The standing rule and the prg server these runs used are described at the top of [E10](#e10).

**Reasoning-effort comparison** (`configs/experiments/prg-effort.yaml`, `scripts/prg/effort.sh`,
2026-11-12 01:08–08:55, 7 h 47 min). The pilot changed effort, thinking budget, cap and clock
together. Here only `reasoning_effort` differs (`medium` against `xhigh`, sent as
`chat_template_kwargs`); cap 16,384, 150,000 tokens and 60 calls per step are the same, and the
budgets do not depend on server load. Tasks: every ratelimit and txnledger hand-off (20 tasks,
30 agent steps per cell, one attempt), chosen by chain because mini-swe-agent does not compact and
its cronspec and jpatch steps need 50–130k tokens of context at `xhigh`.

The setting reached the server for both agents: the canary's first request has 1,137 prompt tokens
at `medium` and 1,175 at `xhigh` for mini-swe-agent, 825 and 867 for Terminus-2 (the template's
effort line differs by about 40 tokens). All four cells exit 0, both canaries pass in each arm.

| | mswea `medium` | mswea `xhigh` | Terminus-2 `medium` | Terminus-2 `xhigh` |
|---|---|---|---|---|
| steps passed, of 30 | 28 | 28 | 25 | 26 |
| trials passed, of 20 | 18 | 19 | 16 | 17 |
| output tokens | 396,816 | 978,398 | 613,508 | 1,022,606 |
| input tokens | 8.3M | 17.7M | 5.0M | 8.6M |
| agent time | 6,037 s | 17,363 s | 10,253 s | 20,193 s |
| cell wall time, two trials in flight | 54 min | 151 min | 89 min | 173 min |
| largest step, output tokens | 20,448 | 46,201 | 42,622 | 101,812 |
| largest reply | 4,885 | 16,384 | 15,068 | 16,088 |
| replies cut at the cap | 0 | 8 | 1 re-query | 17 re-queries in 12 steps |
| replies rejected as format errors | 0 | 38 | – | – |
| largest prompt | 35,357 | 49,068 | – | – |
| steps ended by context overflow | 0 | 10 (9 pass) | 0 | 0 |
| budget or clock endings | 0 | 0 | 0 | 0 |

Paired by task and step: `xhigh` used more output tokens in 30 of 30 mini-swe-agent steps (median
2.5×) and 26 of 30 Terminus-2 steps (median 1.7×), and took 2.9× and 2.0× the agent time. Passes
do not separate the arms: for mini-swe-agent 26 steps pass in both, 2 only at `medium`, 2 only at
`xhigh`; for Terminus-2 21, 4 and 5. With 4 and 9 discordant pairs only a large effect would show,
so this is a no-harm check on two chains that were already near the ceiling, not a measurement of
what effort buys.

What it does show is cost. `medium` needs 40–60% of the output tokens and 35–50% of the time for
the same pass count. At `xhigh` mini-swe-agent's context grows about twice as fast: on prg's
65,536-token context a third of its steps died on `BadRequestError` (prompt above 49,152 with
16,384 reserved for the reply; nine of the ten had already done the work and pass), and none did at
`medium`. Replies cut at the cap are almost all at `xhigh`, for both agents. No step in either arm
came near 150,000 tokens or 60 calls on these chains.

Limits: one attempt per cell; two of the four chains, the two with the smallest context; NVFP4 on
SGLang rather than FP8 on vLLM; no thinking budget on prg, so `thinking_token_budget: 8192` of the
queued pass is not covered. The Maint matrix `yuka analyze` prints for these jobs is a prg table,
not cells of the TSUBAME matrix. Outputs: `jobs/prg-effort-*`, `analysis/prg-effort/` (prg and
local copy).

<a id="e12"></a>

## E12 · Budgeted hand-off matrix on prg — finished

- **Status:** finished 2026-11-12
- **Host:** prg · **Configs:** `prg-strat-budget`, `prg-succ-budget` (`scripts/prg/matrix.sh`) · **Jobs:** –
- **Dates:** 2026-11-12 10:29–20:30
- **Heading in the original notes:** On prg while job 9349130 waited (2026-11-12, no points), third
  part: "Budgeted hand-off matrix on prg"

The standing rule and the prg server these runs used are described at the top of [E10](#e10).

**Budgeted hand-off matrix on prg** (`configs/experiments/prg-strat-budget.yaml`,
`configs/experiments/prg-succ-budget.yaml`, `scripts/prg/matrix.sh`, 2026-11-12 10:29–20:30,
10 h, no points). The TSUBAME hand-off set has one writer scaffold (mini-swe-agent ×
four strategies), written at `xhigh` with the step clock as its budget, so `SelfBias` is undefined
there and the writers ran under a regime the successors no longer use. This run puts both
scaffolds on both sides under one regime (effort `medium`, cap 16,384, 150,000 tokens and 60 calls
per step): writers {mini-swe-agent, Terminus-2} × {vanilla, plan-first, tdd, maintainer} on
ratelimit, txnledger and jpatch; hand-offs compiled with the human row from the oracle job (the
same eight human tasks as `tsubame-strat-run3`); successors mini-swe-agent and Terminus-2, vanilla.
9 predecessors × 2 successors, one attempt. cronspec is left out: mini-swe-agent needed 103–125k
tokens of context for its zones step at `medium` in the pilot, prg serves 65,536. It is the prg
version of the next TSUBAME experiment and its rehearsal; outputs `jobs/prg-strat-budget__*`,
`jobs/prg-succ-budget__*`, `analysis/prg-matrix/`, marker `build/matrix.done`.

Result (prg, NVFP4 on SGLang, 65,536 context, one attempt; not cells of the TSUBAME matrix). All
ten jobs exited 0, every step has a verifier reward, and no step ended on the clock or on a budget.
Six mini-swe-agent steps ended on a context overflow (`BadRequestError`), all on jpatch/diff; five
of them pass. The writers took 4 h (17–43 min per cell), the two successor cells 2 h 12 min and
3 h 53 min.

| writer cell (9 chain steps) | steps passed | jpatch | ratelimit | txnledger | hand-offs |
|---|---|---|---|---|---|
| mini-swe-agent vanilla | 5 | 000 | 111 | 110 | 4 |
| mini-swe-agent plan-first | 9 | 111 | 111 | 111 | 6 |
| mini-swe-agent tdd | 9 | 111 | 111 | 111 | 6 |
| mini-swe-agent maintainer | 4 | 111 | 000 | 100 | 3 |
| Terminus-2 vanilla | 7 | 100 | 111 | 111 | 5 |
| Terminus-2 plan-first | 8 | 111 | 111 | 110 | 6 |
| Terminus-2 tdd | 6 | 100 | 110 | 111 | 5 |
| Terminus-2 maintainer | 6 | 000 | 111 | 111 | 4 |

A chain reads 000 when one hidden test of its first step fails: the reward is strict, so the same
test fails the regression check of both later steps, and the chain yields no hand-off. Three of the
four such rows miss one input-validation case (`test_cost_validation`, `test_structural_validation
[patch0-None]`, `test_pointer_syntax_errors`); with one attempt these rows say nothing about the
strategies.

39 agent hand-offs and 6 human ones (the 2 human cronspec tasks excluded) went to each successor:
45 hand-off trials and 69 steps per successor cell.

| | mini-swe-agent successor | Terminus-2 successor |
|---|---|---|
| first step after the hand-off passed | 43 of 45 | 43 of 45 |
| human predecessor | 6 of 6 | 6 of 6 |
| all steps passed (strict) | 60 of 69 | 65 of 69 |
| `SelfBias` (vanilla on its own code vs the other's) | 0.000 (4 of 4 vs 5 of 5) | −0.200 (4 of 5 vs 4 of 4) |

`Maint(P→S)` is 1.000 in 14 of the 18 cells and the other four are one failure each (0.800 or
0.833, n = 5 or 6). Two of the four failures are one hand-off (Terminus-2 tdd, ratelimit after
`keyed`) failing the same hidden test, `test_window_len_tracks_stored_events`, for both successors;
that test is also the most failed overall (6 of 40 trials, 4 of 8 cells). **On these three chains
at one attempt the first-step measure sits at its ceiling and separates nothing**: no strategy,
scaffold or self-pairing effect can be read from it. What the TSUBAME matrix needs in order to
separate predecessors is therefore cronspec (the chain left out here, and the one with budget and
context endings in the pilot), three attempts, and probably harder chains; this is a prg result,
but the three chains and the regime are the same.

`CostTax` is the only measure with spread: a Terminus-2 successor used 1.06–2.54× the tokens on
agent-written code that it used on the human code, a mini-swe-agent successor 0.51–1.24×. One
attempt, 3–6 tasks per cell: not interpreted.

One canary failed, the same way as in the first strategy run: Terminus-2 with the `maintainer`
strategy wrote a `fizzbuzz` that raises `ValueError` for `n < 1`, and `tasks/dev/hello-yuka`
asserts `fizzbuzz(0) == []`, which its instruction does not state. The trial ran normally (agent
finished, verifier scored 1 of 2), so it is not a plumbing failure; seen twice now, both times
under `maintainer`, it is the canary failing for a reason that is not plumbing. The task is left
as it is while jobs that read it are queued; a failed canary in a `maintainer` cell of the TSUBAME
writer pass has to be read against this before it is called an infrastructure failure.

TSUBAME jobs 9349130, 9365421 and 9365422 were all still `qw` at 2026-11-13 00:16 (9349130 for
37 h); `qstat -j` on 11-12 showed only nodes held by advance reservations, no error.

<a id="e13"></a>

## E13 · Budgeted writer pass (`tsubame-strat-budget`) — finished

- **Status:** finished 2026-11-13
- **Host:** TSUBAME · **Configs:** `tsubame-strat-budget` · **Jobs:** 9364934 (CPU rehearsal), 9365421
  (mini-swe-agent), 9365422 (Terminus-2)
- **Dates:** prepared and submitted 2026-11-12; ran 2026-11-13
- **Heading in the original notes:** Budgeted writer pass (prepared and submitted 2026-11-12)

### Why, and the design

Why: the matrix exists to test `SelfBias` (is an agent's code easier for itself than for others),
the effect of writing strategies on the next developer, and later model size. The hand-off set in
use cannot do the first: all agent-written code comes from mini-swe-agent, written at `xhigh` with
the step clock as its budget, one attempt per cell. `configs/experiments/tsubame-strat-budget.yaml`
rewrites the chains under the regime of the budgeted successor pass:

| | run 3 (hand-off set in use) | budgeted writer pass |
|---|---|---|
| writer scaffolds | mini-swe-agent | mini-swe-agent, Terminus-2 |
| strategies | vanilla, plan-first, tdd, maintainer | the same |
| attempts per task | 1 | 3 |
| reasoning | template default `xhigh`, no budget | `medium`, 8,192 thinking tokens per reply |
| what ends a step | 3600 s clock | 150,000 output tokens or 60 calls; 7200 s backstop |
| trials | 20 | 120 (288 chain steps) |

Two allocations, one per scaffold, each with its four cells at two trials each (8 in flight, the
load the 27B was measured at), written by the new `yuka tsubame plan --bundle-by agent`:

```bash
source configs/tsubame.env; source configs/tsubame/models/qwen3.8-27b-fp8-rmed.env
uv run yuka matrix configs/experiments/tsubame-strat-budget.yaml \
    --out configs/harbor/generated/tsubame-strat-budget-qwen3.8-27b-fp8-rmed
uv run yuka tsubame plan configs/harbor/generated/tsubame-strat-budget-qwen3.8-27b-fp8-rmed/manifest.json \
    --out build/qsub/tsubame-strat-budget --model-env configs/tsubame/models/qwen3.8-27b-fp8-rmed.env \
    --bundle-by agent --walltime 08:00:00 --n-concurrent 2
```

Scripts on the cluster: `~/yuka/build/qsub/tsubame-strat-budget/tsubame-strat-budget__qwen3.8-27b-fp8-rmed__{mswea,terminus2}.sh`
(node_q=1, h_rt 08:00:00). Sizing from measured steps: non-zones steps took 0.2–0.4 of their run-3
time in the pilot at `medium`, zones 0.7 (it is budget-bound either way), which gives ≈1.7–2 h of
agent time per mini-swe-agent cell and attempt and about 1.4 times that for Terminus-2.

| job | expected run time | points at that time | if it runs the full 8 h |
|---|---|---|---|
| mini-swe-agent, 4 cells | ≈4 h | ≈0.9 | 1.6 |
| Terminus-2, 4 cells | ≈5 h | ≈1.1 | 1.6 |

The estimates are ±50%: Terminus-2 has never run a strategy other than vanilla on the cluster.

### Checks without points, and two fixes found on the way

Checked on the login node without spending points: `yuka matrix` passes Harbor's kwargs preflight
for all eight cells; the jobs' own regeneration step replayed with placeholder endpoints gives
each cell the served model name, three attempts, two concurrent trials and the strategy prompt; no
`tsubame-strat-budget__*` job dir exists under `$JOBS_DIR`; both scripts pass `bash -n`.

**Two jobs of one model must not share a config directory.** A job regenerates its cell configs
after its server is up, because the server's URL (free port on a shared node) is written into
them. Two jobs planned from one manifest regenerated the same directory, so a job starting while
the other was between `yuka matrix` and `harbor run` would have sent its trials to the other
job's port. `--bundle-by agent` gives each script its own `CONFIG_DIR` (`…-rmed__mswea`,
`…-rmed__terminus2`); the test `test_tsubame_plan_bundles_per_agent` holds it.

**Re-materialising must not touch a dataset a job is reading.** The CPU rehearsal re-materialises
`build/tasks/{dev,chains,derived-tsubame-strat-run3}`, and `yuka tasks materialize` used to delete
and re-copy every task. With job 9349130 queued on the derived set, a trial starting during those
seconds would have found its task missing. `materialize` now builds each task in a staging
directory beside the dataset and swaps it in only if it differs (`_same_tree`: paths, bytes,
permission bits), so an up-to-date task is not touched (test
`test_materialize_leaves_unchanged_tasks_untouched`). Checked on the login node before the
rehearsal: all 45 live tasks equal a fresh materialisation; after its step 3 the live directories
still carry their 2026-11-07 dates.

**CPU rehearsal, fifth run** (2026-11-12, job 9364934, cpu_4, queued 4 s, 36.6 min, ≈0.01 pt):
0 failures. Oracle 25 trials all 1, the 660 s exec, both zombie parts with 0 leftover processes,
the hand-off swap on all four tasks.

### Submission

**Submitted 2026-11-12 13:25** with the user's OK ("submit the CPU rehearsal, then both writer
jobs if it passes"): job 9365421 (mini-swe-agent, four cells) and job 9365422 (Terminus-2, four
cells), node_q=1, h_rt 08:00:00 each. Ledger after submission: 4.81 pt held (three 8-h node_q
jobs at 1.60 and the rehearsal), balance 145.78. Job stdout:
`~/yuka/build/qsub/tsubame-strat-budget/logs/yuka-tsubame-strat-budget__qwen3.8-27b-fp8-rmed__{mswea,terminus2}.o<id>`;
cell logs `~/yuka/logs/<cell>.<job id>.log`.

Expected in the result: cronspec/zones sits at both limits for the 27B (pilot: 48–60 of 60 calls,
108–137k of 150k tokens, mini-swe-agent prompts of 103–125k against a 131,072 context), so budget
and context endings will appear there. zones is the last step of its chain and is not handed off.

After it: `yuka handoff compile` over the eight writer jobs and the oracle job. With every attempt
handed off that is up to 192 agent tasks plus the 8 human ones (39 today), about five times the
successor pass now queued (≈4–5 pt in two jobs); handing off one attempt per writer cell gives up
to 72 tasks (≈1.7 pt). Which of the two is a decision for after the writer pass. The prg run
`scripts/prg/matrix.sh` ([E12](#e12)) is this experiment's free rehearsal on three chains with Docker;
the CPU rehearsal ran before the GPU jobs, as [the
rule](../tsubame.md#rules-for-spending-points-agreed-2026-10-31) requires.

### Result

**Result (2026-11-13).** Job 9365421 (mini-swe-agent) waited 22 h 56 min and ran 12:22–15:59
(3 h 37 min, ≈0.83 pt); job 9365422 (Terminus-2) waited 23 h 40 min and ran 13:06–18:00 (4 h 54 min,
≈1.06 pt). Both exit 0, on different nodes, each with its own config dir. Start-up as designed in
both: thinking-budget probe answered with content, `default_chat_template_kwargs:
{'reasoning_effort': 'medium'}`, no hidden re-query. Every cell rc 0, 15 of 15 trials, 36 of 36
chain steps scored. Analysis: `analysis/tsubame-strat-budget/`; job dirs in `jobs/`.

How steps ended (288 chain steps): **none on the clock.** 273 finished, 13 ended on a budget
(mini-swe-agent 6 on 60 calls, 3 passed; Terminus-2 7 on 150,000 tokens, 2 passed) and 2 on a
context overflow (mini-swe-agent, both passed) — all 15 on cronspec/zones, as expected.

| writer cell (36 chain steps) | steps passed | cronspec | jpatch | ratelimit | txnledger | hand-offs |
|---|---|---|---|---|---|---|
| mini-swe-agent vanilla | 29 | 6/9 | 6/9 | 8/9 | 9/9 | 21 |
| mini-swe-agent plan-first | 33 | 8/9 | 8/9 | 8/9 | 9/9 | 24 |
| mini-swe-agent tdd | 28 | 5/9 | 9/9 | 7/9 | 7/9 | 21 |
| mini-swe-agent maintainer | 32 | 9/9 | 9/9 | 7/9 | 7/9 | 23 |
| Terminus-2 vanilla | 31 | 8/9 | 6/9 | 9/9 | 8/9 | 22 |
| Terminus-2 plan-first | 30 | 8/9 | 6/9 | 9/9 | 7/9 | 21 |
| Terminus-2 tdd | 29 | 7/9 | 9/9 | 8/9 | 5/9 | 22 |
| Terminus-2 maintainer | 32 | 8/9 | 8/9 | 8/9 | 8/9 | 24 |

Both scaffolds pass 122 of 144 steps. By strategy over both: vanilla 60, plan-first 63, tdd 57,
maintainer 64 of 72; a strict reward propagates one failed test through the rest of a chain
(patterns 100 and 110), so these differ by two or three chains and are not a strategy effect.
First steps pass 93 of 96. Output tokens per cell 0.66–0.96M (mini-swe-agent) and 1.14–1.40M
(Terminus-2). Three of 24 canaries failed, all under `maintainer` (mini-swe-agent 1, Terminus-2 2)
and all the known `fizzbuzz(0)` case (`ValueError: n must be >= 1`), not plumbing.

<a id="e14"></a>

## E14 · Second hand-off set and its successor pass (`tsubame-succ2-*`) — finished

- **Status:** finished 2026-11-14
- **Host:** TSUBAME · **Configs:** `tsubame-succ2-cron-parse`, `tsubame-succ2-cron-sched`,
  `tsubame-succ2-rest`; hand-off set `tasks/derived/tsubame-strat-budget` · **Jobs:** 9378343 (CPU
  rehearsal), 9378894, 9378896, 9378897, 9378899, 9378900, 9378902
- **Dates:** prepared and submitted 2026-11-13; ran 2026-11-14 06:51–11:20
- **Heading in the original notes:** Second hand-off set and its successor pass (prepared and submitted
  2026-11-13)

### The set and the plan

`yuka handoff compile` over the oracle job and the eight writer jobs, with the combined manifest
from the login node, gives **186 tasks** in `tasks/derived/tsubame-strat-budget` (git-ignored,
synced to the cluster): 8 human and 178 agent-written, 21–24 per writer cell, 32 duplicate
snapshots skipped. By chain: cronspec 47, jpatch 44, ratelimit 50, txnledger 45; 97 hand-offs after
the first step (two successor steps) and 89 after the second (one), 283 successor steps per
successor against 59 in the first set. Both scaffolds are on both sides under one regime, so
`SelfBias` is defined on this set.

The pass is split into three experiments by task name (`configs/experiments/tsubame-succ2-
{cron-parse,cron-sched,rest}.yaml`, identical below `datasets`; commands in the header of the
first) and six jobs, one per shard and agent, sized from the agent time of job 9349130 per shard and the measured ratio of
wall time to agent time at 8 trials in flight (≈1 : 6.5 in jobs 9349130, 9365421, 9365422):

| job script (`build/qsub/tsubame-succ2-<shard>/`) | tasks | in flight | agent-hours | expected wall |
|---|---|---|---|---|
| cron-parse, mini-swe-agent | 25 | 8 | 21 | 3.3 h |
| cron-parse, Terminus-2 | 25 | 8 | 32 | 4.9 h |
| cron-sched, mini-swe-agent | 22 | 8 | 14 | 2.2 h |
| cron-sched, Terminus-2 | 22 | 8 | 22 | 3.4 h |
| rest, mini-swe-agent | 139 | 8 | 23 | 3.5 h |
| rest, Terminus-2 | 139 | 8 | 27 | 4.2 h |

All `node_q=1`, `h_rt=08:00:00` (cron-sched `06:00:00`), each with the hello-yuka canary. About
21.5 node-hours, **≈5.0 pt expected** (3.9 of run time plus 1.1 for the requested walltime), 8.8 if
every job ran to its walltime. The estimates are ±50 %; the longest job (4.9 h expected) still fits
its walltime at half as long again, which is why cron-sched is not bundled into one 5.6 h job. The alternative of one attempt per writer cell (≈70 tasks) costs ≈1.8 pt and leaves 7–8
tasks per predecessor, the n at which the first matrix separated nothing.

Matrices and job scripts were generated on the login node with the Harbor preflight (cells name
`openai/Qwen/Qwen3.8-27B-FP8`, budgets as in `tsubame-succ-budget.yaml`); no `tsubame-succ2-*` job
dir exists. Before the GPU jobs the CPU rehearsal has to run again: `job_rehearsal.sh` now
materialises this set as `build/tasks/derived-tsubame-strat-budget` (the job scripts read it from
there; it does not exist yet), and `tsubame-rehearsal-handoff.yaml` runs the swap check on four of
its tasks, two written by mini-swe-agent and two by Terminus-2, each with a predecessor-only file
(42 of the 186 tasks have none and could not serve).

### Submission

**Submitted 2026-11-13 with the user's OK.** CPU rehearsal job 9378343 (18:43–19:20, 37 min,
≈0.01 pt): 0 failures; the set materialised (186 tasks), the swap check passed on all four tasks
(1–2 predecessor-only files each, none missing, no leftovers), oracle 25 trials all rewarded, both
timeout-kill checks clean. Then, at 19:28:

| job | script | walltime |
|---|---|---|
| 9378894 | cron-parse, mini-swe-agent | 08:00:00 |
| 9378896 | cron-parse, Terminus-2 | 08:00:00 |
| 9378897 | cron-sched, mini-swe-agent | 06:00:00 |
| 9378899 | cron-sched, Terminus-2 | 06:00:00 |
| 9378900 | rest, mini-swe-agent | 08:00:00 |
| 9378902 | rest, Terminus-2 | 08:00:00 |

Job dirs `$JOBS_DIR/tsubame-succ2-<shard>__<agent>__qwen3.8-27b-fp8-rmed__vanilla`, stdout
`build/qsub/tsubame-succ2-<shard>/logs/*.o<id>`. Result below. To analyse: the six successor job
dirs, the eight writer jobs and the oracle job, with the three shard manifests and the combined
writer manifest, `--task-root tasks/derived/tsubame-strat-budget`; "How steps ended" first.

What this pass can and cannot show, given the first matrix and the prg matrix: outside cronspec the
first step after a hand-off passed 57 of 60 and 86 of 90 times, so per-cell differences there will
be small; with 21–24 tasks per predecessor and both scaffolds pooled over strategies (≈90 tasks per
writer scaffold) a `SelfBias` of about 0.1 becomes visible, and cronspec contributes 47 tasks where
the measure has headroom. Harder chains remain the lever for separating strategies.

### Result

Result (2026-11-14, `analysis/tsubame-succ2`, job logs in `logs/tsubame-succ2`). The six jobs
waited 11.4–11.9 h, ran 06:51–11:20, all exit 0, 19.2 node-hours, about 4.5 points
(9378894 0.71, 9378896 0.95, 9378897 0.58, 9378899 0.68, 9378900 0.66, 9378902 0.89). Every
server came up with `reasoning_effort: medium` and the thinking-budget probe answered with
content; all six canaries passed; 5 Terminus-2 re-queries after cut replies.

How the 564 successor steps ended: **none on the clock.** mini-swe-agent 263 finished, 10 budget,
8 gave up (context), 1 error; Terminus-2 266 finished, 15 budget, 1 error. All budget and
gave-up endings are on cronspec. Two steps are unscored and excluded below:
`cronspec__from-parse__mswea-qwen__WGjQZCJ` (mini-swe-agent, `schedule`: the container exceeded
its 3,891 MB memory limit during the agent's step) and `ratelimit__from-bucket__mswea-qw__cseHVLs`
(Terminus-2: the container did not start within 900 s).

First step after the hand-off (370 scored; 186 hand-off tasks × 2 successors):

| | mini-swe-agent as successor | Terminus-2 as successor |
|---|---|---|
| all | 154/185 = 0.83 | 163/185 = 0.88 |
| code by human | 6/8 | 8/8 |
| code by mini-swe-agent | 69/88 = 0.78 | 75/88 = 0.85 |
| code by Terminus-2 | 79/89 = 0.89 | 80/89 = 0.90 |
| cronspec | 32/46 = 0.70 | 38/47 = 0.81 |
| jpatch | 40/44 | 41/44 |
| ratelimit | 42/50 | 40/49 |
| txnledger | 40/45 | 44/45 |

By the writer's strategy (both successors): vanilla 77/85 = 0.91, plan-first 77/89 = 0.87,
tdd 75/86 = 0.87, maintainer 74/94 = 0.79, human 14/16 = 0.88. All successor steps:
mini-swe-agent 221/281, Terminus-2 225/281.

Reading, with the hand-off task as the unit (the two successors agree on 155 of 184 tasks, so
steps are not independent):

- **No longer at the ceiling**, but the headroom is two places: cronspec (0.75) and one test on
  ratelimit/`hardening` (33/50).
- **SelfBias: none.** Same scaffold 149/177, other scaffold 154/177. H2 is not supported on this
  model; both scaffolds drive the same model, so this tests scaffold, not model, self-preference.
- **Writer scaffold:** Terminus-2's code is continued more often than mini-swe-agent's (0.89 vs
  0.82), task-level permutation p = 0.12. Without ratelimit/`hardening` the difference is 0.90 vs
  0.88 (p = 0.62): it comes from that one step.
- **Strategies:** `maintainer` is lowest, the opposite of H3 (maintainer − vanilla = −0.12,
  p = 0.08; −0.10, p = 0.08 without ratelimit/`hardening`). Suggestive only; on cronspec it is
  14/24 against 19/22 for vanilla. Not yet explained.
- **MaintGap:** human code 14/16 against agent code 303/354 = 0.86; 8 human tasks cannot show a gap.
- **ratelimit/`hardening` is a wording problem, not yet a result.** All 17 failures are one
  assertion, `len(w) == 2` after `allow(2)` in `test_window_len_tracks_stored_events`: the
  inherited window stores one `(time, cost)` entry per call and the successor returns the number
  of entries. The outcome is decided by the snapshot (8 snapshots fail under both successors,
  6 of them written by mini-swe-agent), which is the kind of effect Maint is meant to see, but
  "events" is defined only in the `keyed` instruction ("records `cost` events"), which a
  successor starting at `hardening` never reads. The test also fails in 42 of 123 trials overall,
  writers included. Decide whether the `hardening` instruction should define the term before
  using this step as evidence.

<a id="e15"></a>

## E15 · gridcalc, the harder chain: draft and two calibration rounds on prg — finished

- **Status:** finished 2026-11-15 (round one: not usable as drafted; round two, after `recalc` was
  trimmed: `recalc` left the floor)
- **Host:** prg · **Configs:** `prg-gridcalc-oracle`, `prg-gridcalc`, `prg-gridcalc-succ`
  (`scripts/prg/gridcalc.sh`); `prg-gridcalc2-oracle`, `prg-gridcalc2-succ` (`scripts/prg/gridcalc2.sh`)
  · **Jobs:** –
- **Dates:** drafted 2026-11-13; round one 2026-11-13 19:43 – 11-14 10:55; round two 2026-11-14 16:43 –
  11-15 04:32
- **Heading in the original notes:** Harder chain: gridcalc (drafted 2026-11-13, calibration on prg, no
  points)

### Why, and the chain

Why: on the first three chains the first step after a hand-off passed 57 of 60 times on TSUBAME
(job 9349130) and 86 of 90 on prg; only cronspec has headroom, and there the difficulty is the
zones step itself (DST rules, context), not the inherited code. A fifth chain, `tasks/chains/gridcalc`
(design and rationale in its README), is built so that what a successor has to do depends on how
the predecessor represented formulas:

| step | request | hidden tests | reference after the step |
|---|---|---|---|
| `formulas` | `Sheet` with numbers, text and a formula language (references, ranges, precedence, comparisons, `&`, error values, six functions) | 52 | 518 lines in 7 modules |
| `recalc` | values kept; exact evaluation counts; `precedents`/`dependents`; `#CYCLE!`; `on_change`; `batch()`; 3,000-cell chains | 18 | 649 |
| `restructure` | insert/delete rows and columns with every formula rewritten in place, `#REF!`, ranges that widen, shrink and vanish; latent reversed-range bug | 29 | 812 |

It is two to four times the size of the other chains (their references end at 200–350 lines).
Local checks: `tests/test_chains.py` (each reference passes its suite and all earlier ones, each
suite fails on the previous step's reference), full suite 63 passed. The instructions state every
rule the hidden tests use; two items I had written into the tests without stating them (spacing
inside a rewritten range, `#REF!` as a range corner) were taken out again.

<a id="e15-round1"></a>

### Round one: the chain as drafted

Calibration, `scripts/prg/gridcalc.sh` (started 2026-11-13 19:43 on prg): oracle in Docker
(`prg-gridcalc-oracle.yaml`: steps rewarded 1, 1, 1), then both scaffolds, vanilla, three attempts,
budgeted regime (`prg-gridcalc.yaml`), hand-offs compiled with the human row, both scaffolds as
successors with two attempts (`prg-gridcalc-succ.yaml`), analysis in `analysis/prg-gridcalc`.
What it has to show before the chain is used on TSUBAME: writers pass `formulas` most of the time
(otherwise there are no agent hand-offs), and the first step after a hand-off passes roughly half
the time (neither ceiling nor floor). prg serves 65,536 tokens of context against 131,072 on
TSUBAME, so context overflows there overstate the difficulty.

Result (prg, 2026-11-13 19:43 – 2026-11-14 10:55, all five cells rc 0, canaries 10 of 10,
`analysis/prg-gridcalc`): **not usable as drafted. `recalc` is at the floor and almost every
step ended on a limit, not because the agent stopped.**

| | passed |
|---|---|
| writers, `formulas` | 4 of 6 (mini-swe-agent 2/3, Terminus-2 2/3; the two failures missed one test each) |
| writers, `recalc` in the same session | 1 of 6 |
| writers, `restructure` | 0 of 6 |
| hand-offs compiled | 7: human after `formulas` and after `recalc`, 4 agent snapshots after `formulas`, 1 after `recalc` |
| first step after a hand-off, `recalc` | 2 of 20 (human code 0/4, agent code 2/16) |
| first step after a hand-off, `restructure` | 4 of 8 (human code 2/4, agent code 2/4) |

How the 66 agent chain steps ended: none on the clock; 5 finished on their own.
mini-swe-agent: 30 of 33 on a context overflow at 65,536 tokens (a prg-only limit, also on steps
that passed: it keeps working until the wall), 2 on six cut replies in a row. Terminus-2: 21 of 33
on the step budget (13 at 150,000 output tokens, 8 at 60 turns, the same budget as on TSUBAME),
8 on three cut replies in one turn (16,384-token reply cap with no thinking cap on prg; in 7 of
these nothing of the step was written).

Why `recalc` fails: of 26 attempts, 3 passed, 7 left the step untouched (cut replies) and 10
failed three tests or fewer. The dominant failure is one bug, not an ambiguity: the update
evaluates a cell before one of its precedents has its final value (`E1` = `=D1+A1` comes out 9
instead of 21 in `test_diamond_is_evaluated_once_and_in_dependency_order`, 7 trials; a formula
set in a batch comes out 8 instead of 12 in `test_batch_recalculates_and_notifies_once`,
6 trials). Section A of the instruction states the rule ("only after all of its precedents have
their final values") but gives no example with unequal path lengths. The two tests the report
flags as failed by every cell were read against the instruction and stand.

Reading: `restructure` on a correct `recalc` snapshot is where the chain should be (4 of 8), but
only one agent snapshot reached it. `recalc` asks for three things at once (kept values with
exact counts, cycles, notification with batches), it does not fit the step budget for
Terminus-2, and one trap decides most outcomes whatever the inherited code looks like.

<a id="e15-round2"></a>

### Round two: `recalc` trimmed

Second round (user OK 2026-11-14, "Yes, trim it"; run on prg 2026-11-14 16:43 – 11-15 04:32, no points). A split of
`recalc` into two steps was considered and dropped: a snapshot is handed off only when every
earlier step passed, so a fourth step would let fewer snapshots reach `restructure`, the one
step that already sits where it should, and the ordering trap would only move into a smaller
step. `recalc` was trimmed instead:

- `batch()` is gone from the instruction, the suite (18 → 16 tests) and both references (631 and
  794 lines now). Nothing in `restructure` used it, and its failures were the ordering bug again.
- Section A of the instruction has a worked example of evaluation order (`B1` = `=A1+1`,
  `C1` = `=B1*2`, `D1` = `=A1+C1`), a different shape from the hidden diamond test.
- Still three steps. `tests/test_chains.py` passes, full suite 63 passed.

`formulas` is unchanged, so the first round's writer jobs are reused: `scripts/prg/gridcalc2.sh`
runs a new oracle (`prg-gridcalc2-oracle.yaml`, rewarded 1, 1, 1), recompiles the hand-offs from
it and the first round's writer jobs into `tasks/derived/prg-gridcalc2` (7 tasks: human after
`formulas` and `recalc`, 4 agent snapshots after `formulas`, 1 after `recalc`; that last snapshot
still carries the `batch()` its writer added), and runs both scaffolds as successors with two
attempts (`prg-gridcalc2-succ.yaml`, images rebuilt because the task names repeat). Analysis in
`analysis/prg-gridcalc2`. What it can show: whether `recalc` after a hand-off leaves the floor
(2 of 20 before). What it cannot: the pass rate under the TSUBAME regime. Of the first round's
26 `recalc` attempts, 8 never wrote the step and mini-swe-agent ended 30 of 33 steps on the
context limit, both prg limits, so the real number needs a small TSUBAME pilot (about 1 point,
needs an OK).

Result of the second round (prg, 2026-11-14 16:43 – 11-15 04:32, both cells rc 0, canaries passed,
no step ended on the clock; a prg result, not a TSUBAME one):

| first step after hand-off | round one | round two | on human code | on agent code |
|---|---|---|---|---|
| `recalc` | 2/20 | 12/20 | 3/4 | 9/16 |
| `restructure` | 4/8 | 3/8 | 2/4 | 1/4 |

- `recalc` left the floor. Both successors 6/10; on mini-swe-agent-written code 4/8, on
  Terminus-2-written code 5/8. The evaluation-order bug no longer dominates: no step fails the
  ordering test alone. The 8 that did not pass: 3 Terminus-2 steps ended by cut replies
  (`LengthRetriesExceeded`; two wrote nothing, one broke the package), 1 mini-swe-agent step left a
  package that does not import, 1 broke eight `formulas` tests, 2 failed a single test (cycles;
  `precedents`/`dependents`), and 1 is unscored: the verifier ran into its time limit because the
  update loop written for the ordering rule does not terminate (`while wave or pending`, read from
  the code, not run), trial `gridcalc__from-formulas__human__3QPnKYC`.
- `restructure` is now the hard step: 3/8 as the first step after a hand-off, 2/19 as the second
  step of the same session (2/12 when that session's `recalc` had passed), 5/27 in all. Of the 27:
  5 passed, 2 failed 1–3 of the 29 `restructure` tests, 10 failed four or more, 7 also broke
  earlier suites, 3 passed none. Most-failed tests: `test_dependencies_follow_the_cells` (16),
  `test_invalid_arguments_and_grid_limits` (15).
- Endings are prg limits, not finished work: every mini-swe-agent step (24 of 24) ended on the
  65,536-token context limit; Terminus-2 ended 19 of 24 on the step budget (14 tokens, 5 turns),
  4 on cut replies, 1 finished. So the `restructure` rate says little about the TSUBAME regime
  (131,072 context, thinking capped at 8,192).
- Terminus-2's step budget does not count summarisation sub-calls (documented in
  `_yuka_note_tokens`). With prg's 49,152-token input 15 of 24 steps summarised and one step
  produced 200,998 output tokens against the 150,000 budget. No TSUBAME Terminus-2 step has
  summarised so far (0 of 425 in `tsubame-succ2-*` and `tsubame-strat-budget`), so no result there
  is affected; gridcalc is larger, so count the sub-calls before a TSUBAME run of it.

Reading: the trim did what it was for; `recalc` after a hand-off is in a range where predecessors
can differ in either direction. Whether `restructure` is too hard or only cut short by prg's
limits cannot be told here; that is what the TSUBAME pilot would show.

<a id="e16"></a>

## E16 · gridcalc pilot on TSUBAME (`tsubame-gridcalc-pilot`) — finished

- **Status:** finished 2026-11-15
- **Host:** TSUBAME · **Configs:** `tsubame-gridcalc-pilot`; hand-off set `tasks/derived/prg-gridcalc2`
  · **Jobs:** 9399481 (SIF build), 9399498 (CPU rehearsal), 9400183 (mini-swe-agent), 9400184
  (Terminus-2)
- **Dates:** prepared, submitted and run 2026-11-15 (13:08–15:58)
- **Heading in the original notes:** TSUBAME pilot (prepared 2026-11-15, user OK "Yes, prepare it";
  nothing submitted)

### Design and preparation

`configs/experiments/tsubame-gridcalc-pilot.yaml` repeats the second round under the cluster's
regime: the same seven hand-off tasks (`tasks/derived/prg-gridcalc2`, written on prg by the NVFP4
build), both scaffolds, two attempts, budgets as in `tsubame-succ2-*`. Per scaffold 14 trials and
24 chain steps (10 `recalc`, 10 `restructure` after it, 4 `restructure` first) plus the canary,
so prg's 12/20 and 3/8 each get a counterpart in which only the regime differs. It does not give
writer pass rates under this regime and it is not matrix data.

Done without points:

- Terminus-2's step budget now counts summarisation sub-calls (`_yuka_note_tokens` adds the gain
  of Harbor's `_subagent_metrics.total_completion_tokens`; test
  `test_summarisation_sub_calls_count_against_the_step_budget`; suite 64 passed).
- `yuka-task-gridcalc:latest` built on prg and its tarball relayed to `~/yuka-gs/tars/`
  (401,592,320 bytes, like the others). **The base image had to be pinned first.** `yuka images
  build` rebuilt `yuka-base:0.2` from the moved `ubuntu:24.04` tag: 1.73 GB instead of 1.66 GB,
  newer apt packages and newer unpinned dependencies in the mini-swe-agent toolchain layer
  (693 MB against 668 MB), and it retagged the four older chain images onto that base.
  `images/base/Dockerfile` now names the digest of 2026-10-29
  (`sha256:24737cef…`); with it every layer came from prg's build cache, the base and the four
  chain images are back to their original IDs and dates, and gridcalc's image shares their eight
  base layers (it is the image Harbor built for the prg calibration on 2026-11-13). Without that
  cache the base cannot be rebuilt identically (apt and `uv tool install` are unpinned); the
  tarballs and SIFs are the record.
- Rehearsal part 9 (`configs/experiments/tsubame-rehearsal-handoff-gridcalc.yaml`, run by
  `job_rehearsal.sh` when `tasks/derived/prg-gridcalc2` is there): the oracle on two gridcalc
  hand-offs with the swap check. On prg under Docker (free, plumbing only): three steps, all
  rewarded 1, no exception, predecessor-only files present, no leftovers.
- Repo synced to the cluster (chain, hand-off set, configs, the budget fix). On the login node
  the set is materialised as `build/tasks/derived-prg-gridcalc2` (pinned to
  `$SIF_DIR/yuka-task-gridcalc.sif`, which does not exist yet), and the matrix and two job scripts
  are generated in `build/qsub/tsubame-gridcalc-pilot/` (cells name `openai/Qwen/Qwen3.8-27B-FP8`,
  2 attempts, 8 in flight; `h_rt` 04:00:00 for mini-swe-agent, 05:00:00 for Terminus-2). No
  `tsubame-gridcalc-pilot*` job dir exists.

Since the sync, `tasks/chains/gridcalc` is on the cluster, so anything that reads
`build/tasks/chains` whole (the rehearsal's oracle part, `tsubame-strat-budget.yaml`) includes it
once materialised and fails until the SIF exists. Order of the three submissions, each needing an
OK:

| # | job | resource, request | shows | cost |
|---|---|---|---|---|
| 1 | `job_build_sifs.sh` | cpu_16, 00:30:00 | converts the gridcalc tarball to a SIF (others skipped) | ≈0.02 pt at submission, ≈0.01 settled |
| 2 | `job_rehearsal.sh` | cpu_4, 01:00:00 | all nine parts; first run of gridcalc (chain ×5, two hand-offs) under singularity | ≈0.01 pt |
| 3 | two pilot jobs | node_q, 04:00:00 and 05:00:00 | `recalc` and `restructure` after a hand-off under the TSUBAME regime, step endings | ≈1.1 pt expected, 1.8 if both run to walltime |

### Submissions

Submission 1 done (user OK 2026-11-15, "Yes, submit it"): job 9399481, cpu_16 with
`-l h_rt=00:30:00`, no queue wait, 10:51:03–10:51:40. `yuka-task-gridcalc.sif` built
(383,328,256 bytes, the size of the other chain SIFs), every other SIF and the weights skipped.

Submission 2 done (user OK 2026-11-15, "Yes, submit it"): rehearsal job 9399498, cpu_4, no queue
wait, 10:52:46–11:35:22 (43 min), **0 failures** in all nine parts. Oracle part 30 trials (hello-yuka
and the five chains, five attempts each; gridcalc's 15 steps among them), every step rewarded 1, no
exception; 660 s exec passed; both zombie parts clean on every step; swap check passed on the four
older hand-offs and on the two gridcalc ones (4 predecessor-only files each, none missing, no
leftovers, every step 1). gridcalc and its hand-offs therefore run under singularity; the chain is
materialised in `build/tasks/chains` on the cluster.

Submission 3 done (user OK 2026-11-15, "Yes, submit them"), 12:54: job **9400183**
(mini-swe-agent, `h_rt=04:00:00`) and job **9400184** (Terminus-2, `h_rt=05:00:00`), both
`node_q=1`. Job dirs `$JOBS_DIR/tsubame-gridcalc-pilot__<agent>__qwen3.8-27b-fp8-rmed__vanilla`,
stdout `build/qsub/tsubame-gridcalc-pilot/logs/*.o<id>` (the `logs/` directory there did not exist
after `yuka tsubame plan`; created by hand while the jobs were queued; `yuka tsubame plan` now creates it).

### Result

**Result of the pilot** (2026-11-15; queued 13 min, both jobs exit 0; mini-swe-agent 13:08–15:20,
2.20 h; Terminus-2 13:08–15:58, 2.83 h; 5.0 node-hours, ≈1.1 pt once settled, 1.84 deducted at
submission; analysis `analysis/tsubame-gridcalc-pilot`, 32 trials / 51 steps). Servers at
`reasoning_effort: medium`, thinking-budget probe passed, canaries 4/4, largest reply 15,613
tokens, one Terminus-2 re-query, no summarisation in any of the 24 Terminus-2 steps, 3.96M output
tokens.

| first step after hand-off | prg round two | TSUBAME pilot | on human code | on agent code |
|---|---|---|---|---|
| `recalc` | 12/20 | 15/20 | 4/4 | 11/16 |
| `restructure` | 3/8 | 5/8 | 4/4 | 1/4 |
| `restructure` as second step of the session | 2/19 | 6/19 | 1/4 | 5/15 |

- No step ended on the clock. mini-swe-agent: 5 finished, 15 on the budget (9 of them passed),
  1 format-error strikes, 1 context limit (both passed), 1 container killed. Terminus-2: 15
  finished, 9 on the budget (8 on 60 turns, 1 on tokens; 1 passed). Mean output tokens per step:
  mini-swe-agent 83k (`recalc`) and 54k (`restructure`), Terminus-2 87k and 117k.
- `recalc` is off the floor and off the ceiling: mini-swe-agent 7/10, Terminus-2 8/10. The four
  scored failures each miss exactly one test (cycles twice, `precedents`/`dependents`, the
  unchanged-aggregate cut-off).
- `restructure` was cut short on prg, not too hard: 11/27 in all against 5/27, and 13 of the 15
  scored failures miss one or two of the 97 tests (most often a range that shrinks or vanishes on
  a delete, cycles across edits, reversed ranges). As the second step of a session it mostly ends
  on the budget with one or two tests to go (Terminus-2: 9 of 10, 8 on 60 turns and 1 on tokens;
  2 of the 10 passed).
- Human-written code was continued 8/8 as a first step, agent-written code 12/20. That is the
  direction MaintGap needs, on 2 human and 5 agent snapshots; no more can be read from it.
- Two steps unscored, both counted as not passed above. `gridcalc__from-formulas__mswea-q__RMdK8nM`
  (mini-swe-agent, `recalc`): the sandbox passed its memory limit while the agent worked
  (3910 MB > 3891 MB, `MemoryLimitExceededError`), the container was killed and the trial has no
  second step; the second such loss after one in `tsubame-succ2-*`.
  `gridcalc__from-formulas__terminu__uhSXZbt` (mini-swe-agent, `restructure`): the verifier ran
  into its 600 s limit (`VerifierTimeoutError`), as on prg a sign of code that does not terminate.
  A hang or a memory blow-up in the agent's code thus leaves a gap instead of a 0.

Reading: the chain is usable. Under the TSUBAME regime both later steps sit in the range where
predecessors can differ (0.75 and 0.41 against 0.83–0.93 for the first step after a hand-off on
ratelimit, jpatch and txnledger), and the gap between human and agent code is visible. Not known
yet: the writers' pass rate on `formulas` under this regime (4/6 on prg), which sets how many
hand-offs a writer pass yields. Next would be gridcalc as a fifth chain: a writer pass (8 cells,
3 attempts, gridcalc only: 72 steps, about 7 node-hours, ≈1.6 pt), the hand-off compile, then both
scaffolds as successors (about 3 pt at this pilot's 84k tokens per step if most writer trials
pass `formulas`). Each needs its own OK.

<a id="e17"></a>

## E17 · Writer pass on gridcalc (`tsubame-strat-budget-gridcalc`) — finished

- **Status:** finished 2026-11-15
- **Host:** TSUBAME · **Configs:** `tsubame-strat-budget-gridcalc` · **Jobs:** 9402173 (mini-swe-agent),
  9402174 (Terminus-2)
- **Dates:** prepared, submitted and run 2026-11-15 (17:06–21:50)
- **Heading in the original notes:** Writer pass on gridcalc (prepared 2026-11-15, user OK "Yes, prepare
  it"; nothing submitted)

`configs/experiments/tsubame-strat-budget-gridcalc.yaml` is `tsubame-strat-budget.yaml` with the
chain dataset limited to `gridcalc` (the two files differ in that one line below `datasets`): both
scaffolds × {vanilla, plan-first, tdd, maintainer}, three attempts, the same budgets. 8 cells,
48 trials (24 gridcalc, 24 canaries), 72 chain steps. It shows how often each cell passes
`formulas` under the cluster regime, which sets the number of hand-offs (at most 24 after
`formulas`, fewer after `recalc`), and it yields snapshots from all eight writer cells for a
successor pass. The human hand-offs come from the oracle cell of rehearsal job 9399498
(gridcalc × 5, all rewarded 1).

Sized from the pilot: a step took 33 min on average with mini-swe-agent and 46 min with
Terminus-2 at 8 in flight, 66 min at most, so the 7200 s clock is out of reach; `formulas` is
guessed at 20–25 min (39k and 51k tokens on prg). A trial is three steps in a row, and a cell runs
its three attempts as two rounds (2 in flight, then 1).

| job script (`build/qsub/tsubame-strat-budget-gridcalc/`) | cells | in flight | expected | `h_rt` | cost |
|---|---|---|---|---|---|
| mini-swe-agent | 4 | 8, then 4 | ≈3 h | 06:00:00 | ≈0.7 pt |
| Terminus-2 | 4 | 8, then 4 | ≈4 h | 07:00:00 | ≈0.9 pt |

≈1.6 pt expected, 2.6 pt if both run to their walltime. The repo is synced; the matrix and both
job scripts were generated on the login node (cells name `openai/Qwen/Qwen3.8-27B-FP8`, 3
attempts, 2 trials per cell, `logs/` now created by the planner); no
`tsubame-strat-budget-gridcalc*` job dir exists. No new rehearsal: job 9399498 ran after the last
change to the agents, the job scripts and the chain; the only code synced since is the planner's
`logs/` directory. Known and unchanged: a sandbox that passes its memory limit loses the rest of
its trial (one of 28 pilot trials), which for a writer also removes that trial's hand-offs.

**Submitted 2026-11-15 16:34 with the user's OK ("Yes, submit them"):** job **9402173**
(mini-swe-agent, `h_rt=06:00:00`) and job **9402174** (Terminus-2, `h_rt=07:00:00`), both
`node_q=1`. Job dirs `$JOBS_DIR/tsubame-strat-budget-gridcalc__<agent>__qwen3.8-27b-fp8-rmed__<strategy>`,
stdout `build/qsub/tsubame-strat-budget-gridcalc/logs/*.o<id>`.

**Result** (2026-11-15; queued 32 min, both jobs exit 0; mini-swe-agent 17:06–19:58, 2.86 h;
Terminus-2 17:06–21:50, 4.73 h; 7.6 node-hours, ≈1.65 pt once settled, 2.6 deducted at
submission; analysis `analysis/tsubame-strat-budget-gridcalc`, 48 trials / 96 steps, 5.72M output
tokens). Servers at `reasoning_effort: medium`, thinking-budget probe passed, no step on the
clock, none unscored, no container killed, no summarisation in the 36 Terminus-2 steps.

| cell | `formulas` | `recalc` | `restructure` | hand-offs after `formulas` + after `recalc` |
|---|---|---|---|---|
| mini-swe-agent, vanilla | 2/3 | 2/3 | 1/3 | 2 + 2 |
| mini-swe-agent, plan-first | 2/3 | 1/3 | 0/3 | 2 + 1 |
| mini-swe-agent, tdd | 2/3 | 2/3 | 1/3 | 2 + 2 |
| mini-swe-agent, maintainer | 1/3 | 1/3 | 1/3 | 1 + 1 |
| Terminus-2, vanilla | 2/3 | 1/3 | 0/3 | 2 + 1 |
| Terminus-2, plan-first | 0/3 | 0/3 | 0/3 | 0 + 0 |
| Terminus-2, tdd | 3/3 | 2/3 | 0/3 | 3 + 2 |
| Terminus-2, maintainer | 1/3 | 1/3 | 1/3 | 1 + 1 |
| all | 13/24 | 10/24 | 4/24 | 13 + 10 |

- Rewards are strict, so the columns are cumulative: `recalc` passed in 10 of the 13 trials whose
  `formulas` had passed, `restructure` in 4 of those 10. By scaffold: mini-swe-agent 7/12, 6/12,
  3/12; Terminus-2 6/12, 4/12, 1/12.
- `formulas` decides the yield and is a coin flip for this model (0.54). Every `formulas` step
  ended by the agent's own choice, and 9 of the 11 failures miss one of the 52 tests, 2 miss two:
  `test_if_is_lazy_and_checks_its_arguments` five times (at least four different causes: a comparison
  inside `IF` not parsed, a range argument raising instead of giving `#VALUE!`, ...),
  `test_comparisons` three times. The instruction states each of these rules; no single wording
  is behind them.
- Later steps mostly end on the budget: `restructure` 7 of 12 with mini-swe-agent and 11 of 12
  with Terminus-2; `recalc` 5 and 6 of 12. Mean output tokens per step: mini-swe-agent 38k, 78k,
  57k; Terminus-2 62k, 127k, 114k.
- Canaries: 20 of 24 passed. The four failures are strategy cells, as in the first budgeted writer
  pass (maintainer canaries failed 3 of 6 there): Terminus-2 maintainer 0/3 and mini-swe-agent tdd
  2/3, all `test_outputs::test_function` on a step the agent finished by itself. Vanilla and
  plan-first canaries 12/12, so the harness is not in question.
- Yield: 23 agent snapshots (13 after `formulas`, 10 after `recalc`) before duplicates are
  dropped, plus the two human ones; 13 written by mini-swe-agent, 10 by Terminus-2. Per strategy
  (both scaffolds): vanilla 7, plan-first 3, tdd 9, maintainer 4. That is enough to compare
  human with agent code and the two writer scaffolds on this chain, and too few to compare
  strategies; with three attempts per cell nothing can be said about the cells themselves.

<a id="e18"></a>

## E18 · Hand-off set and successor pass on gridcalc; five chains pooled — finished

- **Status:** finished 2026-11-16
- **Host:** TSUBAME · **Configs:** `tsubame-succ-gridcalc`; hand-off set
  `tasks/derived/tsubame-strat-budget-gridcalc` · **Jobs:** 9404595 (CPU rehearsal), 9405562
  (mini-swe-agent), 9405563 (Terminus-2)
- **Dates:** prepared and submitted 2026-11-15 (one attempt, not two); ran 2026-11-15 23:35 – 11-16 04:19
- **Heading in the original notes:** Hand-off set and successor pass on gridcalc (prepared 2026-11-15,
  user OK "Yes, prepare it"; nothing submitted)

### The set and the plan

`yuka handoff compile` over the eight writer jobs and the oracle's five gridcalc trials of
rehearsal job 9399498 (copied out of that job dir, which also holds the other chains) gives
**25 tasks** in `tasks/derived/tsubame-strat-budget-gridcalc` (git-ignored, synced): 2 human and
23 agent-written, no agent snapshot a duplicate of another (the 8 skipped are the oracle's
repeats). 14 after `formulas` (two successor steps) and 11 after `recalc` (one): 39 successor
steps per scaffold and attempt. Written by mini-swe-agent 13, by Terminus-2 10; vanilla 7,
plan-first 3, tdd 9, maintainer 4. Agent-written packages are larger than the reference at the
same point: 584–932 lines against 518 after `formulas`, 862–1327 against 631 after `recalc`.

`configs/experiments/tsubame-succ-gridcalc.yaml`: both scaffolds continue all 25 as vanilla
successors under the regime of `tsubame-succ2-*`, **two attempts** (the snapshots are few and
fixed, the human baseline is two tasks, and in the pilot the same snapshot passed in one attempt
and failed in the other several times). It can show MaintGap (human against agent code), SelfBias
and the writer scaffold on a chain that is not at the ceiling; it cannot compare strategies
(3–9 snapshots each).

| job script (`build/qsub/tsubame-succ-gridcalc/`) | trials | chain steps | expected | `h_rt` | cost |
|---|---|---|---|---|---|
| mini-swe-agent | 50 + canary | 78 | ≈7 h | 10:00:00 | ≈1.5 pt |
| Terminus-2 | 50 + canary | 78 | ≈9 h | 12:00:00 | ≈1.9 pt |

≈3.4 pt expected, 4.4 pt if both run to their walltime; scaled from the pilot (24 steps in 2.2 h
and 2.83 h at 8 in flight). With one attempt (`YUKA_N_ATTEMPTS=1`, matrix and scripts to be
regenerated): ≈3.5 h and ≈4.6 h, walltimes 06:00:00 and 07:00:00, ≈1.75 pt, 2.6 at most.

The repo is synced, the set is materialised on the login node as
`build/tasks/derived-tsubame-strat-budget-gridcalc`, and the matrix and both job scripts are
generated (cells name `openai/Qwen/Qwen3.8-27B-FP8`, 2 attempts, 8 in flight); no
`tsubame-succ-gridcalc*` job dir exists. Before the GPU jobs the CPU rehearsal runs again, as
before the second successor pass: `job_rehearsal.sh` now materialises this set and part 9
(`tsubame-rehearsal-handoff-gridcalc.yaml`) runs the swap check on two of its tasks, one written
by Terminus-2 (tdd, after `formulas`) and one by mini-swe-agent (maintainer, after `recalc`).
Two submissions, each needing an OK: the rehearsal (cpu_4, ≈45 min, ≈0.01 pt), then the two
successor jobs.

### Rehearsal and submission

Rehearsal done (user OK 2026-11-15, "Yes, submit it"): job 9404595, cpu_4, 22:12:29–22:55:39
(43 min), **0 failures** in all nine parts; part 9 on the two tasks of the new set: 6 and 14
predecessor-only files, none missing, no leftovers, every step rewarded 1. The `qsub` call itself
returned "failed receiving gdi request response ... timeout" and the job showed up in `qstat`
about a minute later: after such an error, watch `qstat` before submitting again.

**Submitted 2026-11-15 23:34 with the user's OK ("Yes, one attempt"), with one attempt, not two.**
On review the second attempt bought little: the 186-task pass used one, so gridcalc joins it as a
fifth chain under one design; the pilot already holds eight first-step runs on the same two
human hand-offs (identical code, instructions and tests; 8/8 passed); and 23 snapshots leave
SelfBias and the writer-scaffold comparison underpowered at either setting. The experiment
file's default is now `n_attempts: 1` (the job script regenerates the matrix on the node from
that file, so an environment variable at plan time would not have reached the run); only that
file was copied to the cluster, the matrix and scripts were regenerated there. Jobs **9405562**
(mini-swe-agent, `h_rt=06:00:00`) and **9405563** (Terminus-2, `h_rt=07:00:00`), both `node_q=1`,
running from 23:34 and 23:35 with no queue wait. Per scaffold 25 gridcalc trials, 39 chain steps
and the canary; ≈3.5 h and ≈4.6 h expected, ≈1.75 pt, 2.6 at most. Job dirs
`$JOBS_DIR/tsubame-succ-gridcalc__<agent>__qwen3.8-27b-fp8-rmed__vanilla`, stdout
`build/qsub/tsubame-succ-gridcalc/logs/*.o<id>`. Result below. To analyse: the two job dirs,
the eight gridcalc writer jobs and the pilot's two (for the human baseline), with their
manifests and `--task-root tasks/derived/tsubame-strat-budget-gridcalc --task-root
tasks/derived/prg-gridcalc2 --task-root tasks/chains --task-root tasks/dev`; then pooled with
`tsubame-succ2-*` as the fifth chain.

### Result

**Result** (2026-11-16; both jobs exit 0; mini-swe-agent 23:35–02:46, 3.19 h; Terminus-2
23:35–04:19, 4.73 h; 7.9 node-hours, ≈1.7 pt once settled; analysis
`analysis/tsubame-succ-gridcalc`, pooled with the writer pass and the pilot: 132 trials, 226
steps). Servers at `reasoning_effort: medium`, canaries 2/2, no step on the clock, no
summarisation in the 38 Terminus-2 steps, 6.9M output tokens. Endings: mini-swe-agent 21 budget,
15 finished, 3 gave up; Terminus-2 24 budget (15 turns, 9 tokens), 13 finished. Two steps
unscored and counted as not passed: a Terminus-2 `recalc` whose sandbox passed its memory limit
(4610 MB; the trial lost its second step) and a Terminus-2 `restructure` whose verifier ran into
its 600 s limit. (Fetching the job dirs file by file stalled for hours on 2026-11-16; one tar
archive made on the login node came over in seconds.)

| 50 trials, 77 steps | all | on human code | on agent code |
|---|---|---|---|
| first step after hand-off | 32/50 | 3/4 | 29/46 |
| – `recalc` | 19/28 | 1/2 | 18/26 |
| – `restructure` | 13/22 | 2/2 | 11/20 |
| `restructure` as second step | 10/27 | 0/2 | 10/25 |

- MaintGap: with the pilot's runs on the same two human hand-offs, human code is continued
  11/12 as a first step and agent code 29/46 (Fisher, one-sided, p = 0.05; two human tasks, so
  no task-level test). This pass alone has 3/4 against 29/46 and shows nothing.
- SelfBias: none. Same scaffold 13/23, other scaffold 16/23; per snapshot the same scaffold did
  better 4 times and worse 7 times (sign test p = 0.55).
- Writer scaffold: mini-swe-agent-written 18/26, Terminus-2-written 11/20 (task-level
  permutation p = 0.37), the opposite direction from the other four chains.
- Strategies: vanilla 7/14, plan-first 6/6, tdd 11/18, maintainer 5/8 on 7, 3, 9 and 4
  snapshots: nothing to read.
- The two successors disagree on 11 of the 23 agent snapshots (both pass 9, both fail 3).
  Failures are again near misses on `restructure` (ranges that shrink or vanish on a delete in
  most of them).

<a id="e18-pooled"></a>

### Five chains pooled

**Five chains pooled** (this pass and `tsubame-succ2-*`: 211 hand-offs, 422 first steps after a
hand-off, one model on both sides):

| chain | all | human code | agent code | mini-swe-agent-written | Terminus-2-written |
|---|---|---|---|---|---|
| cronspec | 70/94 (0.74) | 3/4 | 67/90 (0.74) | 28/42 (0.67) | 39/48 (0.81) |
| gridcalc | 32/50 (0.64) | 3/4 | 29/46 (0.63) | 18/26 (0.69) | 11/20 (0.55) |
| jpatch | 81/88 (0.92) | 4/4 | 77/84 (0.92) | 40/44 (0.91) | 37/40 (0.93) |
| ratelimit | 82/100 (0.82) | 4/4 | 78/96 (0.81) | 34/48 (0.71) | 44/48 (0.92) |
| txnledger | 84/90 (0.93) | 3/4 | 81/86 (0.94) | 42/44 (0.95) | 39/42 (0.93) |
| all | 349/422 (0.83) | 17/20 (0.85) | 332/402 (0.83) | 162/204 (0.79) | 170/198 (0.86) |

- MaintGap ≈ 0: human 0.85, agent 0.83. Only gridcalc with the pilot's human runs hints at one.
- SelfBias: same scaffold 162/201 (0.81), other 170/201 (0.85). A positive SelfBias of more
  than a few points is unlikely for this model; on the two hard chains alone 45/68 against
  51/68.
- Strategies: vanilla 84/100, plan-first 83/96, tdd 86/104, maintainer 79/102. Maintainer −
  vanilla = −0.065 (task-level permutation p = 0.36; it was −0.12, p = 0.08, on four chains).
  No strategy reduces a gap that is not there.
- Writer scaffold: Terminus-2-written − mini-swe-agent-written = +0.064 (p = 0.17), carried by
  ratelimit (the `hardening` wording issue) and cronspec, reversed on gridcalc.

Reading for the project: with Qwen3.8-27B writing and continuing, H2 (SelfBias) and H3
(strategies) find nothing at this scale, on easy and on hard chains alike, and H4 has not been
tested at all. "Self" and "other" here differ only in the scaffold around the same model; the
headline metric is defined across agents *and models*, and the model factor is the one the
matrix lacks. More chains or steps with this one model will not change that.

<a id="e19"></a>

## E19 · txnledger `audit`, a harder final step: calibration on prg — finished

- **Status:** finished 2026-11-16: the step is too easy; it stays in the repo and "should not be run as
  matrix data in this form"
- **Host:** prg · **Configs:** `prg-txn-audit-oracle`, `prg-txn-audit-succ`, `prg-txn-audit-human`
  (`scripts/prg/txn_audit.sh`); hand-off set `tasks/derived/tsubame-strat-budget-txn-audit` · **Jobs:**
  –
- **Dates:** drafted 2026-11-15; ran 2026-11-15 23:21 – 11-16 03:49
- **Heading in the original notes:** Harder final steps on existing chains: txnledger `audit` (drafted
  2026-11-15, calibration on prg, no points)

Why (user steer 2026-11-15, "why not also harder tasks?"): the four older chains are at the
ceiling for the 27B successor (0.83–0.93 on the first step after a hand-off), so their 186
hand-offs do not separate writers, and gridcalc's difficulty sits in its *first* step (writers
pass `formulas` 13/24), which halves the yield and leaves 3–9 snapshots per strategy. The
cheaper lever is a hard step *after* the steps writers already pass: the budgeted writer pass
(jobs 9365421, 9365422) stores the final workspace of every trial, and 66 trials passed their
whole chain (cronspec 14, jpatch 19, ratelimit 16, txnledger 17; 33 per scaffold, 1–3 per writer
cell and chain). `yuka handoff compile --boundary 3` turns those into hand-offs for an appended
step with no new writer run, and nothing about the first three steps changes.

Found on the way: in 4 of the 24 txnledger writer trials the workspace download of the last step
failed on the cluster (`tar: ./.git/...: Cannot savedir: Not a directory`, manifest status
`failed`, an empty `artifacts/workspace`; Harbor treats the download as best-effort and the step
keeps its reward). Two of them had passed the chain, so 64 final workspaces are usable, 15 for
txnledger. No other chain and no gridcalc trial is affected, and no existing hand-off set holds
an empty snapshot (checked all four sets). The compiler emitted a task with an empty workspace
for such a trial; it now skips them (`tests/test_pipeline.py`).

**The step.** `tasks/chains/txnledger/steps/audit` (instruction 56 lines, 36 hidden tests,
reference 257 → 370 lines): (A) `void(txn_id)` cancels a transaction by a reversal entry, a
transfer as a whole and atomically, with `is_voided` and `history(active_only=True)`; (B)
`close_account`, after which `record`, `transfer` and `void` must refuse to add an entry; (C)
both carried through `save`/`load` in the version-1 format, files without the new keys still
loading, inconsistent links rejected. It is a cross-cutting change, as `restructure` is for
gridcalc: one rule at every place an entry is added. Chain checks pass (reference 87/87, the
`persistence` reference 0/36 on the new suite), suite 64 passed, and a re-analysis of two older
writer jobs with the four-step chain gave identical values in all 78 rows.

**Calibration on prg** (started 2026-11-15 23:21, `scripts/prg/txn_audit.sh`, runner log
`logs/txn_audit.out`): hand-off set `tasks/derived/tsubame-strat-budget-txn-audit`, 16 tasks, one
successor step each: the reference after `persistence` and 15 agent snapshots written on TSUBAME
(9 by mini-swe-agent, 6 by Terminus-2; vanilla 5, plan-first 5, tdd 1, maintainer 4; 417–690
lines against the reference's 264 at that point). Oracle in the container: 1, 1, 1, 1. Both scaffolds continue
all 16 once (`prg-txn-audit-succ.yaml`) and the human hand-off four more times
(`prg-txn-audit-human.yaml`): 30 runs on agent code, 10 on human code. Analysis in
`analysis/prg-txn-audit`. It can show whether the step is off the ceiling and the floor on human
and on agent code; it cannot give the TSUBAME rate (65,536-token context, no thinking cap).

**Result (prg, 2026-11-15 23:21 – 11-16 03:49, all cells rc 0, canaries 10/10, no step on the
clock, none unscored): the step is too easy.** A prg result, but one that prg's limits can only
have made harder.

| successor | on human code | on agent code |
|---|---|---|
| mini-swe-agent | 5/5 | 15/15 |
| Terminus-2 | 3/5 | 9/15 |
| both | 8/10 | 24/30 |

- All 8 failures are Terminus-2's, and all 8 fail the same single test,
  `test_malformed_links_raise_format_error[reverses-self]` (a file in which an entry reverses
  itself; one of them also broke an older `not json` test). Without that one case the step is
  39/40 on a 27B that prg cuts off at 65,536 tokens. The case splits by successor scaffold (0 of
  20 against 8 of 20), not by whose code is continued: it measures a reading of "another
  transaction", not maintainability.
- No difference between human and agent code (0.80 and 0.80), none by writer scaffold that is
  not the same single test.
- The step is small for this model: mini-swe-agent 25k output tokens and 7 min per step on
  average (16 finished, 4 ended on prg's context limit, all 20 passed), Terminus-2 59k tokens
  and 18 min (18 finished, 2 on 60 turns).

Reading: the mechanism works (hand-offs from stored final workspaces, 40 successor steps, clean),
the step does not. A rule that must hold in four places of a 400–700-line package is not hard
for the 27B, whoever wrote the package. What has been hard for it so far is of another kind:
`restructure` in gridcalc (reference rewriting across the whole formula machinery, 0.41) and
cronspec's later steps (0.75), both with real algorithmic depth and enough volume to reach the
step budget. An appended step has to be of that kind; adding rules to a shallow domain is not
enough. `audit` stays in the repo as drafted but is not calibrated, not synced to the cluster,
and should not be run as matrix data in this form.

Not on the cluster: the four-step txnledger is not synced to TSUBAME, on purpose, until the step
is calibrated (the rehearsal's oracle part reads `build/tasks/chains` whole). If it lands in
range, the same kind of step is to be written for jpatch, ratelimit and cronspec.

> *Clean-up note, 2026-11-24:* the four-step txnledger was synced to the cluster on 2026-11-23 for the
> two-model matrix ([E44](04-strategies-models-quoted-protocol.md#e44)), which runs `audit` as the
> fourth step of the chain and shows it in a table of its own, marked as description
> ([E46](04-strategies-models-quoted-protocol.md#e46)). Probe checks for the step:
> [E46](04-strategies-models-quoted-protocol.md#e46).

> *Clean-up note, 2026-11-24 (correction):* the sentence "should not be run as matrix data in this
> form" was not revised when the matrix runs were prepared. Both matrix runs
> ([E42](04-strategies-models-quoted-protocol.md#e42) on prg,
> [E44](04-strategies-models-quoted-protocol.md#e44) on TSUBAME) run `audit` as the fourth step of
> txnledger. It is not matrix data in the sense meant here: the statements fixed before those runs
> read txnledger at `persistence`, its third step, and `audit` runs after that step, so it cannot
> change them. Its results are reported in a table of their own as description. The finding that
> the step is too easy stands ([E46](04-strategies-models-quoted-protocol.md#e46) shows the same
> on the probe layer). The cost is one more step per txnledger chain (64 on TSUBAME).

<a id="e20"></a>

## E20 · Second model pilot: Qwen3.6-35B-A3B (`tsubame-model2-pilot`) — finished

- **Status:** finished 2026-11-17
- **Host:** TSUBAME (node_h) · **Configs:** `tsubame-model2-pilot` · **Jobs:** 9413725
- **Dates:** prepared and submitted 2026-11-16 12:45; ran 2026-11-17 03:32–04:31
- **Heading in the original notes:** Second model: Qwen3.6-35B-A3B pilot (prepared 2026-11-16, user OK
  "Yes, prepare it"; nothing submitted)

### Why this model

Why: five chains pooled show no MaintGap, no SelfBias and no strategy effect with Qwen3.8-27B on
both sides, and "self" and "other" there differ only in the scaffold. The metric is defined across
agents and models; the model factor, and with it H4, is untested. The user is open to smaller
models (2026-11-15). Candidates looked at: Qwen3.8 has nothing below 27B; Qwen3.5-9B (staged)
passed a first chain step sometimes and a later one never as a writer in October and is a
generation older; Devstral Small 2 (24B) is another family at a similar size; Qwen3.6-35B-A3B
(April 2026, Apache-2.0, 35B total / 3B active MoE) is the 27B's predecessor in the same family
and the closest fit.

Checked on its model card and repo: BF16 only, 26 shards, **71.9 GB**, no official FP8, not gated;
vLLM ≥ 0.19 (staged SIF: 0.32), `--reasoning-parser qwen3`, `--tool-call-parser qwen3_coder` (the
serving profile's defaults); thinking on by default, switchable with `enable_thinking`, **no
`reasoning_effort`** in the template. Consequences, all in `configs/tsubame/models/qwen3.6-35b-a3b.env`:

- The weights do not fit the home quota (55 GB free): `job_harbor.sh` downloads them to node-local
  `$T4TMPDIR` at job start, the Flash-Next mechanism (≈3 min at the rate seen before).
- One H100 leaves ≈17 GiB for the KV cache next to the weights (the 27B used ≈47 GB at 8–13 running
  requests), so the model is served on two: `node_h=1`, `VLLM_TP=2`, twice node_q's rate.
- Regime: thinking at the template's default (the counterpart of the 27B's neutral `medium`),
  `thinking_token_budget: 8192` per request as before; the readiness probe checks that the server
  enforces it for this model and fails the job otherwise. Budgets unchanged.

### Design

`configs/experiments/tsubame-model2-pilot.yaml`, both scaffolds, vanilla, one attempt, one
allocation (two cells against one server, 16 trials in flight):

| part | tasks | steps per scaffold | shows |
|---|---|---|---|
| canary | hello-yuka | – | the harness works with this model |
| successor | ten hand-offs after the first step, two per chain: the human one and one written by mini-swe-agent (vanilla) | 20 | floor, range or ceiling on human and on 27B-written code; the 27B passed 26 of 40 steps on exactly these tasks |
| writer | jpatch and txnledger from scratch | 6 | whether it yields hand-offs at all |

It is one attempt on a handful of tasks and settles only whether the model is usable and roughly
where it lands. Guess, since the model has never run here: ≈1.5 h, `h_rt=03:00:00`, ≈0.7 pt, 1.2 pt
at most. The two new files were copied to the cluster (no full sync: the cluster keeps the
three-step txnledger); matrix and job script are generated in `build/qsub/tsubame-model2-pilot/`
(`node_h=1`, cells name `openai/Qwen/Qwen3.6-35B-A3B`); no `tsubame-model2-pilot*` job dir exists.
No CPU rehearsal: tasks, harness and job scripts are those of rehearsal 9404595. One submission,
needing an OK that also covers the download of `Qwen/Qwen3.6-35B-A3B` (71.9 GB,
huggingface.co) to node-local scratch.

### Submission

**Submitted 2026-11-16 12:45 with the user's OK ("Yes, submit it"):** job **9413725**, `node_h=1`,
`h_rt=03:00:00`. Job dirs `$JOBS_DIR/tsubame-model2-pilot__<agent>__qwen3.6-35b-a3b__vanilla`, stdout
`build/qsub/tsubame-model2-pilot/logs/*.o9413725`. First to read: the download
time and size, the two GPUs in `nvidia-smi`, "server ready", the thinking-budget probe; then
"How steps ended" and the ten hand-offs against the 27B's 26/40.

### Result

**Result (job 9413725, ran 2026-11-17 03:32–04:31 after 14.8 h in the queue; exit 0, 59 min).**
Start-up as planned: two H100, weights fetched to node-local scratch in 51 s (67 GB), server ready
after 4.3 min, the thinking-budget probe passed, both canaries 1, both cells rc 0, 13 of 13 trials
each, no clock endings (28 steps finished, 12 ended on the token or call budget). Analysis
`analysis/tsubame-model2-pilot`.

Steps passed on the ten hand-offs after the first step (two steps each, both scaffolds; the 27B's
runs are those of `tsubame-succ2` and `tsubame-succ-gridcalc`, the 9B's are the prg pilot, [E22](#e22)):

| chain | Qwen3.8-27B | Qwen3.6-35B-A3B | Qwen3.5-9B (prg) |
|---|---|---|---|
| cronspec | 5/8 | 1/8 | 0/8 |
| gridcalc | 2/8 | 0/8 | 0/8 |
| jpatch | 6/8 | 2/8 | 0/8 |
| ratelimit | 7/8 | 5/8 | 3/8 |
| txnledger | 6/8 | 5/8 | 0/8 |
| all | 26/40 | 13/40 | 3/40 |

- By scaffold: mini-swe-agent 6/20, Terminus-2 7/20. By inherited code: human 7/20, 27B-written
  6/20. First step after the hand-off 9/20, second 4/20.
- Many misses are near misses: 12 of the 27 failed steps are within three hidden tests of passing
  (e.g. cronspec `schedule` 48–49 of 50, jpatch `diff` 38–40 of 41, ratelimit `hardening` 38–39 of
  40); mean fraction of the step's new tests passed 0.73 (27B 0.98, 9B 0.53).
- As a writer (one run per scaffold): txnledger 3 of 3 steps with mini-swe-agent and 2 of 3 with
  Terminus-2; jpatch first step 31 of 32 (mini-swe-agent, failed) and passed (Terminus-2), later
  steps failed. It yields hand-offs on txnledger, on jpatch only sometimes.
- Run level, same tasks, one attempt for this model: 27B against 35B-A3B Fisher p = 0.007,
  35B-A3B against 9B p = 0.010. A screen, not a test: runs share hand-offs.

**Reading.** The model is usable and lands in range: below the 27B on every chain, above the 9B,
off the floor on ratelimit and txnledger and at or near it on cronspec, gridcalc and jpatch. So
the three models are ordered 27B > 35B-A3B > 9B as maintainers on these tasks, and the chains on
which a weaker model both writes passing first steps and passes steps after a hand-off are the
same two as for the 9B (ratelimit, txnledger). It does not separate human from 27B-written code
(7/20 against 6/20), as no model has so far.

**Cost.** The ledger shows 1.20 pt deducted at submission and balance 137.57; by the charging rule
the job should settle near 0.50 pt (59 min, `h_rt` 3 h, assuming node_h's factor is 0.5), not
booked yet at 04:50.

If it lands in range, the plan would be a writer pass with this model and successor passes in
both directions (each model on its own and on the other's code), which is what SelfBias and H4
need; sized only after the pilot.

> *Clean-up note, 2026-11-24:* while this job was queued the scheduler stopped answering (2026-11-16
> 17:29) and the queue watcher wrongly reported the job as finished; that record is now in the cluster
> guide under [Scheduler incidents](../tsubame.md#scheduler-incidents).

<a id="e21"></a>

## E21 · jpatch `sequences`, a harder final step: calibration on prg — finished

- **Status:** finished 2026-11-16 (repeats: [E23](#e23))
- **Host:** prg · **Configs:** `prg-jpatch-seq-oracle`, `prg-jpatch-seq-succ`, `prg-jpatch-seq-human`
  (`scripts/prg/jpatch_seq.sh`); hand-off set `tasks/derived/tsubame-strat-budget-jpatch-seq` ·
  **Jobs:** –
- **Dates:** drafted 2026-11-16; ran 2026-11-16 15:42–20:54
- **Heading in the original notes:** Harder final steps, second try: jpatch `sequences` (drafted
  2026-11-16, calibration on prg, no points)

### Why now

Why now: job 9413725 (the second-model pilot) sat in the `node_h` queue from 12:45 and prg was
idle until 15:30, against the standing rule to use prg while TSUBAME waits (the user asked
"What about PRG?"). The work that prg can do with its one model is the other open axis, the
harder task, and `audit` had shown what kind it has to be: an algorithm with volume, not a rule.

### The step, the checks and the hand-off set

**The step.** `tasks/chains/jpatch/steps/sequences` (instruction 72 lines, 55 hidden tests,
reference 434 → 567 lines, new module `jpatch/sequence.py`). Both parts keep their default mode
byte-identical, because the earlier suites are re-run:

- A. `make_patch(src, dst, arrays="lcs")`: two arrays are aligned by a longest common
  subsequence under `json_equal`; the pairs cut them into gaps. Operations come in three phases:
  removes for gaps of unequal length (highest index first, indices of `src`), pairwise recursion
  into gaps of equal length (indices as they are after the removes), adds for gaps of unequal
  length (indices of `dst`).
- B. `merge(base, ours, theirs, arrays="diff3")`: all three arrays are merged as sequences. Base
  elements paired in both LCSs are stable; each gap between them is taken from the side that
  changed it, merged element by element by the general rules when the three runs have the same
  length, and otherwise recorded as one conflict whose path uses the base index.

It is the jpatch analogue of gridcalc's `restructure` (indices that shift under insertion and
removal, threaded through someone else's recursion), the step the 27B passes least often.

**Checks before any model run.** Reference 104/104 over the four suites; the `merge` reference
0/55 on the new suite; chain checks in `tests/` pass. The instruction allows any LCS where
several exist, so no expected output may depend on the choice: the suite was run 100 times
against the reference with every LCS tie broken at random, all 55 passing each time (the check
caught one case that did depend on it, since replaced, and two expectations of mine that
contradicted the stated rules, since corrected). The 20 hand-offs each pass the three earlier
suites (49 tests) locally. Oracle in the container on prg: 1, 1, 1, 1. Images on prg unchanged.

**Hand-off set.** `tasks/derived/tsubame-strat-budget-jpatch-seq`, 20 tasks after `merge`, one
successor step each: the reference and 19 agent snapshots from the budgeted writer pass on
TSUBAME (jobs 9365421, 9365422; 10 by mini-swe-agent, 9 by Terminus-2; vanilla 4, plan-first 4,
tdd 6, maintainer 5; 560–991 lines against the reference's 434). Compiled with `--boundary 3`
and a chains directory holding only jpatch, so that txnledger's uncalibrated `audit` is left out.

### Calibration on prg

**Calibration on prg** (started 2026-11-16 15:42, `scripts/prg/jpatch_seq.sh`, runner log
`logs/jpatch_seq.out`; configs `prg-jpatch-seq-{oracle,succ,human}.yaml`): both scaffolds
continue all 20 once and the human hand-off four more times: 38 runs on agent code, 10 on human
code, budgets as in the `audit` calibration. Analysis to `analysis/prg-jpatch-seq`. What it can
show is whether the step is off the ceiling and the floor, on human and on agent code, and how
steps end; mini-swe-agent hit prg's 65,536-token context on jpatch before (6 steps of the prg
matrix), so prg can only understate the TSUBAME rate. Early reading at
16:16: the first six `sequences` steps (mini-swe-agent, the reference code and five agent-written
packages) all passed with 104/104 tests, about ten minutes each. Six of forty-eight runs, one
scaffold, but it points to "too easy" again.

Interim, 17:27 (mini-swe-agent cell finished, 1 h 44 min, rc 0; Terminus-2 cell running): **17 of
20, human 1/1, agent 16/19.** Near the ceiling for this scaffold, as `audit` was. The three
failures are not one wording test this time: each misses 4 to 10 of the 55 new tests in one
part (two in the LCS patch's phases and indices, one in the gap merge), with every earlier suite
still passing. All three are on the three packages mini-swe-agent wrote with the `tdd` strategy
(3 of 3 failed, 0 of 16 on the other packages; by Fisher's exact test p ≈ 0.001, but it is one
cell, three packages and a comparison chosen after seeing the data). Whether the Terminus-2
successor fails on the same three is the first thing to read when its cell ends.

### Result

**Result** (finished 20:54, 5 h 12 min in all, every cell rc 0; `analysis/prg-jpatch-seq`, copied
to the local checkout). Steps passed, one run per hand-off plus four more on the human one:

| successor | human code | agent code | all |
|---|---|---|---|
| mini-swe-agent | 5/5 | 16/19 | 21/24 |
| Terminus-2 | 2/5 | 15/19 | 17/24 |
| both | 7/10 | 31/38 | 38/48 |

- **Off the ceiling, mostly through Terminus-2.** 38 of 48 (0.79) against 39 of 40 for `audit`.
  The failures are algorithm misses, not one wording test: 2 to 10 of the 104 tests in nine
  trials, and one trial that ran out of calls (`MaxTurnsReached`, 74/104). The commonest miss
  (4 trials, both scaffolds) is the LCS patch with several uneven gaps: the exact cases
  `remove-several-highest-first` and `uneven-gaps` fail together with the round-trip property,
  so the patch is wrong, not merely ordered differently from the instruction. Second (3 trials)
  is diff3 on an array inside an array. Three Terminus-2 trials also broke earlier behaviour
  (`invert_patch`, default-mode `merge`).
- **The `tdd` observation did not hold.** Terminus-2 passed all three packages that
  mini-swe-agent had failed (104/104 each), and its own four failures on agent code are on
  other packages (both mswea-vanilla ones, one Terminus-2 plan-first, one Terminus-2 vanilla).
  No package failed with both successors. With one run per hand-off and successor, a failure
  cannot be told from run-to-run noise, and the noise is large: the same human code gave
  Terminus-2 two passes and three failures.
- **No MaintGap, again.** Human code 7/10, agent code 31/38 (Fisher p = 0.41); for Terminus-2
  alone human code is the worse (2/5 against 15/19, p = 0.13). By writer strategy on agent
  code, both successors pooled: vanilla 5/8, plan-first 7/8, tdd 9/12, maintainer 10/10
  (vanilla against maintainer p = 0.07, chosen after seeing the data, five packages each).
- **How steps ended.** No clock endings. mini-swe-agent hit prg's 65,536-token context in 14
  of 24 steps (`BadRequestError`) and still passed 13 of them, so the limit cost at most one
  step; TSUBAME's 131,072 would remove it. Terminus-2 needed 14 hidden length-retries in 12
  steps and one step ended on the call limit.

Reading: `sequences` is the first appended step that leaves room below the ceiling for the 27B
(0.71 with Terminus-2, 0.88 with mini-swe-agent), and it is the hardest step jpatch has. It
does not yet separate predecessors: what it shows is successor variance on a hard step. Using
it for a hand-off comparison needs repeats per hand-off (three attempts would be 114 agent-code
runs for the two scaffolds), which prg can do without points in about a day, or TSUBAME after
the four-step jpatch is synced there.

Not on the cluster: the four-step jpatch is not synced to TSUBAME either, for the same reason as
txnledger. The pilot job 9413725 reads the three-step jpatch that is on the cluster.

> *Clean-up note, 2026-11-24:* the repeats that followed are [E23](#e23); the run with the earlier
> requests quoted is [E35](04-strategies-models-quoted-protocol.md#e35); the four-step jpatch was synced
> to the cluster on 2026-11-23 ([E44](04-strategies-models-quoted-protocol.md#e44)).

<a id="e22"></a>

## E22 · Qwen3.5-9B as maintainer on prg — finished

- **Status:** finished 2026-11-17
- **Host:** prg · **Configs:** `prg-model9b-smoke`, `prg-model9b-pilot` (`scripts/prg/model9b.sh`) ·
  **Jobs:** –
- **Dates:** prepared 2026-11-16; ran 2026-11-16 21:01 – 11-17 00:49
- **Heading in the original notes:** A weaker maintainer on prg: Qwen3.5-9B (prepared 2026-11-16, user
  OK "Yes, download it"; no points)

Why: if `sequences` is at the ceiling too, two hand-written harder steps have failed to get the
27B off it. A weaker successor makes the existing hand-offs informative without new tasks, and
it is the cell H4 asks for (small maintainer, large writer). It also does not depend on the
`node_h` queue. Qwen3.8 has nothing below 27B; `Qwen/Qwen3.5-9B` (checked on its Hugging Face
repo and card 2026-11-16: Apache-2.0, not gated, BF16, 19.31 GB in four shards, native context
262,144, thinking on or off only, `qwen3` reasoning parser, `qwen3_coder` tool parser) fits
prg's 32 GB unquantised. It is an older generation and may sit near the floor; the card asks for
SGLang main, prg has 0.5.20, so whether it loads is the first thing the run shows.

- **Download** (approved): `hf download Qwen/Qwen3.5-9B --local-dir /home/xie/models/Qwen3.5-9B`
  on prg, log `logs/hf_qwen3.5-9b.out`. The default Xet transfer client stalled after the small
  files ("connection struggling" in its log, no bytes for four minutes); restarted with
  `HF_HUB_DISABLE_XET=1`, plain HTTPS runs at about 11 MB/s. Started 16:22, restarted 16:25.
  Finished in 28 min: four shards, 19 GB.
- **Server**: `configs/serving/prg-rtx5090-sglang-qwen3.5-9b.yaml`, the 27B profile's flags on
  port 30003 with a 131,072-token context. Only one of the two servers fits the GPU; the run
  script stops Yuka's 27B server, and starts it again when it ends, however it ends.
- **Not the TSUBAME regime**: no thinking cap (SGLang 0.5.20 has no `thinking_token_budget`, the
  template no `reasoning_effort`), thinking at its default below the 16,384 reply cap. The model
  ships no `generation_config.json`, so the configs send the 27B's sampling defaults (top_p
  0.95, top_k 20) with each request. Step budgets as on TSUBAME: 150,000 output tokens, 60 calls.
- **Run** (`scripts/prg/model9b.sh`, queued 16:28 behind the calibration, log
  `logs/model9b.out`, done marker `build/model9b.done`): canary first
  (`prg-model9b-smoke.yaml`, hello-yuka with both scaffolds); for a scaffold whose canary scores
  1, the ten hand-offs of the TSUBAME second-model pilot (`prg-model9b-pilot.yaml`: per chain the
  human hand-off after the first step and one written by mini-swe-agent with the 27B), 20 steps
  per scaffold. The 27B passed 26 of 40 steps on these tasks on TSUBAME, and job 9413725 runs
  Qwen3.6-35B-A3B on them, so three models can be read on the same tasks. Analysis to
  `analysis/prg-model9b-pilot`.

What it can show: whether the 9B works with each scaffold at all, and where it lands between
floor and the 27B. What it cannot: a Maint matrix (ten tasks, one attempt), or a like-for-like
comparison with TSUBAME numbers (different server, no thinking cap). If it lands in range, the
next step is the full hand-off sets on prg with this successor, which is hours of free GPU time
and needs no points.

> *Clean-up note, 2026-11-24:* a "**Result pending.**" marker stood here; the result is recorded further
> down in this section.

False start, 20:55: the runner stopped at its own weights check before touching the server
("weights incomplete", although no shard was missing). The check treated any `*.incomplete` file
in the download cache as an unfinished download, and the first, stalled Xet attempt had left four
behind. The four shards match the SHA-256 that `hf download` recorded for them; the check now
compares those hashes and ignores leftovers. Restarted 21:01. SGLang 0.5.20 loads the model
(`Qwen3_5ForConditionalGeneration`, 17.6 GB, KV cache for 286k tokens), which was the first open
question.

Interim, 22:59 (mini-swe-agent cell finished, 1 h 54 min, rc 0; canary 1; Terminus-2 canary 1 and
its cell running): **2 of 20 steps passed** with the strict reward, both of them ratelimit
`keyed`; the 27B passed 26 of 40 on these tasks on TSUBAME with the two scaffolds together. The
failures are near misses rather than nothing: 35 to 47 tests of 39 to 59 pass on most steps
(gridcalc `restructure` 54/97). One trial has no score at all: on the human cronspec hand-off the
solution was slow enough for the hidden tests to hit the 600 s verifier limit
(`VerifierTimeoutError`), which ends the trial without a reward and without running `zones`
(the known gap: it should count as 0). Three steps ended with a non-zero agent exit and were
scored. So with mini-swe-agent the 9B is close to the floor of the strict reward on these chains.

**Result** (finished 2026-11-17 00:49; `analysis/prg-model9b-pilot`, copied to the local
checkout; both cells rc 0, both canaries 1). Steps passed with the strict reward:

| successor | human code | 27B-written code | all |
|---|---|---|---|
| mini-swe-agent | 1/10 | 1/10 | 2/20 |
| Terminus-2 | 1/10 | 0/10 | 1/20 |
| both | 2/20 | 1/20 | 3/40 |

The 27B passed 26 of 40 on the same tasks on TSUBAME. All three passes are ratelimit `keyed`
(3 of its 4 runs); on the first step after the hand-off the 9B passed 3 of 20. It is at the
floor of the strict reward on four of the five chains, with either scaffold and on human code
as much as on agent code, so as a maintainer it cannot separate predecessors by passes. It is
not far off: most failed steps pass the bulk of their tests (mean fraction of the new suite's
tests 0.48 to 0.62 per cell). Seventeen of the 39 scored steps ended on the token or call budget
(the 27B: rarely), and two had no score from Harbor because the hidden tests ran into the
verifier's time limit (now scored 0, see [E24](03-writer-size-and-quality-measures.md#e24)). Where the
9B is still useful is as
a **writer**: whether code it wrote, when it does pass a first step, is harder for the 27B to
continue. That is [E24](03-writer-size-and-quality-measures.md#e24).

<a id="e23"></a>

## E23 · jpatch `sequences` repeats on prg (`prg-jpatch-seq-rep`) — finished

- **Status:** finished 2026-11-18
- **Host:** prg · **Configs:** `prg-jpatch-seq-rep` (`scripts/prg/jpatch_seq_rep.sh`) · **Jobs:** –
- **Dates:** approved and queued 2026-11-16 23:13; ran 2026-11-18 04:03–18:24
- **Heading in the original notes:** Harder final steps, second try: jpatch `sequences` (drafted
  2026-11-16, calibration on prg, no points), paragraphs "Repeats" and "Result of the repeats"

The step, its hand-off set and the calibration these repeats extend: [E21](#e21). The same hand-offs
with the earlier requests quoted: [E35](04-strategies-models-quoted-protocol.md#e35).

**Repeats** (user OK 2026-11-16 "Yes, run repeats"; no points). `configs/experiments/prg-jpatch-seq-rep.yaml`
runs every one of the 20 hand-offs three more times with both scaffolds (120 runs; same server,
model, effort and budgets, no canary), so that each agent-written hand-off has four runs per
successor and the human one eight. `scripts/prg/jpatch_seq_rep.sh` was queued at 23:13 behind
the 9B run (it waits for `scripts/prg/model9b.sh` to end, makes sure the 27B server is the one
that is up, and refuses to run against any other model); log `logs/jpatch_seq_rep.out`, done
marker `build/jpatch_seq_rep.done`, analysis pooled with the calibration's runs in
`analysis/prg-jpatch-seq-rep`. Expected about 13 hours from the calibration's rates. What it can
show: per hand-off pass rates, and so whether any package is harder to continue than the human
one or than the others, beyond run-to-run noise.

**Result of the repeats** (prg, 2026-11-18 04:03–18:24, 120 runs; pooled with the calibration:
168 hand-off runs). As in the calibration, mini-swe-agent ended 25 of its 60 new steps on an
exception (prg's context limit) and Terminus-2 4 of 60 on the token budget; no clock endings.

| successor | passed | per hand-off (20) | are hand-offs different? (permutation of outcomes over hand-offs, statistic: variance of the rates) |
|---|---|---|---|
| mini-swe-agent | 75/84 | 4/4 ten times, 3/4 nine times, human 8/8 | p = 0.83 |
| Terminus-2 | 63/84 | 4/4 nine times, 3/4 six, 2/4 one, 1/4 two, 0/4 one, human 5/8 | p = 0.005 |

- **With mini-swe-agent the step is at the ceiling again** (0.89), and no hand-off stands out.
- **With Terminus-2 hand-offs differ beyond run-to-run noise.** Three agent-written code bases
  account for it: `e6058e2c` 0/4, `061275a3` 1/4, `7dd2bb18` 1/4.
- **The two successors do not agree on which code is hard** (correlation of the per-hand-off
  rates 0.02 over 20 hand-offs). The same three code bases give mini-swe-agent 3/4, 4/4 and 3/4.
  So this is not a property of the code that any maintainer meets.
- **What the Terminus-2 failures are.** 10 of its 21 failures break the same earlier behaviour:
  the hidden tests of `invert_patch` (`test_invert_exact_output`,
  `test_invert_move_onto_existing_member_and_root`) fail, and in 7 of the 10 they are the only
  failures. mini-swe-agent never broke them (0 of 84). In the stored end states Terminus-2 had
  rewritten the whole file that holds both the diff function and `invert_patch`. All 10
  regressions fall on 5 of the 16 code bases that keep the two in one file and none on the 4
  that keep `invert_patch` in a file of its own (10/68 against 0/16 runs, Fisher p = 0.20, so
  the placement alone is not shown to matter).
- **Human code is not easier to continue.** Human 13/16, agent-written 125/152. By the strategy
  that wrote the code, both successors pooled: vanilla 20/32, maintainer 35/40, tdd 42/48,
  plan-first 28/32. Vanilla-written against the other agent-written code bases, permutation
  over hand-offs: 0.62 against 0.88, p = 0.014. This comparison was chosen after seeing the data
  (it was 5/8 against 10/10 in the calibration) and rests on four vanilla code bases.

Reading: with repeats, a hard appended step does separate inherited code bases, but only for one
scaffold, and what separates them is a regression that scaffold causes by rewriting a file whole.
It is an interaction of scaffold and inherited code, not a ranking of the code. For measuring
the quality of the code this adds little beyond what the probe suites show directly; it does
show a concrete way one scaffold damages working code that the other does not.
