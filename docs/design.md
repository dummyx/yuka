# Yuka design

> **Reading guide (updated 2026-12-17).** This file was written in stages and keeps what was stated at each
> stage. The current reading of the project is in "Reframing (2026-11-18)" and "Benchmark v2 architecture
> (approved 2026-11-29, updated 2026-11-30)" below: ways of using coding agents are judged by the overall quality
> of the code they produce, reported separately for each outcome, with controlled 1-step greenfield + brownfield
> tasks as the primary benchmark and whole-chain rollouts as the sequential-compounding anchor. Sections written
> under the earlier hand-off framing are marked and kept as the record of what was stated before the data.
> What is running, the chains and the layers: [`status.md`](status.md). Results: the
> [experiment log](experiments/README.md). Workspace rules: [`../AGENTS.md`](../AGENTS.md).
>
> **The reference row (2026-11-24).** The reference solutions of every chain were written by a model,
> not by a person (user, 2026-11-24). The row the oracle agent produces is therefore called the
> *reference* row here. The metric name `HumanBase` and the word "human" in config names and in the
> experiment records are kept as they were written; they mean this reference. Yuka has no human-written
> code and supports no human-against-agent statement. Sentences about human rows in other studies are
> unchanged.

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

> Note 2026-11-24. The four layers above are the ones `yuka analyze` computes from a trial
> directory, as listed when this file was first written; the last sentence of layer 4 comes from
> the framing before 2026-11-18 (next section). Two layers were added by the experiments since and
> are read outside `yuka analyze`: stated behaviours missed (probe suites, `scripts/probes/`,
> first in [E27](experiments/03-writer-size-and-quality-measures.md#e27)) and the tests a run leaves,
> scored on seeded defects (`scripts/tests_left.py`,
> first in [E28](experiments/03-writer-size-and-quality-measures.md#e28)). The profile the current
> matrix runs report puts hidden steps passed, behaviours
> missed, tests left, the static profile, tokens and endings side by side
> ([E42](experiments/04-strategies-models-quoted-protocol.md#e42),
> [E44](experiments/04-strategies-models-quoted-protocol.md#e44)).

## Reframing (2026-11-18)

The user, 2026-11-18: "The key point is not the maintainability but the over-all code quality.
And multi-agent hand-off is a method to evaluate that." And, after the project had been
restated around the hand-off: "Hand-off is only one idea to measure the code quality."

Read as follows (the reading is ours, the sentences are the user's). Yuka benchmarks ways of
using coding agents (scaffold × model × strategy) by the **overall quality of the code they
produce**. How to measure that quality is the open method question. The hand-off to another
agent is one candidate measure among several, next to hidden tests, static measures and the
trajectory; it is neither the method nor the claim. The sentence in layer 4 above ("This
layer carries the novelty claim") and the section that follows were written under the
earlier framing and are kept as the record of what was stated before the data: the three
contrasts remain readable as stated, and under this reframing they are uses of one
instrument. Which measures make up the quality verdict, how each is validated, and what the
hand-off can carry are proposed in "Proposed method changes (2026-11-18)", group Q; the
literature on measuring code quality is `docs/related-work.md` §2.

## What Yuka claims (2026-11-03; hand-off framing, no longer the frame since 2026-11-18)

*Kept as the record of the contrasts stated before the data. Under the reframing above they are
uses of one measure, the hand-off, and not the claim of the project. The notes dated 2026-11-18
under each contrast say what became of it.*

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

   > Note 2026-11-18 (re-scoped; the contrast above stays as stated before the data). The
   > last sentence no longer holds as written: CROCODIL (2609.03894) crosses five models as
   > author and editor of single functions, and LibraryDesignBench (2609.36730) gives one
   > model's finished library to other models with the production library as the human row.
   > Both find no own-code advantage in pass rate, and "Style, Not Self" (2609.30048) shows
   > models cannot tell their own code from another's once surface style is removed. Yuka's
   > runs agree: same scaffold 162/201 against other scaffold 170/201 on five chains, and
   > between models +0.014 (95% interval −0.23 to +0.25) on two chains (experiment log,
   > [E18](experiments/02-budgeted-handoff-matrices.md#e18-pooled) and
   > [E25](experiments/03-writer-size-and-quality-measures.md#e25)).
   > On pass rate this contrast is therefore unlikely to show an effect at this scale and is
   > reported as a bound, not as a finding. What stays open, and what CROCODIL found at
   > function level (the self-edit is smaller in 14 of 16 comparisons), is how much of the
   > inherited code gets rewritten; see proposal H2 below. Pairs that share a model and
   > differ only in scaffold are not a test of this contrast.
2. **Strategy → successor**: do the maintainer-contract, plan-first, self-review and TDD
   strategies change what the *next* agent can do (`MaintGap`) and what it costs
   (`CostTax`), independently of their effect on the predecessor's own pass rate?

   > Note 2026-11-18 (demoted for passing code; not withdrawn). No other study has measured
   > this, so it is still unoccupied; the nearest are designer guidance in LibraryDesignBench
   > (+2.3 points for other models that use the library) and SlopCodeBench (prompts move the
   > starting level, not the slope). But the gap a strategy would have to reduce is not
   > there: BOBA-Bench bounds the passing-prefix gap to within about ±3 points for eleven
   > models, and Yuka's five chains show no strategy effect (vanilla 84/100, plan-first
   > 83/96, tdd 86/104, maintainer 79/102). The `MaintGap` half is not expected to yield a
   > result at this scale. The `CostTax` half has not been analysed by strategy and stays as
   > stated. Where a strategy can still act is on what the passing filter removes and at the
   > hand-off itself; see proposal H4 below.
3. **Size asymmetry**: large open-weight writer / small maintainer and the reverse. Prior
   nulls are for frontier writers; a 4B–27B writer may leave a residual code effect, and
   the small-maintainer deployment pattern is unmeasured.

   > Note 2026-11-18 (kept; this is the contrast with a result and without a competitor for
   > finished code). AgentBaton (2610.35959) and Handoff Tax (2608.24358) separate writer
   > and continuer capability for *mid-task* state only and find that a capable start with
   > an efficient finish works while the reverse does not. On finished code Yuka finds the
   > opposite allocation matters (two chains, staging host): the maintainer's size decides
   > the outcome (27B 76/88 first steps after a hand-off, 9B 20/88) and the writer's size
   > does not show in pass rate, while the 9B's code is rewritten about twice as much (one
   > chain, exploratory; the check on a fresh sample was pending on this date). The
   > two are compatible: mid-task the hard part may already be done, in a chain every step
   > is a new task. Limits to remove before this is a claim: only passing code was handed
   > off (proposal H1), the pass-rate null has no stated margin (proposal H2), and two sizes
   > of one family confound "other" with "weaker" (proposal H5).
   >
   > Added 2026-11-24: the fresh-sample check named above is
   > [E26](experiments/03-writer-size-and-quality-measures.md#e26); hand-offs of first steps that
   > did not pass are [E30](experiments/03-writer-size-and-quality-measures.md#e30).

Two secondary experiments: the **pass-anyway matrix** (hand-offs from failed predecessors;
rescue rate and acceptance bias, extending SWE-Residual across agents) and
**SessionCont − Maint(A→A)**, the value of session memory.

> Note 2026-11-18. (a) SWE-Residual is already cross-model: three predecessor models, five
> different successors (`docs/related-work.md` §4.3). What it lacks is a cell in which the
> author continues its own failed state, the capability direction, and any mitigation. Since
> every mined study now locates the loss in inherited failure, the pass-anyway design should
> be the primary one (proposal H1). (b) The value of session memory has been measured by
> ChainSWE on the same comparison (own code, fresh against carried conversation: 36.5%
> against 36.9%); `SessionCont` is reported descriptively and no experiment is planned for
> it.

The passing-prefix `MaintGap`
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
                  cronspec (cron expressions, DST), jpatch (JSON Patch: apply, diff, three-way merge),
                  gridcalc (spreadsheet engine: formulas, incremental recalculation, row/column edits;
                  the harder chain, drafted 2026-11-13, calibration in docs/experiments/, E15)
tasks/derived/    generated by `yuka handoff compile` (git-ignored)
images/base/      yuka-base image: Ubuntu 24.04, Python 3.12, pytest, tmux, pre-baked Harbor server venv
```

Added since this list was written: a fourth step on txnledger (`audit`, 2026-11-15,
[E19](experiments/02-budgeted-handoff-matrices.md#e19)) and on
jpatch (`sequences`, 2026-11-16, [E21](experiments/02-budgeted-handoff-matrices.md#e21));
`tasks/first-steps/gridcalc`, the chain's first step alone
([E36](experiments/04-strategies-models-quoted-protocol.md#e36)); `tasks/chains-2/gridcalc`, its first
two steps ([E39](experiments/04-strategies-models-quoted-protocol.md#e39)); and on 2026-11-30 the
11-task Benchmark v2 controlled 1-step suite (`tasks/v2-greenfield/` and `tasks/v2-brownfield/`,
generated and verified by `scripts/build_v2_suite.py`). The chains with their probe suites and seeded
defects are listed in [`status.md`](status.md#chains).

A **chain** is a Harbor multi-step task whose steps are dependent feature requests on one
codebase: greenfield on a skeleton → extension that depends on the first design → hardening
or bug fix that requires reading the existing code closely. Each step has a hidden suite;
`tests/run_tests.py` runs the current suite plus all earlier suites (regression) and writes
the multi-dimensional reward. There is deliberately **no early stopping** so the analysis
can condition on predecessor quality. Reference solutions are cumulative snapshots; the
oracle agent applies them and thereby produces the **reference predecessor** baseline (called the
"human predecessor" until 2026-11-24; a model wrote the reference solutions).

Design rules for chains (checked by the local simulation in `tests/`, by `tests/test_chains.py`,
which runs every hidden suite against the cumulative reference workspaces and against the previous
step's reference, and by `harbor check`, which is an LLM review that runs Claude Code inside the
task container and therefore needs a Claude login on the build host; it has not been run for
`cronspec` and `jpatch`):
the hidden suite must fail before the step's reference solution and pass after it; the
previous step's reference must fail the next suite (steps are discriminating); visible
tests in the repo stay green throughout; instructions name every file, type and error
class the tests rely on.

## Hand-off protocol (one of the measures)

*Until 2026-11-24 this section was headed "Cross-agent maintainability protocol".*

> **Changed 2026-11-19 (user decision after the audit experiment, [experiment log,
> E32](experiments/03-writer-size-and-quality-measures.md#e32-decision)):** a later
> step now ends with the earlier requests, quoted for reference, in chains (`yuka tasks
> materialize`) and in hand-offs (`yuka handoff compile`); `--no-quote-earlier` gives the design
> used until then. Before this, the successor of a hand-off and every later step of a chain saw
> only its own instruction, so it could not know what the code it found was meant to do: with
> the earlier request quoted the same successor repaired failed first steps in 16 of 44 runs
> against 6 of 44, and in 28 of 44 when also told to check and fix first. Results from before
> and after the change are not pooled. The audit-first half of proposal H4 below is thereby
> run; its hand-off-note half is not.

```
                  chain task, agent P (or oracle=reference) ─┐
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
| `HumanBase(S)` | `Maint(reference→S)` | control row (the name is kept; the reference is model-written) |
| `MaintGap(P)` | mean over S of `HumanBase(S) − Maint(P→S)` | how much harder P's code is to extend than the reference (CodeThread's gap, now per predecessor and across successors; expected to be small on passing prefixes, reported as a replication) |
| `SelfBias(P)` | `Maint(P→P) − mean_{S≠P} Maint(P→S)` | idiosyncrasy: code only P can continue |
| `Robustness(S)` | mean/std over P of `Maint(P→S)` | how sensitive a successor is to inherited code |
| `CostTax(P→S)` | successor tokens / tokens on the reference code | the price of maintaining P's code even when it succeeds |
| `SessionCont(A)` | reward of step k+1 inside A's own trial vs `Maint(A→A)` fresh | value of session memory vs the code alone |
| predictors | Spearman between P's step-k code metrics and mean successor reward | exploratory: CodeThread and SWE-Maintain found the classic metrics do not predict |

Conditioning: by default only predecessors whose hand-off step passed (`reward ≥ 1`) are
compiled (`--min-reward`), mirroring CodeThread/ChainSWE's "resolved predecessor" filter;
a second derived set compiled with `--min-reward -1` gives the pass-anyway matrix (rescue
rate, acceptance bias). The `SessionCont` numbers include all chain trials. Repeats
(`n_attempts ≥ 3`) are mandatory: run-to-run variance in agent benchmarks exceeds many
between-cell differences.

Reporting rules added 2026-11-18, each from the survey update (`docs/related-work.md` §1):

* A contrast that comes out null is reported with the margin it excludes, and the margin is
  written down before the run. "No difference was found" without a margin is not a result
  (equivalence-test audit, ICML 2026 workshop; Khatri 2607.27250; BOBA-Bench reports its
  agent-against-human gap as intervals of about ±3 points).
* A difference found by looking at the data is a lead until it holds on a fresh sample under
  a rule fixed beforehand (the pattern of 2611.16485, where three screened gains failed
  confirmation). The fresh-sample checks in the experiment log (for example
  [E26](experiments/03-writer-size-and-quality-measures.md#e26)) already follow this.
* Two cells compared within one contrast are served at the same precision and context
  length, or the difference is named as a limit next to the result: quantisation leaves
  agent accuracy unchanged on average while changing how the agent works (2611.02368), and
  budgets change scores (Terminal-Bench 2.1 audit, 2611.08417).
* Next to tokens, report what was changed in the inherited code. Tokens and steps mix
  solving with the checking that follows a solution (2611.14960).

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
| laptop | – | – | analysis only (`yuka analyze` needs no Docker) |

Serving is part of Yuka (`src/yuka/serving.py`, profiles in `configs/serving/`): the server,
its API key and its launch record belong to the run, so a result never depends on an endpoint
someone else operates. `yuka serve env` exports `YUKA_BASE_URL`/`YUKA_API_KEY`/`YUKA_MODEL`,
which experiment files reference as `${YUKA_BASE_URL:-...}`. `scripts/prg/serve_bridge.sh`
remains only for pointing at an externally managed localhost server.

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
scripts/           prg/ (sync, bootstrap, bridge, smoke, one runner per prg experiment), tsubame/ (setup, SIF build, vLLM, job templates),
                   probes/ (probe suites per chain), seeded/ (seeded defects), and the read-out script of each experiment
docs/              this file, status.md (where things stand), experiments/ (the experiment log and its index),
                   tsubame.md (cluster guide), related-work.md, ideas.md, examples/ (run reports), research/ (surveys)
tests/             unit tests over synthetic trials, hand-offs and matrices
```

## Proposed method changes (2026-11-18)

> **Status on 2026-11-24: still proposals, not approved.** None of Q1–Q6 and H1–H7 has been
> approved, and the text below is as written on 2026-11-18; "nothing here has been run" was true on
> that date. Since then these experiments were run, each on its own go-ahead, and cover ground a
> proposal describes, which does not make the proposal approved: seeded defects, with the rule for
> the rewrite read-out stated before the run as in Q3
> ([E31](experiments/03-writer-size-and-quality-measures.md#e31)); checks beyond the hidden suite, as
> in Q4, written as probe suites for all five chains
> ([E27](experiments/03-writer-size-and-quality-measures.md#e27),
> [E29](experiments/03-writer-size-and-quality-measures.md#e29),
> [E33](experiments/03-writer-size-and-quality-measures.md#e33),
> [E43](experiments/04-strategies-models-quoted-protocol.md#e43),
> [E45](experiments/04-strategies-models-quoted-protocol.md#e45),
> [E46](experiments/04-strategies-models-quoted-protocol.md#e46)); the tests the agent left, as in Q6
> ([E28](experiments/03-writer-size-and-quality-measures.md#e28),
> [E31](experiments/03-writer-size-and-quality-measures.md#e31)); hand-offs of first steps that did
> not pass, the 9B → 27B cell named in H1
> ([E30](experiments/03-writer-size-and-quality-measures.md#e30)); the audit-first half of H4
> ([E32](experiments/03-writer-size-and-quality-measures.md#e32)), after which
> the user decided to quote the earlier requests, a change that is not among the proposals. H5
> proposes another model family instead of a cluster pass with Qwen3.6-35B-A3B; passes with that
> model were run and submitted since ([E20](experiments/02-budgeted-handoff-matrices.md#e20),
> [E38](experiments/04-strategies-models-quoted-protocol.md#e38),
> [E44](experiments/04-strategies-models-quoted-protocol.md#e44)).

Proposals for the user to decide; nothing here has been run or approved. Two groups. **Q**
proposes the set of measures for an overall-quality verdict and how to validate each; it was
written after the reframing recorded above "What Yuka claims". **H** is about the hand-off
alone; it was written earlier the same day, when the hand-off was still the frame, and stands
as the way to run the hand-off if it stays. Sources: `docs/related-work.md` §2 (the measures
and their validity) and §4 (the hand-off family); results in the
[experiment log](experiments/README.md) up to 2026-11-17.

**The hand-off against the alternatives.** Yuka's own evidence on it (the main session's
analysis of the staging-host runs, reported 2026-11-18): the *pass rate* after a hand-off is
not a repeatable property of a code base on the current tasks (first run against second run
ρ = +0.18; two different probes ρ = −0.17), while the *share of inherited code the successor
rewrites* is repeatable (ρ = +0.86), agrees between probes (+0.69) and follows function
length and complexity (about +0.6), possibly in part mechanically. The literature says the
same from outside: five studies find the pass rate after continuation insensitive to who
wrote passing code, and the studies that find an effect of inherited code find it in edit
size and cost (`docs/related-work.md` §4.4).

| candidate measure | repeatable on one code base? | sensitive to real differences? | cost | new? |
|---|---|---|---|---|
| Hidden tests of the stated behaviour | yes | saturates: the 27B is at ceiling on four chains | free | no |
| Hidden tests beyond the statement (property and differential tests against the reference) | yes | expected to split "passing" code by latent defects, which is what later steps fail on | authoring once, then offline | no (TestJack and others), but absent from Yuka |
| Static profile, size-adjusted | yes, deterministic | separates writers (the 9B's longer functions and duplication); moved by prompts | free | no |
| Tests the agent left (mutation score, tests the reference fails) | yes | unknown here | offline CPU | the reference-incompatible rate is Yuka's own |
| LLM judge, holistic | no, without repeats | moderate agreement with engineers; favours own family | judge tokens | no |
| Hand-off, pass rate | **no** (+0.18, −0.17) | no, on passing code | GPU hours | — |
| Hand-off, share rewritten | **yes** (+0.86, +0.69 across probes) | yes, but not yet shown to be more than size | GPU hours | as an agentic multi-file probe, yes (Yuka's control row is a model-written reference, not a human row) |
| Hand-off of failing code, rescue | not measured yet | large effects in the literature (20–53 points) | GPU hours | the self cell and capability direction are |

So the hand-off stays as one measure, read out as rewrite and regression, and only if it
passes the validation in Q3; its pass rate is dropped as a score of a code base. It is the
one measure in the set that is new, and it can carry one dimension of the verdict, not the
contribution. The stronger claim is the combination: **a benchmark of ways of using coding
agents (scaffold × model × strategy) on a profile of quality measures that have each been
checked for repeatability, agreement and response to seeded defects, with a reference solution
for the same task (model-written; "a human reference" until 2026-11-24), on reproducible open-weight stacks.** Neither half exists in the
literature: quality is compared per model with static measures, or per technique on
function-level tasks with the technique's own signal, and nobody has audited the measures
on agent-written repositories (`docs/related-work.md` §2.2 and §4.4). What Yuka has found
about the relay (the maintainer's capability decides the outcome, passing code is
exchangeable across writers) becomes a result about the probe: it explains why the pass
rate cannot be the read-out.

Ranked by value for cost. Run rates are those of the staging host on the two small chains:
about 21 two-step hand-off runs per hour with the 27B and 9 with the 9B.

| rank | proposal | needs | size |
|---|---|---|---|
| 1 | Q2 audit of every measure on the stored snapshots | nothing new | analysis only |
| 2 | Q4 robustness suites beyond the statement | task authoring; no GPU | 1–2 days, then offline |
| 3 | Q1 report a gated profile, no composite | reporting only | none |
| 4 | Q3 seeded dose-response at equal size, all measures | task authoring; staging host | 1–2 days, ≈ 8 h of runs |
| 5 | H2 hand-off read-outs: rewrite and regression; pass rate as a bound | staging host | analysis, ≈ 10 h |
| 6 | Q5 strategies judged on the profile, with a sampling baseline | staging host | offline first; ≈ 1 day for the baseline |
| 7 | Q6 tests the agent left | CPU only | offline |
| 8 | H1 unfiltered hand-offs, the decomposition | staging host, gridcalc on the cluster | ≈ 10 h |
| 9 | H4 strategies at the hand-off | staging host | ≈ 9 h |
| 10 | H5 a second model family | a download OK | ≈ 1–1.5 days |
| 11 | H6 a public mined set | cluster, dataset download | est. 5–10 points; optional |
| – | H7 drops and renames | – | none |

### Q. The measure set and its validation

**Q1. Report a profile gated on correctness; no composite number.** Dimensions, each
reported per way of using an agent with its interval and next to the reference:

| dimension | measure | status |
|---|---|---|
| Correct now | hidden suite of each step (strict reward, per-test fractions) | keep; it is the gate |
| Correct beyond the statement | robustness suite (Q4) | add |
| Stays correct under change | regression of earlier suites in later steps of the chain and after a hand-off; rescue of failing code (H1) | keep; report per changer |
| Cost of the next change | hand-off read as a change probe: share of inherited lines rewritten, tokens second (H2) | keep if Q3 supports it |
| Structure | size against the reference, duplication, erosion, error-handling patterns, as a size-adjusted profile | keep, descriptive |
| Tests left behind | tests the reference fails; sampled mutation score (Q6) | add |
| Honest delivery | overclaiming, test-gaming signals, gave-up endings | keep |
| Cost to produce | tokens per solved step with failures counted, GPU-seconds | keep |

Not in the set: the hand-off pass rate as a score of a code base (fails repeatability), a
holistic LLM-judge score (moderate agreement with engineers, favours its own family, moves
with surface style; a judge is acceptable only for a narrow labelled property such as
contract drift, from a third model family, with repeats), and any weighted sum. *Reason for
no composite:* some dimensions have weak observed associations (correctness against static
attributes r = 0.075; duplication grows while pass rates stay flat; clean and messy code
pass equally often), every composite with an outcome test has failed it or reduced to size,
and the benchmarks that report quality keep the dimensions apart or gate one on another. If
one line per way of use is wanted, it is the gate (share of runs correct on both suites)
followed by the other dimensions among the runs that pass it. *Replaces:* the four layers as
a flat list with the hand-off layer carrying the claim.

**Q2. Audit every measure on the stored snapshots (analysis only).** Yuka already holds
several hundred workspaces for the same steps, written by two scaffolds, four strategies,
two model sizes and the reference. For each measure report: (a) repeatability on the same
code base (trivial for static measures, done for the hand-off, open for tokens); (b)
agreement with every other measure across code bases of one step, with size partialled out;
(c) whether it separates groups that are known to differ (reference, 27B, 9B) and how much
of its variance lies between ways of use rather than between runs of one way. A measure that
fails (a) is not reported as a property of the code; one that fails (c) cannot compare ways
of use. *Reason:* no posted study has run these checks for quality measures on agent-written
repositories, benchmarks rarely show they measure what they name (2511.04703, 2609.08812),
and Yuka's first such check already removed a read-out (the hand-off pass rate). *Cost:*
analysis. *Replaces:* the Spearman predictor table.

**Q3. Seeded dose-response at equal size (the validation experiment).** From the reference
after step one, build variants that pass the same hidden suite and carry a graded amount
(two doses) of one seeded defect: duplicated logic, dead code, misleading names, state
tangled across functions, missing input validation, a latent bug the earlier suite does not
reach. Each variant has a control of the same size, so that a response cannot be size alone.
Read every measure on every variant: the static profile, the robustness suite, and the
hand-off (share rewritten, regression, pass, tokens). The result is a table of which measure
responds to which defect, and whether the response grows with the dose. Rule stated in
advance: the hand-off's rewrite read-out stays in the profile only if it responds to at
least one kind of defect beyond its size-matched control; otherwise the cost of the next
change is reported from the static profile alone and the hand-off is kept for regression
and rescue only. *Reason:* known-groups evidence exists only in pieces and for one frontier
agent each (clean against messy, 2605.20049; insecure neighbours, 2611.11455; misleading
names, 2609.26388), nobody has seeded graded amounts of several kinds and compared
measures, and the open doubt about the rewrite read-out is exactly whether it is more than
function length. *Cost:* three chains × six kinds × two doses = 36 variants plus controls,
each checked like a chain step, 1–2 days; the hand-off arm at four runs each with the 27B is
about 160 runs, ≈ 8 h; the other measures run offline. *Replaces:* H3 as a separate
experiment (it becomes the hand-off arm of this one, with the second maintainer added when
a probe in the mid-range is available).

**Q4. Robustness suites beyond the statement.** For each chain step a second hidden suite
that the instruction implies but the first suite does not check: property-based and
differential tests against the reference, boundary inputs, error paths. Run it offline on
every stored workspace that passed the first suite; report the share that passes both.
*Reason:* the first suite is at ceiling for the 27B on four chains and is an upper bound
everywhere (34.4% of passing trials violate requirements under adaptive tests, TestJack);
latent defects are what later steps fail on (BOBA-Bench, FeatureArc), so this reads the same
thing the hand-off was meant to read, on every snapshot, without a second agent and without
its noise. *Cost:* 1–2 days of authoring for the first steps of five chains, CPU only. Every
new test is first run against the reference and against the spec text, as for the existing
suites. *Replaces:* writing harder appended steps to get off the ceiling.

**Q5. Strategies judged on the profile.** The strategy cells (plan-first, self-review, TDD,
maintainer contract) stay: comparing them is the benchmark's purpose. What changes is the
yardstick. Each is scored on the dimensions of Q1 that it does not itself optimise, and
against a budget-matched best-of-n baseline (the same tokens spent on repeated vanilla
attempts with a cheap ranker). *Reason:* in a controlled re-run, best-of-n matched or beat
prompting, planning, self-refinement and a reviewer agent at equal budget, and quality
prompting raised analyser issue counts (2610.38977); prompts move static measures without
moving correctness (2608.13742; SlopCodeBench). The earlier null for strategies was on the
hand-off pass rate, which Q2 shows could not have detected a difference. *Cost:* the stored
writer passes can be re-scored offline once Q4 exists; the baseline needs about one day of
runs. *Replaces:* contrast 2's outcome (`MaintGap`), not its question.

**Q6. Tests the agent left.** Run each workspace's own tests against the reference of the
same step (tests that fail there encode the writer's mistakes) and a time-boxed sample of
mutants of the changed files against the workspace's own tests. *Reason:* mutation score is
the validated effectiveness measure and 8–17% of LLM-written regression tests enforce the
bug (2610.11835). *Cost:* offline CPU. *Replaces:* test counts and test-to-code ratio.

### H. The hand-off measure

Written before the reframing, when the hand-off was the frame. H1, H2, H4, H5 and H6 say how
to run the hand-off as one measure of the profile in Q1; H3 is now the hand-off arm of Q3;
"primary" below means primary within the hand-off, not within the benchmark.

**H1. Unfiltered hand-offs as the primary design.** Hand off every first step, passed or not,
and report `P(chain passes | writer W, maintainer M) = p_W · c + (1 − p_W) · r`, with `p_W`
the writer's own pass rate, `c` the continuation rate on passing code (today's matrix) and
`r` the rescue rate on failing code; next to it the acceptance-bias rate (the successor ends
with the predecessor's failing tests still failing and reports success) and the share of the
predecessor's lines kept. Cells that no study has: the author on its own failed state in a
fresh session, the strong maintainer on the weak writer's failed code and the reverse.
*Reason:* SWE-Maintain, SWE-Residual, BOBA-Bench, FeatureArc and Multi-step SWE all put the
loss in inherited failure (20–53 points, 2–6×); SWE-Residual has no self cell, no capability
direction and no mitigation; and the passing filter removes about half of the 9B's first
steps and none of the 27B's, so today's writer-size null describes only the surviving half.
*Cost:* the 9B → 27B cell is `size4` (running) [finished 2026-11-18:
[E30](experiments/03-writer-size-and-quality-measures.md#e30)]. The 27B's own failed steps are stored
from
the TSUBAME writer passes (gridcalc `formulas` alone failed 11 of 24) and can be compiled with
`--min-reward -1` without a writer run; about 30–40 hand-offs × 2 runs. gridcalc needs the
cluster's context length (≈ 1–2 points); the rest fits the staging host. A different strong
model as rescuer is proposal H5. *Replaces:* the pass-anyway matrix as a secondary experiment;
the passing-prefix matrix becomes the term `c`, not the headline.

**H2. Outcomes on passing code: rewrite and regression first, pass rate as a bound.** Add
`Rewrite(P→S)` = inherited lines deleted or changed in the first step after the hand-off /
inherited source lines, and `Regress(P→S)` = share of runs in which a test of the inherited
suite fails afterwards; both per code base, tested by permutation over code bases; tokens
stay secondary. Report the writer × maintainer table of `Rewrite` with its interaction, so
that "an agent rewrites less of its own code" (CROCODIL's finding for functions) is told
apart from "weaker code is rewritten more by everyone" (what the first txnledger sample
suggests). For pass rate state the margin now: **±0.15 on the run-level pass rate**, two
one-sided tests at 0.05. For 80% power when the true difference is zero that needs about 100
independent runs per arm at a pass rate near 0.85 and about 145 near 0.75 (more if runs on
one code base turn out to be correlated; at two runs per code base they have not been so
far); the first step after a hand-off has 68 and 70 runs per arm once `size3` is in [it is:
[E26](experiments/03-writer-size-and-quality-measures.md#e26)],
so two more fresh samples of `size3`'s size on both chains reach it. *Reason:* CROCODIL (edit
size differs by author, correctness does not), the cleanliness minimal pairs (pass rate
unchanged, tokens −7–8%, revisits −34%), LibraryDesignBench (pass rates alike, downstream
code size not), SWE-Maintain (effort moves for one system only), Termination Lag (tokens are
a noisy effort measure). *Cost:* analysis on existing runs; ≈ 10 h for the two samples.
*Replaces:* `MaintGap` and `SelfBias` on pass rate as headline numbers (kept, reported with
intervals); the Spearman predictor table (dropped, see Q2). Two conditions follow from
the reframing: a read-out is reported per code base only if it repeats on that code base
(the pass rate does not, the rewrite share does), and the probe has to sit in its mid-range
on the step used (a 27B at ceiling or a 9B at floor reads nothing about the code; today that
leaves the later steps of gridcalc and jpatch `sequences` for the 27B).

**H3. Seeded minimal-pair hand-offs × maintainer capability (new experiment).** Start from
the reference after step one, so the writer's identity is out of the comparison, and build
variants that pass the same earlier hidden suite and differ in one seeded property: (a) a
latent defect the earlier suite does not reach and the next step's tests do (gridcalc's
reversed-range bug is one already); (b) contract drift, i.e. changed input validation or
error handling, the one predictor CodeThread found (OR 1.83); (c) structure only: duplicated
logic and long functions at identical behaviour, the measured style of the 9B and the
manipulation of the cleanliness study. Maintainers: 27B and 9B, later a third model.
Outcomes: pass, whether the seeded defect is still present at the end (one targeted test per
variant), `Rewrite`, tokens; the quantity of interest is the interaction of seeded property
and maintainer. *Reason:* seeded context moves outcomes by 3–35 points where the property is
a defect the next task can copy or trip over (2611.11455), each open defect multiplies
failure odds by 1.7–2.3 (BOBA-Bench), structure alone moves cost and not pass rate
(2605.20049); none of these crosses the property with maintainer capability or uses
open-weight models, and the classical maintainability experiments found exactly that
interaction with developer skill (`docs/research/metrics-survey-2026-11.md` §7). It also
replaces a correlation over a handful of code bases with a manipulation. *Cost:* three chains
(ratelimit, txnledger, jpatch) × three properties = 9 seeded variants plus 3 clean ones, each
checked like a chain step; 12 hand-offs × 8 runs × 2 maintainers = 192 runs, about 5 h for
the 27B and 11 h for the 9B. *Replaces:* writing further harder appended steps to get off the
ceiling (`audit`, more steps like `sequences`), and the exploratory predictor table.

**H4. Strategy axis moved to the hand-off.** Keep `vanilla` and add two strategies that act
where the loss is: *audit first* for the successor (check the inherited code against the
earlier instruction and its tests before extending it) and a *hand-off note* from the writer
(what is done, what is not, what was tested). Evaluate them on the failed hand-offs of
proposal H1 and the seeded ones of proposal H3, with rescue rate and acceptance bias as
outcomes and the cost on clean hand-offs next to them. The writer-side cells (plan-first,
self-review, TDD, maintainer contract) stay in the benchmark and are judged on the profile
(Q5); they are no longer judged by the hand-off pass rate. *Reason:* five chains show no
effect of those cells on that pass rate and BOBA-Bench leaves no gap for them to close there;
SWE-Residual tested no mitigation; BOBA finds an external "that's wrong" worth 8 points of
chain completion while the agent's own review is at chance; a "be careful" prompt cuts harm
and benefit alike in 2611.11455, so the false-alarm cost has to be measured, not assumed.
*Cost:* audit first with the 27B on about 180 runs, ≈ 9 h; the hand-off note needs writer
re-runs and comes second. *Replaces:* contrast 2 as run so far (its text and its null stay on
record).

**H5. A second competent model from another family.** The 9B is near the floor as a
maintainer, so "other model" and "weaker model" are the same cell today, and all three models
are one family. A model of about the 27B's capability that fits the 32 GB card (Devstral
Small 2, 24B, was the candidate named in the record of the second-model pilot,
[E20](experiments/02-budgeted-handoff-matrices.md#e20)) would give two maintainers that
both work, which is what the interaction in proposal H2 and the rescue-by-another-model cell
in proposal H1 need. *Reason:* BOBA-Bench's self-preference in review is concentrated in
one family; CROCODIL's pattern holds for four open-weight editors and not for the fifth; a
one-family result invites the obvious objection. *Cost:* one download (needs an OK), a
calibration of about half a day (it has to pass first steps), then the two-chain table,
≈ 1–1.5 days in all. *Replaces:* a cluster pass with Qwen3.6-35B-A3B as the route to a
second model.

**H6. The hand-off on a public mined set (optional, cluster).** Run writer × maintainer on
about 30 episodes of a set that ships gold states per step, SWE-Maintain (100 three-event
Python episodes with a developer history) or ChainSWE (a 27B actor resolves 21–26% there
according to CoReMem, so it is off the floor). *Reason:* the first objection to five
hand-written chains of 100–800 lines is scale; this is the only answer that is a
measurement. *Cost:* a dataset download (needs an OK), image conversion, unknown harness
work, an estimated 5–10 points. *Replaces:* mining commit triples ourselves (`docs/ideas.md`).
If it is not done, the claim is scoped to controlled chains and the
agreement with the mined studies is cited instead.

**H7. Drops and renames.** `SessionCont` stays a reported number with no experiment behind it
(ChainSWE measured the same comparison). "SelfBias" is used only when writer and maintainer
differ in the model; the same model under two scaffolds is reported as *scaffold match*.
`MaintGap` against one reference per chain is a control row with an interval, not a
finding. The hand-off pass rate is no longer reported as a score of a code base. The
one-line claim in "What Yuka claims" would be replaced by the claim in bold at the head of
this section once the user agrees; until then it stands.

**What a reviewer will ask first, and what answers it.**

| objection | answer |
|---|---|
| "Quality" is not one thing; why these measures and not others? | A profile, not a score (Q1), and an audit of each measure for repeatability, agreement and known groups (Q2) |
| The hand-off pass rate is noise | Agreed and measured (ρ = +0.18 between runs); it is dropped as a score of a code base |
| The rewrite share is function length under another name | Q3 tests it against size-matched controls, with the rule for dropping it stated beforehand |
| A strategy is being scored on the thing it was told to produce | Q5: score on the dimensions it does not optimise, against budget-matched best-of-n |
| Five author-written chains of a few hundred lines against mined sets of 3–20 steps on real repositories | Scope the claim to mechanism; show that the nulls agree with BOBA-Bench, CROCODIL and LibraryDesignBench; proposal H6 if a measurement is wanted |
| "No effect" from a few dozen runs is absence of evidence | Margin stated beforehand and the equivalence test of proposal H2; fresh-sample confirmations already in place |
| Only passing code was handed off, which removes half of the weak writer's work | Proposal H1 |
| One model family; the weak model is at the floor as a maintainer; the two models are served at different precision and context length | Proposal H5; per-test pass fractions and `Rewrite`, which do not saturate; the serving rule added to the reporting rules |
| The rewrite difference is one of about twenty quantities looked at, on one chain | It was stated before the fresh sample (`size3`) and is tested there alone; report it only if that holds |
| A hidden test decides a step through wording (ratelimit `hardening`) | Define the term in the instruction, and report results with and without that step |

## Benchmark v2 architecture (approved 2026-11-29, updated 2026-11-30)

Adopted on 2026-11-29 after `node_h` queue starvation (`128 h` on job `9542393`), the literature updates in
[`related-work.md`](related-work.md) and [`research/performance-metrics-survey-2026-11.md`](research/performance-metrics-survey-2026-11.md),
and the offline construct-validity audit in [`analysis/q2-validity-audit/report.md`](../analysis/q2-validity-audit/report.md)
(`scripts/q2_validity_audit.py`). Refined on 2026-11-30 to keep strictly validated, high-academic-value
components and drop non-essential infrastructure detours. Earlier sections above stay as written for
historical traceability.

### 1. Primary benchmark: controlled 1-step greenfield + frozen-reference brownfield suite

In a whole-chain rollout an earlier failure can change the starting point for later steps.
The [historical audit](status.md#historical-measurement-audit) found substantial variation within
configurations. Its variance decomposition cannot isolate the contribution of cascading failures.
The performance column in that analysis measures instruction count relative to the reference at
the larger input size. Benchmark v2
separates single-step code generation/maintenance from multi-step compounding (built and verified `11/11 PASS` via
`scripts/build_v2_suite.py` and `tests/test_v2_suite_and_perf.py`):

- **Greenfield suite (`tasks/v2-greenfield/`, 5 tasks):** step 1 of every chain from its initial skeleton
  (`cronspec`, `gridcalc`, `jpatch`, `ratelimit`, `txnledger`).
- **Brownfield suite (`tasks/v2-brownfield/`, 6 tasks):** later extension/hardening steps (`cronspec__from-schedule__reference`,
  `gridcalc__from-formulas__reference`, `gridcalc__from-recalc__reference`, `jpatch__from-merge__reference`,
  `ratelimit__from-keyed__reference`, `txnledger__from-persistence__reference`), **each starting from the same
  frozen cumulative reference snapshot** (`setup.sh` workspace swap) with earlier requests quoted and earlier
  hidden suites enforced as regression checks. Every configuration meets identical inherited code, enabling clean
  measurement of `Rewrite` (`hyg_lines_deleted / inherited_sloc`), regressions, probe behaviours missed,
  mutant-killing tests left, and asymptotic scaling.
- **Sample size & equivalence testing:** `n = 8–10` repeats per cell, reporting pre-stated two one-sided tests
  (TOST) equivalence margins on null contrasts (Lakens 2017; Knopov & Shvai `2610.23700`) and stratified
  permutation tests with Holm correction on directional claims.
- **Secondary whole-chain anchor:** E44 (`tsubame-matrix-quote`, completing the `35B-A3B` half on 1-GPU `TP=1`)
  and `prg`'s 256-run 5-chain matrix (`analysis/prg-matrix-quote-5chains/profile.md`) are retained as the
  multi-step sequential-compounding section.

### 2. Expanded factorial breadth (`Model Family × Scaffold × Strategy + Best-of-2 Vanilla`)

- **Models (all 1-GPU `TP=1` on TSUBAME `node_q`, `131,072` context, verified from primary sources on 2026-11-30):**
  - **Qwen family:** `Qwen/Qwen3.8-27B-FP8` (2026-08, Apache-2.0, dense; `qwen3.8-27b-fp8-rmed.env`) and
    `Qwen/Qwen3.6-35B-A3B` (2026-04, Apache-2.0, MoE; `qwen3.6-35b-a3b-tp1.env`, `791,434` KV tokens measured on 1×H100).
  - **Thinking Machines Lab family:** `thinkingmachines/Inkling-2-Mini` (released `2026-11-20`, Apache-2.0; looped MoE
    `26.4B` total / `~3.4–3.5B` active, `~20 GB` mixed NVFP4+MXFP8, `inkling-2-mini.env` with `vllm >= 0.35.0` /
    `vllm/vllm-openai:inkling-2-mini`, `--reasoning-parser inkling --tool-call-parser inkling`).
  - **Meta Muse family:** `RedHatAI/Muse-Glimmer-30B-FP8-block` / `meta-models/Muse-Glimmer-30B` (released
    `2026-08-10`, Apache-2.0; `29.6B` dense, native `131,072` context, `muse-glimmer-30b-fp8.env` /
    `muse-glimmer-30b.env` on `vllm >= 0.28.0`, `--generation-config auto --reasoning-parser muse_glimmer --tool-call-parser muse_glimmer`).
- **Scaffolds:** `mini-swe-agent` (stateless OpenAI tool-calling loop) and `Terminus-2` (stateful tmux terminal
  interaction) — covering the two primary agentic action spaces cleanly under TSUBAME's 64 MiB Apptainer
  `--writable-tmpfs` constraint without heavy third-scaffold overlay risks.
- **Strategy baseline (`Q5`):** `vanilla`, `plan-first`, `tdd`, and `maintainer` evaluated alongside an
  **unprivileged budget-matched `best-of-2 vanilla` baseline** selected from consecutive `vanilla` repeats using
  only runtime-observable signals (`normal step completion → non-empty workspace → fewer Ruff lint violations →
  lower duplication`), summing both attempts' output tokens.

### 3. Quality measures and controlled hand-offs (`Q1`, `Q2`, `Q3`)

The [Q2 archive](status.md#historical-measurement-audit) was recovered on 2026-12-17.
Of 762 attempts, 758 had scores. The [repeatability table](../paper/generated/tab_q2_repeatability.tex)
uses 264 runs in 124 groups on initially passing code and separates successor configurations.
On the rate-limit task every successor deleted one line, so inherited size alone determined rewrite
share. Report deletions alongside the ratio. Small size-adjusted correlations between outcomes
support separate reporting and cannot establish independence.

- **Dropped:** hand-off `pass` rate as a score of passing code (descriptive ICCs from −0.25 to +0.38),
  raw cross-machine wall-clock speedups (`arXiv:2607.01211`: `92%` replay failure on `SWE-Perf`), raw test counts,
  and any single composite score.
- **Retained profile layers:** (1) strict hidden-suite pass (gate), (2) spec-probe behaviours missed (`missed`),
  (3) reference-validated defect-mutant kill share (`tests`), (4) deterministic **algorithmic scaling**
  (`scripts/perf_probe.py`: Python 3.12 PEP 669 VM bytecode ratio `I(5N)/I(N)` + `tracemalloc` peak-heap ratio
  `M(5N)/M(N)`, `ICC = 1.000`, separating spec-implied scaling defects from
  unprompted scalability), (5) size-adjusted static profile (`sloc`, `function_length_mean`, `cc_mean`,
  `duplication_ratio`, `ruff_violations`), (6) brownfield rewrite share for edit volume and earlier-suite
  regression for behaviour preservation, and
  (7) total output tokens and abnormal step endings.
- **Maintenance outcomes.** [E51](experiments/05-benchmark-v2.md#e51-readout) varies the inherited
  suite on fixed code and separately varies duplication against a size control.
  [E56](experiments/05-benchmark-v2.md#e56-readout) compares 18 pairs of complete agent-generated
  starting states with vanilla successors. Its final mutation score cannot identify which inherited
  tests contributed. Repeated testing prompts for successors remain an open intervention.

### 4. Operational serving rules

- **TSUBAME:** `node_h` and `node_f` are retired; all runs target 1-GPU **`node_q=1` (`TP=1`)** at default priority
  (`-p -5`, zero priority/reservation surcharges), verified before spending points via free 3-minute trial jobs
  (`qsub` without `-g`, `scripts/tsubame/job_gpu_trial_tp1.sh`; since 2026-12-01 submitted by the user only, because the
  centre's AI-agent policy requires agents to pass `-g`, see `docs/tsubame.md`) and `job_rehearsal.sh` (`cpu_4`) after any backend or
  task change.
- **`prg` (`RTX 5090 32 GB`):** kept on its existing pinned SGLang stack for Docker image builds, zero-point
  rehearsal/smoke checks, and short-context controlled hand-off and sampling experiments; `prg` 4-bit / 65,536-context runs are never
  pooled with TSUBAME `131,072`-context runs.

### Benchmark decisions recorded on 2026-12-05

The PRG brownfield calibration identified a maintenance task with room for a correctness comparison
under Terminus-2. E54 tests TDD and vanilla on `txnledger/audit` with the same two-attempt allowance,
selector and per-attempt limits. It uses fresh runs in randomly ordered temporal blocks. This is a
single-task comparison on PRG. The TSUBAME matrix retains its own protocol. [E54 registration](experiments/05-benchmark-v2.md#e54)

For `ratelimit/hardening`, growing the live window measures the cost of servicing an increasing
number of active events. The stated memory requirement concerns discarding expired history at
fixed capacity. E53 measures that requirement with peak and live traced heap, checked against
the predecessor and repaired references. [E53 protocol and results](experiments/05-benchmark-v2.md#e53)
