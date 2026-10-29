# Yuka analysis (prg real-model smoke, 2026-10-28)

Qwen3.8-27B-NVFP4 served by `yuka serve -p prg-rtx5090-sglang`; Terminus-2 and mini-swe-agent on `hello-yuka`, Docker sandboxes on the host network.

Jobs analysed: 2; trials: 2; steps: 2

## Outcome by cell

| experiment | agent | model | strategy | kind | n | mean reward | pass rate | errors | mean tokens | mean agent s |
|---|---|---|---|---|---|---|---|---|---|---|
| - | mswea | qwen3.8-27b | vanilla | dev | 1 | 1.000 | 1.000 | 0 | 16830.000 | 29.059 |
| - | terminus2 | qwen3.8-27b | vanilla | dev | 1 | 1.000 | 1.000 | 0 | 5230.000 | 69.164 |

## Code quality, hygiene and trajectory by cell (means over steps)

| agent | model | strategy | n steps | reward | cc_mean | mi_mean | duplication_ratio | docstring_coverage | ruff_violations | security_total | diff_size | scratch_files_left | baseline_tests_modified | n_agent_steps | n_test_runs | rework_ratio | error_rate | total_tokens |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mswea | qwen3.8-27b | vanilla | 1 | 1.000 | 5.000 | 85.081 | 0.000 | 1.000 | 0.000 | 0.000 | 26.000 | 0.000 | 0.000 | 6.000 | 0.000 | 0.000 | 0.000 | 16830.000 |
| terminus2 | qwen3.8-27b | vanilla | 1 | 1.000 | 5.000 | 59.595 | 0.000 | 0.000 | 0.000 | 0.000 | 16.000 | 0.000 | 0.000 | 3.000 | 0.000 | 0.000 | 0.000 | 5230.000 |

## Cross-agent maintainability

_No derived (hand-off) trials found; run `yuka handoff compile` and a successor job first._

