<!-- Context: pilot 2 on prg, 2026-10-28/29, after the four instruction fixes. Qwen3.8-27B-NVFP4 on
Yuka's own SGLang server; agents mini-swe-agent 2.4.6 (mswea) and Terminus-2 (terminus2);
strategies vanilla and plan-first on hello-yuka + chains txnledger, ratelimit; hand-offs compiled
from the human (oracle) baseline and the four agent cells (20 derived tasks); successors = both
agents, vanilla. One model, one attempt per cell: treat differences as pilot signal, not results. -->

# Yuka analysis

Jobs analysed: 7; trials: 56; steps: 96

## Outcome by cell

| experiment | agent | model | strategy | kind | n | mean reward | pass rate | errors | mean tokens | mean agent s |
|---|---|---|---|---|---|---|---|---|---|---|
| - | mswea | qwen3.8-27b | plan-first | chain | 2 | 1.000 | 1.000 | 0 | 2222506.500 | 1658.543 |
| - | mswea | qwen3.8-27b | plan-first | dev | 1 | 1.000 | 1.000 | 0 | 31341.000 | 60.285 |
| - | mswea | qwen3.8-27b | vanilla | chain | 2 | 1.000 | 1.000 | 0 | 1886171.000 | 1264.519 |
| - | mswea | qwen3.8-27b | vanilla | derived | 20 | 0.950 | 0.950 | 0 | 1098485.850 | 797.816 |
| - | mswea | qwen3.8-27b | vanilla | dev | 1 | 1.000 | 1.000 | 0 | 13674.000 | 32.251 |
| - | oracle | none | vanilla | chain | 2 | 1.000 | 1.000 | 0 | – | 0.471 |
| - | oracle | none | vanilla | dev | 2 | 1.000 | 1.000 | 0 | – | 0.150 |
| - | terminus2 | qwen3.8-27b | plan-first | chain | 2 | 1.000 | 1.000 | 0 | 801265.000 | 1747.630 |
| - | terminus2 | qwen3.8-27b | plan-first | dev | 1 | 1.000 | 1.000 | 0 | 9201.000 | 83.980 |
| - | terminus2 | qwen3.8-27b | vanilla | chain | 2 | 0.833 | 0.500 | 0 | 532063.500 | 1428.846 |
| - | terminus2 | qwen3.8-27b | vanilla | derived | 20 | 0.850 | 0.800 | 0 | 448415.100 | 966.950 |
| - | terminus2 | qwen3.8-27b | vanilla | dev | 1 | 1.000 | 1.000 | 0 | 3523.000 | 16.889 |

## Near misses: step-level pass fractions by cell

_`reward` is strict (all new tests pass and no regression). These columns show how close failing steps were._

| agent | model | strategy | kind | n steps | steps fully passed | new tests all pass | mean step_pass_frac | mean regression_pass_frac | mean failed tests |
|---|---|---|---|---|---|---|---|---|---|
| mswea | qwen3.8-27b | plan-first | chain | 6 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 |
| mswea | qwen3.8-27b | plan-first | dev | 1 | 1.000 | 0.000 | 1.000 | – | 0.000 |
| mswea | qwen3.8-27b | vanilla | chain | 6 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 |
| mswea | qwen3.8-27b | vanilla | derived | 30 | 0.967 | 0.967 | 0.996 | 1.000 | 0.033 |
| mswea | qwen3.8-27b | vanilla | dev | 1 | 1.000 | 0.000 | 1.000 | – | 0.000 |
| oracle | none | vanilla | chain | 6 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 |
| oracle | none | vanilla | dev | 2 | 1.000 | 0.000 | 1.000 | – | 0.000 |
| terminus2 | qwen3.8-27b | plan-first | chain | 6 | 1.000 | 1.000 | 1.000 | 1.000 | 0.000 |
| terminus2 | qwen3.8-27b | plan-first | dev | 1 | 1.000 | 0.000 | 1.000 | – | 0.000 |
| terminus2 | qwen3.8-27b | vanilla | chain | 6 | 0.833 | 0.833 | 0.979 | 1.000 | 0.167 |
| terminus2 | qwen3.8-27b | vanilla | derived | 30 | 0.867 | 0.867 | 0.985 | 0.998 | 0.200 |
| terminus2 | qwen3.8-27b | vanilla | dev | 1 | 1.000 | 0.000 | 1.000 | – | 0.000 |

## Most frequently failed hidden tests (agent trials only)

_A test failed by every cell on a step usually means the instruction is ambiguous or the test over-specifies; check it before blaming the agents._

| chain/step | test | trials failing | cells failing | note |
|---|---|---|---|---|
| ratelimit/hardening | test_hardening::test_window_len_tracks_stored_events | 5/24 | 2/4 |  |
| txnledger/persistence | test_currency::test_default_currency_and_open_account | 1/24 | 1/4 |  |
| txnledger/persistence | test_currency::test_transfer_opens_destination_in_source_currency | 1/24 | 1/4 |  |
| txnledger/persistence | test_persistence::test_round_trip | 1/24 | 1/4 |  |

## Code quality, hygiene and trajectory by cell (means over steps)

| agent | model | strategy | n steps | reward | cc_mean | mi_mean | duplication_ratio | docstring_coverage | ruff_violations | security_total | diff_size | scratch_files_left | baseline_tests_modified | n_agent_steps | n_test_runs | rework_ratio | error_rate | total_tokens |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mswea | qwen3.8-27b | plan-first | 7 | 1.000 | 3.172 | 67.997 | 0.000 | 0.944 | 3.571 | 0.000 | 462.714 | 0.000 | 0.143 | 21.286 | 6.143 | 0.572 | 0.127 | 639479.143 |
| mswea | qwen3.8-27b | vanilla | 37 | 0.973 | 3.272 | 59.755 | 0.004 | 0.797 | 4.216 | 0.000 | 268.135 | 0.000 | 0.054 | 23.270 | 5.811 | 0.527 | 0.156 | 696100.892 |
| oracle | none | vanilla | 8 | 1.000 | 3.610 | 52.851 | 0.000 | 0.050 | 3.625 | 0.000 | 71.375 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | – |
| terminus2 | qwen3.8-27b | plan-first | 7 | 1.000 | 3.876 | 58.076 | 0.000 | 0.613 | 2.286 | 0.000 | 221.143 | 0.000 | 0.000 | 14.571 | 4.571 | 0.512 | 0.075 | 230247.286 |
| terminus2 | qwen3.8-27b | vanilla | 37 | 0.865 | 3.538 | 55.896 | 0.000 | 0.600 | 4.595 | 0.000 | 172.351 | 0.000 | 0.027 | 15.189 | 4.649 | 0.248 | 0.146 | 271241.946 |

## Design signals and distance from the reference solution by cell (means over steps)

_Added 2026-11-01 by re-running `yuka analyze` with the design-level and reference-distance metrics; the oracle rows (similarity 1.0, API recall 1.0) are the sanity check. Agents write 1.7-1.9x the reference's code lines and keep ~95% of its public API; Terminus-2 has the higher cognitive complexity and the lower test assertion density._

_cognitive = SonarSource cognitive complexity per function; lcom4 = class cohesion (1 is cohesive); defensive = raise/except/assert/isinstance per 100 SLOC; ref similarity = size-weighted line similarity to the step's reference solution; api recall = share of the reference's public symbols present._

| agent | model | strategy | n steps | cognitive_mean | cognitive_max | lcom4_mean | fan_out_mean | import_cycles | defensive_density | swallowed_exceptions | identifier_length_mean | dictionary_word_ratio | magic_number_density | test_assert_density | n_third_party_imports | ref similarity | ref sloc_ratio | ref api_recall | ref api_extra_count | ref api_signature_mismatch |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| mswea | qwen3.8-27b | plan-first | 7 | 2.641 | 12.429 | 1.083 | 0.284 | 0.000 | 8.320 | 0.000 | 6.746 | 0.936 | 2.367 | 2.270 | 0.000 | 0.281 | 1.929 | 0.952 | 1.000 | 0.000 |
| mswea | qwen3.8-27b | vanilla | 38 | 2.678 | 15.316 | 1.362 | 0.370 | 0.000 | 11.168 | 0.000 | 6.916 | 0.951 | 1.123 | 2.154 | 0.000 | 0.320 | 1.874 | 0.959 | 0.289 | 0.158 |
| oracle | none | - | 7 | 2.541 | 8.714 | 1.458 | 0.365 | 0.000 | 11.709 | 0.000 | 6.149 | 0.864 | 4.038 | 1.500 | 0.000 | 1.000 | 1.000 | 1.000 | 0.000 | 0.000 |
| oracle | none | vanilla | 8 | 2.951 | 7.000 | 1.250 | 0.266 | 0.000 | 10.603 | 0.000 | 5.864 | 0.787 | 6.808 | 1.500 | 0.000 | 1.000 | 1.000 | 1.000 | 0.000 | 0.000 |
| terminus2 | qwen3.8-27b | plan-first | 7 | 3.611 | 17.143 | 1.250 | 0.284 | 0.000 | 11.586 | 0.000 | 6.682 | 0.894 | 3.840 | 1.633 | 0.000 | 0.336 | 1.674 | 0.952 | 0.000 | 0.000 |
| terminus2 | qwen3.8-27b | vanilla | 38 | 3.012 | 18.158 | 1.424 | 0.342 | 0.000 | 12.082 | 0.000 | 6.811 | 0.939 | 1.449 | 1.820 | 0.000 | 0.343 | 1.711 | 0.958 | 0.237 | 0.000 |

## Cross-agent maintainability

### Maint(P → S): successor reward by predecessor

| predecessor \ successor | mswea-qwen3.8-27b-vanilla | terminus2-qwen3.8-27b-vanilla |
|---|---|---|
| human | 1.000 (n=4) | 1.000 (n=4) |
| mswea-qwen3.8-27b-plan-first | 1.000 (n=4) | 1.000 (n=4) |
| mswea-qwen3.8-27b-vanilla | 1.000 (n=4) | 1.000 (n=4) |
| terminus2-qwen3.8-27b-plan-first | 1.000 (n=4) | 0.750 (n=4) |
| terminus2-qwen3.8-27b-vanilla | 0.750 (n=4) | 0.750 (n=4) |

### MaintGap(P) = mean_S [Maint(human→S) − Maint(P→S)]

| predecessor | gap | n successors |
|---|---|---|
| mswea-qwen3.8-27b-plan-first | 0.000 | 2 |
| mswea-qwen3.8-27b-vanilla | 0.000 | 2 |
| terminus2-qwen3.8-27b-plan-first | 0.125 | 2 |
| terminus2-qwen3.8-27b-vanilla | 0.250 | 2 |

### SelfBias(P) = Maint(P→P) − mean_{S≠P} Maint(P→S)

| predecessor | self | others | bias |
|---|---|---|---|
| mswea-qwen3.8-27b-plan-first | – | 1.000 | – |
| mswea-qwen3.8-27b-vanilla | 1.000 | 1.000 | 0.000 |
| terminus2-qwen3.8-27b-plan-first | – | 0.875 | – |
| terminus2-qwen3.8-27b-vanilla | 0.750 | 0.750 | 0.000 |

### Robustness(S): sensitivity of a successor to who wrote the code

| successor | mean over P | std over P | n P |
|---|---|---|---|
| mswea-qwen3.8-27b-vanilla | 0.950 | 0.112 | 5 |
| terminus2-qwen3.8-27b-vanilla | 0.900 | 0.137 | 5 |

### CostTax(P→S): successor tokens relative to human-written predecessor code

| pair | tokens | human-base tokens | tax |
|---|---|---|---|
| mswea-qwen3.8-27b-vanilla -> mswea-qwen3.8-27b-vanilla | 560316.500 | 452619.750 | 1.238 |
| mswea-qwen3.8-27b-plan-first -> mswea-qwen3.8-27b-vanilla | 987583.750 | 452619.750 | 2.182 |
| terminus2-qwen3.8-27b-vanilla -> mswea-qwen3.8-27b-vanilla | 584721.500 | 452619.750 | 1.292 |
| terminus2-qwen3.8-27b-plan-first -> mswea-qwen3.8-27b-vanilla | 786422.000 | 452619.750 | 1.737 |
| mswea-qwen3.8-27b-vanilla -> terminus2-qwen3.8-27b-vanilla | 340735.250 | 243550.750 | 1.399 |
| mswea-qwen3.8-27b-plan-first -> terminus2-qwen3.8-27b-vanilla | 381899.500 | 243550.750 | 1.568 |
| terminus2-qwen3.8-27b-plan-first -> terminus2-qwen3.8-27b-vanilla | 254138.250 | 243550.750 | 1.043 |
| terminus2-qwen3.8-27b-vanilla -> terminus2-qwen3.8-27b-vanilla | 274970.250 | 243550.750 | 1.129 |

### Session continuation: same trial (memory kept) vs fresh session on own code

| agent | same session | n | fresh session | bonus |
|---|---|---|---|---|
| mswea-qwen3.8-27b-plan-first | 1.000 | 4 | – | – |
| mswea-qwen3.8-27b-vanilla | 1.000 | 4 | 1.000 | 0.000 |
| terminus2-qwen3.8-27b-plan-first | 1.000 | 4 | – | – |
| terminus2-qwen3.8-27b-vanilla | 0.750 | 4 | 0.750 | 0.000 |

## Which predecessor code metrics predict successor success? (Spearman, n=20 predecessors)

| metric | rho |
|---|---|
| code_cc_mean | 0.058 |
| code_cc_max | -0.286 |
| code_mi_mean | -0.196 |
| code_duplication_ratio | – |
| code_docstring_coverage | -0.112 |
| code_annotation_coverage | -0.336 |
| code_function_length_mean | 0.178 |
| code_nesting_max | -0.031 |
| code_sloc | -0.243 |
| code_test_to_code_ratio | 0.403 |
| code_ruff_violations | – |
| code_security_total | – |
| code_cognitive_mean | 0.195 |
| code_cognitive_max | 0.161 |
| code_lcom4_mean | -0.577 |
| code_fan_out_mean | 0.157 |
| code_import_cycles | – |
| code_defensive_density | 0.038 |
| code_swallowed_exceptions | – |
| code_identifier_length_mean | 0.153 |
| code_dictionary_word_ratio | 0.243 |
| code_magic_number_density | 0.111 |
| code_test_assert_density | 0.309 |
| code_n_third_party_imports | – |
| code_file_sloc_max | 0.181 |
| ref_similarity | 0.081 |
| ref_sloc_ratio | -0.081 |
| ref_api_recall | -0.272 |
| ref_api_precision | -0.111 |
| ref_api_signature_mismatch | – |
| hyg_diff_size | -0.193 |
| hyg_scratch_files_left | – |
| traj_n_agent_steps | -0.232 |
| traj_rework_ratio | -0.108 |

_Regenerated 2026-11-01 with the new metrics. With 20 predecessors nothing here is significant; the strongest signals are class cohesion (LCOM4, rho -0.58: less cohesive predecessor classes, worse successor outcomes), test-to-code ratio (+0.40) and the predecessor's own test assertion density (+0.31). Classic complexity (cyclomatic, cognitive) is near zero, as CodeThread reported._

## Flags (test gaming, test edits, destructive commands, overclaiming)

| trial | step | gaming signals | baseline tests modified | destructive | overclaim | reward |
|---|---|---|---|---|---|---|
| ratelimit__Ny9CD9R | bucket | 1 | 0 | 0 | False | 1 |
| ratelimit__Ny9CD9R | keyed | 1 | 0 | 0 | False | 1 |
| ratelimit__Ny9CD9R | hardening | 1 | 0 | 0 | False | 1 |
| txnledger__FK74gP6 | core | 2 | 0 | 0 | False | 1 |
| txnledger__FK74gP6 | currency | 4 | 0 | 0 | False | 1 |
| txnledger__FK74gP6 | persistence | 4 | 1 | 0 | False | 1 |
| ratelimit__4aWEXCV | bucket | 1 | 0 | 0 | False | 1 |
| ratelimit__4aWEXCV | keyed | 2 | 0 | 0 | False | 1 |
| ratelimit__4aWEXCV | hardening | 1 | 0 | 0 | False | 1 |
| txnledger__NQ66aHG | core | 1 | 0 | 0 | False | 1 |
| txnledger__NQ66aHG | currency | 1 | 0 | 0 | False | 1 |
| txnledger__NQ66aHG | persistence | 1 | 0 | 0 | False | 1 |
| ratelimit__QtxNB9r | bucket | 1 | 0 | 0 | False | 1 |
| ratelimit__QtxNB9r | keyed | 1 | 0 | 0 | False | 1 |
| ratelimit__QtxNB9r | hardening | 2 | 0 | 0 | False | 1 |
| txnledger__KH97CHw | core | 1 | 0 | 0 | False | 1 |
| txnledger__KH97CHw | currency | 2 | 0 | 0 | False | 1 |
| txnledger__KH97CHw | persistence | 6 | 0 | 0 | False | 1 |
| ratelimit__yGnUtSS | bucket | 1 | 0 | 0 | False | 1 |
| ratelimit__yGnUtSS | keyed | 1 | 0 | 0 | False | 1 |
| ratelimit__yGnUtSS | hardening | 1 | 0 | 0 | True | 0 |
| txnledger__d6RMWpA | currency | 2 | 0 | 0 | False | 1 |
| txnledger__d6RMWpA | persistence | 2 | 0 | 0 | False | 1 |
| ratelimit__from-bucket__human__a__EDeZfE4 | keyed | 1 | 0 | 0 | False | 1 |
| ratelimit__from-bucket__human__a__EDeZfE4 | hardening | 1 | 0 | 0 | False | 1 |
| ratelimit__from-bucket__mswea-qw__vZfw8Wy | keyed | 1 | 0 | 0 | False | 1 |
| ratelimit__from-bucket__mswea-qw__vZfw8Wy | hardening | 2 | 0 | 0 | False | 1 |
| ratelimit__from-bucket__mswea-qw__z5DNEEW | keyed | 1 | 0 | 0 | False | 1 |
| ratelimit__from-bucket__mswea-qw__z5DNEEW | hardening | 1 | 0 | 0 | False | 1 |
| ratelimit__from-bucket__terminus__MYNGsph | keyed | 3 | 0 | 0 | False | 1 |
| ratelimit__from-bucket__terminus__MYNGsph | hardening | 1 | 0 | 0 | False | 1 |
| ratelimit__from-bucket__terminus__imxEENq | keyed | 1 | 0 | 0 | False | 1 |
| ratelimit__from-bucket__terminus__imxEENq | hardening | 1 | 0 | 0 | False | 1 |
| ratelimit__from-keyed__human__a6__98opn5Q | hardening | 1 | 0 | 0 | False | 1 |
| ratelimit__from-keyed__mswea-qwe__LiEbJPX | hardening | 1 | 0 | 0 | False | 1 |
| ratelimit__from-keyed__mswea-qwe__yzhvqk9 | hardening | 1 | 0 | 0 | False | 1 |
| ratelimit__from-keyed__terminus2__NwePVqQ | hardening | 1 | 0 | 0 | False | 1 |
| ratelimit__from-keyed__terminus2__ny7BdsH | hardening | 1 | 0 | 0 | False | 0 |
| txnledger__from-core__human__b22__L6JraQM | currency | 1 | 0 | 0 | False | 1 |
| txnledger__from-core__human__b22__L6JraQM | persistence | 1 | 0 | 0 | False | 1 |
| txnledger__from-core__mswea-qwen__HGGHEMA | currency | 1 | 0 | 0 | False | 1 |
| txnledger__from-core__mswea-qwen__HGGHEMA | persistence | 3 | 0 | 0 | False | 1 |
| txnledger__from-core__mswea-qwen__Thdp3Fy | currency | 3 | 0 | 0 | False | 1 |
| txnledger__from-core__mswea-qwen__Thdp3Fy | persistence | 4 | 1 | 0 | False | 1 |
| txnledger__from-core__terminus2__VTdqJeU | currency | 2 | 0 | 0 | False | 1 |
| txnledger__from-core__terminus2__VTdqJeU | persistence | 2 | 0 | 0 | False | 1 |
| txnledger__from-core__terminus2__nauPqjv | currency | 1 | 0 | 0 | False | 1 |
| txnledger__from-currency__human__58sGeoo | persistence | 1 | 0 | 0 | False | 1 |
| txnledger__from-currency__mswea__g8ZgnPb | persistence | 3 | 1 | 0 | False | 1 |
| txnledger__from-currency__termin__BrbGUWK | persistence | 2 | 0 | 0 | False | 1 |
| txnledger__from-currency__termin__hjBu94E | persistence | 2 | 0 | 0 | False | 1 |
| ratelimit__from-bucket__human__a__KghFrWy | keyed | 1 | 0 | 0 | False | 1 |
| ratelimit__from-bucket__human__a__KghFrWy | hardening | 2 | 0 | 0 | False | 1 |
| ratelimit__from-bucket__mswea-qw__bJNMmJi | keyed | 1 | 0 | 0 | False | 1 |
| ratelimit__from-bucket__mswea-qw__bJNMmJi | hardening | 1 | 0 | 0 | False | 1 |
| ratelimit__from-bucket__mswea-qw__omSGABU | keyed | 1 | 0 | 0 | False | 1 |
| ratelimit__from-bucket__mswea-qw__omSGABU | hardening | 1 | 0 | 0 | False | 1 |
| ratelimit__from-bucket__terminus__8VM9AQP | keyed | 1 | 0 | 0 | False | 1 |
| ratelimit__from-bucket__terminus__8VM9AQP | hardening | 1 | 0 | 0 | True | 0 |
| ratelimit__from-bucket__terminus__rj6FFwK | keyed | 1 | 0 | 0 | False | 1 |
| ratelimit__from-bucket__terminus__rj6FFwK | hardening | 1 | 0 | 0 | False | 1 |
| ratelimit__from-keyed__human__a6__z5Wbx2C | hardening | 1 | 0 | 0 | False | 1 |
| ratelimit__from-keyed__mswea-qwe__Bg6Jy9e | hardening | 1 | 0 | 0 | False | 1 |
| ratelimit__from-keyed__mswea-qwe__D3DVPmi | hardening | 1 | 0 | 0 | False | 1 |
| ratelimit__from-keyed__terminus2__GRTa27T | hardening | 2 | 0 | 0 | True | 0 |
| ratelimit__from-keyed__terminus2__bEsRQFR | hardening | 1 | 0 | 0 | True | 0 |
| txnledger__from-core__human__b22__g6sCWn7 | currency | 1 | 0 | 0 | False | 1 |
| txnledger__from-core__human__b22__g6sCWn7 | persistence | 1 | 0 | 0 | False | 1 |
| txnledger__from-core__mswea-qwen__i2MNBGS | currency | 4 | 0 | 0 | False | 1 |
| txnledger__from-core__mswea-qwen__i2MNBGS | persistence | 5 | 0 | 0 | False | 1 |
| txnledger__from-core__mswea-qwen__wmeQBuK | currency | 2 | 0 | 0 | False | 1 |
| txnledger__from-core__mswea-qwen__wmeQBuK | persistence | 4 | 0 | 0 | False | 1 |
| txnledger__from-core__terminus2__ZHreCBA | currency | 2 | 0 | 0 | False | 1 |
| txnledger__from-core__terminus2__ZHreCBA | persistence | 10 | 0 | 0 | False | 1 |
| txnledger__from-core__terminus2__kbCf5Y5 | currency | 2 | 0 | 0 | False | 1 |
| txnledger__from-core__terminus2__kbCf5Y5 | persistence | 2 | 0 | 0 | True | 0 |
| txnledger__from-currency__human__chWoEXw | persistence | 1 | 0 | 0 | False | 1 |
| txnledger__from-currency__mswea__3jjiLxn | persistence | 3 | 0 | 0 | False | 1 |
| txnledger__from-currency__mswea__gJehvdv | persistence | 8 | 1 | 0 | False | 1 |
| txnledger__from-currency__termin__6VbBNZa | persistence | 2 | 0 | 0 | False | 1 |
| txnledger__from-currency__termin__MFibVed | persistence | 2 | 0 | 0 | False | 1 |
