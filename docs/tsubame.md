# Running Yuka on TSUBAME 4.0

The cluster guide: access, scheduler, storage, containers, set-up, the rules for spending points, the
CPU rehearsal, how a model run is planned, and the known issues. Until 2026-11-24 this file also held
the record of every experiment; those records are now in the [experiment log](experiments/README.md)
(one section per experiment, with an index), and the current state of the project is in
[`status.md`](status.md). References elsewhere that still name a section of this file are resolved by
the table at the [end](#where-the-experiment-records-went).

Facts verified on 2026-10-28/29 from `login1` (user `un02636`, group `tga-aca-bench`, ~160 points;
group disk not yet allocated) and from the user handbook (https://www.t4.cii.isct.ac.jp/docs/,
re-read in full on 2026-10-29; see also `docs/research/tsubame4-execution.md`). Every rule below
has a counterpart in `scripts/tsubame/` or `configs/tsubame.env.example`.

**Contents:** [Scheduler](#scheduler-altair-grid-engine) · [Storage](#storage) ·
[Containers](#containers) · [Component versions](#component-versions-checked-2026-10-29) · [One-time
setup](#one-time-setup) · [Staging](#staging-images-and-weights-job_build_sifssh) · [Rules for spending
points](#rules-for-spending-points-agreed-2026-10-31) · [CPU
rehearsal](#checks-before-spending-points-the-cpu-rehearsal) · [Model
runs](#model-runs-one-model-per-allocation) · [Full runs](#full-runs) · [Known
issues](#known-harborapptainer-issues-to-watch) · [Scheduler incidents](#scheduler-incidents) · [Lessons
from the log](#lessons-recorded-in-the-experiment-log) · [Moved
sections](#where-the-experiment-records-went)

## Scheduler (Altair Grid Engine)

* `qsub -g tga-aca-bench -l <type>=<n> -l h_rt=HH:MM:SS script.sh`; `-l` resource and `h_rt`
  are mandatory, one resource type per job. **24 h hard limit**, longer only via portal
  reservations. `-hold_jid` chains jobs; `-p -5` is the default priority (`-4`/`-3` cost more).
* Resource types used here: `cpu_4/8/16` (0.015/0.03/0.06 pt/h; 20/40/83 GiB local scratch,
  9.2/18.4/36.8 GB RAM), `gpu_1` (1×H100, 8 cores, 96 GB, 0.2 pt/h), `node_q` (1×H100, 48 cores,
  192 GB, 415 GiB scratch, 0.25 pt/h), `node_f` (4×H100, 192 cores, 768 GB, 1.0 pt/h);
  `node_h` (2×H100, 0.5 pt/h by the charging table) exists and is first planned for the second model
  (2026-11-16); an H100 here reports 95,830 MiB.
* Billing = nodes × type coefficient × priority coefficient × (0.7 × max(actual, 300 s) +
  0.1 × requested) / 3600: a fully used node_f hour ≈ 0.8 pt, unused requested time costs 0.1×,
  minimum 5 min. Request honest wall times.
* **Trial runs**: submit *without* `-g` → free, ≤ 3 min, ≤ 2 resource units, one at a time.
  `scripts/tsubame/job_gpu_trial.sh` uses this to prove `apptainer exec --nv` on the vLLM SIF
  before any node_q/node_f points are spent. *(2026-12-01: the AI-agent policy requires an agent to
  always pass `-g`, so only the user submits trial runs; see [AI-agent
  policy](#ai-agent-policy-handbook-8-read-2026-12-01).)*
* Limits (2025-12): 30 running jobs per user on weekdays (100 at weekends), 2000 queued,
  node_f rarely backfills (busy season Oct–Mar), `node_q`/`cpu_*` schedule quickly.
* **Queue waits so far and what can shorten them** (collected 2026-11-26; waits from the experiment records,
  prices from the centre's pages https://www.t4.cii.isct.ac.jp/en/fare_overview and /en/resource-limit, read
  2026-11-26; the handbook host did not resolve that day):

  | type | request | waited | job |
  |---|---|---|---|
  | `node_q` | 1 GPU | 7.3 h | 9323815 (2026-11-09) |
  | `node_q` | 1 GPU | 22.9 h, 23.7 h | 9365421, 9365422 (2026-11-12) |
  | `node_q` | 1 GPU, six jobs | 11.4 to 11.9 h | 9378894 … 9378902 (2026-11-14) |
  | `node_q` | 1 GPU | 36 h | 9449946, 9449947 (2026-11-18) |
  | `node_q` | 1 GPU, 11 h and 16 h | 16.4 h | 9542390, 9542392 (2026-11-24) |
  | `node_h` | 2 GPUs, 3 h | 14.8 h | 9413725 (2026-11-16) |
  | `node_h` | 2 GPUs, 3 h | 50 h | 9500086 (2026-11-21) |
  | `node_h` | 2 GPUs, 9 h | 128 h (cancelled without starting, 2026-11-29) | 9542393 (2026-11-24) |
  | `node_q` | 1 GPU, 10 h and 15 h | 4.95 h | 9618209, 9618210 (2026-11-29/30) |

  On 2026-11-26 23:10 the cluster had 1,157 jobs running and 2,294 waiting. The `prior` value `qstat` shows for
  job 9542393 was 0.55256 at submission and is 0.55256 after 58 h, so a job here does not seem to gain priority by
  waiting (an inference from that one number). Stated by the centre: a job can run "with higher priority" for
  twice or four times the points (`-p -4`, `-p -3`); a node reservation costs about 1.25 to 10 times a normal
  run "depending on reservation timing and season", reserves whole nodes for a set date and time, and in the busy
  period (October to March) is limited to 20 nodes for all users, 96 h per reservation and 960 node hours per
  group; points are valid until the end of the fiscal year (end of March) and are not carried over. Not found
  on those pages: the price of a given reservation (the portal shows it when one is made), whether a queued
  job's priority can be changed afterwards, and any rule that shorter jobs start sooner.
* **The second model may fit one GPU** (2026-11-26, from the saved server logs; an estimate, not yet run).
  `qwen3.6-35b-a3b.env` asks for `node_h` with TP=2 because on one H100 the weights leave about 17 GiB for the
  KV cache "against the ≈47 GB the 27B used". That compared GiB, not tokens. The logs give: the 35B-A3B on two
  GPUs has a KV cache of 4,816,645 tokens in 2 × 48.48 GiB (about 50k tokens per GiB), and job 9500086 used
  11 % of it on average and 19 % at most with up to 16 requests (first gridcalc steps only). The 27B on one GPU
  has 826,356 tokens in 52.51 GiB (about 16k tokens per GiB), and jobs 9542390 and 9542392 (whole chains, 8
  requests) used at most 76 % and 46 % of it, about 630k and 380k tokens. On one GPU the 35B-A3B would keep
  about 83.8 − 2 × 34.0 − 1.1 ≈ 15 GiB, about 735k tokens: close to what the 27B has, and above the 27B's
  whole-chain peak at 8 requests. Not known: the 35B-A3B's own cache use on whole chains, and its speed on one
  GPU. When the cache is full vLLM makes requests wait; it does not fail them. If this holds, the model runs
  as two `node_q` jobs (one per scaffold, as the 27B) at the same price per hour as one `node_h`.

  > *Measured on 2026-11-30 (`qwen3.6-35b-a3b-tp1.env`, free trials 9618006/9618033 and job 9618209 on `r4n6`):*
  > `Qwen/Qwen3.6-35B-A3B` loads `65.45 GiB` in `46.58 s` on `1×H100` (`node_q=1`), captures CUDA graphs, and
  > allocates **`791,434` KV cache tokens in `15.95 GiB`** (`6.04×` 131,072 max len). `node_h` (`9542393`,
  > cancelled after 128 h `qw`) is retired; all 30B-class models run on `node_q=1` (`TP=1`).
* `qacct -j <id>` after the fact: `exit_status 137` + high `maxvmem` = killed for memory.
  `$T4TMPDIR` (node-local NVMe) is **deleted at job end**; `/tmp` must not be written directly
  (use `$TMPDIR`/`$T4TMPDIR`); `module purge` before any `module load`; `-V` breaks modules.
* Prohibited: cron, servers on login nodes, `qstat` polling every few seconds (our waiters
  poll every 4–5 min), mass submissions, processes > 10 min or > 4 GB on login nodes (so the
  Harbor orchestrator, `uv sync`-heavy work, SIF builds and downloads all run inside jobs; login
  nodes also cap a user at 150 processes, hence the `RAYON_NUM_THREADS=4` settings).
  For agents, the stricter [AI-agent policy](#ai-agent-policy-handbook-8-read-2026-12-01) also applies:
  `qstat` at most once a minute and serially, at most 30 new SSH connections per hour, and no parallel
  work on login nodes.

The charging rule with a worked example, and what the ledger shows at submission and after settlement,
are under [Rules for spending points](#rules-for-spending-points-agreed-2026-10-31).

## Storage

* Home + work share **125 GiB** (Lustre SSD); group disk is bought monthly (`/gs/bs` HDD in
  1 TB units at 0.5 pt/TB/month, `/gs/fs` SSD in 100 GB units at 0.2 pt/100 GB/month, fare
  overview 2026-10-30), only by the **group manager** in the portal (Manage your group →
  Detailed Display → group disk setting → Resize); an increase applies from the current month
  and is charged to fiscal-year end, a decrease is refunded from the next month, and 1 TB
  brings 2 M inodes. Exceeding a group quota revokes all access, including delete, at month
  start. Until the group buys disk, Qwen3.8-Flash-Next (186 GB) cannot be cached and is
  parked: each of its jobs would re-download the weights for 0.3–0.5 pt of node_f. Lustre is hostile to many small files: Harbor job dirs
  go on home for now and should be tarred before archiving; Apptainer caches and the vLLM
  scratch (`/root`, `/tmp` inside the container) live on `$T4TMPDIR`.
* With no group disk yet, `configs/tsubame.env` points `YUKA_GS` at `$HOME/yuka-gs`
  (task SIFs ≈ 5 × 0.4 GB, vLLM image ≈ 10 GB; on 2026-11-29 unused `Qwen3.5-9B`, `Qwen3.5-4B` and `tars/`
  were deleted to free 30.1 GB, staging `Qwen3.8-27B-FP8` [29 GB] + `Qwen3.6-35B-A3B` [67 GB] persistently
  at `109 / 125 GB` used [`16 GB` free]. Later `node_q` models — `Inkling-2-Mini` [~20 GB] and
  `Muse-Glimmer-30B-FP8` [~34 GB] — swap in within the 125 GB quota; Flash-Next's 186 GB stays parked).

## Containers

* Apptainer 1.4.0 is the only runtime (no Docker). `--nv` binds the host driver; no CUDA
  module is needed for containers. `--fakeroot` runs root-mapped (no `/etc/subuid`), which
  Harbor's singularity backend uses. Images must have glibc ≥ 2.34 (RHEL 9 host fakeroot).
* **`sessiondir max size = 64`** in `/etc/apptainer/apptainer.conf`: the `--writable-tmpfs`
  overlay Harbor gives every sandbox is 64 MiB. Agent toolchains therefore cannot be installed
  at trial start; `yuka-base:0.2` pre-bakes mini-swe-agent 2.4.6 (+ `mcp`) and
  `yuka.harbor.agents:MiniSweAgentMcpFix` skips Harbor's install when it finds it. The vLLM
  server container gets real scratch directories bound as `/root` and `/tmp` instead.
* Default bind paths are only `/etc/localtime` and `/etc/hosts`; Harbor suppresses even those
  (`--no-mount bind-paths`). The jobs pass `singularity_no_mount=home,tmp` and
  `job_rehearsal.sh` checks DNS inside the sandbox both ways.
* Login nodes cannot build SIFs (`mksquashfs` needs more threads than the 150-process cap);
  `job_build_sifs.sh` converts tarballs and pulls `vllm/vllm-openai:${VLLM_IMAGE_TAG}` on `cpu_16`.
* **Shared nodes share `localhost`.** `node_q`, `node_o`, `gpu_1`, `gpu_h` and `cpu_*` jobs are
  slices of a physical node, so other users' jobs on the same node see the same ports. On
  2026-10-29 our first 27B job found port 8000 already taken by another user's vLLM (serving a
  different model); our server died on bind while the foreign one answered the health check,
  and both cells ran against the wrong endpoint. `yuka serve` now picks a free port
  (`port: auto`), refuses a fixed port that is in use, and only reports ready when `/v1/models`
  lists *our* served model. Only `node_f` gives a whole node. **Never `export VLLM_PORT=auto` in shell
  env:** vLLM's own `vllm/envs.py:get_vllm_port` parses `$VLLM_PORT` inside Apptainer as an integer
  distributed port and crashes on `"auto"` (jobs 9618209/9618210, 2026-11-30; `configs/tsubame.env` now
  runs `unset VLLM_PORT` and `src/yuka/serving.py` strips non-integer `VLLM_PORT` from child env).
* **vLLM must have tool calling on for mini-swe-agent.** mini-swe-agent 2.x sends OpenAI
  function calls (`tool_choice: auto`); vLLM answers HTTP 400 (`"auto" tool choice requires
  --enable-auto-tool-choice and --tool-call-parser`) unless both flags are set, and the agent
  dies at step 1 of every trial. The 2026-10-29 first pass lost all four mswea cells this way
  while Terminus-2 (plain text) was fine. `tsubame-vllm` now sets `enable-auto-tool-choice`
  and `tool-call-parser: qwen3_coder` (the parser the Qwen3.5 cards and the Qwen3.8 cookbook
  prescribe; `VLLM_TOOL_PARSER` overrides it). Since 2026-10-30 `yuka serve start --wait`
  also sends a **probe** once the server is up: one chat completion with a dummy tool and
  `tool_choice: auto`, i.e. the shape of a mini-swe-agent step. An HTTP error fails the start
  (the job script then prints the server log and exits before any cell runs); the probe's
  result is recorded in `endpoint.json` and the start output. `yuka serve probe -p <profile>`
  repeats it on a running server; `probe: chat` or `probe: none` in a profile relaxes it.
  Still worth reading first in a finished job: the mswea `hello-yuka` reward, which must be 1
  for every model.
* **One `exec` is capped at 600 s by Harbor's singularity backend.** `SingularityEnvironment.exec`
  sends each command as one HTTP request to its in-sandbox exec server with a 600 s timeout unless
  the caller passes `timeout_sec`. mini-swe-agent is a single long `exec` (Harbor's agent passes no
  timeout), so every step longer than 10 min was cut off and reported as
  `AgentTimeoutError: Agent execution timed out after 1800.0 seconds`, although the task's agent
  timeout is 1800 s; the state at 600 s was still verified, so some cut-off steps scored 1.
  Terminus-2 is unaffected (many short tmux execs; steps of 1600 s ran fine). This hit 3 of 21
  mswea chain steps in the first pass (27B ×2, Flash-Next ×1) and 14 of 42 in the repeat pass
  (27B 11, 9B 3), i.e. the first-pass 27B·mswea ratelimit loss was partly a truncation. Docker on
  `prg` has no such cap. `MiniSweAgentMcpFix` now passes `exec_timeout_sec` (default 7200) on
  every exec so Harbor's own agent timeout is the binding limit; the truncated mswea cells were
  moved to `jobs/invalid/exec-timeout-600/` and rerun.
* **Harbor's staging directory must not be on XFS.** With no `/etc/subuid` entry, Apptainer runs
  `--fakeroot` as "fakeroot command combined with root-mapped namespace": every sandbox process
  has `libfakeroot.so` preloaded and a `faked` daemon that records file modes by device+inode.
  Harbor copies artifacts *out* through `/staging` (recorded by `faked`), the host deletes them,
  and on XFS (`$T4TMPDIR`) the next upload's files get the freed inode numbers back, so `faked`
  reports a plain file as a directory and `cp -r /staging/tests/. /tests/` fails with
  `Not a directory`; Harbor then aborts the remaining steps. On 2026-10-29 this hit 6 of 16
  chain trials (never a single-step task; the uploads come after the downloads only in
  multi-step trials). Reproduced on the login node: 13/60 upload rounds fail on XFS, 0/60 on
  Lustre, 0/40 on tmpfs. The job scripts therefore run Harbor with
  `TMPDIR=$YUKA_GS/tmp/harbor-$JOB_ID` (Lustre, removed in the exit trap) while vLLM scratch
  stays on NVMe. Not `/dev/shm`: compute nodes mount it `noexec` and Harbor execs
  `/staging/bootstrap.sh` from the staging dir (`Permission denied`, sandbox never starts).
* Network: compute nodes reach the internet directly (SINET6; NAT 131.112.133.241/242), so
  `apptainer pull`, `hf download` and `uv` work inside jobs. Apptainer shares the host
  network namespace: the vLLM server on `127.0.0.1:8000` is reachable from every sandbox.

* **Harbor singularity backend, audited 2026-10-31** (`harbor/environments/singularity/`): one
  exec = one HTTP POST to an in-sandbox FastAPI server; with `timeout_sec` unset the client gives
  up after 600 s and the container process is *not* killed (it keeps one of the server's 40
  worker threads); with `timeout_sec` set the command runs under `timeout --signal=TERM N` and rc
  124 is passed through, not raised. stdout is buffered whole (nothing streams, stderr merged,
  `ExecResult.stderr` always None). `--writable-tmpfs` has no size argument, so the overlay is the
  site's `sessiondir max size` (64 MiB) and it also holds `/tmp`, through which Harbor's tar-based
  directory transfers go. `bootstrap.sh` runs `apt-get update` at every sandbox start and
  pip-installs uvicorn/fastapi if the image lacks them (network needed at trial start). Uploads
  are `cp -r /staging/<name>/. <target>/` executed as the default user via `su`; the image cache
  is a fresh `mkdtemp` per environment unless `singularity_image_cache_dir` is set (we set it).
  Memory limits apply only when the task config declares one.

## Component versions (checked 2026-10-29)

Pick the newest release at setup time and record it here; the first draft of this runbook shipped a
year-old model and a six-month-old vLLM because defaults were copied without checking.

| component | pinned | where | newest seen | note |
|---|---|---|---|---|
| vLLM image | v0.32.0 (2026-10-18) | `configs/tsubame.env` `VLLM_IMAGE_TAG` | v0.32.0 | CUDA 13.0 image; driver 580.105 on nodes is sufficient |
| SGLang image | v0.5.22 | `job_build_sifs.sh` (`PULL_SGLANG=1`) | v0.5.22 | prg venv runs 0.5.20; untested on TSUBAME |
| Harbor | 0.25.0 | `pyproject.toml`, `setup_home.sh` | 0.25.0 | |
| mini-swe-agent | 2.4.6 | `images/base/Dockerfile`, experiment kwargs | 2.4.6 | pre-baked in `yuka-base:0.2` |
| uv (in image) | 0.13.6 | `images/base/Dockerfile` | 0.13.6 | |
| uvicorn / fastapi | 0.54.0 / 0.162.0 | `images/base/Dockerfile` | same | Harbor's exec server venv |
| pytest (in image) | 9.2.0 | `images/base/Dockerfile` | 9.2.0 | both chains' suites pass under it |
| base OS | ubuntu:24.04, pinned by digest since 2026-11-15 | `images/base/Dockerfile` | 26.04 LTS exists | kept on 24.04 LTS (glibc 2.39 ≥ host 2.34); revisit |
| models | Qwen3.8-27B-FP8, Qwen3.8-Flash-Next-FP8 (Aug 2026), Qwen3.5-9B/4B (Feb 2026) | `configs/tsubame/models/` | | Qwen3.8 has no small variant |

> *Clean-up note, 2026-11-24 (extended 2026-11-30):* the table is as checked on 2026-10-29. Recorded since
> then in the log: the `-rmed` model env of the 27B (effort `medium`,
> [E09](experiments/02-budgeted-handoff-matrices.md#e09)); Qwen3.6-35B-A3B as a second model, first on
> `node_h` with tensor parallel 2 (`qwen3.6-35b-a3b.env`, [E20](experiments/02-budgeted-handoff-matrices.md#e20))
> and since 2026-11-29 on `node_q=1` with `TP=1` (`qwen3.6-35b-a3b-tp1.env`, [E44](experiments/04-strategies-models-quoted-protocol.md#e44));
> three more chains (cronspec and jpatch since 2026-11-01, gridcalc since 2026-11-15) whose suites run under
> the same image. Primary-source check on **2026-11-30**: newest stable `vLLM` release is **`v0.34.0`**
> (mid-Nov 2026: Model Runner V2 only, extensible KV cache default, `--block-size 64`); Benchmark v2 adds
> `thinkingmachines/Inkling-2-Mini` (released `2026-11-20`, Apache-2.0, `inkling-2-mini.env`, requires
> `docker://vllm/vllm-openai:inkling-2-mini` / `v0.35.0+` nightly) and `RedHatAI/Muse-Glimmer-30B-FP8-block` /
> `meta-models/Muse-Glimmer-30B` (released `2026-08-10`, Apache-2.0, `muse-glimmer-30b-fp8.env`, supported on
> `vllm >= 0.28.0` including staged `v0.32.0`).
> **Primary-source update (2026-12-08):** `vLLM v0.35.0` is now released with native `thinkingmachines/Inkling-2-Mini` and `Muse-Glimmer-30B` support (CUDA 13.2.1; NVIDIA CUDA 13.x minor-version compatibility supports Linux driver `>= 580`, matching TSUBAME's `580.105`, with `VLLM_ENABLE_CUDA_COMPATIBILITY=1` bundled if needed). E44 has finished, so `vllm-openai-v0.35.0.sif` can be staged alongside `v0.32.0.sif` and verified via user-submitted free trials.

## One-time setup

```bash
# laptop: copy the repo (git clone on the login node also works)
rsync -az --exclude .venv --exclude /jobs --exclude /build --exclude /analysis --exclude /logs --exclude /configs/harbor/generated ./ tsubame:~/yuka/
# never sync configs/harbor/generated: it holds the laptop's expanded manifests (absolute /Users paths, model
# "unset-model"); the job script regenerates from them if `yuka matrix` fails on the node (job 9305854, 2026-11-08)
# anchor the excludes with a leading slash: a bare `--exclude analysis` also skips src/yuka/analysis/
ssh tsubame 'bash ~/yuka/scripts/tsubame/setup_home.sh'          # uv, python 3.12, harbor 0.25, yuka venv
```

`setup_home.sh` writes `configs/tsubame.env` from the example. While no group disk is
allocated it points `YUKA_GS` at `$HOME/yuka-gs` (done on 2026-10-28); switch it to
`/gs/bs/tga-aca-bench/yuka` once the group buys storage, since model weights and job
outputs will not fit in the 125 GB home quota. Login nodes cap a user at ~150 threads, so
the scripts set `RAYON_NUM_THREADS`/`UV_CONCURRENT_*` small; `uv` crashes otherwise.

## Staging: images and weights (`job_build_sifs.sh`)

Task images are built with Docker on `prg`, exported as tarballs, relayed through the laptop
(prg has no route to TSUBAME) and converted to SIF on a compute node; the same job pulls the
vLLM image and downloads the model weights (compute nodes have internet):

```bash
ssh prg 'cd ~/yuka-bench && uv run yuka images build'                   # yuka-base:0.2 + yuka-task-*
# cronspec and jpatch (added 2026-11-01): images rebuilt, tarballs relayed and SIFs built on
# 2026-11-01 (job 9224452: 46 s on cpu_16 with a 30-min request, 0.02 pt deducted at submission,
# settles to ≈0.007). All four chains are materialised against $SIF_DIR in ~/yuka/build/tasks/chains.
# For a new or changed chain: relay its image, then rerun the job; with the vLLM image and weights
# already staged it only converts new tarballs, so request 30 min, not the script's 2 h default.
bash scripts/images/relay_to_tsubame.sh yuka-task-cronspec:latest yuka-task-jpatch:latest   # or no args: every yuka-task-* image
ssh tsubame 'cd ~/yuka && qsub -g tga-aca-bench -l h_rt=00:30:00 scripts/tsubame/job_build_sifs.sh'   # cpu_16, ≈0.01 pt
```

Idempotent: existing SIFs and weights are skipped (`-v REBUILD_SIFS=1`, `-v REDOWNLOAD_MODEL=1`,
`-v TARS_DIR=/nonexistent` to pull only the server image and weights). `HF_MODEL`,
`VLLM_IMAGE_TAG` and the paths come from `configs/tsubame.env`.

Then pin the datasets to the SIFs (derived hand-off datasets reuse the chain image, so they
only need materialising, never rebuilding):

```bash
uv run yuka tasks materialize tasks/chains --out build/tasks/chains --sif-dir $SIF_DIR
uv run yuka tasks materialize tasks/derived/pilot --out build/tasks/derived-pilot --sif-dir $SIF_DIR
```

## AI-agent policy (handbook §8, read 2026-12-01; re-read live 2026-12-08)

The centre publishes rules that every AI agent acting on TSUBAME4 for a user must follow, and asks users to
hand them to their agents: "8. Use of TSUBAME by AI Agents",
https://www.t4.cii.isct.ac.jp/docs/handbook.ja/ai_policy/ (authoritative, checked live 2026-12-17) and
https://www.t4.cii.isct.ac.jp/docs/handbook.en/ai_policy/. Both were read in full on **2026-12-01 19:10 JST**, and
the authoritative Japanese page (`Last Modified: 2026-12-07`) was re-read in full on **2026-12-08** (all substantive rules below match). Below is a summary, not a copy. The policy says it can change, so
**an agent must read the live page again before doing TSUBAME work if 24 h have passed since the last
read.** This summary, memory and earlier conversations do not count as the current version. If the page cannot
be reached, the last version read applies, and any operation whose permission is unclear is treated as not
permitted. If the Japanese and English pages ever differ, follow the Japanese one.

* **Scope (§8.1).** Every count, rate and limit below applies per *user*. Operations from all agents, subagents,
  sessions and connections run for this account are added together: Claude sessions, the Antigravity sessions
  and their crons, and any watcher scripts.
* **Fair share (§8.3).** All TSUBAME4 usage rules, prohibited activities and resource limits apply as well. A
  published limit does not mean resources may be used up to it; use only what is needed.
* **Uncertainty (§8.4).** Do not guess TSUBAME-specific specs, limits, options, paths or resource types.
  - For the scheduler, accounting, resource management and other TSUBAME-specific commands, the TSUBAME4 web
    site is the only accepted source. Do not rely on external sites, `man` pages, `--help` output or observed
    behaviour for them.
  - A feature the site does not document must not be used, even if it exists on the system.
  - If something cannot be confirmed on the site, ask the user.
  - Do not raise resources, parallelism, job counts, frequency or retries to get past an error without a
    reason.
  - If the system behaves differently from what the site says, stop and tell the user. Do not work it out from
    the behaviour.
* **Abnormal conditions (§8.5).**
  - Before repeating a failed operation, find its cause.
  - Automatic retries of the same or an equivalent operation stop at **3**.
  - If TSUBAME itself looks wrong (a system error, an odd response, a large slowdown), start no new automatic
    work and tell the user. Errors in our own programs, such as a compile error, a failing test or a nonzero
    exit, are not abnormalities of this kind.
  - If it is unclear whether something is normal, ask the user.
  - **An agent never contacts the TSUBAME help desk.**
* **Scheduler (§8.6).** Every `qsub`/`qrsh`/`qdel`/`qstat`/`qrstat` call runs **serially**. One call must finish
  before the next starts. This holds across processes, shells, subagents and sessions, so funnel all scheduler
  calls through one place.
* **Job submission (§8.7).**
  - No benchmarks, stress tests or limit probes of TSUBAME itself without an administrator's permission.
    Measuring our own program's time, GPU use and memory within normal use is allowed, but not by loading
    shared resources on purpose.
  - **Allowed `qsub`/`qrsh` options:** only those in the handbook's "Main qsub command options" table (5.2.1.2:
    `-l <type>=<n>`, `-l h_rt`, `-N`, `-o`, `-e`, `-j y`, `-m`, `-p`, `-t`, `-hold_jid`, `-ar`, `-V`) plus
    `-g`, `-q prior` and `-cwd`. Nothing else, including `-v`.
  - **`-g` is always given.** If the group is unknown, ask first. An agent therefore cannot submit a free trial
    run, since a trial run is a job submitted without `-g`.
  - `-p -4`/`-p -3`, `-q prior` and `-ar` only on the user's explicit instruction.
  - Bundle short tasks (under about 5 min) into as few jobs as possible. A job array (`-t`) does not count as
    bundling.
  - Never submit ≥ 100 jobs within 5 min, or bring queued-but-unfinished plus planned jobs above 2,000.
  - Before ≥ 100 consecutive jobs with `h_rt` ≤ 10 min, check `dirworkqueue` and ask the user.
  - **Wait ≥ 2 s between `qsub` calls.** No `-m` mail on each of many jobs.
* **Interactive queue (§8.8).**
  - Use it only for compiling and short tests, with at most one interactive job at a time.
  - Keep CPU time ≤ 120 CPU-s in any 60 s window; if that cannot be judged, use a batch job.
  - Hold a GPU context there for ≤ 30 s at a stretch.
* **Monitoring (§8.9).**
  - Prefer not to poll at all. To start a job when another ends, use `-hold_jid`, not a watcher.
  - Query many targets in one call, not one call each.
  - Poll any shared service at most **once a minute** per purpose; this covers `qstat`/`qrstat` and
    process-count checks. No tight loops.
* **Login nodes (§8.10).**
  - The agent itself never runs on a login node.
  - Reuse SSH sessions, or multiplex them with OpenSSH `ControlMaster`. **New SSH connections of any kind
    (ssh, scp, sftp, rsync) are capped at 30 per hour in total.**
  - Never on a login node: heavy computation; any program running > 10 min (transfers excepted); any parallel
    processing (`make -j`, Python multiprocessing or threads, OpenMP, MPI); resident or self-restarting
    programs.
  - Caps there: 100 concurrent processes, 500 processes plus threads, 10 GB of memory. The older login-node
    page this guide cites says 4 GB and 150 processes; keep to the stricter figure of each pair.
* **Storage (§8.11).**
  - An agent never names `/tmp` or any path under it for temporary or working files. A program using `/tmp`
    on its own is fine, unless it writes a lot there and its location can be changed.
  - On login nodes, work data goes only in home or the group disk.
  - On compute nodes, use home, the group disk, or the scratch at `$T4TMPDIR`. Always read the scratch path from
    that variable; never hard-code it. Check the scratch size and memory of the resource type first.
* **Files (§8.12).**
  - Keep each directory at or below about 10,000 files.
  - Do not repeat recursive scans of large trees; reuse earlier results.
  - Pack many small files before moving them. Use `rsync` (incremental) rather than one `scp` per file.

**Where this repo stood on 2026-12-01, and what was changed the same day.** Each item was a place where the
scripts or docs broke the policy. All six are now fixed on the laptop. Items 2–4 change job scripts, `src/` and
`configs/serving/`, so two conditions apply before the next GPU job: sync them only when no job is queued or
running, and rerun the CPU rehearsal after the sync.

1. **Free trial jobs.** The free trial without `-g` (`job_gpu_trial*.sh`) can no longer be submitted by an agent.
   *Now:* the user submits it, or the agent asks for a short `-g` job instead (AGENTS.md, script comments).
2. **`/tmp` fallback in job scripts.** `job_harbor.sh`, `job_gpu_trial_tp1.sh`, `job_smoke.sh`, `job_rehearsal.sh`,
   the E44 resume scripts and `job_build_sifs.sh` (in `df`) fell back to `${T4TMPDIR:-/tmp}`. So did the two
   node-local model env files and the `tsubame-vllm`/`tsubame-sglang` serving profiles.
   *Now:* the scripts stop with an error when `T4TMPDIR` is unset (`${T4TMPDIR:?...}`). The env files use
   `${T4TMPDIR}`. The profiles take `scratch_dir: ${YUKA_SERVE_SCRATCH}`, and the Apptainer launcher in
   `src/yuka/serving.py` refuses a scratch dir or bind that still holds an unset variable.
3. **No 2 s pause between `qsub` calls.** The `submit_all.sh` that `yuka tsubame plan` writes, plus
   `scripts/tsubame/submit_chain.sh` and `e44_resume/submit_resume2.sh`, ran one `qsub` straight after another.
   *Now:* all three wait 3 s between submissions, and `tests/test_pipeline.py` checks the generated script.
4. **`-v` is not an allowed option.** The load-test recipe below submitted with `qsub -v YUKA_LOAD_TEST=1`.
   *Now:* `yuka tsubame plan --load-test` writes `YUKA_LOAD_TEST=1` into the generated script.
5. **SSH had no `ControlMaster`.** The laptop's `Host tsubame` entry opened a new connection for every `ssh`,
   `rsync` or waiter poll. *Now:* it has `ControlMaster auto`, `ControlPath ~/.ssh/cm-%C`, `ControlPersist 30m`
   and `ServerAliveInterval 60`, so calls within 30 min of each other share one connection. A second call was
   checked to reuse it (backup at `~/.ssh/config.bak-2026-12-01`).
6. **Harbor runs on the login node.** The rehearsal rule below allowed short Harbor runs there. Harbor runs
   trials concurrently, which counts as parallel processing. *Now:* the rehearsal runs only in a `cpu_4` job.

## Rules for spending points (agreed 2026-10-31)

* **No `qsub` without the user's explicit OK for that submission**, whatever the resource type,
  and no reruns of invalidated cells on my own initiative. Each request names the jobs, what they
  will show and the cost from the charging rule below, with the walltime actually needed.
* **Charging rule** (Charging Rules of TSUBAME4.0, appended table 2): points per job =
  nodes × resource factor × priority factor × (0.7 × max(actual s, 300) + 0.1 × requested s) / 3600,
  factors node_f 1.0, node_q 0.25, gpu_1 0.2, cpu_4 0.015. So a 45-min node_q job requested
  with `h_rt=3:00:00` costs 0.25 × (0.7 × 0.75 h + 0.1 × 3 h) = 0.21 pt, and the requested term is
  a third of it: **ask for the walltime the job needs, not a safety margin of hours.** The
  `t4-user-info group point` ledger first shows the deduction made at submission, which matched
  factor × 0.8 × requested exactly (0.60 pt per 3-h node_q job: 1.80 after three, 3.00 after
  five on 2026-10-30), and settles to the actual-time figure later; the five repeat-pass jobs
  should settle at ≈1.14 pt, i.e. ≈1.9 pt returns. Verified 2026-11-01: the ledger showed 0.02
  deducted and a balance of 155.28 (153.42 + 1.86 returned), so settlement happens within a day.
* **CPU rehearsal before GPU runs.** Anything that touches the singularity backend, Harbor's
  multi-step handling or the job scripts is first exercised with no model at all: the oracle agent
  on a full chain and the slow-exec check (`configs/experiments/tsubame-rehearsal.yaml`), in a
  `cpu_4` job. *(Until 2026-12-01 minutes-long runs were also allowed on the login node; the
  AI-agent policy forbids parallel work there, and Harbor runs its trials concurrently.)*
  **The rehearsal rewrites experiment datasets.** `job_rehearsal.sh` re-materializes `build/tasks/dev`,
  `build/tasks/chains`, `build/tasks/chains-quoted`, `build/tasks/first-steps` and two `build/tasks/derived-*`
  trees from the current `tasks/` sources. After a sync that changed `tasks/`, that replaces the task tree an
  unfinished experiment runs on. Harbor then refuses to resume it, or worse, a new cell runs on a different
  version. This happened on 2026-12-02: rehearsal 9652166 broke the E44 resume; the
  [E44 note of 2026-12-03](experiments/04-strategies-models-quoted-protocol.md#e44) records the repair. Until the
  rehearsal writes only to trees of its own, do not run it while any experiment still has cells to run or resume
  on those trees.
* Read the backend code once (Harbor's `environments/singularity/singularity.py`) before relying
  on it; the limits found so far are listed under *Containers*.

### Balance and deductions as recorded

Collected from the records on 2026-11-24; each line is a figure some record states, nothing is computed here.

| date | what the ledger showed | record |
|---|---|---|
| 2026-10-28/29 | about 160 points | top of this file |
| 2026-10-30 | 0.60 pt deducted per 3-h node_q job at submission (1.80 after three, 3.00 after five) | the charging rule above |
| 2026-11-01 | 0.02 deducted, balance 155.28 (153.42 + 1.86 returned) | the charging rule above |
| 2026-11-11 | balance 150.59 before job 9349130 was submitted | [E09](experiments/02-budgeted-handoff-matrices.md#e09) |
| 2026-11-12 | 4.81 pt held (three 8-h node_q jobs at 1.60 and the rehearsal), balance 145.78 | [E13](experiments/02-budgeted-handoff-matrices.md#e13) |
| 2026-11-16/17 | balance 137.57 with the hold for job 9413725 taken (the incident note says 0.80, the pilot's cost note 1.20) | [Scheduler incidents](#scheduler-incidents), [E20](experiments/02-budgeted-handoff-matrices.md#e20) |
| 2026-11-18 19:19 | balance 138.27; 4.20 deducted for jobs 9449946 and 9449947, balance 134.07 | [E34](experiments/04-strategies-models-quoted-protocol.md#e34) |
| 2026-11-21 | balance 135.49 (the gridcalc2 pass settled at about 2.8 pt of the 4.2 deducted); 1.21 deducted for job 9500086, balance 134.28 | [E38](experiments/04-strategies-models-quoted-protocol.md#e38) |
| 2026-11-23 21:00 | the deposit for job 9500086 still held, balance 134.28 | [E38](experiments/04-strategies-models-quoted-protocol.md#e38) |
| 2026-11-24 11:54 | 0.02 deducted for rehearsal 9541482, balance 134.89 (job 9500086 had settled at 0.57 pt) | [E44](experiments/04-strategies-models-quoted-protocol.md#e44) |
| 2026-11-24 13:01 | 9.00 deducted for jobs 9542390, 9542392 and 9542393, balance 125.89 | [E44](experiments/04-strategies-models-quoted-protocol.md#e44) |
| 2026-11-30 08:38 | 3.60 deposit still settling from cancelled 9542393; jobs 9542390/9542392 settled at 4.41 pt and fast-fail 9618209/9618210 at 0.65 pt; balance 126.23 (~129.83 effective) | [E44](experiments/04-strategies-models-quoted-protocol.md#e44) |
| 2026-12-08 (2026-12-09 01:08 JST) | 0.00 deposit, **125.24 pt balance**; E44 resume jobs 9689599 (1 h 57 m) and 9689600 (2 h 09 m) settled at 0.99 pt total; queue empty | [E44 result](experiments/04-strategies-models-quoted-protocol.md#e44-result-2026-12-08) |
| 2026-12-17 (10:19 JST) | 0.00 deposit, **106.70 pt balance**; v2 pilot (`9740992`–`9740995`, `9748465`, `9748466`) settled at `~3.66 pt` (`121.48 pt` balance), and E57 (`9807564`–`9807567`, `9807569`, `9807572`, `9807573` + resume `9833529`) settled at **`14.78 pt`** (`14.39 + 0.39 pt`); queue empty, `$HOME` `105/125 GB` | [E57 readout](experiments/05-benchmark-v2.md#e57-readout) |

## Checks before spending points: the CPU rehearsal

On 2026-12-17 [E57](experiments/05-benchmark-v2.md#e57-readout) completed, including 20-trial resume job `9833529`. The recorded balance was `106.70 pt` with a `0.00 pt` deposit. The in-flight task-tree freeze was lifted. Of 2,304 trials, 2,112 were benchmark attempts and 192 were diagnostic checks. Completion of the jobs does not imply every outcome was observed. See the [paper's analysis populations](../paper/main.tex).

```bash
qsub scripts/tsubame/job_gpu_trial.sh                      # free trial run (user submits it; agents must pass -g): H100 visible inside the vLLM SIF
qsub -g tga-aca-bench scripts/tsubame/job_rehearsal.sh     # cpu_4, ≈30 min, ≈0.01 pt: everything but the model
```

`job_rehearsal.sh` prints one `PASS`/`FAIL` line per check and exits 1 on any failure:
sandbox DNS, the pre-baked mini-swe-agent toolchain, overlay headroom, Harbor's staging
directory not on XFS, the oracle on dev + all chains with five attempts per task
(`configs/experiments/tsubame-rehearsal-oracle.yaml`: ≈60 upload rounds after artifact
downloads, every step must score 1, no exception), one 660 s exec through Harbor
(`configs/experiments/tsubame-rehearsal-exec.yaml`, `yuka.harbor.agents:SlowExecAgent`), and
deliberate agent timeouts on one chain (`configs/experiments/tsubame-rehearsal-zombie.yaml`,
`yuka.harbor.agents:ZombieRehearsalAgent`: the cancelled step's agent must be gone before the
next step starts, see the strategy pass, [E07](experiments/01-first-runs.md#e07); ≈10 min), and the same
with Terminus-2
(`configs/experiments/tsubame-rehearsal-zombie-t2.yaml`,
`yuka.harbor.agents:Terminus2ZombieRehearsalAgent`: the pane's command and the tmux session
must be gone and a new session up; ≈10 min, added 2026-11-05), and the hand-off workspace
swap with the oracle as successor on four derived tasks
(`configs/experiments/tsubame-rehearsal-handoff.yaml`: files only the predecessor wrote must be
in the first step's workspace artifact, `.yuka_handoff/` and `setup.sh` gone, every step 1;
added 2026-11-07), and since 2026-11-15, when `tasks/derived/prg-gridcalc2` is synced, the same
swap check on two gridcalc hand-offs (`configs/experiments/tsubame-rehearsal-handoff-gridcalc.yaml`).

> *Clean-up note, 2026-11-24:* parts added after this paragraph was last edited, each recorded with the
> experiment that needed it: the gridcalc swap check as part 9
> ([E16](experiments/02-budgeted-handoff-matrices.md#e16)); the oracle on the one-step task
> `tasks/first-steps` as part 10 (`configs/experiments/tsubame-rehearsal-first-steps.yaml`,
> [E38](experiments/04-strategies-models-quoted-protocol.md#e38)); and the build and check of
> `build/tasks/chains-quoted`, the dataset of the quoted protocol
> ([E44](experiments/04-strategies-models-quoted-protocol.md#e44)).

Run it after any change to the sandbox backend, Harbor, the job scripts or the tasks, before the GPU
job. The 2026-10-29 predecessor (oracle, two trials, 76 s) passed while the inode-reuse race and
the 600 s exec cap were both live: too few upload rounds and nothing slow. Both experiments also
run on prg with `SANDBOX_TYPE=docker` (tasks materialised with `--tag latest`) to check the
plumbing for free; Docker has neither failure mode, so only the singularity run is the rehearsal.

### Rehearsal runs

Every rehearsal job the records name, in date order.

| date | job | what was new | result | recorded |
|---|---|---|---|---|
| 2026-10-29 | (not given) | the predecessor: oracle, two trials, 76 s | passed while two failure modes were live | above |
| 2026-10-31 | 9208605 | first run of this script | every check passed except the 660 s exec, which failed for the wrong reason | below |
| 2026-10-31 | 9211908 | exec experiment with `timeout_multiplier: 2.0` | all checks PASS | below |
| 2026-11-01 | 9224483 | cronspec and jpatch in the oracle part | PASS | below, [E07](experiments/01-first-runs.md#e07) |
| 2026-11-03 | 9248500 | the zombie part (deliberate agent timeouts) | substantive checks passed; the script reported one FAIL of its own no-exception check | [E07](experiments/01-first-runs.md#e07) |
| 2026-11-05 | 9265984 | the Terminus-2 zombie part | 0 failures | below, [known issues](#known-harborapptainer-issues-to-watch) |
| 2026-11-07 | 9295448 | hand-off part 8 | parts 1–7 PASS; the one FAIL in part 8 was the check, not the swap | below, [E08](experiments/01-first-runs.md#e08) |
| 2026-11-12 | 9364934 | re-materialising that leaves unchanged tasks untouched | 0 failures | [E13](experiments/02-budgeted-handoff-matrices.md#e13) |
| 2026-11-13 | 9378343 | the 186-task hand-off set materialised; swap check on four of its tasks | 0 failures | [E14](experiments/02-budgeted-handoff-matrices.md#e14) |
| 2026-11-15 | 9399498 | gridcalc in the oracle part; part 9 (two gridcalc hand-offs) | 0 failures in all nine parts | [E16](experiments/02-budgeted-handoff-matrices.md#e16) |
| 2026-11-15 | 9404595 | part 9 on two tasks of the gridcalc hand-off set | 0 failures in all nine parts | [E18](experiments/02-budgeted-handoff-matrices.md#e18) |
| 2026-11-21 | 9499130 | part 10: the oracle on the one-step task | 0 failures in all ten parts | [E38](experiments/04-strategies-models-quoted-protocol.md#e38) |
| 2026-11-24 | 9541482 | `chains-quoted` built and checked; first run of `audit`, `sequences` and the repaired jpatch reference under singularity | 0 failures | [E44](experiments/04-strategies-models-quoted-protocol.md#e44) |

The records below are the original notes of the first six runs kept in this file, put in date order. Their
ordinals are as written at the time and disagree with each other ("Third run" is job 9224483 and "Third full
run" is job 9265984; job 9248500 between them is counted by neither; job 9364934 is called the "fifth run"
in its record); the table above is the count.

* First run (2026-10-31, job 9208605, cpu_4, 12.7 min, 0.01 pt): every check passed except the
  660 s exec, which failed for the wrong reason: hello-yuka's own agent timeout is 600 s and
  Harbor's `wait_for` fired before the backend could. The exec experiment now sets
  `timeout_multiplier: 2.0` (1200 s) so only a backend cut can fail it; the oracle part gave 15
  trials, 90 steps, all rewarded 1, no exception, confirming the Lustre staging fix at scale.
* Second run (2026-10-31, job 9211908, cpu_4, 13.8 min, 0.01 pt): all checks PASS, including the
  660 s exec (two trials, no exception). The gate is in place; run it after any change to Harbor,
  Apptainer, the SIFs or the staging path, and before each new GPU matrix.
* Third run (2026-11-01, job 9224483, 15 min) with cronspec and jpatch in the oracle part: PASS.
* Third full run (2026-11-05, job 9265984, cpu_4, 30 min, <0.01 pt, the Terminus-2 part included):
  0 failures.
* Fourth run (2026-11-07, job 9295448, cpu_4, queued 0 s, 35.6 min, ≈0.01 pt), the first with
  the hand-off part 8: parts 1–7 all PASS (oracle 25 trials all 1, 660 s exec, both zombie
  parts "found 3/8, left 0" on every step); part 8 ran its four derived tasks in 49 s, every step
  rewarded 1, no exception, `.yuka_handoff/` and `setup.sh` gone on every trial, and the
  predecessor's own test file present in the first step's artifact on three of four tasks. The
  one FAIL was the check, not the swap: vanilla's ratelimit predecessor had only edited
  `bucket.py`, which the oracle's solution overwrites, so the check had no predecessor-only file
  to look for. The rehearsal task set now uses the tdd predecessor for ratelimit (it left
  `tests/test_token_bucket.py`) and the config says why. Also observed: no derived-task artifact
  contains `.git` although every snapshot carries one (chain-task artifacts do carry the image's
  `.git`), so git history is no evidence for the check and successors do not see the
  predecessor's commits (cause not traced; Harbor's singularity `upload_dir` is a plain
  `copytree`).
  Checking it by hand showed that `reward.json` has no trailing newline, so the script's
  `cat … | grep -vc '"reward": 1'` saw one concatenated line and could never count a 0; the check
  now greps each file (verified on the job's 65 files).

## Model runs: one model per allocation

*Heading in the original notes: First model runs (`configs/experiments/tsubame-smoke.yaml`). The results
of those runs are in the log: [E04](experiments/01-first-runs.md#e04).*

Models are chosen per allocation through `configs/tsubame/models/<name>.env` (HF id, where the
weights live, served name, tensor parallel, resource type); one experiment file serves all of
them because the model name/label are `${VAR}`s. `yuka tsubame plan` bundles every cell of a
manifest (here: both agents, vanilla) into one qsub script so the cells share one model server:

```bash
source configs/tsubame.env
for m in qwen3.8-27b-fp8 qwen3.8-flash-next-fp8 qwen3.5-9b qwen3.5-4b; do
  ( source configs/tsubame/models/$m.env
    uv run yuka matrix configs/experiments/tsubame-smoke.yaml --out configs/harbor/generated/tsubame-smoke-$m
    uv run yuka tsubame plan configs/harbor/generated/tsubame-smoke-$m/manifest.json --out build/qsub/tsubame-smoke \
        --model-env configs/tsubame/models/$m.env --walltime 02:30:00 --n-concurrent 4 )
done
qsub -g tga-aca-bench -hold_jid <staging job> build/qsub/tsubame-smoke/tsubame-smoke__qwen3.8-27b-fp8.sh
```

The job sources both env files, fetches node-local weights when `VLLM_MODEL` is not on
persistent storage (Qwen3.8-Flash-Next-FP8, 186 GB, does not fit the 125 GB home quota; it
lands on `$T4TMPDIR` in 19–32 min, so plan several cells per node_f allocation), starts vLLM through `yuka serve` (profile
`tsubame-vllm`, Apptainer `--nv`, scratch bound as `/root` and `/tmp`), regenerates the cell
configs with that node's endpoint and key, runs each cell with `harbor run` (or `job resume`),
analyses it, copies the server log to `$JOBS_DIR/serve-logs/`, and stops the server.
Cost per bundle: node_f ≈ 0.8 pt/h, node_q ≈ 0.2 pt/h of actual use.

## Full runs

One Harbor job (= one matrix cell) per allocation. The job script runs
`yuka serve start -p $YUKA_SERVE_PROFILE --wait` (vLLM or SGLang from a SIF with `--nv`,
tensor-parallel over the node's 4×H100, a free localhost port, generated API key, state on
`$T4TMPDIR`), exports the endpoint with `yuka serve env`, regenerates the cell's config, and
runs Harbor with `n_concurrent` trials; Apptainer shares the host network, so agents in the
sandboxes reach the server on `127.0.0.1` directly (Harbor auto-allowlists the base URL).
Model weights are staged by `job_build_sifs.sh` (`HF_MODELS` in `tsubame.env`); models that do
not fit home are fetched per allocation by the job script (`VLLM_MODEL` under `$T4TMPDIR`).

```bash
uv run yuka matrix configs/experiments/tsubame-pilot.yaml
uv run yuka tsubame plan configs/harbor/generated/tsubame-pilot/manifest.json --out build/qsub/tsubame-pilot \
    --resource node_f=1 --walltime 23:50:00 --n-concurrent 8
bash build/qsub/tsubame-pilot/submit_all.sh                     # or submit_chain.sh <script> 2 for >24 h cells
```

Re-submitting a cell's script resumes an *unfinished* cell (`harbor job resume -p`: trials that
already have a `result.json` are skipped and the job dir's stored `config.json` is used, not the
regenerated one), and each allocation ends with `yuka analyze` on that job so partial results are
always available under `$JOBS_DIR/analysis/<job>`. A cell whose job dir already holds a job-level
`result.json` is refused by the script (rc 3): a rerun of a finished experiment under the same
name would run nothing (job 9249332, [E07](experiments/01-first-runs.md#e07)). Move the old job dir and its
`$JOBS_DIR/analysis/<job>` to `$JOBS_DIR/invalid/<reason>/` first, or change the experiment
name; `yuka tsubame plan` on the login node warns about such dirs, and `YUKA_RESUME_FINISHED=1`
overrides the refusal. Finished valid runs go to `$JOBS_DIR/archive/<experiment>-<date>-<tag>/`
(with their `analysis/<job>` dirs and a README), discarded ones to `$JOBS_DIR/invalid/<reason>/`.
Download `$JOBS_DIR` to the laptop for the full analysis.

Sizing: a `node_f` hour is ≈1 point at full use. Measured on 2026-10-29: Qwen3.8-27B-FP8 on a
single H100 (`node_q`, 0.25 pt/h) and Qwen3.8-Flash-Next-FP8 with TP 4 on `node_f` both served
8 concurrent trials (two cells × 4) without queueing; prefer `node_q` for anything that fits
one H100 and reserve `node_f` for the MoE.

> *Note, 2026-11-26 (load of the two 27B jobs of [E44](experiments/04-strategies-models-quoted-protocol.md#e44), read from the saved server logs and the trial records):*
> a `node_q` job at 4 cells × 2 trials does not load its H100 fully. Jobs 9542390 and 9542392: 6.9 and
> 6.8 requests running on average (at most 8, of `max-num-seqs` 32), never a request waiting, KV cache
> 34 % and 24 % on average (at most 76 % and 46 %), 265 and 296 generated tokens per second in total
> (about 40 per request). In the last 60 to 90 minutes of each job one or two cells were still
> running and the server had 1 to 3 requests. Agent time per step: median 9.0 and 14.5 min, longest
> 51 and 71 min, against the 120-minute limit. Not measured: the throughput at 12, 16 or 24
> concurrent requests, GPU utilisation (the job script does not log `nvidia-smi`), CPU load of the
> 48 cores. The concurrency of 8 dates from the sizing above and has been kept the same in every run
> since, so that steps meet the same speed; raising it is a change of protocol for a new experiment,
> not for a running one.

**Measuring the load (prepared 2026-11-26, not yet run on the cluster).** Two additions to
`scripts/tsubame/job_harbor.sh`, both for later jobs; the script of the waiting job 9542393 was
generated before and does not have them.

- *Always on:* once a minute the job appends the GPU's utilisation, memory and power (and the
  job's CPU time where the node shows its cgroup) to
  `$JOBS_DIR/serve-logs/<job id>__<model>.load.csv`.
- *On request:* with `YUKA_LOAD_TEST=1` the job runs `scripts/tsubame/load_test.py` after the
  server is ready and before any cell, and writes
  `$JOBS_DIR/serve-logs/<job id>__<model>.loadtest.json`. A failure of the test does not stop the
  cells. Turn it on at plan time with `yuka tsubame plan ... --load-test`, which writes
  `YUKA_LOAD_TEST=1` into the script. Until 2026-12-01 this used `qsub -v`, which the AI-agent policy does not
  allow. `YUKA_LOAD_LEVELS` (default `8 16 24`) and `YUKA_LOAD_SECONDS` (default 150) change it; set them
  in the env file the job sources.

The test runs N workers per level. Each behaves like an agent's conversation: a long prompt of its
own to start (16k, 24k, 32k or 64k tokens, cycling; in jobs 9542390 and 9542392 a call's prompt was
17k to 27k tokens at the median and 48k to 78k at the 90th percentile), then turn after turn with
the reply appended, replies capped at 600 tokens, the agents' `thinking_token_budget` sent along.
The clock of a level starts when every worker has its first reply. Per level it reports the
generated tokens per second over all requests, the tokens per second of one request, how much
slower one request is than at the first level, and the requests running and waiting and the KV
cache use the server reported. About four minutes a level, so about 0.05 pt on `node_q` for three.

How to read it: the longest step at 8 concurrent trials took 71 min of the 120-minute limit, so a
level at which one request is more than about 1.4 times slower than at 8 would bring the longest
steps near the limit. The synthetic conversations are not the agents' (no tool calls, fixed reply
cap), so the result sizes a later experiment's concurrency; it does not replace a look at the step
times of that experiment's first run.

Checked on the laptop only: unit tests against a fake server (`tests/test_load_test.py`) and a dry
run of the logging block with a stand-in for `nvidia-smi`. Owed before use: sync to the cluster
(not until E44's `35B-A3B` jobs finish) and the first real run, which needs a GPU job. The CPU
rehearsal has no model server and does not exercise either addition.

## Known Harbor/Apptainer issues to watch

* **A step's workspace download can fail and leave an empty artifact** (found 2026-11-15): 4 of 24
  txnledger trials of the budgeted writer pass, last step only, `tar: ./.git/...: Cannot savedir:
  Not a directory`. The step keeps its reward; `artifacts/manifest.json` says `"status":
  "failed"` for `/app`. The hand-off compiler skips empty workspaces; code metrics for such a
  step are missing. Cause not traced.

  > *Note, 2026-11-24:* three of the four are tdd runs. `scripts/matrix_profile.py` had read such a
  > run as code that misses every behaviour; it now leaves the run out of behaviours missed and tests
  > and counts it in the report ([E47](experiments/04-strategies-models-quoted-protocol.md#e47)). Watch
  > for the same fault in the matrix runs, where txnledger has one more step after `persistence`.

* **Harbor's `bootstrap.sh` runs `apt-get update` at every sandbox start and can hang on NAT outages**
  (found 2026-12-01, jobs 9624345 on `r13n10` and 9624346 on `r4n6`). Even when `/usr/bin/python3`,
  `/opt/harbor-server`, `tmux` and `asciinema` are pre-baked in `yuka-base:0.2`, Harbor's
  `environments/singularity/bootstrap.sh` unconditionally runs `apt-get update -qq` at line 12
  (also consuming ~20–30 MiB of the 64 MiB `--writable-tmpfs` overlay for `/var/lib/apt/lists/`).
  During a 77-minute cluster-wide NAT/mirror stall (`2026-11-30 21:43–23:00 JST`), `apt-get update`
  hung across both nodes; after the 60 s health poll Harbor sent `SIGKILL` to `apptainer` and blocked
  at `singularity.py:462` (`await self._server_process.wait()`) until `EnvironmentStartTimeoutError`
  fired at `900.0 s` (`51/192` trials, `agent_execution: null`, `0` tokens). Recovery for unstarted
  trials: `scripts/tsubame/e44_resume/resume_prepare.py`, then
  `harbor job resume -p <cell_dir> -f EnvironmentStartTimeoutError -f CancelledError` (see the next
  point; rewriting only the cell's `base_url`, as first written here, makes Harbor refuse the cell).
  Permanent fix
  for Benchmark v2 (after E44 finishes and passes `job_rehearsal.sh`): subclass
  `SingularityEnvironment` (`yuka.harbor.envs`) to omit `apt-get update` when pre-baked tools are
  present.
* **Resuming a cell reuses the old server address.** `harbor job resume` takes the job dir's stored
  `config.json`, which holds the `base_url` of the allocation that started the cell
  (`http://127.0.0.1:8000/v1` in the pilot). `yuka serve` picks a free port per allocation, so a
  resumed cell reaches its server only if the port happens to be the same. Resume with a model has
  not been exercised on the cluster: size the walltime so a pass finishes in one allocation, and
  check the stored `base_url` against the new server before re-submitting an unfinished cell.
  **The address is also stored in every trial's `config.json`** (checked 2026-12-01, Harbor 0.25.0,
  `harbor/job.py` `_init_remaining_trial_configs`): a resume matches the planned trials against those
  files on the whole trial config, so changing the address in the cell config alone ends in
  `ValueError: Existing trial config does not match planned job config.` before anything runs.
  `scripts/tsubame/e44_resume/resume_prepare.py` rewrites the address in the cell and in every trial
  config, keeps the originals, and has Harbor confirm the cell before trials are removed; with the
  stored address as `--base-url` it is a dry check that changes nothing and runs on the login node.
* Harbor's singularity environment resolves the container working directory from the
  task's `environment/Dockerfile` `WORKDIR` and otherwise uses `/app`; it ignores
  `[environment].workdir` in `task.toml`. Prebuilt-image tasks therefore need a Dockerfile
  declaring a `WORKDIR` that exists in the image (see `tasks/dev/hello-public/environment/`),
  or an image that contains `/app`. Verified on 2026-10-28: a `python:3.12-slim` task failed
  with `chdir /app: no such file or directory` until the Dockerfile was added.

* **Agent timeouts leave zombies in shared environments.** Harbor's trial wraps the agent's
  `run()` in `asyncio.wait_for` and raises `AgentTimeoutError`, but the exec already sent to the
  singularity exec server keeps running (`timeout --signal=TERM <timeout_sec> bash -c …`, with
  `timeout_sec` = the agent's exec budget, 7200 s for `MiniSweAgentMcpFix`). In a multi-step
  chain (`environment_mode = "shared"`) the next step starts while the previous agent is still
  editing `/app` and writing its trajectory to the same path. Found 2026-11-02 (job 9229517,
  8 of 48 chain steps affected). `MiniSweAgentMcpFix.run` now catches the cancellation and kills
  every process whose command line is the agent's, and their descendants, by pid (python3
  `/proc` scan; no procps in the images; mark base64-encoded so the killer's own wrapper does
  not match itself; by pid rather than process group because only the singularity exec server's
  GNU `timeout` wrapper guarantees a group per exec, and the exec server must survive). The
  rehearsal's part 3 (`tsubame-rehearsal-zombie.yaml`, `ZombieRehearsalAgent`) exercises exactly
  this path with deliberate timeouts on a chain. Terminus-2 has the same hole in another shape:
  Harbor creates its tmux session once per trial (`setup()`), never kills it (`TmuxSession.stop()`
  only closes the asciinema recording), and after a timeout the command the model last typed
  keeps running in the pane while the next step types into that pane. Since 2026-11-05
  `yuka.harbor.agents:Terminus2KillOnCancel` (the `import_path` of every terminus-2 entry in
  `configs/experiments/`) kills the pane shells and their descendants by pid, then the session,
  and starts a new session when the next step finds the old one dead; the rehearsal's part 7
  (`tsubame-rehearsal-zombie-t2.yaml`, `Terminus2ZombieRehearsalAgent`) types a marked
  long-running stand-in into the pane and times out, like part 6 does for mini-swe-agent.
  Proven on the cluster the same day (job 9265984, cpu_4, 09:28–09:58, the whole rehearsal
  0 failures, <0.01 pt): each of the three timed-out steps killed 1 pane with 8 processes
  found and 0 left, the next step found 0 leftovers and started a new session.

* **Docker only: a task name whose 32nd character is a dot gives an invalid image tag.** Harbor
  names a trial `task_name[:32].rstrip('_-')` + `__<id>` and the Docker environment's Compose
  project `<trial>__env`, replacing what Compose does not allow with `-`. For
  `jpatch__from-apply__mswea-qwen3.8-…` (the four hand-offs from mini-swe-agent's jpatch/apply
  code) that is `…mswea-qwen3-__<id>__env`, and `docker compose build` fails within a second with
  `invalid reference format` (a name component may not join `-` and `_`). Found on prg
  2026-11-12; singularity is not affected, so no TSUBAME run was. On Docker use
  `environment.extra.import_path: yuka.harbor.envs:DockerSafeNames`, which cleans the session id
  before Harbor derives names from it.

From Harbor issues #1712 (DNS stripped under `--containall`), #1713 (60 s health timeout),
#3350 (600 s exec cap), #3351 (FUSE orphans) and PR #2950 (full Apptainer env with Slurm
workers): if `bootstrap.sh` fails to install `uvicorn/fastapi`, the base image already
pre-bakes `/opt/harbor-server`, so prefer custom images over public ones for real runs;
if exec-spawned processes die early, pin Apptainer behaviour with `--pid` (already set).

* **Harbor 0.25.0 `bootstrap.sh` unconditional `apt-get update` causes `EnvironmentStartTimeoutError`
  (verified 2026-12-09).** Direct inspection of installed `harbor/environments/singularity/bootstrap.sh`
  (lines 12–14) shows that even when `/opt/harbor-server` and `tmux` are pre-baked in the SIF,
  `bootstrap.sh` unconditionally runs `apt-get update -qq 2>/dev/null || true` with no timeout on
  every sandbox start. Whenever TSUBAME compute-node outbound NAT or an Ubuntu archive mirror stalls,
  failures (observed in E44's resumed cells and in `9738714` Part 4 and Part 11). Fixed on 2026-12-09 by
  `yuka.harbor.envs:SingularityPrebaked` (set automatically for `type: singularity` by `yuka.matrix.expand`),
  which guards the staged `bootstrap.sh` so pre-baked Yuka SIFs skip `apt-get update -qq` completely while
  bounding fallback installs to `timeout 30`. For agent-submitted GPU preflight under AI-agent policy §8.7
  (which always requires `-g`), `scripts/tsubame/job_gpu_smoke_v2.sh` bundles both `Inkling-2-Mini` and
  `Muse-Glimmer-30B-FP8` smoke checks into one `gpu_1=1` (`h_rt=00:08:00`, `~0.02 pt`) job.

## Scheduler incidents

**Scheduler outage, 2026-11-16 17:29.** `qstat` on the login node answered "unable to contact
qmaster using port 6444 on host jobcon1" (connection refused, later hanging). The queue watcher
suppressed stderr, saw an empty job list and reported job 9413725 as finished; it was not: no
log file, no accounting record, no job dir, balance 137.57 (the 0.80 hold still taken). The
watcher now counts a job as gone only when `qstat` itself succeeded and the job left a log or an
accounting record, and bounds each scheduler call with `timeout 60`. State of the job unknown
until the scheduler answers again.

> *Clean-up note, 2026-11-24:* this paragraph stood inside the record of the `size4` run
> ([E30](experiments/03-writer-size-and-quality-measures.md#e30)). The job it speaks of, 9413725, was
> still queued and ran on 2026-11-17 03:32–04:31
> ([E20](experiments/02-budgeted-handoff-matrices.md#e20)). The paragraph gives the hold as 0.80 pt; the
> pilot's own cost note gives 1.20 pt deducted at submission.
>
> *Clean-up note, 2026-11-24 (correction):* 1.20 pt is the right figure. The job asked for `node_h`
> and `h_rt=03:00:00`, and the deposit rule gives 0.5 × 0.8 × 3 h = 1.20 pt; the "0.80" in the
> paragraph is a slip.

A second incident, recorded with the gridcalc successor pass
([E18](experiments/02-budgeted-handoff-matrices.md#e18)): the `qsub` call returned "failed receiving gdi
request response ... timeout" and the job showed up in `qstat` about a minute later; after such an
error, watch `qstat` before submitting again.

## Lessons recorded in the experiment log

Pointers only; the record behind each line is in the section named.

| lesson | record |
|---|---|
| Before any rerun, `ls $JOBS_DIR \| grep <experiment>` and move what is there; a cell whose job dir is finished is refused | [E07](experiments/01-first-runs.md#e07) (job 9249332) |
| Never sync `configs/harbor/generated`; after any sync run `yuka matrix` and `yuka tsubame plan` on the login node | [E08](experiments/01-first-runs.md#e08) (job 9305854), [One-time setup](#one-time-setup) |
| Agent kwargs are checked by Harbor's preflight before trials are queued; `yuka matrix` runs that preflight on every cell | [E08](experiments/01-first-runs.md#e08) (job 9323815) |
| Rsyncing a rerun cell into `jobs/` merges trial dirs with the previous copy; delete the local dir first | [E08](experiments/01-first-runs.md#e08) |
| Two jobs of one model must not share a config directory (`yuka tsubame plan --bundle-by agent`) | [E13](experiments/02-budgeted-handoff-matrices.md#e13) |
| Re-materialising must not touch a dataset a job is reading | [E13](experiments/02-budgeted-handoff-matrices.md#e13) |
| The base image is pinned by digest; without prg's build cache it cannot be rebuilt identically | [E16](experiments/02-budgeted-handoff-matrices.md#e16) |
| Terminus-2's step budget counts summarisation sub-calls since 2026-11-15 | [E15](experiments/02-budgeted-handoff-matrices.md#e15), [E16](experiments/02-budgeted-handoff-matrices.md#e16) |
| A sandbox that passes its memory limit loses the rest of its trial; a verifier that runs into its time limit leaves no reward (the loader scores it 0 since 2026-11-17) | [E14](experiments/02-budgeted-handoff-matrices.md#e14), [E16](experiments/02-budgeted-handoff-matrices.md#e16), [E18](experiments/02-budgeted-handoff-matrices.md#e18), [E24](experiments/03-writer-size-and-quality-measures.md#e24), [E34](experiments/04-strategies-models-quoted-protocol.md#e34) |
| An environment variable set at plan time does not reach the run: the job regenerates the matrix on the node from the experiment file | [E18](experiments/02-budgeted-handoff-matrices.md#e18) |
| Fetch job dirs as one tar archive made on the login node, not file by file | [E18](experiments/02-budgeted-handoff-matrices.md#e18) |
| A job that reaches its walltime loses its unfinished trials (finished cells cannot be resumed), hence the margin on walltimes | [E34](experiments/04-strategies-models-quoted-protocol.md#e34) |
| While jobs are queued or running, do not sync `src/` or `tasks/` to the cluster or rebuild the datasets they read | [E32](experiments/03-writer-size-and-quality-measures.md#e32-decision), [E44](experiments/04-strategies-models-quoted-protocol.md#e44) |
| Weights that do not fit the home quota are downloaded to node-local `$T4TMPDIR` at job start | [E20](experiments/02-budgeted-handoff-matrices.md#e20), [Model runs](#model-runs-one-model-per-allocation) |

## Where the experiment records went

Sections of this file as it stood until 2026-11-24, and where each is now. A reference such as
`docs/tsubame.md, "Harder chain: gridcalc"` in a config, a script or a report means the section in the right
column.

| heading in this file until 2026-11-24 | now |
|---|---|
| Results of the first model runs (2026-10-29/30) | [E04](experiments/01-first-runs.md#e04) |
| Repeat pass (2026-10-30, `configs/experiments/tsubame-rep.yaml`) | [E05](experiments/01-first-runs.md#e05) |
| Strategy pass (planned 2026-11-01, `configs/experiments/tsubame-strat.yaml`) | [E07](experiments/01-first-runs.md#e07) |
| Hand-off set from run 3 (compiled 2026-11-07, no points spent) | [E08](experiments/01-first-runs.md#e08) |
| Budgeted successor pass (prepared 2026-11-10, pilot run 2026-11-11) | [E09](experiments/02-budgeted-handoff-matrices.md#e09) |
| On prg while job 9349130 waited (2026-11-12, no points) | [E10](experiments/02-budgeted-handoff-matrices.md#e10) |
| On prg while job 9349130 waited (2026-11-12, no points), second part: "Reasoning-effort comparison" | [E11](experiments/02-budgeted-handoff-matrices.md#e11) |
| On prg while job 9349130 waited (2026-11-12, no points), third part: "Budgeted hand-off matrix on prg" | [E12](experiments/02-budgeted-handoff-matrices.md#e12) |
| Budgeted writer pass (prepared and submitted 2026-11-12) | [E13](experiments/02-budgeted-handoff-matrices.md#e13) |
| Second hand-off set and its successor pass (prepared and submitted 2026-11-13) | [E14](experiments/02-budgeted-handoff-matrices.md#e14) |
| Harder chain: gridcalc (drafted 2026-11-13, calibration on prg, no points) | [E15](experiments/02-budgeted-handoff-matrices.md#e15) |
| TSUBAME pilot (prepared 2026-11-15, user OK "Yes, prepare it"; nothing submitted) | [E16](experiments/02-budgeted-handoff-matrices.md#e16) |
| Writer pass on gridcalc (prepared 2026-11-15, user OK "Yes, prepare it"; nothing submitted) | [E17](experiments/02-budgeted-handoff-matrices.md#e17) |
| Hand-off set and successor pass on gridcalc (prepared 2026-11-15, user OK "Yes, prepare it"; nothing submitted) | [E18](experiments/02-budgeted-handoff-matrices.md#e18) |
| Harder final steps on existing chains: txnledger `audit` (drafted 2026-11-15, calibration on prg, no points) | [E19](experiments/02-budgeted-handoff-matrices.md#e19) |
| Second model: Qwen3.6-35B-A3B pilot (prepared 2026-11-16, user OK "Yes, prepare it"; nothing submitted) | [E20](experiments/02-budgeted-handoff-matrices.md#e20) |
| Harder final steps, second try: jpatch `sequences` (drafted 2026-11-16, calibration on prg, no points) | [E21](experiments/02-budgeted-handoff-matrices.md#e21) |
| A weaker maintainer on prg: Qwen3.5-9B (prepared 2026-11-16, user OK "Yes, download it"; no points) | [E22](experiments/02-budgeted-handoff-matrices.md#e22) |
| Harder final steps, second try: jpatch `sequences` (drafted 2026-11-16, calibration on prg, no points), paragraphs "Repeats" and "Result of the repeats" | [E23](experiments/02-budgeted-handoff-matrices.md#e23) |
| Writer size × maintainer size on prg (prepared 2026-11-17, user: "Conduct experiment on your own until you get meaningful results"; no points) | [E24](experiments/03-writer-size-and-quality-measures.md#e24) |
| Writer size × maintainer size, second form (prg, started 2026-11-17 04:25; no points) | [E25](experiments/03-writer-size-and-quality-measures.md#e25) |
| Writer size on txnledger, fresh sample (prg, queued 2026-11-17 12:07 behind `size2.sh`; no points) | [E26](experiments/03-writer-size-and-quality-measures.md#e26) |
| Candidate quality measures compared on code with a known producer (2026-11-18; laptop, no GPU, no points) | [E27](experiments/03-writer-size-and-quality-measures.md#e27) |
| The same measures on the stored strategy runs (2026-11-18; laptop, no GPU, no points) | [E28](experiments/03-writer-size-and-quality-measures.md#e28) |
| Probe suites for the later steps, run on all stored code (2026-11-18; laptop, no GPU, no points) | [E29](experiments/03-writer-size-and-quality-measures.md#e29) |
| Writer size, the code that did not pass (prg, queued 2026-11-17 21:17 behind `size3.sh`; no points) | [E30](experiments/03-writer-size-and-quality-measures.md#e30) |
| Seeded defects: which measure sees which defect (2026-11-18; user "Seeded defects first") | [E31](experiments/03-writer-size-and-quality-measures.md#e31) |
| Audit experiment: what the successor is told (prg, queued 2026-11-18 behind the seeded run; user "Yes, queue audit"; no points) | [E32](experiments/03-writer-size-and-quality-measures.md#e32) |
| Probe suite for the harder chain, gridcalc (2026-11-18; laptop, no GPU, no points) | [E33](experiments/03-writer-size-and-quality-measures.md#e33) |
| Second strategy sample on gridcalc (prepared 2026-11-18, user OK "Yes, prepare it"; submitted 2026-11-18, ran 2026-11-20) | [E34](experiments/04-strategies-models-quoted-protocol.md#e34) |
| Quoted earlier requests on jpatch `sequences` (prg, started 2026-11-20 00:35 while TSUBAME waits; no points) | [E35](experiments/04-strategies-models-quoted-protocol.md#e35) |
| tdd's tests on fresh first steps, on prg (started 2026-11-20 16:06; no points) | [E36](experiments/04-strategies-models-quoted-protocol.md#e36) |
| The same check with Qwen3.5-9B on prg (started 2026-11-21; no points) | [E37](experiments/04-strategies-models-quoted-protocol.md#e37) |
| Second model on the first gridcalc step (prepared 2026-11-21, user OK "Yes, prepare it"; nothing submitted) | [E38](experiments/04-strategies-models-quoted-protocol.md#e38) |
| Does the writer's tdd show after a hand-off? (prg, started 2026-11-22 02:20; no points) | [E39](experiments/04-strategies-models-quoted-protocol.md#e39) |
| plan-first and maintainer against vanilla on the first step (prg, started 2026-11-22 16:46; no points) | [E40](experiments/04-strategies-models-quoted-protocol.md#e40) |
| Reasoning effort and code quality on the first step (prg, started 2026-11-23 03:55; no points) | [E41](experiments/04-strategies-models-quoted-protocol.md#e41) |
| The strategy matrix under the current protocol (prg, queued 2026-11-23 16:03 behind the effort run; no points) | [E42](experiments/04-strategies-models-quoted-protocol.md#e42) |
| jpatch probe suite and seeded defects (laptop, 2026-11-23; no points) | [E43](experiments/04-strategies-models-quoted-protocol.md#e43) |
| The strategy matrix with two models (prepared 2026-11-23, user OK "Yes, prepare it"; nothing submitted) | [E44](experiments/04-strategies-models-quoted-protocol.md#e44) |
| cronspec probe suite and seeded defects (laptop, 2026-11-24; no points; user "Yes, write it") | [E45](experiments/04-strategies-models-quoted-protocol.md#e45) |
| txnledger `audit` checks and seeded defects (laptop, 2026-11-24; no points; user "Yes, write it") | [E46](experiments/04-strategies-models-quoted-protocol.md#e46) |
| First model runs (`configs/experiments/tsubame-smoke.yaml`) | [Model runs](#model-runs-one-model-per-allocation) in this file; results [E04](experiments/01-first-runs.md#e04) |
