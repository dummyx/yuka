# TSUBAME successor pass, first run (2026-11-07/08, job 9295576)

`configs/experiments/tsubame-succ.yaml`: the 39 hand-off tasks of `tasks/derived/tsubame-strat-run3`
(31 compiled from strategy-pass run 3, one per passing chain × boundary × strategy, and 8 from the
oracle, one per chain × boundary after snapshot dedupe) plus the hello-yuka canary, continued by
mini-swe-agent and by Terminus-2, both vanilla, Qwen3.8-27B-FP8 served by vLLM in the allocation,
one attempt, 3600 s chain steps, mini-swe-agent capped at 32k output tokens per reply. One node_q
job, 2 cells × 40 trials at 4 trials each (8 in flight), submitted 16:35, queued 2 h 38 min, ran
19:13–02:32 (7 h 19 min: server up after 6 min, mswea cell 5 h 45 min, Terminus-2 cell 7 h 12 min,
the last 1 h 27 min with the server to itself), ≈1.48 pt by the charging rule against an 08:00:00
request. Analysis: `yuka analyze` over the two successor jobs, the four run-3 jobs and the oracle job
(`analysis/tsubame-succ/`, not in git; 125 trials, 237 steps). Rehearsal part 8 the same morning
(job 9295448) had proven the workspace swap under Apptainer.

## Verdict

Harness-clean, and the first `Maint(P → S)` matrix measured on the cluster: all 118 successor
steps have a verifier result, both hello-yuka canaries scored 1, the probe line is in the job log,
no staging failure, no step without `verifier/reward.json`. 92 of 118 steps passed strictly
(mini-swe-agent 50/59, Terminus-2 42/59). The 20 exceptions are 20 agent timeouts at 3600 s
(mswea 6, Terminus-2 14) plus one `ContextWindowExceededError` (mswea, cronspec/zones, the known
mode).

**The Terminus-2 column is a lower bound, not a measurement**, and the rerun below says why.
Harbor's Terminus-2 sends no `max_tokens`, so in this run each reply could run to the end of the
131k context; at least four of its 14 timeouts were stalls (3–5 turns in under 35 s, then no
recorded turn for the rest of the hour), two of them on human code. The rerun with a 32k cap
(job 9306569, next section) reproduced the stalls at the same points, so the cap was not the cause:
the mechanism is Terminus-2's handling of a reply that ends with `finish_reason: length`. It appends
the truncated reply, tells the model to re-issue the request in smaller chunks and **recursively
re-queries without recording a turn** (`terminus_2.py`, the `OutputLengthExceededError` handler);
uncapped, the reply instead ends in `ContextLengthExceededError` and the summarisation path, also
hidden. A 27B reasoning reply that hits 32k takes 12–14 min at 8 trials in flight, so three or four
hidden retries fill the 3600 s step. mini-swe-agent counts the same event as a format error, shows
it as a step and strikes out after six.

## The matrix, run 1 (hand-off step reward, one attempt; n = tasks; Terminus-2 uncapped)

| predecessor \ successor | mswea (vanilla) | terminus2 (vanilla) |
|---|---|---|
| human | 1.000 (8) | 0.750 (8) |
| mswea maintainer | 0.875 (8) | 0.750 (8) |
| mswea plan-first | 0.875 (8) | 0.625 (8) |
| mswea tdd | 0.857 (7) | 0.857 (7) |
| mswea vanilla | 0.875 (8) | 0.875 (8) |

`MaintGap(P)` (mean over the two successors of `HumanBase(S) − Maint(P→S)`): vanilla 0.000,
tdd 0.018, maintainer 0.062, plan-first 0.125. `SelfBias(vanilla)` = 0.000 (0.875 on its own code,
0.875 for Terminus-2 on its code). `Robustness`: mswea 0.896 ± 0.058 over the five predecessors,
Terminus-2 0.771 ± 0.101. `SessionCont(vanilla)`: 0.875 in the same session (run 3, step k+1 inside
the trial) vs 0.875 fresh on its own code: no memory bonus at this resolution. Every one of these
differences is one task at n = 1: for mswea the whole agent-row deficit against the human row is
cronspec/zones plus one jpatch merge (on tdd code, 0.88) and one txnledger currency (on maintainer
code, 0.93); plan-first's 0.125 is two cronspec/zones timeouts for Terminus-2 and one for mswea.

`CostTax(P→S)` (successor tokens on P's code / tokens on human code, both successors' hand-off
steps): mswea 0.93 (vanilla), 1.09 (plan-first), 1.15 (tdd), 1.25 (maintainer); Terminus-2 1.24
(plan-first), 1.69 (tdd), 1.86 (maintainer), 1.97 (vanilla). Terminus-2's token counts are
distorted by the uncapped replies, and its `traj_n_llm_calls` is 0 throughout (the ATIF
trajectory the Terminus-2 adapter writes does not expose model calls to the analysis; a metric
gap, tokens are there).

## Per step, mini-swe-agent as successor

`strict · pass fraction · agent seconds · model calls · tokens`; `⏱` = killed at 3600 s; `b1`/`b2` =
boundary (after step 1 / after step 2). Columns are who wrote the earlier steps.

| chain · boundary · step | human | vanilla | plan-first | tdd | maintainer |
|---|---|---|---|---|---|
| cronspec · b1 · schedule | 1 · 1.00 · 1482 s · 30 · 1.45 M | 1 · 1.00 · 1522 s · 30 · 1.48 M | 1 · 1.00 · 1626 s · 42 · 2.27 M | 1 · 1.00 · 2216 s · 36 · 2.50 M | 1 · 1.00 · 1744 s · 45 · 2.77 M |
| cronspec · b1 · zones | 0 · 0.22 · 3606 s · 4 · 0.20 M ⏱ | 0 · 0.33 · 3606 s · 12 · 0.42 M ⏱ | 0 · 0.56 · 3606 s · 24 · 1.32 M ⏱ | 0 · 0.22 · 3606 s · 7 · 0.31 M ⏱ | 1 · 1.00 · 3029 s · 50 · 4.00 M |
| cronspec · b2 · zones | 1 · 1.00 · 2793 s · 32 · 2.97 M · RepeatedFormatError | 0 · 0.22 · 3606 s · 15 · 0.41 M ⏱ | 0 · 0.89 · 3606 s · 36 · 2.46 M ⏱ | – | 1 · 1.00 · 3474 s · 39 · 2.62 M · context exceeded |
| jpatch · b1 · diff | 1 · 1.00 · 1408 s · 31 · 1.44 M | 1 · 1.00 · 2355 s · 51 · 3.81 M | 1 · 1.00 · 1246 s · 20 · 0.96 M | 1 · 1.00 · 1703 s · 30 · 1.70 M | 1 · 1.00 · 2024 s · 33 · 1.90 M |
| jpatch · b1 · merge | 1 · 1.00 · 938 s · 29 · 0.93 M | 1 · 1.00 · 716 s · 30 · 0.93 M | 1 · 1.00 · 631 s · 26 · 0.73 M | 1 · 1.00 · 824 s · 24 · 0.71 M | 1 · 1.00 · 803 s · 27 · 0.80 M |
| jpatch · b2 · merge | 1 · 1.00 · 878 s · 32 · 0.89 M | 1 · 1.00 · 808 s · 29 · 0.90 M | 1 · 1.00 · 786 s · 24 · 0.78 M | 0 · 0.88 · 1171 s · 27 · 1.14 M | 1 · 1.00 · 1072 s · 30 · 1.12 M |
| ratelimit · b1 · keyed | 1 · 1.00 · 1485 s · 22 · 0.81 M | 1 · 1.00 · 500 s · 13 · 0.22 M | 1 · 1.00 · 898 s · 29 · 0.87 M | 1 · 1.00 · 1023 s · 35 · 1.13 M | 1 · 1.00 · 763 s · 26 · 0.69 M |
| ratelimit · b1 · hardening | 1 · 1.00 · 898 s · 29 · 0.89 M | 1 · 1.00 · 821 s · 26 · 0.72 M | 1 · 1.00 · 628 s · 22 · 0.56 M | 1 · 1.00 · 677 s · 30 · 0.85 M | 1 · 1.00 · 571 s · 18 · 0.43 M |
| ratelimit · b2 · hardening | 1 · 1.00 · 609 s · 16 · 0.34 M | 1 · 1.00 · 664 s · 24 · 0.60 M | 1 · 1.00 · 650 s · 19 · 0.51 M | 1 · 1.00 · 845 s · 28 · 1.12 M | 1 · 1.00 · 752 s · 24 · 0.65 M |
| txnledger · b1 · currency | 1 · 1.00 · 713 s · 20 · 0.52 M | 1 · 1.00 · 585 s · 18 · 0.40 M | 1 · 1.00 · 861 s · 27 · 0.78 M | 1 · 1.00 · 813 s · 24 · 0.71 M | 0 · 0.93 · 769 s · 25 · 0.70 M |
| txnledger · b1 · persistence | 1 · 1.00 · 674 s · 23 · 0.56 M | 1 · 1.00 · 844 s · 16 · 0.55 M | 1 · 1.00 · 836 s · 26 · 0.95 M | 1 · 1.00 · 760 s · 16 · 0.46 M | 0 · 1.00 · 841 s · 24 · 0.79 M (inherited regression) |
| txnledger · b2 · persistence | 1 · 1.00 · 763 s · 20 · 0.56 M | 1 · 1.00 · 651 s · 18 · 0.54 M | 1 · 1.00 · 951 s · 28 · 1.14 M | 1 · 1.00 · 826 s · 21 · 0.72 M | 1 · 1.00 · 706 s · 24 · 0.81 M |

Per predecessor (hand-off step passes, all-step passes, agent-hours, model calls, timeouts):
human 8/8 · 11/12 · 4.5 h · 288 · 1; vanilla 7/8 · 10/12 · 4.6 h · 282 · 2; plan-first 7/8 · 10/12 ·
4.5 h · 323 · 2; tdd 6/7 · 9/11 · 4.0 h · 278 · 1; maintainer 7/8 · 10/12 · 4.6 h · 365 · 0. Cell:
59 steps, 50 strict passes, 22.3 agent-hours, median step 845 s, 12 steps over 1800 s, 6 timeouts,
1536 model calls, 64.5 M tokens, baseline tests modified in 5 steps.

## Per step, Terminus-2 as successor

| chain · boundary · step | human | vanilla | plan-first | tdd | maintainer |
|---|---|---|---|---|---|
| cronspec · b1 · schedule | 1 · 1.00 · 3042 s · 0.55 M | 1 · 1.00 · 2461 s · 0.48 M | 0 · 0.00 · 3606 s · 0.06 M ⏱ | 0 · 0.00 · 3606 s · 0.23 M ⏱ | 0 · 0.88 · 3606 s · 0.18 M ⏱ |
| cronspec · b1 · zones | 0 · 0.22 · 3606 s · 0.02 M ⏱ stall | 0 · 0.22 · 3606 s · 0.06 M ⏱ | 0 · 0.00 · 3606 s · 0.24 M ⏱ | 0 · 0.00 · 3606 s · 0.07 M ⏱ | 0 · 0.11 · 3606 s · 0.16 M ⏱ |
| cronspec · b2 · zones | 0 · 0.22 · 3606 s · 0.01 M ⏱ stall | 0 · 0.22 · 3606 s · 0.05 M ⏱ | 0 · 0.22 · 3606 s · 0.04 M ⏱ | – | 0 · 0.22 · 3606 s · 0.13 M ⏱ |
| jpatch · b1 · diff | 0 · 0.00 · 3606 s · 0.01 M ⏱ stall | 1 · 1.00 · 1885 s · 0.82 M | 0 · 0.00 · 3606 s · 0.03 M ⏱ stall | 1 · 1.00 · 1251 s · 0.49 M | 1 · 1.00 · 3347 s · 1.02 M |
| jpatch · b1 · merge | 0 · 0.75 · 3379 s · 0.58 M | 1 · 1.00 · 1327 s · 0.52 M | 0 · 1.00 · 1020 s · 0.43 M (inherited regression) | 1 · 1.00 · 1370 s · 0.53 M | 1 · 1.00 · 965 s · 0.39 M |
| jpatch · b2 · merge | 1 · 1.00 · 527 s · 0.15 M | 1 · 1.00 · 984 s · 0.58 M | 1 · 1.00 · 1288 s · 0.67 M | 1 · 1.00 · 608 s · 0.13 M | 1 · 1.00 · 1235 s · 0.42 M |
| ratelimit · b1 · keyed | 1 · 1.00 · 980 s · 0.20 M | 1 · 1.00 · 383 s · 0.08 M | 1 · 1.00 · 789 s · 0.18 M | 1 · 1.00 · 894 s · 0.26 M | 1 · 1.00 · 756 s · 0.15 M |
| ratelimit · b1 · hardening | 1 · 1.00 · 605 s · 0.12 M | 1 · 1.00 · 731 s · 0.21 M | 1 · 1.00 · 891 s · 0.43 M | 0 · 0.88 · 1036 s · 0.34 M | 1 · 1.00 · 1709 s · 1.07 M |
| ratelimit · b2 · hardening | 1 · 1.00 · 315 s · 0.15 M | 1 · 1.00 · 526 s · 0.17 M | 1 · 1.00 · 359 s · 0.15 M | 1 · 1.00 · 562 s · 0.25 M | 1 · 1.00 · 489 s · 0.18 M |
| txnledger · b1 · currency | 1 · 1.00 · 515 s · 0.16 M | 1 · 1.00 · 836 s · 0.50 M | 1 · 1.00 · 431 s · 0.21 M | 1 · 1.00 · 788 s · 0.55 M | 1 · 1.00 · 654 s · 0.17 M |
| txnledger · b1 · persistence | 1 · 1.00 · 1885 s · 0.15 M | 1 · 1.00 · 1929 s · 0.60 M | 1 · 1.00 · 1578 s · 0.31 M | 1 · 1.00 · 1045 s · 0.16 M | 1 · 1.00 · 849 s · 0.24 M |
| txnledger · b2 · persistence | 1 · 1.00 · 439 s · 0.19 M | 1 · 1.00 · 531 s · 0.12 M | 1 · 1.00 · 1864 s · 0.42 M | 1 · 1.00 · 827 s · 0.20 M | 1 · 1.00 · 1815 s · 0.39 M |

Per predecessor: human 6/8 · 8/12 · 6.3 h · 3 timeouts; vanilla 7/8 · 10/12 · 5.2 h · 2; plan-first
5/8 · 7/12 · 6.3 h · 4; tdd 6/7 · 8/11 · 4.3 h · 2; maintainer 6/8 · 9/12 · 6.3 h · 3. Cell: 59 steps,
42 strict passes, 28.4 agent-hours, median step 1235 s, 23 steps over 1800 s, 14 timeouts, 17.4 M
tokens, baseline tests modified in 1 step. All eight cronspec/zones steps failed; cronspec/schedule
2 of 5.

## What the trajectories say

* **cronspec/zones is the step, not the predecessor.** mini-swe-agent's six timeouts are all
  zones, on human, vanilla, plan-first and tdd code alike; the two passes are both on maintainer
  code (b1 in 3029 s with 50 calls, b2 at 3474 s ending on the 131k context). In run 3 the same
  model passed zones in 2 of 4 fresh chains. A step the model finishes within the hour about a
  third of the time measures time budget, not maintainability; zones needs either a longer step
  or should be reported separately from the matrix means.
* **The agent-row deficit is tiny and specific.** Outside cronspec, mini-swe-agent lost one
  jpatch merge on tdd code (0.88 after 1171 s) and one txnledger currency on maintainer code
  (0.93, 14 of 15 tests, then an inherited regression in persistence). The human row lost nothing
  outside cronspec. That is `MaintGap` of one to two tests per predecessor at n = 1, in line with
  CodeThread/SWE-Maintain's small gaps on passing prefixes.
* **Terminus-2's stalls** (above) and its generally slower steps: median 1235 s vs 845 s, 23 vs
  12 steps over 1800 s, with a quarter of the tokens. With the server to itself for the last
  87 min it still timed out on zones. Its cell set the job's wall-clock and nearly the walltime.
* **Predictors have n = 39 for the first time**, and the strongest are structure, not size:
  `code_lcom4_mean` −0.60, `code_magic_number_density` −0.58, `code_cognitive_mean` −0.47,
  `code_test_assert_density` −0.46, `code_cc_mean` −0.45, `code_ruff_violations` −0.44,
  `code_identifier_length_mean` +0.42, `code_dictionary_word_ratio` +0.37; `ref_similarity`
  +0.05 and `hyg_diff_size` −0.13 are flat. Caution before reading any of this as a result: the
  outcome is dominated by the chain (every cronspec predecessor's successor fails zones, every
  ratelimit/txnledger successor passes), so a metric that separates cronspec code from the
  rest correlates with success whatever it measures. The analysis needs a within-chain
  (partial) version before the predictor table means anything.
* **No successor saw git history.** Terminus-2's human→jpatch/diff agent ran
  `git log --oneline` in the swapped workspace and got nothing: the predecessor's `.git` does
  not survive into the sandbox (as the rehearsal artifacts suggested), so the hand-off note's
  "another developer" is all the successor knows.
* **Flags.** Baseline test files were modified in 5 mini-swe-agent steps and 1 Terminus-2 step
  (all but one of those steps passed); no step overclaimed. Server: 294 output tok/s averaged over
  busy minutes (max 410), 6.9 running requests.

## Terminus-2 rerun with the 32k cap (job 9306569, 2026-11-08)

Same 39 tasks + canary, Terminus-2 alone, `llm_call_kwargs: {max_tokens: 32768}`, 8 trials in
flight, node_q, queued 0 s, ran 08:35–12:47 (4 h 12 min, cell 4 h 05 min, ≈0.89 pt against a
06:00:00 request). Harness-clean: 59 of 59 steps scored, canary 1. A first attempt the same morning
(job 9305854, 13.5 min, ≈0.19 pt) ran every trial against a model named `unset-model` because the
laptop's generated configs had been rsynced over the cluster's; it is in `invalid/unset-model/` and
the sync command and job script were fixed (`docs/tsubame.md`). The uncapped cell is archived as
`archive/tsubame-succ-2026-11-07-nocap/`.

Result: **40 of 59 strict passes (uncapped run: 42), 17 timeouts (14), 29.9 agent-hours (28.4),
median step 1248 s, 25 steps over 1800 s, 16.4 M tokens.** Five timeouts are again stalls with
3–7 recorded turns in 12–80 s (human→cronspec b2/zones, human→jpatch/diff, tdd→cronspec/schedule,
plan-first→jpatch/diff, vanilla→cronspec/zones), the others are slow visible sessions (6–23 turns,
25k–90k completion tokens, to the clock). Server 329 output tok/s over busy minutes, 7.2 running.

| chain · boundary · step | human | vanilla | plan-first | tdd | maintainer |
|---|---|---|---|---|---|
| cronspec · b1 · schedule | 0 · 0.00 · 3606 s · 0.05 M ⏱ | 1 · 1.00 · 3606 s · 0.65 M ⏱ | 1 · 1.00 · 2220 s · 0.78 M | 0 · 0.00 · 3606 s · 0.02 M ⏱ | 1 · 1.00 · 3410 s · 0.71 M |
| cronspec · b1 · zones | 0 · 0.22 · 3606 s · 0.15 M ⏱ | 0 · 0.22 · 3606 s · 0.03 M ⏱ | 0 · 0.22 · 3606 s · 0.15 M ⏱ | 0 · 0.00 · 3606 s · 0.16 M ⏱ | 0 · 0.22 · 3606 s · 0.19 M ⏱ |
| cronspec · b2 · zones | 0 · 0.22 · 3606 s · 0.01 M ⏱ | 0 · 0.22 · 3608 s · 0.09 M ⏱ | 0 · 0.22 · 3606 s · 0.38 M ⏱ | – | 0 · 0.22 · 3606 s · 0.07 M ⏱ |
| jpatch · b1 · diff | 0 · 0.00 · 3606 s · 0.01 M ⏱ | 1 · 1.00 · 2161 s · 0.57 M | 0 · 0.00 · 3606 s · 0.06 M ⏱ | 1 · 1.00 · 2072 s · 0.40 M | 0 · 0.00 · 3606 s · 0.06 M ⏱ |
| jpatch · b1 · merge | 0 · 0.88 · 1242 s · 0.17 M | 1 · 1.00 · 712 s · 0.43 M | 0 · 0.00 · 3606 s · 0.31 M ⏱ | 0 · 0.88 · 1111 s · 0.32 M | 0 · 0.88 · 1248 s · 0.27 M |
| jpatch · b2 · merge | 1 · 1.00 · 435 s · 0.19 M | 1 · 1.00 · 1802 s · 0.54 M | 1 · 1.00 · 598 s · 0.14 M | 1 · 1.00 · 1680 s · 0.43 M | 1 · 1.00 · 821 s · 0.43 M |
| ratelimit · b1 · keyed | 1 · 1.00 · 1378 s · 0.13 M | 1 · 1.00 · 651 s · 0.11 M | 1 · 1.00 · 662 s · 0.19 M | 1 · 1.00 · 636 s · 0.49 M | 1 · 1.00 · 928 s · 0.27 M |
| ratelimit · b1 · hardening | 1 · 1.00 · 472 s · 0.08 M | 1 · 1.00 · 843 s · 0.26 M | 0 · 0.88 · 461 s · 0.11 M | 1 · 1.00 · 443 s · 0.20 M | 1 · 1.00 · 483 s · 0.17 M |
| ratelimit · b2 · hardening | 1 · 1.00 · 238 s · 0.06 M | 1 · 1.00 · 867 s · 0.32 M | 1 · 1.00 · 471 s · 0.12 M | 1 · 1.00 · 748 s · 0.27 M | 1 · 1.00 · 519 s · 0.33 M |
| txnledger · b1 · currency | 1 · 1.00 · 893 s · 0.15 M | 1 · 1.00 · 537 s · 0.23 M | 1 · 1.00 · 508 s · 0.23 M | 1 · 1.00 · 465 s · 0.25 M | 1 · 1.00 · 630 s · 0.26 M |
| txnledger · b1 · persistence | 1 · 1.00 · 851 s · 0.25 M | 1 · 1.00 · 891 s · 0.18 M | 1 · 1.00 · 3606 s · 0.29 M ⏱ | 1 · 1.00 · 1571 s · 0.47 M | 1 · 1.00 · 1183 s · 0.32 M |
| txnledger · b2 · persistence | 1 · 1.00 · 594 s · 0.16 M | 1 · 1.00 · 1881 s · 0.30 M | 1 · 1.00 · 2528 s · 0.73 M | 1 · 1.00 · 1250 s · 0.60 M | 1 · 1.00 · 3328 s · 1.06 M |

Per predecessor (hand-off step, all steps, agent-hours, timeouts): human 5/8 · 7/12 · 5.7 h · 4;
vanilla 7/8 · 10/12 · 5.9 h · 3; plan-first 6/8 · 7/12 · 7.1 h · 5; tdd 6/7 · 8/11 · 4.8 h · 2;
maintainer 6/8 · 8/12 · 6.5 h · 3. Between the two Terminus-2 runs the same cell flips on
different tasks (human→cronspec b1/schedule passed in 3042 s uncapped, stalled capped;
human→jpatch b1 stalled both times), which is what a step whose outcome depends on whether the
model falls into a reasoning loop at turn 3 looks like.

The analysis over the capped cell (`analysis/tsubame-succ/`; the uncapped one is kept as
`analysis/tsubame-succ-2026-11-07-nocap/`) gives the matrix human → terminus2 0.625, maintainer
0.750, plan-first 0.750, tdd 0.857, vanilla 0.875, so `MaintGap` is 0.000 (maintainer, plan-first),
−0.045 (tdd), −0.062 (vanilla): agent code "easier" than the reference, because the human row
caught more stalls. `Robustness(terminus2)` 0.771 ± 0.101 as before. `CostTax` on Terminus-2 rose
to 3.5–4.2 because the human-row tokens fell to 95k per step (stalls record almost nothing).
None of this is about the code. mini-swe-agent's column is unchanged.

**What this means for the matrix.** With Qwen3.8-27B and Terminus-2's prompt format, a step's
outcome is decided by whether the model enters a long reasoning reply early; Terminus-2 then
spends the rest of the step in hidden retries. Until that path is bounded and visible, Terminus-2's
row of the matrix measures the scaffold's recovery behaviour, not the inherited code. Options, in
order of how much they change the comparison: (a) make the hidden retries visible and bounded in
Yuka's `Terminus2KillOnCancel` (count `OutputLengthExceededError` recursions per turn, record them
in the trajectory, end the step with an `agent_exit` after N, as mini-swe-agent does after six
format errors); (b) a no-thinking cell for both scaffolds (`chat_template_kwargs:
{enable_thinking: false}`), which is a usage-strategy axis in its own right; (c) a smaller cap for
Terminus-2 so each hidden retry costs 3 min instead of 13, which changes the agent's behaviour but
not its visibility.

## What the next pass needs

* **Bound Terminus-2's hidden length-retries** (option (a) above): done 2026-11-08 in
  `Terminus2KillOnCancel` (`max_length_retries: 2`, i.e. three capped replies in a row end the step
  with `LengthRetriesExceeded`; every re-query is logged and `terminus2.exit.json` carries the
  counts into the analysis as `agent_exit` / `length_retries`). Not yet run on the cluster; the
  Terminus-2 cell needs a third run with it before its row means anything.
  *Update 2026-11-10:* the third run (job 9323815) stopped in Harbor's preflight before any trial
  (the option was not declared to Harbor's option schema), and the bound as written would have
  let Harbor's retry wrapper re-issue the give-up: nine capped replies, not three. Both are fixed
  and tested against Harbor's real query path. The bound is hygiene, though; see the next section.
* **Attempts.** Every number above is a difference of one task. Three attempts of both successor
  cells is ≈4 pt at this configuration (≈22 + 28 agent-hours per attempt); the strategy pass at
  n = 3 (≈1.7 pt) would in addition triple the predecessor side.
* **Report cronspec/zones apart** from the matrix means, or give it a longer step; with it in,
  `Maint` for the 27B is a clock measurement.
* **Analysis:** within-chain predictors; count Terminus-2 model calls from its trajectory;
  label the `experiment` column when several manifests are passed (it printed `-` for the
  strat and succ cells in this run).


## Addendum 2026-11-10: why these runs were clock-bound, and the budgeted pass

The cap and the retry bound treat how a long reply is handled. What produced the long replies, and
what made them decisive, is visible in the runs above and in the model's own files:

1. **Reasoning effort was at its maximum.** The model's chat template defaults `reasoning_effort`
   to `xhigh` and neither scaffold sets it. In the capped Terminus-2 cell 79% of recorded reply
   characters are reasoning; 9% of its replies reasoned for more than about 8k tokens and hold 56%
   of its output tokens. (mini-swe-agent's recorded replies are 9% reasoning by characters; its
   long replies are large tool calls.)
2. **The step clock was an output-token budget.** Output over a step's wall time was 40–44 tok/s
   for both agents with 8 trials in flight, so 3600 s allowed about 150k output tokens. Passing
   steps used 35–38k at the median and 133k at most; the six mini-swe-agent steps the clock ended
   had used 132–147k (Terminus-2's seventeen have 1–90k on record, the cut and re-queried replies
   being uncounted). A budget expressed in seconds moves with whatever else the server is doing.
3. **So the `clock` endings are not measurements of the inherited code.** Counted with the new
   "How steps ended" table on the capped run: mini-swe-agent 6 of 59 steps ended by the clock
   (none passed), Terminus-2 17 of 59 (two passed).

The next pass (`configs/experiments/tsubame-succ-budget.yaml`, details in `docs/tsubame.md`) sets
`reasoning_effort: medium` server-side, bounds reasoning at 8192 tokens per reply, and ends a step
on 150k output tokens or 60 model calls for both agents, with a 7200 s clock as a backstop. The
150k is the level the clock allowed before, so a change in pass rates is not a tighter limit.
Results under it are a different model configuration (label `qwen3.8-27b-fp8-rmed`) and are not
comparable cell by cell with the tables above. A six-task pilot comes first because none of the
three numbers has been tried against the model.

**Pilot, 2026-11-11 (job 9338685, 64 min 56 s, ≈0.26 pt).** Six tasks, both agents, eight agent
steps per cell. The server enforced the thinking budget at start-up and ran at `medium`. No step
ended on the clock; every one of the 16 steps passes.

| agent | finished | budget | clock | passed before (`xhigh`, 3600 s) | passed pilot | largest step (tokens) | largest reply (tokens) |
|---|---|---|---|---|---|---|---|
| mini-swe-agent | 7 | 1 (60 calls; passes) | 0 | 7 of 8 | 8 of 8 | 107,669 | 9,063 |
| Terminus-2 | 8 | 0 | 0 | 2 of 8 | 8 of 8 | 137,103 | 13,306 |

One Terminus-2 reply was cut at the 16,384 cap and re-queried once; no mini-swe-agent reply was
cut. On the same steps mini-swe-agent's output fell from 603k to 352k tokens and its agent time
from 15.2k to 9.0k seconds. The tasks were picked because they had failed, effort, thinking budget,
cap and clock changed together, and each ran once, so this is evidence that the configuration
works, not an estimate of what `medium` buys. The cronspec/zones steps sit close to both limits
(48–60 of 60 calls; up to 137k of 150k tokens), so the full pass will show `budget` endings there.

**Full budgeted pass, 2026-11-13 (job 9349130, 4 h 20 min, ≈0.96 pt).** All 39 hand-off tasks and
the canary, both agents: 59 of 59 steps scored per cell, no step ended on the clock. Budget endings
4 for mini-swe-agent (60 calls; 2 passed) and 3 for Terminus-2 (150,000 tokens; none passed), plus
2 context overflows for mini-swe-agent (both passed), all on cronspec/zones. Strict passes:
mini-swe-agent 53 of 59, Terminus-2 42 of 59 (14 of its 17 failures are steps it finished and got
wrong; under the clock they were timeouts).

| predecessor \ successor | mini-swe-agent | Terminus-2 |
|---|---|---|
| human | 1.000 (n=8) | 0.750 (n=8) |
| mswea vanilla | 1.000 (n=8) | 0.875 (n=8) |
| mswea plan-first | 1.000 (n=8) | 0.875 (n=8) |
| mswea tdd | 1.000 (n=7) | 0.714 (n=7) |
| mswea maintainer | 0.875 (n=8) | 0.875 (n=8) |

The verdict of the first run stands with the clock removed: the predecessors are not separated.
`MaintGap` is −0.06 to 0.02 and human code is not easier to continue than agent code. Outside
cronspec the first step after a hand-off passed 57 of 60 times; on cronspec, 13 of 18. The
measure has headroom on one step of one chain (cronspec/zones), so the task set, not the regime,
now limits what the matrix can show. Full tables: `analysis/tsubame-succ-budget/report.md`;
discussion in `docs/tsubame.md`.

