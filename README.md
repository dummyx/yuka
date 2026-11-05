# Yuka

**Benchmark *ways of using* coding agents** — agent scaffold × open-weight model × usage
strategy — with evaluation that goes beyond pass/fail: traditional code-quality metrics,
trajectory metrics, and a **cross-agent / cross-model maintainability** matrix (can agent B
extend what agent A wrote, at what cost, compared with human-written code, and does the way
A was told to work change that?). Built on the
[Harbor](https://harborframework.com) framework; runs on Docker (`prg`) and on TSUBAME 4.0
via Harbor's Singularity/Apptainer backend.

* `docs/design.md` – architecture, task format, metric definitions
* `docs/related-work.md` – what the latest benchmarks and evaluation papers do (Oct 2026)
* `docs/ideas.md` – research questions and extensions
* `docs/tsubame.md` – HPC runbook; `docs/research/` – the underlying surveys

## How it fits together

```
configs/experiments/*.yaml ──yuka matrix──► Harbor job configs (one per cell) + manifest.json
tasks/chains/<chain>/      multi-step maintenance chains, hidden per-step suites, reference solutions
        │  harbor run (docker | singularity), agent P (or oracle = human)
        ▼
jobs/<job>/<trial>/steps/<step>/{agent/trajectory.json, verifier/reward.json, artifacts/workspace/}
        │  yuka handoff compile ──► tasks/derived/<set>/   (successor tasks starting from P's workspace)
        │  harbor run, agent S
        ▼
yuka analyze jobs/... ──► analysis/<name>/{steps.csv, trials.csv, maintainability.json, report.md}
```

## Quick start (workstation with Docker)

```bash
uv sync --extra dev --extra analysis           # Python 3.12+, installs harbor 0.25 + yuka
uv run yuka images build                       # yuka-base + one image per task/chain
uv run yuka tasks list

# 1. human baseline + pipeline check (no model)
uv run yuka matrix configs/experiments/prg-oracle.yaml
uv run harbor run -c configs/harbor/generated/prg-oracle/prg-oracle__oracle__none__vanilla.yaml -y

# 2. agents on Yuka's own model server (SGLang here; vLLM/Apptainer profiles exist for HPC).
#    On prg the experiments add a host-network compose overlay because ufw blocks container->host traffic.
uv run yuka serve start -p prg-rtx5090-sglang          # pinned SGLang venv, generated API key, waits for /health + a tool-call probe
eval "$(uv run yuka serve env -p prg-rtx5090-sglang)"  # YUKA_BASE_URL / YUKA_API_KEY / YUKA_MODEL
uv run yuka matrix configs/experiments/prg-sglang.yaml
for c in configs/harbor/generated/prg-sglang/*.yaml; do uv run harbor run -c "$c" -y; done

# 3. hand-offs: successors continue from every predecessor snapshot (agents and human)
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
| maintainability | derived (hand-off) tasks | `Maint(P→S)`, `MaintGap(P)`, `SelfBias(P)`, `Robustness(S)`, `CostTax`, session-vs-code, metric→maintainability predictors |

## Repository layout

See `docs/design.md#repository-map`. Tests: `uv run pytest`.

## Status (2026-10-28)

Task sets: four 3-step Python chains (`txnledger`, `ratelimit`, `cronspec`, `jpatch`) plus two smoke
tasks. The pilot and TSUBAME results below predate `cronspec` and `jpatch` (added 2026-11-01); every
chain's reference solutions are checked against its hidden suites by `tests/test_chains.py`.

Verified:
* reference solutions pass their hidden suites and fail without them (local simulation, `tests/`);
* `prg` (Docker): oracle on dev + chains → `yuka handoff compile` (4 derived tasks from the human
  baseline) → oracle on the derived tasks → `yuka analyze` report (`docs/examples/`);
* TSUBAME 4.0 (Harbor `singularity` backend): a CPU rehearsal (`scripts/tsubame/job_rehearsal.sh`:
  oracle on both chains × 5 attempts, a 660 s exec, sandbox/filesystem checks) gates every GPU
  run; the first real-model matrix and a three-attempt repeat pass (below) ran inside qsub
  allocations;
* every generated model config (`mini-swe-agent`, `terminus-2` on an OpenAI-compatible server)
  passes `harbor run --dry-run`.

Model serving is self-contained (`yuka serve`: SGLang/vLLM, native venv or Apptainer, own API
key). First real-model runs on `prg` against Yuka's own SGLang server (Qwen3.8-27B-NVFP4):
Terminus-2 and mini-swe-agent (via `yuka.harbor.agents:MiniSweAgentMcpFix`) both solve
`hello-yuka` with full trajectory and code metrics (`docs/examples/prg-model-smoke-report.md`).

TSUBAME 4.0 first model runs (2026-10-29/30, `configs/experiments/tsubame-smoke.yaml`,
`docs/examples/tsubame-smoke-report.md`): vLLM v0.32.0 in Apptainer via `yuka serve`, Harbor
sandboxes from SIFs, 2 scaffolds × 4 models (Qwen3.8-Flash-Next-FP8 on 4×H100, Qwen3.8-27B-FP8,
Qwen3.5-9B and 4B on one H100 each) on `hello-yuka` and both chains, 24 trials / 56 steps, all
verified. Both Qwen3.8 models solve both chains with Terminus-2 (Flash-Next also with
mini-swe-agent); the 9B/4B are near misses on validation edge cases, and the strongest cell
spends 10× the tokens of an equally successful one. Getting valid numbers took three fixes
(shared-node port collision, vLLM tool calling for mini-swe-agent, Harbor staging on XFS under
fakeroot), all in the repo and documented in `docs/tsubame.md`. A repeat pass with three attempts per cell (2026-10-30/31, `tsubame-rep.yaml`,
node_q models only) confirms the 27B as a solver of both chains under both scaffolds
(Terminus-2 with a third of the tokens) and shows the 9B/4B passing only a chain's first step,
in 1–2 of 3 attempts. Getting there cost five cluster-specific lessons, each now a guard in the
code (free port + identity check, tool-call probe, Lustre staging, exec budget, CPU rehearsal).
The strategy pass (`tsubame-strat.yaml`: mini-swe-agent × four prompting strategies × four
chains, 27B) took two runs. The first (2026-11-02, `docs/examples/tsubame-strat-run1-report.md`)
was only partly valid: 13 of 48 chain steps hit the 30-min agent timeout on the two new chains,
and a timed-out step's agent turned out to survive into the next step of its chain (Harbor
cancels the coroutine, not the sandboxed process), invalidating 8 later steps. The wrapper now
kills the agent on cancellation (a rehearsal cell with deliberate timeouts exercises that path;
Terminus-2 gets the same treatment for its tmux session, with its own rehearsal cell)
and caps one reply at 16k tokens. The rerun with 60-min steps (2026-11-04,
`docs/examples/tsubame-strat-run2-report.md`) had no timeout and no zombie: strict passes on 12
chain steps were vanilla 11, plan-first 9, tdd 9, maintainer 8, with both old chains solved by
every strategy. Its artefact was the cap: 5 steps died with mini-swe-agent's
`RepeatedFormatError` after three 16k-token reasoning replies in a row produced no tool call. The
third run (same day, `docs/examples/tsubame-strat-report.md`: 32k cap, six strikes, and the
agent's own exit status per step as `agent_exit`) is the first with no harness artefact: the cap
was hit 7 times and ended nothing, the only timeouts are three cronspec/zones steps that ran to
60 min and were killed cleanly, and strict passes were vanilla 11, plan-first 12, tdd 10,
maintainer 12, every loss on cronspec. At one attempt the ranking hangs on that one step; the
next spend should buy attempts, not configuration.

Pilot 1 on `prg` (2026-10-28, `scripts/prg/pilot.sh`: 2 agents × {vanilla, plan-first} on both
chains, then hand-off compile and successor runs) completed end to end, 24 trials / 48 steps
(`docs/examples/prg-pilot1-report.md`). It found four defects in the benchmark itself rather
than in the agents: every cell failed exactly the same hidden test on step 1 of each chain
(whitespace-only account names; clock-going-backwards semantics), plus two more on later
steps (`stats()` keys; the persistence file layout). The step instructions were tightened, and
`yuka analyze` now prints a near-miss table (`step_pass_frac`, `regression_pass_frac`) and a
"most frequently failed hidden tests" table that flags tests failed by every cell. Because no
agent trial reached reward 1.0 on a chain, the pilot-1 maintainability matrix only has the human
row: on human-written predecessor code mini-swe-agent passed 4/4 successor tasks and Terminus-2
2/4.

Pilot 2 (corrected specs, same matrix; 2026-10-29, 56 trials / 96 steps,
`docs/examples/prg-pilot2-report.md`): mini-swe-agent solved both chains under both
strategies, Terminus-2 solved both under plan-first and one of two under vanilla. Hand-off
compile produced 20 derived tasks (human + 4 agent predecessors × 4 boundaries); both
successors ran all 20. First full `Maint(P→S)` matrix: human- and mini-swe-agent-written code
was continued successfully by both successors in every case (MaintGap 0); Terminus-2-written
code had MaintGap 0.125 (plan-first) and 0.25 (vanilla). All three hand-off failures are the
same `ratelimit` test: Terminus-2 stores sliding-window events as `(timestamp, cost)` pairs,
so successors inheriting that representation return the wrong `len(window)`. Successors also
spent 1.04–2.18× the tokens on agent-written code compared with the human baseline (CostTax).
With 20 hand-offs and 3 failures the Spearman predictors are not yet meaningful.
