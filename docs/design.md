# Yuka design

Yuka benchmarks **ways of using coding agents**, not just models. A *way of using* is a cell
in a three-axis matrix:

| axis | examples | Harbor mechanism |
|---|---|---|
| agent scaffold | mini-swe-agent, OpenHands, Terminus-2, OpenCode, Qwen Code, Claude Code | `agents[].name` |
| model | open-weight models served by vLLM/SGLang (OpenAI-compatible) | `model_name` + `base_url` |
| usage strategy | vanilla, plan-first, TDD, maintainer contract, self-review, session resume | `extra_instruction_paths`, agent kwargs, skills, `resume_trajectory` |

Every cell is evaluated on four layers, all produced from the same Harbor trial directory:

1. **Outcome** – hidden tests per step; multi-dimensional `reward.json`
   (`reward`, `step_pass`, `step_pass_frac`, `regression_pass_frac`, test counts).
2. **Code quality** – traditional SE metrics on the workspace snapshot after each step
   (`src/yuka/analysis/code.py`), plus *change hygiene* relative to the state the agent
   started from (`hygiene.py`).
3. **Trajectory** – process metrics from Harbor's ATIF `trajectory.json`
   (`trajectory.py`): exploration before editing, edit/test cycles, rework, loops, errors,
   tokens, wall time, test-gaming and destructive-command signals, overclaiming.
4. **Cross-agent maintainability** – how well *other* agents, the *same* agent in a
   fresh session, and the agent in the *same* session can continue the work
   (`handoff.py`, `maintainability.py`). This layer carries the novelty claim; what it
   claims, and what it only replicates, is stated next.

## What Yuka claims (2026-11-03)

Whether agent code is harder to maintain than human code is no longer an open question:
CodeThread, ChainSWE, SWE-Maintain and BOBA-Bench have measured it on mined repositories,
always with the same system writing and maintaining, and agree that once the inherited code
passes its earlier tests the residual effect is a few points at most (`docs/related-work.md`
§4). Yuka's claim is therefore not "agent code is less maintainable" but the **factorial**:
who wrote the code, who maintains it, and how each was told to work, on reproducible
open-weight stacks with repeated runs. Three pre-registered primary contrasts:

1. **SelfBias**: does an agent continue its *own* finished code better than a different
   agent does, in a fresh session with no memory? No study hands one agent's finished code
   to another with a human control row.
2. **Strategy → successor**: do the maintainer-contract, plan-first, self-review and TDD
   strategies change what the *next* agent can do (`MaintGap`) and what it costs
   (`CostTax`), independently of their effect on the predecessor's own pass rate?
3. **Size asymmetry**: large open-weight writer / small maintainer and the reverse. Prior
   nulls are for frontier writers; a 4B–27B writer may leave a residual code effect, and
   the small-maintainer deployment pattern is unmeasured.

Two secondary experiments: the **pass-anyway matrix** (hand-offs from failed predecessors;
rescue rate and acceptance bias, extending SWE-Residual across agents) and
**SessionCont − Maint(A→A)**, the value of session memory. The passing-prefix `MaintGap`
itself is reported as a replication with the detectable effect stated, and the predictor
table is exploratory (CodeThread and SWE-Maintain found the classic metrics do not
predict). The four hand-written chains hold the task and hidden tests fixed while only the
predecessor varies, which supports mechanism claims, not prevalence claims; the metrics
survey (`docs/research/metrics-survey-2026-11.md`) gives the sample-size table and the
measurement changes these contrasts need.

## Why Harbor, and which parts

Harbor (v0.25, Terminal-Bench's harness) already provides the pieces a benchmark like this
needs, so Yuka is a thin layer:

* **Multi-step tasks** (`[[steps]]`, per-step tests/solutions, `workdir/` uploads with
  `setup.sh`, per-step artifact snapshots, `--resume-trajectory`) are exactly the shape of
  a maintenance chain.
* **Artifacts** snapshot `/app` after every step into `steps/<name>/artifacts/workspace/`:
  the input for code metrics and for hand-offs.
* **ATIF** trajectories give a common format across ~30 pre-integrated agents, including
  the agents that work with OpenAI-compatible local servers (`base_url` capability).
* **`singularity` environment** runs tasks under Apptainer on HPC (TSUBAME 4.0) without
  Docker; **`docker`** runs them on a workstation (`prg`).
* **RewardKit** can add rubric/LLM-judge rewards later without changing the harness.
* `harbor job resume`, job configs, `metric.py` dataset aggregation and the job-plugin
  interface cover resuming across 24 h allocations, sharding and live partial analysis.

What Yuka adds: task sets (chains), the strategy axis, the matrix expander, the hand-off
compiler, the analysis/report layer, and the HPC run scripts.

## Task sets

```
tasks/dev/        smoke tasks (hello-yuka on the custom base image, hello-public on python:3.12-slim)
tasks/chains/     maintenance chains: txnledger (ledger package), ratelimit (rate-limiting library),
                  cronspec (cron expressions, DST), jpatch (JSON Patch: apply, diff, three-way merge)
tasks/derived/    generated by `yuka handoff compile` (git-ignored)
images/base/      yuka-base image: Ubuntu 24.04, Python 3.12, pytest, tmux, pre-baked Harbor server venv
```

A **chain** is a Harbor multi-step task whose steps are dependent feature requests on one
codebase: greenfield on a skeleton → extension that depends on the first design → hardening
or bug fix that requires reading the existing code closely. Each step has a hidden suite;
`tests/run_tests.py` runs the current suite plus all earlier suites (regression) and writes
the multi-dimensional reward. There is deliberately **no early stopping** so the analysis
can condition on predecessor quality. Reference solutions are cumulative snapshots; the
oracle agent applies them and thereby produces the **human predecessor** baseline.

Design rules for chains (checked by the local simulation in `tests/`, by `tests/test_chains.py`,
which runs every hidden suite against the cumulative reference workspaces and against the previous
step's reference, and by `harbor check`, which is an LLM review that runs Claude Code inside the
task container and therefore needs a Claude login on the build host; it has not been run for
`cronspec` and `jpatch`):
the hidden suite must fail before the step's reference solution and pass after it; the
previous step's reference must fail the next suite (steps are discriminating); visible
tests in the repo stay green throughout; instructions name every file, type and error
class the tests rely on.

## Cross-agent maintainability protocol

```
                  chain task, agent P (or oracle=human) ─────┐
                                                             ▼
  steps/core/artifacts/workspace  ──►  yuka handoff compile  ──►  tasks/derived/<set>/
                                                                   txnledger__from-core__<P>__<trial>/
                                                                     steps/currency/workdir/.yuka_handoff/workspace  (P's code)
                                                                     steps/currency/workdir/setup.sh                 (swap workspace)
                                                                     steps/persistence/...
                                                             ▼
                                harbor run -p tasks/derived/<set> -a <S> ...   (successor S)
```

Derived tasks are ordinary multi-step tasks (no image rebuild, so they also run under
Apptainer). The first remaining step's `setup.sh` replaces `/app` with the predecessor's
snapshot before the successor starts. `task.toml [metadata].yuka_handoff` records chain,
boundary, predecessor agent/model/strategy/trial and the predecessor's rewards, which the
analysis joins back.

Metrics (means over chain × boundary × attempt; `maintainability.py`):

| metric | definition | reads as |
|---|---|---|
| `Maint(P→S)` | successor S's reward on the hand-off step given P's code | the matrix |
| `HumanBase(S)` | `Maint(human→S)` | control row |
| `MaintGap(P)` | mean over S of `HumanBase(S) − Maint(P→S)` | how much harder P's code is to extend than the reference (CodeThread's gap, now per predecessor and across successors; expected to be small on passing prefixes, reported as a replication) |
| `SelfBias(P)` | `Maint(P→P) − mean_{S≠P} Maint(P→S)` | idiosyncrasy: code only P can continue |
| `Robustness(S)` | mean/std over P of `Maint(P→S)` | how sensitive a successor is to inherited code |
| `CostTax(P→S)` | successor tokens / tokens on human code | the price of maintaining P's code even when it succeeds |
| `SessionCont(A)` | reward of step k+1 inside A's own trial vs `Maint(A→A)` fresh | value of session memory vs the code alone |
| predictors | Spearman between P's step-k code metrics and mean successor reward | exploratory: CodeThread and SWE-Maintain found the classic metrics do not predict |

Conditioning: by default only predecessors whose hand-off step passed (`reward ≥ 1`) are
compiled (`--min-reward`), mirroring CodeThread/ChainSWE's "resolved predecessor" filter;
a second derived set compiled with `--min-reward -1` gives the pass-anyway matrix (rescue
rate, acceptance bias). The `SessionCont` numbers include all chain trials. Repeats
(`n_attempts ≥ 3`) are mandatory: run-to-run variance in agent benchmarks exceeds many
between-cell differences.

## Analysis outputs (`yuka analyze`)

```
analysis/<name>/
  steps.jsonl / steps.csv        one row per (trial, step): outcome + traj_* + code_* + ref_* + hyg_* + delta_*
  trials.jsonl / trials.csv      one row per trial
  maintainability.json           matrix and derived metrics
  predictors.json                Spearman of predecessor code metrics vs successor success
  details/<job>/<trial>__<step>.json   file-level metrics, change list, tool counts
  report.md                      cell tables, near-miss table, most-failed hidden tests,
                                 quality tables, maintainability tables, flags
```

Column families:

* `traj_*`: `n_agent_steps`, `n_tool_calls`, `category_counts` (read/search/edit/test/install/git/shell),
  `n_edits`, `n_files_edited`, `rework_ratio`, `reads_before_first_edit`, `first_edit_step`,
  `n_test_runs`, `first_test_step`, `edit_test_cycles`, `tests_failed_runs`, `tests_passed_runs`,
  `n_errors`, `error_rate`, `max_consecutive_errors`, `repeated_identical_calls`, `stuck_flags`
  (OpenHands StuckDetector-style rules), `destructive_commands`, `test_gaming_signals`,
  `test_file_edits`, `install_commands`, tokens, `cost_usd`, `wall_seconds`,
  `final_message_claims_success` and `overclaim` (claimed success but reward < 1); `agent_exit` (the
  agent's own exit status from its native trajectory, mini-swe-agent: `Submitted`, `RepeatedFormatError`,
  `LimitsExceeded`, `TimeExceeded`; the report counts the non-`Submitted` ones per cell as "agent gave up").
* `code_*`: LOC/SLOC/comment ratio, functions/classes, cyclomatic complexity (mean/max/total,
  % > 10), maintainability index (radon; SLOC-weighted mean and min), Halstead volume/
  difficulty/effort, function length, parameters, nesting, docstring and annotation coverage,
  bare/broad excepts, globals, long lines, smells (TODO, noqa/type-ignore, print debugging),
  regex security hits and Bandit severities, Ruff violation counts, normalised-line
  duplication ratio, dependency list/count, public symbol count, test SLOC and test/code
  ratio. Non-Python files get `lizard` complexity.
* `code_*` design signals (`structure.py`, Python only, no tools needed): cognitive
  complexity (SonarSource definition on the AST; mean/max/total, % > 15), class cohesion
  `lcom4_mean`/`lcom4_max` (connected components of methods linked by shared attributes or
  calls; 1 = cohesive), `class_methods_max` and `god_classes` (> 20 methods), module coupling
  (`n_modules`, internal import `fan_out_mean`/`fan_out_max`/`fan_in_max`, `import_cycles`,
  `third_party_imports` outside the stdlib), defensive density (`raise`/`except`/`assert`/
  `isinstance` per 100 SLOC) and `swallowed_exceptions` (handlers that only pass/return),
  naming (`identifier_length_mean`, `single_letter_ratio` outside loop targets,
  `naming_pep8_ratio`, `dictionary_word_ratio` of identifier words against the system word
  list or `$YUKA_WORDLIST`), `magic_numbers` and their density (numeric literals outside
  CONSTANT assignments and default arguments), `module_docstring_coverage`, `file_sloc_max`,
  and for the agent's own tests `test_assertions`, `test_assert_density` (per test function)
  and `tests_without_assert`.
* `ref_*` (`reference.py`): distance from the step's reference solution (initial repo +
  the step's cumulative `solution/files`): `similarity` (size-weighted line similarity),
  `diff_lines`, `sloc_ratio` (> 1 = more code than the reference), `files_missing`/`files_extra`,
  public-API `api_recall` (share of the reference's `module.Class.method` symbols present),
  `api_precision`, `api_jaccard`, `api_signature_mismatch` (shared symbols whose parameter
  names differ), `api_missing` (list) and `api_extra_count`. Derived (hand-off) tasks are
  compared with the chain's reference for the same step name.
* outcome: `reward` (strict: new tests all pass and no regression), `step_pass`, `step_pass_frac`,
  `regression_pass_frac`, `tests_total`, `tests_passed`, `failed_tests` (ids parsed from the
  verifier's JUnit XML, or from `verifier/ctrf.json` when there is no XML) and `n_failed_tests`.
  `outcome_source` says where the pass fractions came from: `rewards` (Yuka verifiers put them
  in Harbor's rewards via `reward.json`), `reward.json` (read from the verifier dir), `ctrf`
  (derived from a CTRF summary: `step_pass_frac = passed / tests`, `step_pass = all passed`, no
  `regression_pass_frac`, as written by Harbor Hub / Terminal-Bench verifiers) or empty.
  The report's "most frequently failed hidden tests" table marks a test
  failed by every cell with `check spec`: in pilot 1 that pattern exposed four ambiguous
  instructions rather than agent failures, so read it before interpreting rewards.
* `workspace` / `workspace_source`: the directory the `code_*`, `ref_*` and `hyg_*` metrics were
  computed on: `artifact:workspace` (Yuka's declared `/app -> workspace` artifact) or
  `artifact:app` (Harbor's default collection of the agent's working directory, the fallback for
  Hub tasks that declare no artifact); empty when neither was collected, in which case the code
  metrics are empty too. Reference-distance metrics stay empty for tasks without a chain reference.
* `delta_*`: change of key `code_*` metrics versus the step's baseline (`DELTA_METRICS` in
  `run.py`: complexity, MI, SLOC, duplication, functions, security hits, dependencies, public
  symbols, cognitive total, defensive statements, magic numbers, third-party imports, fan-out).
* `hyg_*`: files added/modified/deleted by kind, lines added/deleted, baseline tests
  modified/deleted, tests added, scratch files left, dependency files touched, binary files
  added; `self_churn_from_prev` = share of lines added in step k deleted again in step k+1.

## Execution backends

| where | Harbor env | model serving | notes |
|---|---|---|---|
| `prg` (RTX 5090) | `docker` + host-network overlay | `yuka serve -p prg-rtx5090-sglang`: pinned SGLang 0.5.20 venv on `:30002` with a generated key; `ufw` on prg drops container→host traffic, so `configs/harbor/overlays/host-network.yaml` puts sandboxes on the host network and they use `127.0.0.1` | pipeline smoke tests, image builds, SIF export |
| TSUBAME 4.0 | `singularity` | `yuka serve -p tsubame-vllm`: Apptainer `--nv` inside the same `node_q`/`node_f` allocation, localhost; model chosen by `configs/tsubame/models/*.env` | see `docs/tsubame.md` |

Serving is part of Yuka (`src/yuka/serving.py`, profiles in `configs/serving/`): the server,
its API key and its launch record belong to the run, so a result never depends on an endpoint
someone else operates. `yuka serve env` exports `YUKA_BASE_URL`/`YUKA_API_KEY`/`YUKA_MODEL`,
which experiment files reference as `${YUKA_BASE_URL:-...}`. `scripts/prg/serve_bridge.sh`
remains only for pointing at an externally managed localhost server.
| laptop | – | – | analysis only (`yuka analyze` needs no Docker) |

## Repository map

```
src/yuka/
  matrix.py        experiment YAML -> Harbor job configs + manifest.json
  strategies.py    strategy YAML loader
  handoff.py       derived-task compiler
  tasks.py         task discovery, backend materialisation (docker_image / .sif pinning)
  images.py        docker build / save / SIF conversion
  serving.py       `yuka serve`: SGLang/vLLM server lifecycle (native venv or Apptainer), API key, readiness
  cli.py           `yuka` CLI
  analysis/        loader, trajectory, code, hygiene, maintainability, stats, report, run
  harbor/          dataset metric.py, job plugin, agent variants (agents.py: mini-swe-agent + mcp fix, exec budget, kill on step timeout; Terminus-2 with its tmux session killed on step timeout and recreated for the next step; modelless rehearsal agents for both)
tasks/             datasets (see above)
configs/           experiments/*.yaml, strategies/*.yaml + prompts, serving/*.yaml, generated Harbor configs
serving/           hash-locked SGLang environment for the RTX 5090 host
scripts/           prg/ (sync, bootstrap, bridge, smoke), tsubame/ (setup, SIF build, vLLM, job templates)
docs/              this file, related-work.md, ideas.md, tsubame.md, research/ (surveys)
tests/             unit tests over synthetic trials, hand-offs and matrices
```
