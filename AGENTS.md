# Workspace Rules for Yuka

These rules are mandatory across every session and directory in this repository.

## 1. Hard Rule: Never Rely on Pretrained Memory

- **Zero unverified recall:** Never rely on pretrained model memory for any external, empirical, or time-sensitive fact — including model names, Hugging Face repository IDs, release dates, architectures, parameter counts, quantization formats, CLI/serving flags (`--tool-call-parser`, `--reasoning-parser`, `--generation-config`, env vars), package/container versions (`vLLM`, `SGLang`, `Harbor`, `Apptainer`), paper claims/arXiv IDs, or cluster rules.
- **Verify from primary sources first:** Before proposing, configuring, coding, or documenting any external artifact, verify it live against primary sources (`search_web` on `huggingface.co`, `vllm.ai`, `github.com`, Zotero MCP / arXiv text, or direct local/SSH inspection) and record the verification date (`YYYY-MM-DD`) alongside the source.
- **No stale defaults:** Never recommend older models or outdated container tags out of training-cutoff familiarity. Always check current releases as of the active date before naming candidates.

## 2. Hard Rule: Strict Academic Value & Methodological Validity Gate

- **Only validated, high-value work:** Propose and execute only experiments, baselines, models, and metrics that directly strengthen Yuka's scientific claims using proper, validated methodology. Drop engineering detours that add operational risk without a distinct scientific contribution (e.g., do not port heavy third scaffolds that strain TSUBAME's 64 MiB Apptainer `--writable-tmpfs`, and do not rebuild `prg`'s 32 GB serving stack to mimic TSUBAME).
- **Construct validity before headline use:** Every quality layer must pass repeatability (`ICC`), discriminant independence (SLOC-partialled correlation), and specification–oracle checks (`analysis/q2-validity-audit/report.md`, `docs/research/performance-metrics-survey-2026-11.md`).
  - Hand-off strict `pass` on passing code has zero repeatability (`ICC = -0.04`) and is **never** used as a score of a codebase; use `Rewrite share` (`ICC = +0.78`) and earlier-suite regression instead.
  - Algorithmic efficiency is measured via deterministic Python 3.12 PEP 669 VM bytecode scaling `I(5N)/I(N)` and `tracemalloc` peak-heap scaling `M(5N)/M(N)` (`scripts/perf_probe.py`, `ICC = 1.000`), separating spec-implied superlinear defects from unprompted scalability — **never** raw cross-machine wall-clock speedups.
  - Prompted usage strategies (`plan-first`, `tdd`, `maintainer`) must be evaluated on layers they do not trivially target and benchmarked against unprivileged budget-matched `best-of-2 vanilla` (`Q5`).
- **Pre-registration & pooling discipline:**
  - Write down directional hypotheses, stratified permutation tests, Holm corrections, and TOST equivalence margins **before** reading experimental results. Keep post-hoc observations explicitly labeled as descriptive.
  - Never alter pre-stated hypotheses or historical records in `docs/experiments/*.md`.
  - Never pool runs across mismatched quantization (`4-bit` on `prg` vs `FP8`/`BF16` on TSUBAME), context limits (`65,536` vs `131,072`), or prompt protocols (unquoted vs quoted earlier requests).

## 3. Hard Rule: TSUBAME 4.0 Operational & Point Discipline

- **Centre AI-agent policy (mandatory, handbook §8):** before any TSUBAME work, read https://www.t4.cii.isct.ac.jp/docs/handbook.ja/ai_policy/ (authoritative; English at `handbook.en`) if 24 h have passed since the last read. Never treat a stored copy as current. Summary and repo gaps: `docs/tsubame.md` "AI-agent policy" (read 2026-12-01). The core rules:
  - **Limits are per user.** Counts and rates add up across all agents, subagents, sessions and watchers on this account.
  - **Scheduler.** Every `qsub`/`qdel`/`qstat`/`qrsh`/`qrstat` call runs serially, never concurrently. Poll `qstat` at most once a minute, and prefer `-hold_jid` to a watcher. Wait ≥ 2 s between `qsub` calls. Never submit ≥ 100 jobs in 5 min.
  - **`qsub` options.** Always pass `-g`. Use only options in the handbook's "Main qsub command options" table plus `-g`, `-q prior` and `-cwd`, so no `-v`. Use `-p -4`/`-p -3`, `-q prior` or `-ar` only on the user's explicit instruction.
  - **No guessing.** Do not guess TSUBAME specs or options; the TSUBAME web site is the only source, and anything else goes to the user. Do not use undocumented features. If the system disagrees with the docs, stop and tell the user.
  - **Failures.** Stop automatic retries at 3. If TSUBAME itself looks abnormal, stop new automatic work and tell the user. Never contact the help desk.
  - **Login nodes.** Run no parallel work there, nothing over 10 min except transfers, and nothing resident. Open at most 30 new SSH connections per hour in total, reusing or multiplexing sessions.
  - **Files.** Never name `/tmp` for work files; on compute nodes use `$T4TMPDIR`, home or the group disk. Keep each directory at or below 10,000 files, and transfer with `rsync`.

- **Explicit user approval for scheduler actions:** Never run `qsub` or `qdel` without the user's explicit OK for that exact action, stating the script paths, resource type, walltime (`h_rt`), and point estimate.
- **Zero extra spend:** Use only existing group points efficiently on 1-GPU `node_q=1` (`TP=1`, default priority `-p -5`). Never use paid priority surcharges (`-p -4`, `-p -3`), paid portal reservations, or paid group disk without explicit user instruction; `node_h` and `node_f` are retired for 1-GPU-capable models.
- **In-flight immutability:** While TSUBAME jobs are queued or running, do **not** sync `src/`, `tasks/`, or `configs/serving/` to TSUBAME, and do not re-materialize datasets or overwrite SIFs they read. Never sync `configs/harbor/generated/` from the laptop.
- **Preflight gates before GPU points:**
  - Test any new model config or vLLM SIF on a **free 3-minute trial job** (`qsub` without `-g`, `scripts/tsubame/job_gpu_trial_tp1.sh`, `0.00 pt`; **the user submits it, an agent never does**, since the AI-agent policy below requires `-g` on every agent submission) to verify weights, CUDA graphs, KV cache tokens, tool-call parser, and thinking-budget enforcement.
  - Run `scripts/tsubame/job_rehearsal.sh` (`cpu_4`, `~0.01 pt`) after any change to `src/`, `tasks/`, Harbor, or job scripts before submitting GPU matrices.
- **Environment safety:** Keep `unset VLLM_PORT` in `configs/tsubame.env` (`$VLLM_PORT` is parsed as an integer distributed port by `vllm/envs.py`; `port: ${VLLM_PORT:-auto}` in `configs/serving/tsubame-vllm.yaml` resolves to `auto` only when `VLLM_PORT` is unset). Keep persistent `$HOME/yuka-gs` well under the `125 GB` quota (`t4-user-info disk home`).

## 4. Hard Rule: Living Documentation Hygiene

- Keep `README.md`, `docs/status.md`, `docs/design.md`, `docs/tsubame.md`, `docs/related-work.md`, and `configs/tsubame/models/README.md` accurate, mutually consistent, and dated (`YYYY-MM-DD`) whenever models, metrics, or experiment states change.
- Treat `docs/experiments/*.md` as an immutable chronological lab notebook: append new experiments or dated addenda, never rewrite historical entries.
