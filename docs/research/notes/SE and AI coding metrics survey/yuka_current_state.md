# Yuka: what is implemented today (context for the report writer, written 2026-11-03 from the code)

This is not research; it summarises the repository so the survey can be mapped onto it.
Authoritative sources: `docs/design.md`, `docs/ideas.md`, `docs/related-work.md`,
`src/yuka/analysis/{trajectory,code,structure,reference,hygiene,maintainability,run}.py`.

## The benchmark

* Yuka benchmarks *ways of using* coding agents: a cell is (agent scaffold) × (open-weight
  model served locally by vLLM/SGLang) × (usage strategy: vanilla, plan-first, TDD,
  maintainer contract, self-review, session resume). Runs on Harbor (Terminal-Bench's
  harness) under Docker (workstation) or Apptainer (TSUBAME 4.0 HPC).
* Tasks are **maintenance chains**: a Harbor multi-step task whose steps are dependent
  feature requests on one small Python codebase (greenfield on a skeleton → extension that
  depends on the first design → hardening/bug fix). Four chains exist: txnledger, ratelimit,
  cronspec, jpatch (3 steps each). Each step has a hidden pytest suite; the verifier runs the
  current suite plus all earlier suites (regression). No early stopping. Reference solutions
  are cumulative snapshots; an oracle agent applying them yields the **human predecessor**.
* **Cross-agent maintainability** (the novelty): `yuka handoff compile` turns the workspace
  snapshot after predecessor P's step k into a derived task that successor S starts from
  (fresh session). This yields the matrix Maint(P→S), with a human control row. By default
  only predecessors whose step passed (reward ≥ 1) are compiled (`--min-reward`).
* Repeats: ≥3 attempts per cell are mandatory by design; bootstrap CIs (n ≥ 5) or Wilson
  intervals.

## Metrics implemented (per (trial, step) row in steps.jsonl)

Outcome (from the verifier): `reward` (strict: all new tests pass and no regression),
`step_pass`, `step_pass_frac`, `regression_pass_frac`, `tests_total`, `tests_passed`,
`failed_tests` (ids), agent/verifier seconds, tokens (input/cache/output), cost, exception.

Trajectory (`traj_*`, from Harbor ATIF trajectory.json, regex classification of tools and
shell commands): n_steps, n_agent_steps, n_llm_calls, n_tool_calls, tool_counts,
category_counts (read/search/edit/test/install/git/shell/finish/other), n_edits,
n_files_edited, edits_per_file_max, rework_ratio (edits beyond the first per file / edits),
n_reads, reads_before_first_edit, first_edit_step, n_test_runs, first_test_step,
edit_test_cycles, tests_failed_runs, tests_passed_runs, n_errors, error_rate,
max_consecutive_errors, repeated_identical_calls, max_identical_streak, stuck_flags
(OpenHands StuckDetector thresholds: 4 identical pairs, 3 consecutive errors, 6-step
ping-pong), destructive_commands, test_gaming_signals (pytest -k/--deselect/--ignore/-x,
skip/xfail marks, writes to /tests or verifier dirs), test_file_edits, install_commands,
git_write_commands, prompt/completion/cached/total tokens, cost_usd, wall_seconds,
final_message_chars, final_message_claims_success, reasoning_chars,
mean_completion_tokens_per_call; derived `overclaim` = claims success and reward < 1.

Code quality (`code_*`, on the workspace snapshot; Python AST for most, radon for MI and
Halstead, lizard for other languages, optional Ruff and Bandit): language_counts,
n_source_files, n_test_files, loc, sloc, comment_lines, comment_ratio, test_sloc,
test_to_code_ratio, n_test_functions, n_functions, n_classes, cc_mean/max/total,
pct_functions_cc_gt_10, mi_mean (SLOC-weighted), mi_min, halstead_volume/difficulty/effort,
function_length_mean/max, long_functions, params_max, nesting_max, docstring_coverage,
annotation_coverage, bare_excepts, broad_excepts, global_statements, long_lines, smells
(TODO/FIXME, noqa/type-ignore, print debugging), security_hits (regex: eval/exec/pickle/
shell=True/yaml.load/...), bandit_high/medium/low, ruff_violations and by code,
duplication_ratio and duplicated_lines (normalised 6-line windows), dependencies and
n_dependencies, public_symbols.

Design-level structure (merged into `code_*`, Python only, `structure.py`): cognitive
complexity (SonarSource rules) mean/max/total and % functions > 15; LCOM4 mean/max,
class_methods_max, god_classes (> 20 methods); defensive_statements and defensive_density
(raise/except/assert/isinstance per 100 SLOC), swallowed_exceptions (handlers that only
pass/return); identifier_count, identifier_length_mean, single_letter_ratio (outside loop
targets), naming_pep8_ratio, dictionary_word_ratio (words of split identifiers in the
system word list); magic_numbers and magic_number_density; n_modules, fan_out_mean/max,
fan_in_max, import_cycles (internal import graph), n_third_party_imports,
module_docstring_coverage, file_sloc_max; for the agent's own tests: test_assertions,
test_assert_density (per test function), tests_without_assert.

Distance from the reference solution (`ref_*`, `reference.py`): similarity (size-weighted
difflib ratio over source files), diff_lines, sloc_ratio (> 1 = more code than the
reference), files_missing, files_extra, public-API api_recall / api_precision / api_jaccard
(module.Class.method symbols), api_signature_mismatch (parameter names differ), api_missing
list, api_extra_count.

Change hygiene (`hyg_*`, workspace vs the baseline the step started from): files added/
deleted/modified/touched, lines added/deleted, diff_size, net_lines, source/test/config/
doc/dependency files touched, baseline_tests_modified/deleted, tests_added,
scratch_files_left (tmp/debug/notes/*.bak ...), binary_files_added, added_line_set_size;
`self_churn_from_prev` = share of lines added in step k deleted again in step k+1.

`delta_*`: change vs baseline for cc_mean, cc_max, mi_mean, sloc, duplication_ratio,
n_functions, security_total, n_dependencies, public_symbols, cognitive_total,
defensive_statements, magic_numbers, n_third_party_imports, fan_out_max.

Cross-agent maintainability (`maintainability.py`, over (chain, boundary, attempt)):
Maint(P→S) matrix with CIs; HumanBase(S) = Maint(human→S); MaintGap(P) = mean_S
HumanBase(S) − Maint(P→S); SelfBias(P) = Maint(P→P) − mean_{S≠P} Maint(P→S);
Robustness(S) = mean/std over P; CostTax(P→S) = successor tokens / tokens on human code;
SessionCont(A) = reward of step k+1 inside A's own trial vs Maint(A→A) fresh; per-chain
rows; steps matrix. `predictors.json`: Spearman between each predecessor code metric in
PREDICTOR_METRICS (≈35 code/ref/hyg/traj columns) and mean successor reward (needs n ≥ 8
predecessors).

Report (`report.md`): outcome by cell, near-miss pass fractions, most-failed hidden tests
(flags tests every cell fails as "check spec"), quality/hygiene/trajectory means by cell,
design and reference-distance means, maintainability tables, predictor table, flags table
(test gaming, baseline test edits, destructive commands, overclaiming).

## Known limitations and open questions already written down (docs/ideas.md)

* Only four small, hand-written Python chains; the matrix multiplies trials, not chains.
  Idea: mine chains from real repository history; multi-language chains.
* Most structure metrics are Python-AST only; other languages get lizard complexity and
  line-based duplication.
* No mutation testing of agent-written tests yet (mutmut considered as an optional reward
  dimension).
* No LLM/agent judge yet; if added, a panel of open-weight judges from families different
  from writer and maintainer, validated against the matrix outcome rather than human ratings.
* Lock-in / decisive-error step would need per-edit snapshots (Harbor PR #1868).
* Strategies to add: predecessor-written AGENTS.md for the successor, reviewer-in-the-loop,
  budget pressure, model-size pairs (big writes / small maintains), hand-off with or without
  the predecessor's own tests.
* The "pass-anyway" matrix (hand off from failed predecessors too) and longer chains
  (compounding at boundary 2).
* Threats: run-to-run variance; hidden-test overfitting of tasks; leakage of predecessor
  identity to the successor; serving nondeterminism; small task count.
* Empirical state: pilot runs on prg (RTX 5090) and TSUBAME with Qwen3.5-4B/9B and
  Qwen3.8-27B via mini-swe-agent and Terminus-2; CodeThread's finding that classic complexity
  metrics do not predict the downstream gap is the main prior for `predictors.json`.
