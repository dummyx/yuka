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

* [`AGENTS.md`](AGENTS.md) – mandatory workspace rules (primary-source verification, construct-validity gate, TSUBAME point rules)
* [`docs/status.md`](docs/status.md) – where things stand: layers, chains, Benchmark v2 suite, what is running, open points
* [`docs/experiments/`](docs/experiments/README.md) – the experiment log, one section per experiment,
  with an index
* [`docs/design.md`](docs/design.md) – architecture, task format, metric definitions, Benchmark v2 architecture (updated 2026-11-30)
* [`docs/related-work.md`](docs/related-work.md) – what the latest benchmarks and evaluation papers do (updated 2026-11-30)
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
| maintainability | derived (hand-off) tasks | `Rewrite` (`hyg_lines_deleted / inherited_sloc`, `ICC = +0.78`) and earlier-suite regression; `Maint(P→S)` pass rate on passing code has `ICC = -0.04` (`analysis/q2-validity-audit/report.md`) and is kept only as a bound |
| stated behaviours missed | probe suites per chain step (`scripts/probes/`) | failed checks grouped into behaviours, on code whose hidden suites pass or not |
| tests left | the run's own tests against seeded defects (`scripts/tests_left.py`, `scripts/seeded/`) | share of defect mutants of the reference the tests detect; tests valid on the reference |
| algorithmic scaling | Python 3.12 PEP 669 VM instruction + `tracemalloc` probes (`scripts/perf_probe.py`) | deterministic `I(5N)/I(N)` bytecode instruction ratio and `M(5N)/M(N)` peak-heap ratio (`ICC = 1.000`), separating spec-implied `O(N²)` defects from unprompted scalability |

The first five rows are computed by `yuka analyze`; the last three were added in November 2026 and are
read by separate scripts. Construct-validity checks across `424` chain runs and `762` hand-off runs are
in [`analysis/q2-validity-audit/report.md`](analysis/q2-validity-audit/report.md).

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

As of 2026-12-05 the E44 resumes are queued on TSUBAME, and PRG is running a fresh,
equal-budget test of TDD against best-of-two vanilla on a ledger maintenance request.
The completed brownfield calibration and controlled hand-offs are recorded in
[the project status](docs/status.md) and [the Benchmark v2 notebook](docs/experiments/05-benchmark-v2.md).
Every experiment since 2026-10-28, with an index (date, config, host, job ids, status, outcome):
[`docs/experiments/README.md`](docs/experiments/README.md).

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
