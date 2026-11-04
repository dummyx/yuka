# TSUBAME strategy pass, rerun (2026-11-04, job 9252093)

Superseded the same day by the third run (`tsubame-strat-report.md`, job 9254295: 32k cap, six
strikes, `agent_exit` column). Kept because its cap failures are the reason for that configuration.

`configs/experiments/tsubame-strat.yaml`: mini-swe-agent × {vanilla, plan-first, tdd, maintainer}
on the four chains (ratelimit, txnledger, cronspec, jpatch) plus the hello-yuka canary,
Qwen3.8-27B-FP8 served by vLLM in the allocation, one attempt, `agent_timeout_multiplier: 2.0`
(3600 s chain steps) and `max_tokens: 16384` per reply. One node_q job, 4 cells concurrent with
2 trials each (8 in flight), queued 17 min, 2 h 14 min wall-clock (server up after 6.5 min, cells
1 h 35 min to 2 h 06 min), ≈0.49 pt by the charging rule. Analysis: `yuka analyze` over the four
job directories (`analysis/tsubame-strat/`, not in git). The first run of this pass (2026-11-02,
invalidated by timed-out agents surviving into the next step) is kept in
`tsubame-strat-run1-report.md`; its trials live in `jobs/invalid/zombie-agents/`.

## Verdict

Valid as a run: all 20 trials finished, every one of the 52 steps has a verifier result, no step
hit the agent timeout (longest 3313 s), no kill was needed, and the maintainer canary passed this
time. The comparison is still clouded by one artefact of the fix: the 16k reply cap. The 27B
reasons for a long time on the hard steps, and when three replies in a row are cut off before a
tool call mini-swe-agent exits with `RepeatedFormatError`. That killed 5 of 48 chain steps after
≈20 min of exploration with no code written (cronspec/zones for vanilla and plan-first,
cronspec/schedule for tdd, jpatch/diff for plan-first and maintainer), and 32 replies in 22 steps
were cut off at least once (≈4 h of the 13.6 agent-hours spent on reasoning that was discarded).
The chain steps after a dead step inherit its failing tests.

## Per step: strict reward, pass fraction, agent seconds, model calls, tokens

`†` = agent exit `RepeatedFormatError` (three capped replies in a row, no code); `‡` = mini-swe-agent
step limit (60 calls); `reg` = regression pass fraction when below 1 (earlier steps' tests broken
or inherited from a failed step).

| chain/step | vanilla | plan-first | tdd | maintainer |
|---|---|---|---|---|
| cronspec/parse | 1 · 1.00 · 756 s · 26 calls · 0.72 M | 1 · 1.00 · 904 s · 23 · 0.72 M | 0 · 0.98 · 955 s · 29 · 0.99 M | 1 · 1.00 · 783 s · 12 · 0.21 M |
| cronspec/schedule | 1 · 1.00 · 1554 s · 32 · 1.20 M | 1 · 1.00 · 1172 s · 23 · 0.73 M | 0 · 0.00 · 1157 s · 5 · 0.11 M † | 0 · 0.88 · 1310 s · 36 · 1.28 M |
| cronspec/zones | 0 · 0.22 · 1202 s · 3 · 0.10 M † | 0 · 0.22 · 1201 s · 4 · 0.13 M † | 0 · 0.89 · 3313 s · 38 · 2.72 M · reg 0.49 | 0 · 0.78 · 3068 s · 59 · 4.65 M · reg 0.94 ‡ |
| jpatch/apply | 1 · 1.00 · 1119 s · 26 · 0.71 M | 1 · 1.00 · 852 s · 21 · 0.36 M | 1 · 1.00 · 1279 s · 25 · 0.67 M | 1 · 1.00 · 1063 s · 16 · 0.41 M |
| jpatch/diff | 1 · 1.00 · 1181 s · 26 · 0.85 M | 0 · 0.00 · 1158 s · 5 · 0.11 M † | 1 · 1.00 · 1141 s · 20 · 0.68 M | 0 · 0.00 · 1155 s · 5 · 0.13 M † |
| jpatch/merge | 1 · 1.00 · 643 s · 26 · 0.68 M | 0 · 0.88 · 1792 s · 36 · 1.58 M · reg 0.72 | 1 · 1.00 · 1682 s · 20 · 0.69 M | 0 · 0.88 · 1591 s · 39 · 1.69 M · reg 0.67 |
| ratelimit/bucket | 1 · 1.00 · 332 s · 10 · 0.11 M | 1 · 1.00 · 412 s · 15 · 0.19 M | 1 · 1.00 · 419 s · 17 · 0.19 M | 1 · 1.00 · 468 s · 18 · 0.29 M |
| ratelimit/keyed | 1 · 1.00 · 653 s · 17 · 0.35 M | 1 · 1.00 · 882 s · 18 · 0.31 M | 1 · 1.00 · 811 s · 15 · 0.39 M | 1 · 1.00 · 1098 s · 25 · 0.78 M |
| ratelimit/hardening | 1 · 1.00 · 685 s · 20 · 0.44 M | 1 · 1.00 · 1178 s · 19 · 0.77 M | 1 · 1.00 · 706 s · 31 · 0.96 M | 1 · 1.00 · 744 s · 27 · 0.92 M |
| txnledger/core | 1 · 1.00 · 456 s · 17 · 0.24 M | 1 · 1.00 · 342 s · 15 · 0.16 M | 1 · 1.00 · 492 s · 30 · 0.51 M | 1 · 1.00 · 641 s · 26 · 0.58 M |
| txnledger/currency | 1 · 1.00 · 668 s · 15 · 0.33 M | 1 · 1.00 · 845 s · 22 · 0.61 M | 1 · 1.00 · 918 s · 27 · 1.22 M | 1 · 1.00 · 660 s · 24 · 0.75 M |
| txnledger/persistence | 1 · 1.00 · 999 s · 18 · 0.57 M | 1 · 1.00 · 980 s · 20 · 0.62 M | 1 · 1.00 · 680 s · 22 · 0.75 M | 1 · 1.00 · 731 s · 19 · 0.52 M |
| hello-yuka | 1 · 39 s · 4 calls | 1 · 75 s · 7 | 1 · 128 s · 8 | 1 · 96 s · 6 |

Per strategy (12 chain steps each): strict passes 11 · 9 · 9 · 8 (vanilla · plan-first · tdd ·
maintainer); steps dead at the cap 1 · 2 · 1 · 1; strict passes on the steps that neither died
at the cap nor followed a dead step in the same chain 11/11 · 8/8 · 7/9 · 7/10; mean step pass
fraction 0.935 · 0.841 · 0.905 · 0.877; steps with a regression 0 · 1 · 2 · 2. Median agent step
721 · 942 · 936 · 923 s. The two old chains (ratelimit, txnledger) were solved by every strategy
on every step; every strict loss is on cronspec or jpatch.

## What the trajectories say

* **The cap replaced the timeout.** Run 1 lost cronspec/zones in all four cells and jpatch
  steps in all four to the 1800 s timeout; this run lost the same places to `RepeatedFormatError`
  or came close. In each dead step the agent read the code for 3–7 short calls, then produced
  three replies of exactly 16,384 tokens of reasoning (≈6–7 min each at ≈40 tok/s per stream)
  without a tool call, ignoring mini-swe-agent's "respond more concisely" interrupt each time.
  Over the run: 1042 model calls, 47 s and 1962 output tokens per call (run 1: 55 s, 1655); 32
  capped replies in 22 of 48 steps, almost all on cronspec/schedule+zones and
  jpatch/apply+diff+merge under every strategy (the old chains: one each in plan-first
  ratelimit/keyed and two persistence steps). The server was less loaded than in run 1: 274
  output tok/s averaged over the busy minutes (max 440), 6.4 running requests, no zombie traffic;
  the pass took 2 h 14 min against 2 h 29 min in run 1 despite the doubled step budget, because
  no step ran to its clock and no zombie doubled the load.
* **cronspec/zones is still unsolved by anyone, in two runs.** The two cells that survived the
  cap there each missed something different: tdd (3313 s, 0.89) one zone test
  (`test_prev_and_matches_unchanged`) on top of the failures it inherited from its dead schedule
  step; maintainer (3068 s, 59 calls, stopped by mini-swe-agent's 60-step limit) the two DST
  tests (`test_europe_transitions`, `test_between_in_zone_is_half_open_on_instants`) on top of
  the inherited leap-day test. Different misses argue against one over-specified test; the step
  is simply the hardest, and the time budget was not what bound it.
* **Clean losses that count.** tdd failed cronspec/parse on one hidden test
  (`test_parse_five_fields_and_whitespace`, 0.98) and that failure carried into schedule and
  zones; maintainer failed cronspec/schedule on `test_leap_day_search_is_fast` (a performance
  test, 0.88) and then zones as above. jpatch/merge for plan-first and maintainer (0.88 each,
  `test_make_patch_escapes_special_keys`) ran on a workspace without the diff step's
  `make_patch`, so they inherit the dead step rather than measure the strategy.
* **The canary.** All four strategies passed hello-yuka this time, including maintainer, whose
  run-1 miss (input validation added to `fizzbuzz`) was a one-off.
* **Code shape (means over steps, from the analysis).** maintainer wrote the smallest diffs
  per step (377 lines) with the highest docstring coverage (0.99) and the most ruff violations
  (5.9); tdd the largest diffs (586 lines) with the most edits per step (13 vs 4–7); vanilla the
  fewest edits and the lowest docstring coverage (0.85). Baseline test files were modified in
  2 steps by maintainer and 1 by plan-first (flagged; those steps passed or inherited a loss).

## What the next pass needs

* The cap must not end a step. Options, cheapest first: raise `max_tokens` to 32k (run 1 saw
  one 33k reply; 16k cut 32 replies) and lift mini-swe-agent's format-error limit for this
  model; or turn the model's thinking down on the server side (a reasoning budget, or
  `enable_thinking: false` as a separate "no-reasoning" cell, itself a usage-strategy axis worth
  measuring). Either way the agent's exit status (`Submitted`, `RepeatedFormatError`,
  `LimitsExceeded`) should become a column in `steps.csv`; today it is only in
  `agent/mini-swe-agent.txt`.
* 3600 s steps were enough: the longest step was 3313 s and 10 of 48 exceeded 1200 s. With
  8 trials in flight the per-stream speed is ≈40 tok/s; the cap, not the clock, is what to fix.
* cronspec/zones: look at the reference solution and the zone tests once more before counting
  the step against any strategy; two runs, eight cells, zero passes.

Done in the repo the same day: `max_tokens: 32768` with `max_consecutive_format_errors: 6`
in `tsubame-strat.yaml`, and `agent_exit` as a `steps.csv` column with an "agent gave up" count
per cell in the report (re-run on this job: `RepeatedFormatError` 1 · 2 · 1 · 1, `LimitsExceeded`
1 for maintainer). The third run is prepared on the cluster and waits for a go-ahead.
