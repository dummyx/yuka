# Running Yuka on TSUBAME 4.0

Facts verified on 2026-10-28/29 from `login1` (user `un02636`, group `tga-aca-bench`, ~160 points;
group disk not yet allocated) and from the user handbook (https://www.t4.cii.isct.ac.jp/docs/,
re-read in full on 2026-10-29; see also `docs/research/tsubame4-execution.md`). Every rule below
has a counterpart in `scripts/tsubame/` or `configs/tsubame.env.example`.

### Scheduler (Altair Grid Engine)

* `qsub -g tga-aca-bench -l <type>=<n> -l h_rt=HH:MM:SS script.sh`; `-l` resource and `h_rt`
  are mandatory, one resource type per job. **24 h hard limit**, longer only via portal
  reservations. `-hold_jid` chains jobs; `-p -5` is the default priority (`-4`/`-3` cost more).
* Resource types used here: `cpu_4/8/16` (0.015/0.03/0.06 pt/h; 20/40/83 GiB local scratch,
  9.2/18.4/36.8 GB RAM), `gpu_1` (1×H100, 8 cores, 96 GB, 0.2 pt/h), `node_q` (1×H100, 48 cores,
  192 GB, 415 GiB scratch, 0.25 pt/h), `node_f` (4×H100, 192 cores, 768 GB, 1.0 pt/h).
* Billing = nodes × type coefficient × priority coefficient × (0.7 × max(actual, 300 s) +
  0.1 × requested) / 3600: a fully used node_f hour ≈ 0.8 pt, unused requested time costs 0.1×,
  minimum 5 min. Request honest wall times.
* **Trial runs**: submit *without* `-g` → free, ≤ 3 min, ≤ 2 resource units, one at a time.
  `scripts/tsubame/job_gpu_trial.sh` uses this to prove `apptainer exec --nv` on the vLLM SIF
  before any node_q/node_f points are spent.
* Limits (2025-12): 30 running jobs per user on weekdays (100 at weekends), 2000 queued,
  node_f rarely backfills (busy season Oct–Mar), `node_q`/`cpu_*` schedule quickly.
* `qacct -j <id>` after the fact: `exit_status 137` + high `maxvmem` = killed for memory.
  `$T4TMPDIR` (node-local NVMe) is **deleted at job end**; `/tmp` must not be written directly
  (use `$TMPDIR`/`$T4TMPDIR`); `module purge` before any `module load`; `-V` breaks modules.
* Prohibited: cron, servers on login nodes, `qstat` polling every few seconds (our waiters
  poll every 4–5 min), mass submissions, processes > 10 min or > 4 GB on login nodes (so the
  Harbor orchestrator, `uv sync`-heavy work, SIF builds and downloads all run inside jobs; login
  nodes also cap a user at 150 processes, hence the `RAYON_NUM_THREADS=4` settings).

### Storage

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
  (task SIFs ≈ 3 × 0.4 GB, vLLM image ≈ 10 GB, persistent weights 31 + 18 + 8 GB: fits the home
  quota; Flash-Next's 186 GB is fetched per job onto `$T4TMPDIR`).

### Containers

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
  lists *our* served model. Only `node_f` gives a whole node.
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

### Component versions (checked 2026-10-29)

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
| base OS | ubuntu:24.04 | `images/base/Dockerfile` | 26.04 LTS exists | kept on 24.04 LTS (glibc 2.39 ≥ host 2.34); revisit |
| models | Qwen3.8-27B-FP8, Qwen3.8-Flash-Next-FP8 (Aug 2026), Qwen3.5-9B/4B (Feb 2026) | `configs/tsubame/models/` | | Qwen3.8 has no small variant |

## One-time setup

```bash
# laptop: copy the repo (git clone on the login node also works)
rsync -az --exclude .venv --exclude /jobs --exclude /build --exclude /analysis ./ tsubame:~/yuka/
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
  on a full chain and the slow-exec check (`configs/experiments/tsubame-rehearsal.yaml`), on the
  login node for minutes-long runs or a `cpu_4` job otherwise.
* Read the backend code once (Harbor's `environments/singularity/singularity.py`) before relying
  on it; the limits found so far are listed under *Containers*.

## Checks before spending points: the CPU rehearsal

```bash
qsub scripts/tsubame/job_gpu_trial.sh                      # free trial run: H100 visible inside the vLLM SIF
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
next step starts, see the strategy pass below; ≈10 min), and the same with Terminus-2
(`configs/experiments/tsubame-rehearsal-zombie-t2.yaml`,
`yuka.harbor.agents:Terminus2ZombieRehearsalAgent`: the pane's command and the tmux session
must be gone and a new session up; ≈10 min, added 2026-11-05). Run it
after any change to the sandbox backend, Harbor, the job scripts or the tasks, before the GPU
job. The 2026-10-29 predecessor (oracle, two trials, 76 s) passed while the inode-reuse race and
the 600 s exec cap were both live: too few upload rounds and nothing slow. Both experiments also
run on prg with `SANDBOX_TYPE=docker` (tasks materialised with `--tag latest`) to check the
plumbing for free; Docker has neither failure mode, so only the singularity run is the rehearsal.
Third full run (2026-11-05, job 9265984, cpu_4, 30 min, <0.01 pt, the Terminus-2 part included):
0 failures. First run (2026-10-31, job 9208605, cpu_4, 12.7 min, 0.01 pt): every check passed except the
660 s exec, which failed for the wrong reason: hello-yuka's own agent timeout is 600 s and
Harbor's `wait_for` fired before the backend could. The exec experiment now sets
`timeout_multiplier: 2.0` (1200 s) so only a backend cut can fail it; the oracle part gave 15
trials, 90 steps, all rewarded 1, no exception, confirming the Lustre staging fix at scale.
Second run (2026-10-31, job 9211908, cpu_4, 13.8 min, 0.01 pt): all checks PASS, including the
660 s exec (two trials, no exception). The gate is in place; run it after any change to Harbor,
Apptainer, the SIFs or the staging path, and before each new GPU matrix.
Third run (2026-11-01, job 9224483, 15 min) with cronspec and jpatch in the oracle part: PASS.
Checking it by hand showed that `reward.json` has no trailing newline, so the script's
`cat … | grep -vc '"reward": 1'` saw one concatenated line and could never count a 0; the check
now greps each file (verified on the job's 65 files).

## First model runs (`configs/experiments/tsubame-smoke.yaml`)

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

## Results of the first model runs (2026-10-29/30)

Full write-up with per-cell numbers: `docs/examples/tsubame-smoke-report.md`. Step rewards
(strict), chains as three steps in order:

| model | allocation | mswea hello / ratelimit / txnledger | Terminus-2 hello / ratelimit / txnledger |
|---|---|---|---|
| Qwen3.8-Flash-Next-FP8 | node_f, TP 4 | 1 / 1 1 1 / 1 1 1 | 1 / 1 1 1 / 1 1 1 |
| Qwen3.8-27B-FP8 | node_q | 1 / 0 0 0 / 1 1 1 | 1 / 1 1 1 / 1 1 1 |
| Qwen3.5-9B | node_q | 1 / 1 1 0 / 1 0 0 | 1 / 0 0 0 / 1 0 0 |
| Qwen3.5-4B | node_q | 1 / 0 0 0 / 1 0 0 | 1 / 0 0 0 / 0 0 0 |

Measured durations: server ready in 2.5 (4B), 3 (9B), 5.5–6 (27B) and 4.5 min (Flash-Next,
after the download); both cells of a model, 4 concurrent trials each, finish in 12–31 min on
node_q and 24 min on node_f. A valid pass of this matrix costs ≈2 points. The three failure
modes that invalidated the first passes (shared port, vLLM tool calling, XFS inode reuse under
fakeroot) are described under *Containers* above. After any job, check first that every
mini-swe-agent `hello-yuka` reward is 1 and that no `steps/*/` directory lacks
`verifier/reward.json`.

### Repeat pass (2026-10-30, `configs/experiments/tsubame-rep.yaml`)

The same cells with `n_attempts: 3` for the three node_q models (Flash-Next parked until the
group has disk), a separate experiment name so the first pass stays an independent sample, the
first jobs with the serve probe (passed on all servers), and, after the 600 s exec cap was found
and fixed, the two mini-swe-agent cells it had truncated rerun. 54 trials, no exception, no
staging failure, no step without a reward, every `hello-yuka` 1. Steps passed over three
attempts, then chain reward mean ± sd:

| cell | ratelimit b/h/k | txnledger c/c/p | ratelimit | txnledger | tokens/step | agent s/step |
|---|---|---|---|---|---|---|
| Terminus-2 · 27B | 3/3 2/3 3/3 | 3/3 3/3 3/3 | 0.89 ± 0.19 | 1.00 ± 0 | 146 k | 594 |
| mini-swe-agent · 27B | 2/3 2/3 2/3 | 3/3 3/3 3/3 | 0.67 ± 0.58 | 1.00 ± 0 | 449 k | 430 |
| mini-swe-agent · 9B | 2/3 0/3 0/3 | 2/3 0/3 0/3 | 0.22 ± 0.19 | 0.22 ± 0.19 | 1160 k | 323 |
| Terminus-2 · 9B | 0/3 0/3 0/3 | 2/3 0/3 0/3 | 0.00 | 0.22 ± 0.19 | 677 k | 321 |
| mini-swe-agent · 4B | 1/3 0/3 0/3 | 1/3 0/3 0/3 | 0.11 ± 0.19 | 0.11 ± 0.19 | 1094 k | 237 |
| Terminus-2 · 4B | 0/3 0/3 0/3 | 2/3 0/3 0/3 | 0.00 | 0.22 ± 0.19 | 1222 k | 341 |

Reading: the 27B solves both chains with either scaffold, Terminus-2 with a third of the
tokens; the first pass's single 0 for mini-swe-agent·27B on ratelimit was one unlucky draw of
three (and partly truncation). The 9B and 4B get the first step of a chain sometimes and the
later steps never, under either scaffold, so "near miss" in the first pass was the optimistic
reading of one sample. Cost: five node_q jobs, 4.35 h wall-clock (≈1.1 pt by the charging rule).

### Strategy pass (planned 2026-11-01, `configs/experiments/tsubame-strat.yaml`)

The first run of the benchmark's own axis: mini-swe-agent × {vanilla, plan-first, tdd,
maintainer} × all four chains (ratelimit, txnledger, cronspec, jpatch) + the hello-yuka canary,
Qwen3.8-27B-FP8 only, one attempt. 4 cells × 5 tasks = 20 trials in one node_q allocation; the
cells run concurrently against the shared server, so `--n-concurrent 2` keeps 8 trials in flight
as in the repeat pass. Plan generated on the login node (paths in the generated configs are the
cluster's):

```bash
YUKA_MODEL_LABEL=qwen3.8-27b-fp8 uv run yuka matrix configs/experiments/tsubame-strat.yaml \
    --out configs/harbor/generated/tsubame-strat-qwen3.8-27b-fp8
uv run yuka tsubame plan configs/harbor/generated/tsubame-strat-qwen3.8-27b-fp8/manifest.json \
    --out build/qsub/tsubame-strat --model-env configs/tsubame/models/qwen3.8-27b-fp8.env \
    --walltime 02:30:00 --n-concurrent 2
```

Estimate from the repeat pass (≈23 min per 9-trial cell at 4 concurrent, 6 min server start):
≈1.5 h wall-clock, 0.25 × (0.7 × 1.5 + 0.1 × 2.5) ≈ 0.33 pt; a full 2.5 h costs 0.5 pt. Gate:
`job_rehearsal.sh` rerun after the two new SIFs landed (2026-11-01, job 9224483, cpu_4, 15 min,
≈0.01 pt): all checks PASS; the oracle part now covers all four chains, 25 trials, 65 step
rewards all 1 (15 per chain, 5 hello-yuka), no exception, and the 660 s exec survived. The
strategy pass was submitted on 2026-11-02 as job 9229517 (node_q, `h_rt=02:30:00`). It ran
10:15–12:44 on r19n8 (2 h 29 min of the 2 h 30 min request; 0.53 pt deducted, ≈0.50 pt by the
charging rule); the login nodes went into emergency maintenance at 12:00 the same day (≈75 min,
compute jobs unaffected), so the post-job check waited for them to return.

**Result: the run is only partly valid** (full write-up: `docs/examples/tsubame-strat-run1-report.md`).
All 20 trials finished, no step lacks a reward, but 13 of the 48 chain steps hit the 1800 s agent
timeout (zones of cronspec in all four cells; jpatch steps in all four; ratelimit/keyed twice), and
the post-mortem found that **a timed-out step's agent keeps running into the next step**: Harbor's
`asyncio.wait_for` cancels the awaiting coroutine only, while the exec server inside the sandbox
keeps `timeout 7200 bash -c "mini-swe-agent …"` alive, so the zombie kept editing `/app` during
the next step of the same chain and overwrote that step's trajectory file (plan-first cronspec:
the zones directory holds the schedule agent's trajectory, running until 02:20 UTC inside the
zones window 02:06–02:36). Eight later steps ran with a zombie predecessor and are invalid:

| strategy | chain steps | timed out | ran with a zombie predecessor | clean steps passed | clean and not timed out | hello-yuka |
|---|---|---|---|---|---|---|
| vanilla | 12 | 2 | 2 (jpatch diff, merge) | 9/10 | 8/8 | 1 |
| plan-first | 12 | 4 | 2 (cronspec zones, jpatch merge) | 8/10 | 7/8 | 1 |
| tdd | 12 | 3 | 2 (jpatch merge, ratelimit hardening) | 7/10 | 6/7 | 1 |
| maintainer | 12 | 4 | 2 (jpatch merge, ratelimit hardening) | 9/10 | 7/7 | 0 |

Why the steps timed out: the 27B is a reasoning model and the harder chains make it think
longer. Mean 55 s and 1655 output tokens per model call (repeat pass: 22 s, 1164) with prompts
twice as long; cronspec/zones 116 s and 3439 output tokens per call, one vanilla reply of 33,338
tokens took 16 min of the 30-min step. The server was decode-bound at 280–320 output tok/s with
8–13 running requests (KV cache up to 88 %, no preemption), i.e. ≈30 tok/s per stream. Fixes in
the repo: `MiniSweAgentMcpFix.run` kills the agent's processes in the sandbox when Harbor
cancels the step (python3 `/proc` scan: the processes whose command line carries the agent mark
plus their descendants, TERM then KILL by pid; verified in the yuka-base image on prg through
the same `timeout … bash -c` wrapper the exec server uses: 3 found, 0 left, killer's wrapper
intact), and the mini-swe-agent cells carry `max_tokens: 16384` (one reply, reasoning
included). The oracle rehearsal cannot catch the zombie (the oracle never times out), so the
rehearsal gained a third part: `configs/experiments/tsubame-rehearsal-zombie.yaml` runs
`yuka.harbor.agents:ZombieRehearsalAgent` on the ratelimit chain with `agent_timeout_multiplier:
0.1` (180 s steps). The agent starts a stand-in on every step (a bash whose argv[0] is the
agent's command-line mark, with a sleeping child that carries no mark, like the agent's own
commands) and waits until the agent timeout cancels it; the next step counts the survivors into
`steps/<step>/agent/zombies_left.txt`. Every step records an `AgentTimeoutError` by design; the
check is every count 0. On prg (docker backend, 2026-11-03, 9.5 min) the three steps timed out
at 180 s, each kill reported `found 2, left 0` in trial.log, and every count was 0. On TSUBAME
(job 9248500, cpu_4, 2026-11-03 20:42–21:07, 25 min, ≈0.01 pt) the whole rehearsal passed its
substantive checks: oracle 25 trials all rewarded 1, the 660 s exec, and the zombie part with
`found 3, left 0` per step (the `timeout` wrapper, the stand-in bash and its sleep) and every
count 0, 3 min 6 s per step. The script itself reported one FAIL: its generic no-exception check
ran on the cell whose steps raise `AgentTimeoutError` by design, and its exception printer
crashed on an f-string with a backslash (python < 3.12 on the nodes; never reached before because
no rehearsal trial had carried an exception). Both fixed and the check re-run offline against the
downloaded job (`JOBS_DIR=jobs`), so the script change needs no second paid run. Readings that
survive on the clean steps: the maintainer prompt made the
agent add input validation to hello-yuka (`fizzbuzz(0)` raises instead of returning `[]`), the
only canary miss so far; tdd lost ratelimit/bucket and keyed on one hidden test each; plan-first
lost cronspec/parse on `test_invalid_fields[*/]`. A rerun with the two fixes is needed before any
strategy comparison; with 1800 s steps and 8 trials in flight it would time out again on cronspec
and jpatch (median agent step 1340 s, 27 of 48 above 1200 s, jpatch 1400–1800 s even when it
passed), so the config now sets `agent_timeout_multiplier: 2.0` (3600 s chain steps, verifier
and build timeouts unchanged) with `--walltime 04:00:00` and still `--n-concurrent 2`: worst case
0.25 × (0.7 × 4 + 0.1 × 4) = 0.8 pt, ≈0.7 pt if it ends in 3.5 h (the ledger deducts 0.8 at
submission). Halving the trials in flight instead would double the wall-clock for the same work.

First rerun attempt (job 9249332, node_q, submitted 2026-11-03 23:08, queued 1 h 53 min, ran
01:01–01:09 on r1n5, ≈0.12 pt by the charging rule): wasted. The experiment name and therefore
the four job-dir names were unchanged, the 2026-11-02 job dirs were still under `$JOBS_DIR`, and
the script's "resume if the dir exists" branch ran `harbor job resume` on four *finished* jobs:
Harbor skipped all 20 trials, rewrote the job-level `config.json`/`lock.json`/`result.json`
(with the stored config, `agent_timeout_multiplier` absent), and `yuka analyze` re-reported the
invalid 2026-11-02 numbers as if new; every cell ended `rc=0` 40 s after the server came up.
Fixes: the old dirs and their analyses now live in `$JOBS_DIR/invalid/zombie-agents/` (with a
README), the generated job script refuses a cell whose job dir has a final `result.json`
(`YUKA_RESUME_FINISHED=1` overrides), and `yuka tsubame plan` warns on the login node when a
cell's job dir is already finished. Lesson for the rules above: before any rerun, `ls
$JOBS_DIR | grep <experiment>` and move what is there.

**Rerun (job 9252093, node_q, submitted 2026-11-04 07:46, queued 17 min, ran 08:03–10:17 on
r8n6, 2 h 14 min, ≈0.49 pt by the charging rule; 0.8 deducted at submission).** Full write-up:
`docs/examples/tsubame-strat-run2-report.md`. All 20 trials finished, 52 of 52 steps have a verifier
result, no agent timeout (longest step 3313 s, 10 of 48 above 1200 s, 2 above the old 1800 s cap),
so the kill path was never exercised; the maintainer canary passed. Strict passes on the 12 chain
steps: vanilla 11, plan-first 9, tdd 9, maintainer 8; the two old chains were solved by every
strategy on every step. The new artefact: the 16k reply cap. The 27B's reasoning filled the cap in
32 replies across 22 steps, and when three capped replies follow each other mini-swe-agent exits
with `RepeatedFormatError`: 5 steps died that way after ≈20 min of reading code and writing none
(cronspec/zones ×2, cronspec/schedule, jpatch/diff ×2), and the steps after them inherit the
failing tests. The whole pass was 15 min faster than run 1 despite the doubled step budget: no
zombie traffic (server 274 output tok/s averaged over busy minutes, 6.4 running requests). Before
the next pass: raise `max_tokens` (32k) and mini-swe-agent's format-error limit, or add a
no-thinking cell; surface the agent exit status in `steps.csv`; look at cronspec/zones once
more (eight cells over two runs, zero passes, each surviving cell missing a different test).

**Third run (job 9254295, node_q, submitted 2026-11-04 11:06, queued 6 h 22 min, ran
17:28–20:10 on r6n2, 2 h 42 min, ≈0.57 pt by the charging rule; 0.8 deducted at submission).**
Full write-up: `docs/examples/tsubame-strat-report.md`. Configuration as prepared: `max_tokens:
32768`, `config.agent.max_consecutive_format_errors: 6`, 3600 s steps, 2 trials per cell. For the
first time no step was ended by an artefact of the harness: 52 of 52 steps have a verifier
result, the reply cap was hit 7 times (run 2: 32) and never ended a step, and the only three
timeouts are the three cronspec/zones steps that ran to 3600 s (vanilla, tdd, maintainer); each
kill reported `found 4, left 0`, so the kill path has now worked under a real run. Strict passes on
the 12 chain steps: vanilla 11, plan-first 12, tdd 10, maintainer 12; every loss is on cronspec.
Two zones passes came from agents that did not finish: maintainer's was killed at 3600 s while
re-verifying with its own tests green, plan-first's ended at 2841 s on
`ContextWindowExceededError` (122k prompt tokens + 32k reserved > 131,072) with its tests green
since message 50 of 78; both workspaces pass all hidden tests, which is what a step scores.
Totals: 1241 model calls, 49 s and 1830 output tokens per call, 17.1 agent-hours (run 2: 13.6),
19 of 48 steps above 1200 s and 10 above 1800 s; server 252 output tok/s over busy minutes, 6.6
running requests. The new `agent_exit` column recorded its first non-mini-swe-agent-native
status (`ContextWindowExceededError`, the run's only "agent gave up" step). The job dirs are
still under `$JOBS_DIR/tsubame-strat__*` (move them to `archive/tsubame-strat-2026-11-04-cap32k/`
before any resubmission; `yuka tsubame plan` will refuse the cells until then); local copies in
`jobs/`, analysis in `analysis/tsubame-strat/`, the run-2 copies under
`jobs/archive/tsubame-strat-2026-11-04-cap16k/` and `analysis/tsubame-strat-2026-11-04-cap16k/`.
What the next spend should buy is attempts (three per cell, ≈8 h node_q, ≈1.7 pt), since at one
attempt the ranking is decided by cronspec/zones and one tdd miss; see the report. Any
submission needs a go-ahead.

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
name would run nothing (job 9249332, below). Move the old job dir and its
`$JOBS_DIR/analysis/<job>` to `$JOBS_DIR/invalid/<reason>/` first, or change the experiment
name; `yuka tsubame plan` on the login node warns about such dirs, and `YUKA_RESUME_FINISHED=1`
overrides the refusal. Finished valid runs go to `$JOBS_DIR/archive/<experiment>-<date>-<tag>/`
(with their `analysis/<job>` dirs and a README), discarded ones to `$JOBS_DIR/invalid/<reason>/`.
Download `$JOBS_DIR` to the laptop for the full analysis.

Sizing: a `node_f` hour is ≈1 point at full use. Measured on 2026-10-29: Qwen3.8-27B-FP8 on a
single H100 (`node_q`, 0.25 pt/h) and Qwen3.8-Flash-Next-FP8 with TP 4 on `node_f` both served
8 concurrent trials (two cells × 4) without queueing; prefer `node_q` for anything that fits
one H100 and reserve `node_f` for the MoE.

## Known Harbor/Apptainer issues to watch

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

From Harbor issues #1712 (DNS stripped under `--containall`), #1713 (60 s health timeout),
#3350 (600 s exec cap), #3351 (FUSE orphans) and PR #2950 (full Apptainer env with Slurm
workers): if `bootstrap.sh` fails to install `uvicorn/fastapi`, the base image already
pre-bakes `/opt/harbor-server`, so prefer custom images over public ones for real runs;
if exec-spawned processes die early, pin Apptainer behaviour with `--pid` (already set).
