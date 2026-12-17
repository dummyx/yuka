# Yuka

**Benchmark *ways of using* coding agents** — agent scaffold × open-weight model × usage
strategy — judged by the overall quality of the code they produce. Quality is read on several
layers per configuration, beyond pass/fail: hidden tests per step, the stated behaviours the code
misses (probe suites derived from the task instructions), the tests a run leaves behind (scored on
seeded defects), traditional code-quality metrics, trajectory metrics and cost. One further
candidate measure, not the goal of the project, is the hand-off: a **cross-agent / cross-model
maintainability** matrix (can agent B
extend what agent A wrote, at what cost, compared with the reference solution, and does the way
A was told to work change that?). Built on the
[Harbor](https://harborframework.com) framework; runs on Docker (`prg`) and on TSUBAME 4.0
via Harbor's Singularity/Apptainer backend.

* [`docs/overview.md`](docs/overview.md) – end-to-end research and architecture guide: evolution of questions, Benchmark v2 design, metric validity, E01–E57 findings, and codebase map (2026-12-17)
* [`AGENTS.md`](AGENTS.md) – mandatory workspace rules (primary-source verification, construct-validity gate, TSUBAME point rules)
* [`docs/status.md`](docs/status.md) – where things stand: layers, chains, Benchmark v2 suite, what is running, open points
* [`docs/experiments/`](docs/experiments/README.md) – the experiment log, one section per experiment,
  with an index
* [`docs/design.md`](docs/design.md) – architecture, task format, metric definitions, Benchmark v2 architecture (updated 2026-12-17)
* [`docs/related-work.md`](docs/related-work.md) – what the latest benchmarks and evaluation papers do (updated 2026-12-17)
* [`docs/research/paper-blueprint-2026-12.md`](docs/research/paper-blueprint-2026-12.md) – evidence, limitations and prioritized submission plan (updated 2026-12-17)
* [`paper/main.tex`](paper/main.tex) – LaTeX manuscript and exhibit generator (`scripts/build_paper_exhibits.py`, 2026-12-17)
* [`docs/ideas.md`](docs/ideas.md) – early research questions and extensions (2026-11-03)
* [`docs/tsubame.md`](docs/tsubame.md) – HPC runbook (cluster guide); `docs/research/` – the underlying surveys;
  `docs/examples/` – reports of single runs

## How it fits together

```
configs/experiments/*.yaml ──yuka matrix──► Harbor job configs (one per cell) + manifest.json
tasks/chains/<chain>/      multi-step maintenance chains, hidden per-step suites, reference solutions
        │  harbor run (docker | singularity), agent P (or oracle = reference)
        ▼
jobs/<job>/<trial>/steps/<step>/{agent/trajectory.json, verifier/reward.json, artifacts/workspace/}
        │  yuka handoff compile ──► tasks/derived/<set>/   (successor tasks starting from P's workspace)
        │  harbor run, agent S
        ▼
yuka analyze jobs/... ──► analysis/<name>/{steps.csv, trials.csv, maintainability.json, report.md}
```

The same job directories are read by the probe suites (`scripts/probes/`, run by
`scripts/probe_steps.py`), by the tests-left measure (`scripts/tests_left.py`, on the seeded defects
of `scripts/seeded/`), by the deterministic asymptotic-scaling probe (`scripts/perf_probe.py`), and
by `scripts/matrix_profile.py`, which puts the layers side by side per configuration.

## Quick start (workstation with Docker)

```bash
uv sync --extra dev --extra analysis           # Python 3.12+, installs harbor 0.25 + yuka
uv run yuka images build                       # yuka-base + one image per task/chain
uv run yuka tasks list

# 1. reference baseline + pipeline check (no model)
uv run yuka matrix configs/experiments/prg-oracle.yaml
uv run harbor run -c configs/harbor/generated/prg-oracle/prg-oracle__oracle__none__vanilla.yaml -y

# 2. agents on Yuka's own model server (SGLang here; vLLM/Apptainer profiles exist for HPC).
#    On prg the experiments add a host-network compose overlay because ufw blocks container->host traffic.
uv run yuka serve start -p prg-rtx5090-sglang          # pinned SGLang venv, generated API key, waits for /health + a tool-call probe
eval "$(uv run yuka serve env -p prg-rtx5090-sglang)"  # YUKA_BASE_URL / YUKA_API_KEY / YUKA_MODEL
uv run yuka matrix configs/experiments/prg-sglang.yaml
for c in configs/harbor/generated/prg-sglang/*.yaml; do uv run harbor run -c "$c" -y; done

# 3. hand-offs: successors continue from every predecessor snapshot (agents and reference)
uv run yuka handoff compile --job jobs/prg-oracle__oracle__none__vanilla --job jobs/prg-sglang__mswea__qwen3.8-27b__vanilla \
    --out tasks/derived/pilot --manifest configs/harbor/generated/prg-sglang/manifest.json
uv run harbor run -p tasks/derived/pilot -a mini-swe-agent -m "$YUKA_MODEL" --base-url "$YUKA_BASE_URL" --ae OPENAI_API_KEY="$YUKA_API_KEY" -y

# 4. analysis
uv run yuka analyze jobs --out analysis/pilot --manifest configs/harbor/generated/prg-sglang/manifest.json
open analysis/pilot/report.md
```

`scripts/prg/smoke.sh` runs steps 1, 3 and 4 with the oracle only (no GPU needed); `scripts/prg/model_smoke.sh` runs step 2 on one task.

## What gets measured

| layer | source | examples |
|---|---|---|
| outcome | hidden suites per step | `reward`, `step_pass_frac`, `regression_pass_frac` |
| code quality | workspace snapshot after each step | cyclomatic and cognitive complexity, maintainability index, Halstead, duplication, cohesion (LCOM4), coupling (fan-in/out, import cycles), defensive density, naming, magic numbers, docstring/annotation coverage, test assertion density, smells, Bandit/Ruff, dependencies, distance from the reference solution (line similarity, size ratio, public-API recall/drift) |
| change hygiene | snapshot vs. the state the agent started from | diff size, scratch files, baseline tests modified, dependency drift, self-churn |
| trajectory | Harbor ATIF | steps, tool mix, exploration before editing, edit/test cycles, rework, loops, errors, tokens, time, test-gaming and destructive commands, overclaiming |
| hand-offs | derived tasks on inherited code | Earlier-suite regression measures preservation. Rewrite share (`hyg_lines_deleted / inherited_sloc`) describes edits and can vary with inherited size alone. We avoid scoring a passing codebase by one successor's strict pass. |
| stated behaviours missed | probe suites per chain step (`scripts/probes/`) | failed checks grouped into behaviours, on code whose hidden suites pass or not |
| tests left | the run's own tests against seeded defects (`scripts/tests_left.py`, `scripts/seeded/`) | share of defect mutants of the reference the tests detect; tests valid on the reference |
| algorithmic scaling | Python 3.12 PEP 669 VM instruction + `tracemalloc` probes (`scripts/perf_probe.py`) | deterministic `I(5N)/I(N)` bytecode instruction ratio and `M(5N)/M(N)` peak-heap ratio (`ICC = 1.000`), separating spec-implied `O(N²)` defects from unprompted scalability |

The first five rows are computed by `yuka analyze`; the last three were added in November 2026 and are
read by separate scripts. The [Q2 audit](docs/status.md#historical-measurement-audit) covered 424 chain
profiles and 762 hand-off attempts. Of the 758 scored hand-offs, 264 contributed to the
[repeatability analysis on initially passing code](paper/generated/tab_q2_repeatability.tex)
(checked 2026-12-17).

## Agent tooling (APM)

Agent-side dependencies (MCP servers, agent packages) are declared in `apm.yml` and installed
with [APM](https://microsoft.github.io/apm/), which writes the harness configs listed under
`targets` (Claude Code: `.mcp.json`; Antigravity: `.agents/mcp_config.json`). Currently declared: the
[Zotero MCP server](https://github.com/54yyyu/zotero-mcp) (`uvx --from zotero-mcp-server zotero-mcp serve`)
in local mode, used for the related-work survey in `docs/`.

```bash
brew install apm            # or: curl -sSL https://raw.githubusercontent.com/microsoft/apm/main/install.sh | sh
apm install                 # regenerates .mcp.json and .agents/mcp_config.json from apm.yml; apm install --frozen in CI
```

Local mode needs the Zotero desktop app running with Settings → Advanced → "Allow other applications
on this computer to communicate with Zotero" ticked (writes additionally need `zotero-mcp authorize-local`).
To use the Zotero web API instead, drop `ZOTERO_LOCAL` from `apm.yml` and set `ZOTERO_API_KEY` /
`ZOTERO_LIBRARY_ID`, then re-run `apm install`.

Antigravity is an explicit-only APM target: it is installed because `apm.yml` lists it, and APM writes
its workspace config only when `.agents/` exists, so keep `.agents/mcp_config.json` tracked.

## Repository layout

See `docs/design.md#repository-map`. Tests: `uv run pytest`.

## Status

### Research findings and next steps · 2026-12-17

The [paper](paper/main.tex) asks when better agent-written tests lead to better software.
The [submission plan](docs/research/paper-blueprint-2026-12.md) maps each claim to the evidence,
lists the checks still needed and outlines a direct follow-up on test maintenance.

- **Test quality and correctness.** [E57](docs/experiments/05-benchmark-v2.md#e57-readout) covered
  2,112 attempts on 11 Python tasks from five projects, plus 192 separate diagnostic runs.
  A TDD prompt raised seeded-defect detection by 12.18 percentage points across all tasks.
  On six maintenance tasks it changed the share of specified behaviours missed by −1.09 points
  (95% interval −2.69 to +0.43, within the registered ±5 points). The
  [post-hoc task breakdown](paper/generated/tab_e57_tasks.tex) shows smaller average detection gains
  on maintenance tasks (+3.54 points) than on initial implementations (+22.48). Task mix and mutant sets differ.
- **Choosing between two attempts.** In [E55](docs/experiments/05-benchmark-v2.md#e55-readout)
  TDD passed 44/72 times with static selection and 45/72 with mutual cross-testing.
  Neither E55 nor E57 established superiority over the respective two-attempt vanilla baseline.
  These comparisons leave equivalence unresolved.
- **Later maintenance.** In [E51](docs/experiments/05-benchmark-v2.md#e51-readout), supplying
  strong suites reduced regressions from 10/48 to 1/48 on six selected JSON patch bases.
  [E56](docs/experiments/05-benchmark-v2.md#e56-readout) followed 18 initially passing pairs
  through three changes with vanilla successors. The final suites from TDD origins detected
  more seeded defects. A reduction in regressions was not established. Continuous testing remains untested.

[Project status](docs/status.md) and the [experiment index](docs/experiments/README.md) retain the
execution records. The [paper build instructions](docs/research/paper-blueprint-2026-12.md#local-verification-and-source-record)
distinguish the saved exhibits from the local analysis files required to regenerate them.

Task sets (updated 2026-11-30):
- **Whole chains (`tasks/chains/`):** five Python chains (`ratelimit`, `txnledger`, `jpatch`, `gridcalc`,
  `cronspec`; three or four steps each, 17 steps in all) plus two smoke tasks (`tasks/dev/`). Every chain's
  reference solutions are checked against its hidden suites by `tests/test_chains.py`, and every chain has a
  probe suite, seeded defects, and asymptotic-scaling probes (`scripts/probes/`, `scripts/seeded/`,
  `scripts/perf_probe.py`).
- **Benchmark v2 controlled 1-step suite (`tasks/v2-greenfield/`, `tasks/v2-brownfield/`):** five greenfield
  step-1 tasks plus six frozen-reference brownfield extension/hardening tasks with quoted earlier requests,
  built and verified by `scripts/build_v2_suite.py` (`tests/test_v2_suite_and_perf.py`).

The status text that stood here until 2026-11-24 (dated 2026-10-28, last extended on 2026-11-04:
pipeline bring-up, pilots 1 and 2 on `prg`, the first model runs, the repeat pass and the strategy
pass on TSUBAME) is now in the log, word for word:
[part 1](docs/experiments/01-first-runs.md), sections E01 to E05 and E07.
