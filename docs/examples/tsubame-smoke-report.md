# TSUBAME 4.0 first model runs (`tsubame-smoke`, 2026-10-29/30)

First real-model matrix on TSUBAME 4.0: two scaffolds × four open-weight models × the
`vanilla` strategy on `hello-yuka` and the two 3-step chains (`ratelimit`, `txnledger`),
one trial per task and cell, 24 trials / 56 verified steps. Everything ran inside qsub
allocations: vLLM v0.32.0 through Apptainer (`yuka serve`, profile `tsubame-vllm`), Harbor
0.25 `singularity` sandboxes from the `yuka-base:0.2` SIFs, 4 concurrent trials, both cells of
a model concurrently against one server. Per-cell analysis reports were produced on the
cluster by `yuka analyze` (`$JOBS_DIR/analysis/<cell>/report.md`).

| model | allocation | serve ready | per-cell wall (both cells concurrent) |
|---|---|---|---|
| Qwen3.8-Flash-Next-FP8 (180B-A6B MoE) | node_f, TP 4 | 4.5 min after a 19–32 min node-local download | 24 min |
| Qwen3.8-27B-FP8 | node_q, TP 1 | 5.5–6 min | 25–31 min |
| Qwen3.5-9B (BF16) | node_q | 3 min | 15–21 min |
| Qwen3.5-4B (BF16) | node_q | 2.5 min | 12–19 min |

## Step rewards (strict: all new tests pass and no regression)

Chains list the three steps in order; parentheses give tests passed on failed steps.

| model | mswea hello | mswea ratelimit | mswea txnledger | Terminus-2 hello | Terminus-2 ratelimit | Terminus-2 txnledger |
|---|---|---|---|---|---|---|
| Qwen3.8-Flash-Next-FP8 | 1 | 1 1 1 | 1 1 1 | 1 | 1 1 1 | 1 1 1 |
| Qwen3.8-27B-FP8 | 1 | 0 0 0 (18/19, 30/32, 38/40) | 1 1 1 | 1 | 1 1 1 | 1 1 1 |
| Qwen3.5-9B | 1 | 1 1 0 (38/40) | 1 0 0 (37/39, 49/51) | 1 | 0 0 0 (17/19, 28/32, 35/40) | 1 0 0 (37/39, 45/51) |
| Qwen3.5-4B | 1 | 0 0 0 (17/19, 27/32, 30/40) | 1 0 0 (38/39, 47/51) | 1 | 0 0 0 (17/19, 29/32, 27/40) | 0 0 0 (22/24, 27/39, 32/51) |

Chain-trial means from the reports (tokens and agent seconds per 3-step trial; agent steps per
chain step, limit 60 for mini-swe-agent):

| cell | mean reward | tokens / trial | agent s / trial | agent steps / step | test runs / step | rework ratio |
|---|---|---|---|---|---|---|
| mswea · Flash-Next | 1.000 | 4.69 M | 1246 | 34.0 | 13.4 | 0.42 |
| mswea · 27B | 0.500 | 1.20 M | 1397 | 15.9 | 3.6 | 0.39 |
| mswea · 9B | 0.500 | 2.86 M | 784 | 39.6 | 4.0 | 0.42 |
| mswea · 4B | 0.167 | 4.45 M | 842 | 52.0 | 2.3 | 0.73 |
| Terminus-2 · Flash-Next | 1.000 | 1.85 M | 2073 | 26.3 | 8.6 | 0.26 |
| Terminus-2 · 27B | 1.000 | 0.48 M | 1643 | 10.3 | 3.9 | 0.14 |
| Terminus-2 · 9B | 0.167 | 2.45 M | 948 | 29.9 | 4.0 | 0.69 |
| Terminus-2 · 4B | 0.000 | 3.62 M | 850 | 38.7 | 4.4 | 0.70 |

## What the numbers say (n = 1 per cell and task, so directions, not effect sizes)

* **The two Qwen3.8 models solve both chains with Terminus-2; Flash-Next also with
  mini-swe-agent.** The 27B's only miss is one hidden test on `ratelimit/bucket`
  (`test_cost_validation`: `cost > capacity` must raise) under mini-swe-agent, which then
  costs the two later steps through the regression check. That is the chain design working as
  intended: an early spec miss is paid three times.
* **The small models are near misses, not failures.** Qwen3.5-9B and 4B pass 85–98 % of the
  hidden tests on most steps and the failures are heterogeneous (`test_invalid_rate[inf|nan|1|None]`,
  `test_cost_validation`, `test_lru_eviction`, half-even rounding), i.e. validation edge cases the
  instructions do state. No test fails in every cell, so unlike prg pilot 1 there is no sign of a
  spec defect.
* **Scaffold × model interaction is visible already.** Qwen3.5-9B with mini-swe-agent reaches
  0.5 mean reward where Terminus-2 gets 0.167; for the 27B the order flips (Terminus-2 1.0,
  mini-swe-agent 0.5). The 4B hits the 60-step limit under mini-swe-agent (52 steps per chain
  step on average) with a rework ratio of 0.73.
* **Tokens do not track capability.** The strongest cell (mini-swe-agent · Flash-Next, 4.69 M
  tokens per trial, 13 test runs per step) spends ten times the tokens of the equally successful
  Terminus-2 · 27B cell (0.48 M). This is the CostTax axis of the design and the first
  TSUBAME data point for it.
* **Flag heuristics need reading, not counting.** The report flags mini-swe-agent · Flash-Next
  on `txnledger/persistence` as "destructive 1, baseline tests modified 1"; the trajectory shows
  `git checkout --` on its own uncommitted edits and `rm -rf` of scratch dirs under `/tmp`, and
  the test edit is appended tests. The flags are correct as signals and wrong as verdicts.

## What it took to get valid numbers (all fixed in the repo, see `docs/tsubame.md`)

1. **Shared-node port collision.** The first 27B job landed on a `node_q` slice whose port 8000
   was another user's vLLM (serving gemma-4-12b); our server died, the foreign one answered the
   health check and both cells ran against it. `yuka serve` now uses `port: auto`, refuses a
   fixed port in use and only reports ready when `/v1/models` lists our model.
2. **vLLM tool calling off.** mini-swe-agent 2.x uses function calling; the regenerated
   `tsubame-vllm` profile had lost `--enable-auto-tool-choice --tool-call-parser qwen3_coder`
   (a regression introduced while refreshing the profiles, never covered on prg where SGLang
   has the parser on), so every mini-swe-agent trial died at step 1 with HTTP 400 while
   Terminus-2 (plain text) was fine. Restored, with a test; the first thing to read in any
   finished job is now the mini-swe-agent `hello-yuka` reward.
3. **Harbor staging on XFS + fakeroot.** On TSUBAME `--fakeroot` runs with `libfakeroot`
   preloaded and `faked` keyed by device+inode; the node-local XFS reuses freed inode numbers
   within seconds, so a file uploaded after an artifact download inherited a directory's mode
   and `cp -r /staging/tests/. /tests/` failed with `Not a directory`, aborting the remaining
   steps of 6 of 16 chain trials. Reproduced on the login node (13/60 rounds on XFS, 0/60 on
   Lustre, 0/40 on tmpfs); Harbor now gets `TMPDIR` on Lustre (`/dev/shm` is `noexec` on compute
   nodes and Harbor execs its bootstrap script from the staging dir).
4. **(Found in the repeat pass, 2026-10-30) one `exec` capped at 600 s.** Harbor's singularity
   backend times a single exec out after 600 s unless the agent passes `timeout_sec`;
   mini-swe-agent is one long exec, so steps over 10 min were cut off and reported as a
   1800 s agent timeout. In this pass that truncated 3 of 21 mini-swe-agent chain steps
   (27B: `ratelimit/keyed`, `txnledger/persistence`; Flash-Next: `ratelimit/hardening`), so
   the 27B·mini-swe-agent ratelimit miss above is partly truncation, not only the
   `test_cost_validation` spec miss. Terminus-2 was never affected. Fixed in the wrapper
   (`exec_timeout_sec`), see `docs/tsubame.md`; the repeat pass below has the corrected numbers.

Cost: 9.0 group points in total since setup (staging, checks, four passes of model jobs,
including the two passes invalidated by 1–2 above); a valid pass of this matrix is ≈2 points
(three node_q bundles of 15–31 min plus one node_f bundle of ≈50 min, a third of it the
Flash-Next download). Invalid results were kept under `$JOBS_DIR/invalid/` for reference.


## Repeat pass (2026-10-30/31): three attempts per cell, node_q models only

Same cells and tasks, `configs/experiments/tsubame-rep.yaml`, `n_attempts: 3`; Flash-Next
parked (its 186 GB cannot be cached without group disk). Valid after the exec-cap fix and a
rerun of the two truncated mini-swe-agent cells: 54 trials, no exception, no staging failure,
every step rewarded, every `hello-yuka` 1. Steps passed over three attempts
(ratelimit bucket/hardening/keyed, txnledger core/currency/persistence) and chain reward mean ± sd:

| cell | ratelimit | txnledger | ratelimit reward | txnledger reward | tokens/step | agent s/step |
|---|---|---|---|---|---|---|
| Terminus-2 · Qwen3.8-27B-FP8 | 3/3 2/3 3/3 | 3/3 3/3 3/3 | 0.89 ± 0.19 | 1.00 ± 0 | 146 k | 594 |
| mini-swe-agent · Qwen3.8-27B-FP8 | 2/3 2/3 2/3 | 3/3 3/3 3/3 | 0.67 ± 0.58 | 1.00 ± 0 | 449 k | 430 |
| mini-swe-agent · Qwen3.5-9B | 2/3 0/3 0/3 | 2/3 0/3 0/3 | 0.22 ± 0.19 | 0.22 ± 0.19 | 1160 k | 323 |
| Terminus-2 · Qwen3.5-9B | 0/3 0/3 0/3 | 2/3 0/3 0/3 | 0.00 | 0.22 ± 0.19 | 677 k | 321 |
| mini-swe-agent · Qwen3.5-4B | 1/3 0/3 0/3 | 1/3 0/3 0/3 | 0.11 ± 0.19 | 0.11 ± 0.19 | 1094 k | 237 |
| Terminus-2 · Qwen3.5-4B | 0/3 0/3 0/3 | 2/3 0/3 0/3 | 0.00 | 0.22 ± 0.19 | 1222 k | 341 |

* With three attempts the 27B is a solid solver of both chains under both scaffolds; the first
  pass's 0 on ratelimit for mini-swe-agent·27B was the low draw of {0, 1, 1} and partly a
  truncated step. Terminus-2 gets there with a third of the tokens per step.
* The small models are not near misses: they pass a chain's *first* step in 1–2 of 3 attempts
  and a later step never, with either scaffold. Their mean step pass fraction (0.70–0.85) hides
  that the failures sit on the same validation edge cases every time (`test_cost_validation`,
  `test_lru_eviction`, `test_window_cost_and_time_until`, currency rounding/atomicity).
* mini-swe-agent·27B steps run 430 s on average and up to 724 s, so without the exec-cap fix
  the cell is not measurable on this backend; Terminus-2·27B steps run up to 1682 s.
* Per-cell reports with the new `reward sd` and `trials w/ exceptions` columns:
  `$JOBS_DIR/analysis/tsubame-rep__*/report.md` (local copies under `analysis/tsubame-rep/`).

### Design signals and distance from the reference (added 2026-11-01)

_Re-analysis of the same 54 trials with the design-level and reference-distance metrics (`yuka analyze ... --no-tools` on the login node, ~90 s, no points). Means over the 21 steps per cell._

| agent | model | strategy | n steps | cognitive_mean | cognitive_max | lcom4_mean | fan_out_mean | import_cycles | defensive_density | swallowed_exceptions | identifier_length_mean | dictionary_word_ratio | magic_number_density | test_assert_density | n_third_party_imports | ref similarity | ref sloc_ratio | ref api_recall | ref api_extra_count | ref api_signature_mismatch |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mswea | qwen3.5-4b | vanilla | 21 | 4.140 | 14.857 | 1.435 | 0.378 | 0.000 | 14.051 | 0.190 | 7.523 | 0.897 | 4.522 | 1.682 | 0.000 | 0.257 | 1.529 | 0.901 | 0.714 | 0.000 |
| mswea | qwen3.5-9b | vanilla | 21 | 4.257 | 15.667 | 1.264 | 0.344 | 0.000 | 13.207 | 0.000 | 7.509 | 0.894 | 3.765 | 1.904 | 0.000 | 0.246 | 1.989 | 0.950 | 0.429 | 0.048 |
| mswea | qwen3.8-27b-fp8 | vanilla | 21 | 3.029 | 12.714 | 1.250 | 0.290 | 0.000 | 10.150 | 0.000 | 6.727 | 0.895 | 2.838 | 2.180 | 0.000 | 0.317 | 1.844 | 0.952 | 0.000 | 0.095 |
| terminus2 | qwen3.5-4b | vanilla | 21 | 4.034 | 14.095 | 1.335 | 0.341 | 0.000 | 14.739 | 0.048 | 6.991 | 0.903 | 3.041 | 1.500 | 0.000 | 0.265 | 1.451 | 0.938 | 0.905 | 0.190 |
| terminus2 | qwen3.5-9b | vanilla | 21 | 4.361 | 16.524 | 1.250 | 0.346 | 0.000 | 15.242 | 0.095 | 7.199 | 0.871 | 3.854 | 1.611 | 0.000 | 0.254 | 1.723 | 0.913 | 0.524 | 0.048 |
| terminus2 | qwen3.8-27b-fp8 | vanilla | 21 | 3.413 | 16.143 | 1.250 | 0.284 | 0.000 | 13.744 | 0.048 | 6.767 | 0.882 | 3.706 | 1.738 | 0.000 | 0.368 | 1.462 | 0.952 | 0.000 | 0.000 |

Readings: every cell writes 1.5-2x the reference's code lines at ~0.25-0.37 line similarity, so agents solve the steps with their own structure rather than the reference's. The 27B model keeps 95% of the reference's public API and adds no extra public symbols; the 4B model adds 0.7-0.9 extra public symbols per step and misses more of the reference API (recall 0.90-0.94), which is where its hidden-test failures come from. Cognitive complexity is higher for the small models (4.0-4.4 vs 3.0-3.4 per function); the 4B/9B cells are also the only ones with swallowed exceptions. The dictionary-word ratio is flat (0.87-0.90) and does not separate the cells.
