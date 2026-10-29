# Yuka analysis (prg oracle smoke run, 2026-10-28)

Produced by `scripts/prg/smoke.sh`: oracle on dev + chain tasks, hand-off compile, oracle on the four derived tasks, `yuka analyze`. Only the human/human cell exists because no model-driven job has run yet.

Jobs analysed: 2; trials: 8; steps: 14

## Outcome by cell

| experiment | agent | model | strategy | kind | n | mean reward | pass rate | errors | mean tokens | mean agent s |
|---|---|---|---|---|---|---|---|---|---|---|
| - | oracle | none | - | derived | 4 | 1.000 | 1.000 | 0 | – | 0.241 |
| - | oracle | none | vanilla | chain | 2 | 1.000 | 1.000 | 0 | – | 0.471 |
| - | oracle | none | vanilla | dev | 2 | 1.000 | 1.000 | 0 | – | 0.150 |

## Code quality, hygiene and trajectory by cell (means over steps)

| agent | model | strategy | n steps | reward | cc_mean | mi_mean | duplication_ratio | docstring_coverage | ruff_violations | security_total | diff_size | scratch_files_left | baseline_tests_modified | n_agent_steps | n_test_runs | rework_ratio | error_rate | total_tokens |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| oracle | none | - | 6 | 1.000 | 3.126 | 47.943 | 0.000 | 0.055 | 6.667 | 0.000 | 94.500 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | – |
| oracle | none | vanilla | 8 | 1.000 | 3.610 | 52.851 | 0.000 | 0.050 | 3.625 | 0.000 | 71.375 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | – |

## Cross-agent maintainability

### Maint(P → S): successor reward by predecessor

| predecessor \ successor | human |
|---|---|
| human | 1.000 (n=4) |

### MaintGap(P) = mean_S [Maint(human→S) − Maint(P→S)]

| predecessor | gap | n successors |
|---|---|---|

### SelfBias(P) = Maint(P→P) − mean_{S≠P} Maint(P→S)

| predecessor | self | others | bias |
|---|---|---|---|

### Robustness(S): sensitivity of a successor to who wrote the code

| successor | mean over P | std over P | n P |
|---|---|---|---|
| human | 1.000 | – | 1 |

## Which predecessor code metrics predict successor success? (Spearman, n=6 predecessors)

| metric | rho |
|---|---|
| code_cc_mean | – |
| code_cc_max | – |
| code_mi_mean | – |
| code_duplication_ratio | – |
| code_docstring_coverage | – |
| code_annotation_coverage | – |
| code_function_length_mean | – |
| code_nesting_max | – |
| code_sloc | – |
| code_test_to_code_ratio | – |
| code_ruff_violations | – |
| code_security_total | – |
| hyg_diff_size | – |
| hyg_scratch_files_left | – |
| traj_n_agent_steps | – |
| traj_rework_ratio | – |
