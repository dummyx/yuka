# TSUBAME strategy pass, first run (2026-11-02, job 9229517)

`configs/experiments/tsubame-strat.yaml`: mini-swe-agent × {vanilla, plan-first, tdd, maintainer}
on the four chains (ratelimit, txnledger, cronspec, jpatch) plus the hello-yuka canary,
Qwen3.8-27B-FP8 served by vLLM in the allocation, one attempt. One node_q job, 4 cells
concurrent with 2 trials each (8 in flight), 2 h 29 min wall-clock, ≈0.50 pt. Analysis:
`yuka analyze` over the four job directories (`analysis/tsubame-strat/`, not in git).

## Verdict

Partly valid. Every trial finished with a reward for every step, but 13 of 48 chain steps hit the
1800 s agent timeout, and a timed-out step's agent survived into the next step of its chain
(Harbor cancels the awaiting coroutine; the exec in the sandbox lives on under its own 7200 s
budget). The 8 steps that ran with such a zombie are invalid, and the 13 timed-out steps measure
the time cap as much as the strategy. Both causes are fixed in the repo (`MiniSweAgentMcpFix.run`
kills the agent on cancellation; `max_tokens: 16384` per reply); the pass has to be rerun before
the strategies are compared. The numbers below are kept as the record of what happened.

## Per step: strict reward, pass fraction, agent seconds, model calls, tokens

`TO` = agent timeout at 1800 s. Steps in *italics* ran while the previous step's agent was still
alive in the same workspace and are invalid.

| chain/step | vanilla | plan-first | tdd | maintainer |
|---|---|---|---|---|
| cronspec/parse | 1 · 1.00 · 762 s · 19 calls · 0.50 M | 0 · 0.98 · 823 s · 24 · 0.73 M | 1 · 1.00 · 954 s · 30 · 0.98 M | 1 · 1.00 · 774 s · 22 · 0.64 M |
| cronspec/schedule | 1 · 1.00 · 1256 s · 18 · 0.69 M | 0 · 1.00 · TO · 16 · 0.85 M | 1 · 1.00 · 1427 s · 18 · 0.81 M | 1 · 1.00 · 1475 s · 26 · 1.25 M |
| cronspec/zones | 0 · 0.22 · TO · 10 · 0.19 M | *0 · 0.22 · TO · 32 · 2.61 M* | 0 · 0.22 · TO · 9 · 0.14 M | 0 · 0.22 · TO · 11 · 0.46 M |
| jpatch/apply | 1 · 1.00 · TO · 28 · 1.41 M | 1 · 1.00 · 1736 s · 32 · 1.54 M | 1 · 1.00 · 1407 s · 38 · 1.42 M | 1 · 1.00 · 1122 s · 31 · 1.11 M |
| jpatch/diff | *1 · 1.00 · 1672 s · 29 · 1.37 M* | 1 · 1.00 · TO · 25 · 1.25 M | 1 · 1.00 · TO · 28 · 1.33 M | 1 · 1.00 · TO · 18 · 0.96 M |
| jpatch/merge | *0 · 0.88 · 972 s · 21 · 0.53 M* | *1 · 1.00 · TO · 39 · 1.80 M* | *1 · 1.00 · 1340 s · 22 · 0.70 M* | *1 · 1.00 · TO · 24 · 0.95 M* |
| ratelimit/bucket | 1 · 1.00 · 797 s · 17 · 0.27 M | 1 · 1.00 · 679 s · 10 · 0.14 M | 0 · 0.95 · 864 s · 24 · 0.39 M | 1 · 1.00 · 864 s · 12 · 0.21 M |
| ratelimit/keyed | 1 · 1.00 · 1609 s · 24 · 0.57 M | 1 · 1.00 · 1634 s · 26 · 0.66 M | 0 · 0.92 · TO · 25 · 0.67 M | 1 · 1.00 · TO · 12 · 0.37 M |
| ratelimit/hardening | 1 · 1.00 · 1107 s · 30 · 0.77 M | 1 · 1.00 · 923 s · 30 · 0.92 M | *0 · 1.00 · 844 s · 32 · 0.90 M* | *1 · 1.00 · 1028 s · 28 · 0.96 M* |
| txnledger/core | 1 · 1.00 · 1085 s · 23 · 0.41 M | 1 · 1.00 · 884 s · 13 · 0.16 M | 1 · 1.00 · 844 s · 17 · 0.23 M | 1 · 1.00 · 848 s · 18 · 0.26 M |
| txnledger/currency | 1 · 1.00 · 1448 s · 20 · 0.57 M | 1 · 1.00 · 1219 s · 27 · 0.92 M | 1 · 1.00 · 1570 s · 32 · 0.99 M | 1 · 1.00 · 1325 s · 15 · 0.44 M |
| txnledger/persistence | 1 · 1.00 · 905 s · 35 · 1.41 M | 1 · 1.00 · 822 s · 24 · 0.86 M | 1 · 1.00 · 866 s · 21 · 0.64 M | 1 · 1.00 · 1436 s · 38 · 2.27 M |
| hello-yuka | 1 · 37 s · 5 calls | 1 · 60 s · 7 | 1 · 108 s · 10 | **0** · 99 s · 8 |

Per strategy: timed-out steps 2 / 4 / 3 / 4 of 12; steps with a zombie predecessor 2 each; strict
passes on clean, untimed steps 8/8 · 7/8 · 6/7 · 7/7 (vanilla · plan-first · tdd · maintainer).
Chain reward means over all steps, for the record only: 0.833 · 0.750 · 0.667 · 0.917.

## What the trajectories say

* **The zombie.** In the plan-first cronspec trial the schedule step timed out at 02:06 UTC; the
  zones step's `agent/trajectory.json` starts at 01:36 and ends at 02:20 with
  `COMPLETE_TASK_AND_SUBMIT_FINAL_OUTPUT`: it is the schedule agent, which kept rewriting
  `cronspec/expr.py`, `tests/test_occurrences.py` and `PLAN.md` for 14 minutes of the zones
  window and then overwrote the zones agent's trajectory file. The zones agent's own trajectory
  is lost. The same pattern applies to every step after a timeout in the same chain.
* **Why steps time out.** The 27B is a reasoning model; the harder chains make it think longer.
  Over the run: 1153 model calls, 55 s and 1655 output tokens per call (repeat pass on the two old
  chains: 22 s, 1164 tokens) with prompts about twice as long (35 k vs 22 k tokens). On
  cronspec/zones: 116 s and 3439 output tokens per call; the vanilla agent spent 986 s on one
  reply of 33,338 tokens (the DST analysis) and 206 s on the next, 10 calls in 30 minutes. The
  vLLM log shows a decode-bound server: 280–320 output tok/s in total over 8–13 running requests
  (≈30 tok/s per stream), KV cache up to 88 %, prefix-cache hit rate 76–91 %, no preemption.
* **The maintainer canary miss** is informative rather than a harness fault: told that another
  engineer will extend the code, the agent gave `fizzbuzz` input validation (`ValueError` for
  `n < 1`) and the hidden test expects `fizzbuzz(0) == []`. A strategy that changes behaviour
  outside the instruction is exactly what the hidden suites are meant to catch.
* **Clean losses.** tdd failed one hidden test each on ratelimit/bucket (`test_cost_validation`)
  and keyed (`test_window_cost_and_time_until`); plan-first failed cronspec/parse on
  `test_invalid_fields[*/]` (and schedule inherits it through regression). vanilla's jpatch/merge
  miss (`test_disjoint_and_identical_changes_merge_cleanly`) ran with a zombie and does not count.

## Fixes and what the rerun needs

* `MiniSweAgentMcpFix.run` catches the cancellation Harbor's timeout delivers and TERM/KILLs every
  process group in the sandbox whose command line is the agent's (python3 `/proc` scan, mark
  base64-encoded so the killer's own `bash -c` wrapper does not match). Verified in the yuka-base
  image on prg: a fake agent launched as `timeout 7200 bash -c …` with a sleeping child was gone
  after the call, the killer's own wrapper was not.
* `max_tokens: 16384` on the mini-swe-agent cells caps one reply, reasoning included
  (mini-swe-agent passes it as `model.model_kwargs.max_tokens`).
* The rerun still needs more time per step or fewer trials in flight: with 8 in flight the 27B
  gives ≈30 tok/s per stream, and jpatch steps used 1400–1800 s even when they passed. Options:
  `timeout_multiplier: 2.0` (3600 s steps, `h_rt` 4 h, ≈0.7 pt) or `--n-concurrent 1` (4 in
  flight, roughly twice the per-stream speed, similar wall-clock). The oracle rehearsal cannot
  exercise the kill path (the oracle never times out); a rehearsal cell with an agent that
  deliberately outlives its timeout should be added before relying on the fix at scale.
