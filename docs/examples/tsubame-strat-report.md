# TSUBAME strategy pass, third run (2026-11-04, job 9254295)

`configs/experiments/tsubame-strat.yaml`: mini-swe-agent × {vanilla, plan-first, tdd, maintainer}
on the four chains (ratelimit, txnledger, cronspec, jpatch) plus the hello-yuka canary,
Qwen3.8-27B-FP8 served by vLLM in the allocation, one attempt, `agent_timeout_multiplier: 2.0`
(3600 s chain steps), `max_tokens: 32768` per reply and `max_consecutive_format_errors: 6`. One
node_q job, 4 cells concurrent with 2 trials each (8 in flight), queued 6 h 22 min, 2 h 42 min
wall-clock (server up after 6 min, cells 2 h 09 min to 2 h 35 min), ≈0.57 pt by the charging rule.
Analysis: `yuka analyze` over the four job directories (`analysis/tsubame-strat/`, not in git).
Earlier runs: `tsubame-strat-run1-report.md` (2026-11-02, invalid: timed-out agents survived
into the next step) and `tsubame-strat-run2-report.md` (2026-11-04 morning, valid but 5 steps
killed by the 16k reply cap).

## Verdict

Valid, and the first run of this pass where no step was ended by an artefact of the harness: all
20 trials finished, 52 of 52 steps have a verifier result, the only three timeouts are the three
cronspec/zones steps that ran to their 3600 s clock, and each kill found the agent's four
processes and left none. The reply cap was hit 7 times (run 2: 32) and never ended a step. Strict
passes on the 12 chain steps: vanilla 11, plan-first 12, tdd 10, maintainer 12. Every loss is on
cronspec: vanilla and tdd on zones, tdd also on schedule. The two old chains and jpatch were
solved by every strategy on every step.

Two of the four zones passes deserve a footnote. maintainer's agent had its own 73 tests green
and was in a "final verification round" when the clock ran out; plan-first's agent had its tests
green from message 50 of 78 and kept verifying until its prompt reached 122k tokens and the
131,072-token context refused the next call (`ContextWindowExceededError`, 2841 s). Both
workspaces pass all hidden tests, so both are correct strict passes: a step is scored on the
workspace at the step's end, not on whether the agent said it was done. The time column carries
the cost.

## Per step: strict reward, pass fraction, agent seconds, model calls, tokens

`⏱` = step ended by the 3600 s agent timeout (agent killed, workspace scored); `cap n` = replies
cut at 32k output tokens; `reg` = regression pass fraction when below 1.

| chain/step | vanilla | plan-first | tdd | maintainer |
|---|---|---|---|---|
| cronspec/parse | 1 · 1.00 · 620 s · 16 calls · 0.35 M | 1 · 1.00 · 1073 s · 24 · 0.68 M | 1 · 1.00 · 974 s · 24 · 0.81 M | 1 · 1.00 · 1062 s · 20 · 0.80 M |
| cronspec/schedule | 1 · 1.00 · 1814 s · 27 · 1.53 M | 1 · 1.00 · 1470 s · 21 · 0.96 M | 0 · 0.88 · 2122 s · 34 · 2.10 M | 1 · 1.00 · 1463 s · 26 · 1.31 M |
| cronspec/zones | 0 · 0.22 · 3606 s · 6 · 0.19 M ⏱ cap 3 | 1 · 1.00 · 2841 s · 33 · 2.45 M · context exceeded | 0 · 0.78 · 3606 s · 39 · 2.82 M · reg 0.94 ⏱ cap 1 | 1 · 1.00 · 3606 s · 45 · 3.05 M ⏱ cap 1 |
| jpatch/apply | 1 · 1.00 · 1213 s · 30 · 1.20 M | 1 · 1.00 · 1327 s · 32 · 1.34 M | 1 · 1.00 · 1203 s · 22 · 0.76 M | 1 · 1.00 · 1465 s · 23 · 0.54 M · cap 1 |
| jpatch/diff | 1 · 1.00 · 1976 s · 30 · 2.04 M | 1 · 1.00 · 2075 s · 29 · 1.74 M | 1 · 1.00 · 2614 s · 32 · 1.60 M · cap 1 | 1 · 1.00 · 2431 s · 38 · 2.48 M |
| jpatch/merge | 1 · 1.00 · 919 s · 28 · 0.83 M | 1 · 1.00 · 1211 s · 28 · 1.16 M | 1 · 1.00 · 1387 s · 34 · 1.44 M | 1 · 1.00 · 1361 s · 26 · 1.08 M |
| ratelimit/bucket | 1 · 1.00 · 411 s · 10 · 0.12 M | 1 · 1.00 · 489 s · 13 · 0.16 M | 1 · 1.00 · 512 s · 19 · 0.28 M | 1 · 1.00 · 446 s · 9 · 0.15 M |
| ratelimit/keyed | 1 · 1.00 · 782 s · 21 · 0.43 M | 1 · 1.00 · 701 s · 17 · 0.39 M | 1 · 1.00 · 1085 s · 27 · 1.03 M | 1 · 1.00 · 1154 s · 25 · 0.97 M |
| ratelimit/hardening | 1 · 1.00 · 751 s · 23 · 0.55 M | 1 · 1.00 · 864 s · 20 · 0.64 M | 1 · 1.00 · 756 s · 32 · 0.93 M | 1 · 1.00 · 805 s · 25 · 0.74 M |
| txnledger/core | 1 · 1.00 · 424 s · 15 · 0.20 M | 1 · 1.00 · 483 s · 19 · 0.27 M | 1 · 1.00 · 652 s · 28 · 0.63 M | 1 · 1.00 · 594 s · 22 · 0.40 M |
| txnledger/currency | 1 · 1.00 · 615 s · 18 · 0.44 M | 1 · 1.00 · 690 s · 25 · 0.62 M | 1 · 1.00 · 938 s · 51 · 1.95 M | 1 · 1.00 · 917 s · 24 · 0.85 M |
| txnledger/persistence | 1 · 1.00 · 826 s · 23 · 0.83 M | 1 · 1.00 · 1094 s · 31 · 1.29 M | 1 · 1.00 · 915 s · 31 · 1.57 M | 1 · 1.00 · 1039 s · 46 · 2.35 M |
| hello-yuka | 1 · 49 s · 7 calls | 1 · 68 s · 7 | 1 · 203 s · 14 | 1 · 151 s · 9 |

Per strategy (12 chain steps each, vanilla · plan-first · tdd · maintainer): strict passes
11 · 12 · 10 · 12; mean step pass fraction 0.935 · 1.000 · 0.971 · 1.000; steps with a regression
0 · 0 · 1 · 0; median agent step 804 · 1083 · 1030 · 1108 s; agent-hours 3.9 · 4.0 · 4.7 · 4.5;
model calls 247 · 292 · 373 · 329; capped replies 3 · 0 · 2 · 2. Over the two valid runs
(run 2 + run 3) the strict passes are vanilla 22/24, plan-first 21/24, maintainer 20/24,
tdd 19/24, but the runs differ in the cap, so they are not two draws of one configuration: the
cap took 2 steps from plan-first and 1 each from the others in run 2 and nothing in run 3.

## What the trajectories say

* **The cap is no longer the limiter; the clock is, on one step.** 1241 model calls, 49 s and
  1830 output tokens per call (run 2: 1042, 47 s, 1962); 7 replies cut at 32k (run 2: 32 at 16k)
  in 5 steps, none followed by another cut except in vanilla's zones. 19 of 48 steps exceeded
  1200 s, 10 exceeded 1800 s, 3 reached 3600 s, all three on cronspec/zones. The run took 28 min
  longer than run 2 because the five steps that died at ≈20 min in run 2 now ran to 40–60 min and
  the whole pass spent 17.1 agent-hours against 13.6. The server averaged 252 output tok/s over
  the busy minutes (max 439) with 6.6 running requests.
* **cronspec/zones, four ways.** maintainer (45 calls) solved it and overran while re-verifying;
  plan-first (33 calls) solved it and talked itself out of context; tdd (39 calls, 0.78) was still
  probing how aware datetimes compare across a DST fold when the clock ran out, missing
  `test_europe_transitions` and `test_spring_forward_gap_fires_once_at_gap_end` on top of the
  schedule failure it inherited; vanilla (6 calls, 0.22) read the code for three calls, then
  produced three 32k-token reasoning replies in a row with no tool call (≈13 min each) and was
  killed with almost no code written. Across the three runs the step has now been passed twice in
  twelve cells, both times by the two strategies whose prompts ask for a written plan or a
  maintainer's checklist before editing; the test set is not the problem (two different cells
  pass all nine tests), the step is simply where this model runs out of time or context.
* **tdd's clean loss.** cronspec/schedule under tdd failed `test_prev_is_strictly_before`
  (0.88) after 2122 s and 34 calls; the failure carried into zones as a regression. In run 2 tdd
  lost cronspec/parse instead; the strategy that writes tests first has lost one cronspec step
  cleanly in both valid runs.
* **Context, not steps, is the new ceiling.** plan-first's zones agent reached 122k prompt
  tokens after 78 messages; with 32k reserved for the reply the next call exceeded 131,072.
  mini-swe-agent has no context management, so a long step under a verbose strategy can now end
  this way rather than at the cap. `agent_exit` records it (`ContextWindowExceededError`), and
  the near-miss table counts it as the only "agent gave up" step of the run.
* **Code shape (means over steps, from the analysis).** vanilla wrote the smallest diffs per
  step (270 lines) and, with maintainer, the highest docstring coverage (0.99); plan-first the
  most ruff violations (9.8, others 4–5); tdd the largest diffs (616 lines), the most test runs
  per step (19 vs 6–8) and the lowest docstring coverage (0.81). Baseline test files were modified
  in 4 steps by maintainer, 2 by plan-first, 2 by tdd and none by vanilla (all those steps
  passed). maintainer's code matches the reference API least (api recall 0.78 vs 0.86) and adds
  the most public symbols beyond it (2.8 per step).

## What the next pass needs

* The pass is now a clean measurement at n = 1, and at n = 1 the strategy ranking is decided by
  one step (cronspec/zones) and one clean miss (tdd on schedule). The next spend should buy
  attempts, not configuration: three attempts per cell on the same configuration (≈8 h node_q,
  ≈1.7 pt) would give the strategy comparison a variance, which the cap-free run has made
  meaningful.
* A reasoning budget or a `no-thinking` cell remains the cheapest way to cut the 13-min capped
  replies and the 40-min verification tails; it is a usage-strategy axis in its own right.
* Context: a strategy whose prompt grows the conversation (plan-first, maintainer) can now hit
  131k tokens inside a 3600 s step. Either mini-swe-agent's step limit (60) should come down for
  those cells or the analysis should report prompt tokens at the last call so the risk is visible
  before a run ends on it.
