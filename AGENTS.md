# Workspace Rules for Yuka

These rules are mandatory across every session and directory in this repository.

## 1. Hard Rule: Research North Star & Anti-Drift Gate

- **Fixed core subject — never drift:**
  - Yuka studies the **overall code quality produced by real coding-agent setups** (`production-grade scaffold × model × usage strategy`) **on large, real-scale codebases**, and **how that code holds up when handed off to other models and agents for continued development, modification, and maintenance**.
  - **Zero metric/strategy drift:** NEVER pivot, narrow, or re-headline the project around a single narrow proxy or single strategy — especially **NOT** TDD / test-mutant detection, static lint counts, or whatever happens to produce an easy `p < 0.05` — just because real code quality is harder to measure or earlier micro-tasks returned nulls.
  - **No streetlight effect:** Statistical tools (pre-registration, ICC, Holm, TOST) exist to verify claims honestly, NEVER as an excuse to abandon the core research question for trivial proxies. When a quality or hand-off signal looks null or noisy, **first check whether task scale, complexity, or scaffold realism is too weak for real code quality to matter** before declaring the construct unmeasurable.
  - **No silent reframing:** Never change the central thesis, paper framing, or benchmark scope without explicit user approval.

- **NO SMALL / TOY TASKS — REQUIRE LARGE, REAL-SCALE CODEBASES (strict requirement):**
  - **NEVER** propose, design, or run new experiments on small/toy tasks (e.g., 60–500 SLOC single-file or few-file libraries where an LLM can swallow the whole codebase in one pass and brute-force changes without architecture, modularity, or maintainability ever mattering).
  - The legacy 5-chain / Benchmark v2 micro-projects (`ratelimit`, `txnledger`, `cronspec`, `jpatch`, `gridcalc`; `E01`–`E57`) are **frozen historical records**. Do **not** spend further GPU hours or TSUBAME points extending them or running follow-ups on them (such as repeated-TDD continuations) unless the user explicitly overrides this rule.
  - **Every new experiment, including each pilot, must use a large, real-scale codebase.** Require thousands of source lines or more across many files, modules and directories. The complete system must be too large for the agent to read in one pass. Tasks must require agents to navigate the codebase and understand module boundaries and dependencies.
  - **The complete benchmark must include both settings.** A focused pilot can use one or both.
    1. **Greenfield** — The agent designs, builds and evolves a large system from scratch. The scaffold, model and usage strategy determine the architecture.
    2. **Brownfield** — The agent modifies a large existing repository. Use a repository from a Harbor dataset or one that meets the same scale and complexity requirements.

- **USE REAL, PRODUCTION-GRADE AGENTS / SCAFFOLDS (strict requirement):**
  - **NEVER** use toy or research-minimal harnesses (`mini-swe-agent`, `Terminus-2`) as primary agents in new experiments.
  - **Every new experiment, including each pilot, must use production-grade coding agents integrated with Harbor.** A focused pilot can use a single agent.
  - **The complete benchmark must include `opencode` (OpenCode), `pi` (Pi Agent) and at least one other strong production-grade agent.** Other registered names include `codex`, `claude-code`, `openhands-sdk`, `goose` and `qwen-coder`.
  - The local Harbor `0.25.0` registry (`harbor.agents.factory.AgentFactory.registered_names()`) confirmed these names on `2026-12-18`. Verify each selected agent against the intended live serving endpoint before collecting experimental data.
  - **Adapt the infrastructure to the science, not the reverse:** Actively adjust container images, Apptainer/Singularity pre-baking or overlays (handling TSUBAME's 64 MiB `--writable-tmpfs` cleanly), Harbor wrappers, serving configs, and execution budgets so real scaffolds and real-scale tasks run reliably. NEVER drop a real scaffold or real-scale task just to avoid infrastructure engineering.

- **Cross-model / cross-agent continuation is a first-class method:**
  - Having **other models (across distinct model families) and other real scaffolds** develop, modify, extend, or maintain code written by a predecessor remains a core experimental paradigm of Yuka.
  - The [historical Q2 audit](docs/status.md#historical-measurement-audit) (checked `2026-12-18`) measured repeatability on the first step after hand-off. The analysis of initially passing micro-projects used 264 runs in 124 groups. Each group used the same code snapshot and the same Qwen successor configuration.
  - The audit standardized results within each combination of dataset, chain and successor before combining them. Strict pass had `ICC(1,1) = -0.04`. Rewrite share (deleted lines divided by inherited source lines) had `ICC(1,1) = +0.78`.
  - Never generalize either estimate to real-scale hand-offs. Check each measure again at that scale. Report raw deletions with rewrite share because inherited size can determine the ratio.

## 2. Hard Rule: Never Rely on Pretrained Memory

- **Zero unverified recall:** Never rely on pretrained model memory for any external, empirical, or time-sensitive fact — including model names, Hugging Face repository IDs, release dates, architectures, parameter counts, quantization formats, CLI/serving flags (`--tool-call-parser`, `--reasoning-parser`, `--generation-config`, env vars), package/container versions (`vLLM`, `SGLang`, `Harbor`, `Apptainer`), agent CLI flags/packages (`opencode`, `pi`, etc.), Harbor datasets, paper claims/arXiv IDs, or cluster rules.
- **Verify from primary sources first:** Before proposing, configuring, coding, or documenting any external artifact, verify it live against primary sources (`search_web` on `huggingface.co`, `vllm.ai`, `github.com`, `harborframework.com`, Zotero MCP / arXiv text, or direct local/SSH inspection) and record the verification date (`YYYY-MM-DD`) alongside the source.
- **No stale defaults:** Never recommend older models, outdated scaffolds, or outdated container tags out of training-cutoff familiarity. Always check current releases as of the active date before naming candidates.

## 3. Hard Rule: Scientific & Methodological Discipline

- **Separate exploration from confirmation**
  - **Pilots.** Run focused pilots before committing to a large experiment with a new benchmark or scaffold. Inspect workspaces, diffs and trajectories. Check task complexity, reliable execution and measurement sensitivity. For example, check whether the verifier detects a known regression.
  - **Task selection.** Use these checks to select tasks. Record the reasons for exclusions. Never require a difference between agents to retain a task. Report null results. A failure to detect a difference does not establish equivalence.
  - **Confirmation.** Record directional hypotheses, primary and secondary outcomes, and statistical tests before reading confirmatory results. Specify stratified permutations, Holm corrections and TOST equivalence margins where applicable. Use fresh runs for confirmation. Exclude pilot observations from confirmatory tests. Label post-hoc observations as descriptive.
- **Measure quality richly and check construct validity at real scale:**
  - Evaluate real-scale code quality across outcomes that actually matter (functional correctness, regressions, design/architectural soundness, downstream modification/comprehension cost, exploration/rework under hand-off, algorithmic/resource behavior, etc.) — not just 0/1 pass rate or raw wall-clock speedups.
  - Check repeatability (`ICC`) and agreement between the specification and the oracle on real-scale tasks. Adjust for code size and other confounders. If an outcome is constant, report that its ICC cannot be estimated.
  - **Strategy comparisons (Q5).** Include outcomes that the strategy does not directly target. Compare each prompted strategy with an unprivileged `best-of-2 vanilla` baseline under the same total budget. Include the cost of both attempts. Select the result without access to hidden tests, probes or reference solutions.
  - Never rely on raw cross-machine wall-clock speedups or single unvalidated composite scores.
- **Immutability & non-pooling discipline:**
  - Never alter pre-stated hypotheses or historical records in `docs/experiments/*.md`.
  - Never pool runs across mismatched quantization (`4-bit` on `prg` vs `FP8`/`BF16` on TSUBAME), context limits (`65,536` vs `131,072`), scaffolds, or prompt protocols.

## 4. Hard Rule: TSUBAME 4.0 Operational & Point Discipline

- **Centre AI-agent policy (mandatory, handbook §8):** before any TSUBAME work, read https://www.t4.cii.isct.ac.jp/docs/handbook.ja/ai_policy/ (authoritative; English at `handbook.en`) if 24 h have passed since the last read. Never treat a stored copy as current. Summary and repo gaps: `docs/tsubame.md` "AI-agent policy" (read 2026-12-01). The core rules:
  - **Limits are per user.** Counts and rates add up across all agents, subagents, sessions and watchers on this account.
  - **Scheduler.** Every `qsub`/`qdel`/`qstat`/`qrsh`/`qrstat` call runs serially, never concurrently. Poll `qstat` at most once a minute, and prefer `-hold_jid` to a watcher. Wait ≥ 2 s between `qsub` calls. Never submit ≥ 100 jobs in 5 min.
  - **`qsub` options.** Always pass `-g`. Use only options in the handbook's "Main qsub command options" table plus `-g`, `-q prior` and `-cwd`, so no `-v`. Use `-p -4`/`-p -3`, `-q prior` or `-ar` only on the user's explicit instruction.
  - **No guessing.** Do not guess TSUBAME specs or options; the TSUBAME web site is the only source, and anything else goes to the user. Do not use undocumented features. If the system disagrees with the docs, stop and tell the user.
  - **Failures.** Stop automatic retries at 3. If TSUBAME itself looks abnormal, stop new automatic work and tell the user. Never contact the help desk.
  - **Login nodes.** Run no parallel work there, nothing over 10 min except transfers, and nothing resident. Open at most 30 new SSH connections per hour in total, reusing or multiplexing sessions.
  - **Files.** Never name `/tmp` for work files; on compute nodes use `$T4TMPDIR`, home or the group disk. Keep each directory at or below 10,000 files, and transfer with `rsync`.

- **Explicit user approval for scheduler actions:** Never run `qsub` or `qdel` without the user's explicit OK for that exact action, stating the script paths, resource type, walltime (`h_rt`), and point estimate.
- **No unauthorized surcharges (use existing group points boldly for high-value work):** Spend existing group points on experiments that genuinely matter (preferring 1-GPU `node_q=1`, `TP=1`, default priority `-p -5` for 1-GPU-capable models, and discussing larger allocations with the user if a larger model or workload justifies them). Never use paid priority surcharges (`-p -4`, `-p -3`), paid portal reservations, or paid group disk without explicit user instruction.
- **In-flight immutability:** While TSUBAME jobs are queued or running, do **not** sync `src/`, `tasks/`, or `configs/serving/` to TSUBAME, and do not re-materialize datasets or overwrite SIFs they read. Never sync `configs/harbor/generated/` from the laptop.
- **Preflight gates before GPU runs:**
  - Test any new model config or vLLM SIF on a **free 3-minute trial job** (`qsub` without `-g`, `scripts/tsubame/job_gpu_trial_tp1.sh`, `0.00 pt`; **the user submits it, an agent never does**, since the AI-agent policy requires `-g` on every agent submission) to verify weights, CUDA graphs, KV cache tokens, tool-call parser, and thinking-budget enforcement.
  - **Before GPU experiments, including pilots, require a successful CPU rehearsal.** Run [`scripts/tsubame/job_rehearsal.sh`](scripts/tsubame/job_rehearsal.sh) (`cpu_4`, `~0.01 pt`) with explicit user approval. Repeat the rehearsal after changes to `src/`, `tasks/`, Harbor, scaffolds or job scripts.
  - Test **each planned scaffold in its intended task image**. Check installation, configuration, available writable space, startup and shutdown. Verify that no agent process remains after cancellation. Extend the rehearsal if it omits a scaffold or a check. Do not submit the GPU experiment until all required checks pass.
- **Environment & storage safety:** Keep `unset VLLM_PORT` in `configs/tsubame.env` (`$VLLM_PORT` is parsed as an integer distributed port by `vllm/envs.py`; `port: ${VLLM_PORT:-auto}` in `configs/serving/tsubame-vllm.yaml` resolves to `auto` only when `VLLM_PORT` is unset). Monitor `$HOME` disk usage under the `125 GB` quota (`t4-user-info disk home`), especially when adding new SIFs or real-scale task images.

## 5. Hard Rule: Living Documentation Hygiene

- Keep `README.md`, `docs/status.md`, `docs/design.md`, `docs/tsubame.md`, `docs/related-work.md`, and `configs/tsubame/models/README.md` accurate, mutually consistent, and dated (`YYYY-MM-DD`) whenever models, scaffolds, tasks, metrics, or experiment states change.
- Treat `docs/experiments/*.md` as an immutable chronological lab notebook: append new experiments or dated addenda, never rewrite historical entries.
