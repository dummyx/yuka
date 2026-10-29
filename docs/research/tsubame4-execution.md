# Running the coding-agent benchmark on TSUBAME 4.0

Research notes, 2026-10-28. Target: Harbor (laude-institute/harbor, now `harbor-framework/harbor`) task runs
(agent + sandbox per task, model served by vLLM) on TSUBAME 4.0 (Institute of Science Tokyo, formerly Tokyo Tech).
Only facts found in the cited sources are stated; items marked **[unverified]** must be checked on a login node.

The user guide moved from `www.t4.gsic.titech.ac.jp/docs/` (301 redirect) to `https://www.t4.cii.isct.ac.jp/docs/`.
Key pages: [Handbook (EN)](https://www.t4.cii.isct.ac.jp/docs/handbook.en/), [Jobs](https://www.t4.cii.isct.ac.jp/docs/handbook.en/jobs/),
[Storage](https://www.t4.cii.isct.ac.jp/docs/handbook.en/storage/), [Software env (incl. 4.6 containers)](https://www.t4.cii.isct.ac.jp/docs/handbook.en/software/),
[Getting started / login rules](https://www.t4.cii.isct.ac.jp/docs/handbook.en/start/), [FAQ](https://www.t4.cii.isct.ac.jp/docs/faq.en/),
[Resource limits](https://www.t4.cii.isct.ac.jp/en/resource-limit), [Software list](https://www.t4.cii.isct.ac.jp/en/applications),
[Charging rules PDF (JA)](https://www.t4.cii.isct.ac.jp/sites/default/files/2026-03/Charging_Rules.pdf),
[2026 user seminar slides (JA)](https://www.t4.cii.isct.ac.jp/sites/default/files/kyodo/Riyo2026v1.pdf).

## 1. Hardware and storage

Source: [handbook §1](https://www.t4.cii.isct.ac.jp/docs/handbook.en/), [jobs §resource types](https://www.t4.cii.isct.ac.jp/docs/handbook.en/jobs/), [storage](https://www.t4.cii.isct.ac.jp/docs/handbook.en/storage/).

- 240 × HPE Cray XD665 nodes. Per node: 2 × AMD EPYC 9654 (96 cores each → 192 physical cores), 768 GiB DDR5-4800,
  **4 × NVIDIA H100 SXM5 94 GB**, 1.92 TB NVMe (exposed as `/local`, 1.62 TiB xfs), 4 × InfiniBand NDR200 ports (fat tree).
  OS RHEL 9.x (handbook says 9.3; 2026 seminar says 9.4). Login nodes have no GPUs.
- Resource types (one type per job; the GPU types below are node slices, GPU "1/2" = MIG instance):

| type | cores | mem GB | GPUs | local scratch GiB | point coeff./h |
|---|---|---|---|---|---|
| node_f | 192 | 768 | 4 | 1660 | 1.000 |
| node_h | 96 | 384 | 2 | 830 | 0.500 |
| node_q | 48 | 192 | 1 | 415 | 0.250 |
| node_o | 24 | 96 | 1/2 | 200 | 0.125 |
| gpu_1 | 8 | 96 | 1 | 200 | 0.200 |
| gpu_h | 4 | 48 | 1/2 | 100 | 0.100 |
| cpu_160 / 80 / 40 | 160/80/40 | 368/184/92 | 0 | 830/415/200 | 0.600/0.300/0.150 |
| cpu_16 / 8 / 4 | 16/8/4 | 36.8/18.4/9.2 | 0 | 83/40/20 | 0.060/0.030/0.015 |

- Storage: `/home` + `/work` share a **125 GiB** quota (Lustre SSD, `/gs/fs` pool, 372 TB total). Group disk is bought per month:
  `/gs/fs` (SSD) in 100 GB units up to 3 TB, `/gs/bs` (HDD Lustre, 44.2 PB) in 1 TB units up to 250 TB; 2,000,000 inodes per TB.
  Over-quota groups lose all access (incl. delete) at month start. Check with `t4-user-info disk home|group`.
  Lustre guidance: prefer few large files; small-file workloads overload the MDS (relevant for thousands of task dirs and `.sif` caches).
- Per-job local scratch: `${T4TMPDIR}` (node-local NVMe, size per table, deleted at job end, not shared between nodes).
  `$TMPDIR` is a per-job dir under `/tmp` (~91 GiB per node, shared with other jobs); writing directly under `/tmp` is not allowed.

## 2. Job scheduler (Altair Grid Engine)

Source: [jobs page](https://www.t4.cii.isct.ac.jp/docs/handbook.en/jobs/), [resource-limit page](https://www.t4.cii.isct.ac.jp/en/resource-limit) (values dated 2025-12-09), [FAQ scheduler](https://www.t4.cii.isct.ac.jp/docs/faq.en/scheduler/), charging PDF, 2026 seminar.

- AGE 2023.1.1 (seminar). Batch: `qsub -g <TSUBAME group> script.sh`; interactive: `qrsh -g <grp> -l node_h=1 -l h_rt=1:00:00`.
  `-l <type>=<n>` and `-l h_rt=[[HH:]MM:]SS` are mandatory; without `-g` the job is a "trial run" (≤3 min, ≤2 resource units).
- **Max walltime 24 h, no extension.** Longer runs (and >72 nodes) only via portal node reservation (node_f/h/q/o only;
  max 168 h in Apr–Sep, 96 h in Oct–Mar; reservation multiplies cost by 1.25–10×). `h_rt` includes job preparation time; points are charged on actual runtime.
- Per-user limits (2025-12-09): 2,000 jobs submitted at once; **30 running at once on weekdays (Sun 09:00–Fri 16:00), 100 on weekends**;
  6,144 / 12,288 running slots (= physical cores × nodes); max 64-way parallel per job (node_f capped at 32 nodes). No separate per-group limits are published except reservations/subscriptions.
- Array jobs: `#$ -t 1-100[:step]`, `$SGE_TASK_ID`; each task is scheduled separately (the guide asks users to bundle short tasks). `-hold_jid` for dependencies, `-p -5|-4|-3` priority (cost ×1/×2/×4), `-V`, `-j y`, `-o/-e`, `-m abe`.
- Interactive queue `iqrsh` (node_o-equivalent slice shared by ≤12 users, 1 job/user, ≤24 h, 0.100 pt/node-h; Apptainer allowed, Docker not).
- Billing (pay-as-you-go, Charging Rules eff. 2024-10-01, rev. 2026): points per job
  = nodes × type coeff. × priority coeff. × (0.7 × max(actual s, 300) + 0.1 × requested s) / 3600. So **1 node_f-hour fully used ≈ 0.8 pt**
  (0.7 actual + 0.1 of requested; over-requesting `h_rt` costs 0.1× the unused time). Minimum 300 s billed.
  Group disk: 0.5 pt per TB-month on `/gs/bs`, 0.2 pt per 100 GB-month on `/gs/fs`. Point price depends on user category (別表1: e.g. ¥1,000 → 16 pt for category-1 academic users, ¥1,000 → 5 pt for others, ¥100,000 → 400 pt for external). Points expire at fiscal-year end.
- Login nodes: 4 GB memory per process, processes >10 min killed (except transfers), no parallel/Python compute, no servers (VS Code Server, Jupyter), no cron, no `qstat` polling every few seconds, no mass submissions in a short time ("significant load on the point settlement process"). FAQ reports users hitting `fork: Resource temporarily unavailable` from the per-user process limit (numeric limit not published).

## 3. Containers

Source: [handbook §4.6 "Use containers"](https://www.t4.cii.isct.ac.jp/docs/handbook.en/software/), [FAQ system_apps](https://www.t4.cii.isct.ac.jp/docs/faq.en/system_apps/), [software list](https://www.t4.cii.isct.ac.jp/en/applications), [apptainer-olderenv](https://www.t4.cii.isct.ac.jp/docs/experimental/apptainer-olderenv/), [resource-limit page](https://www.t4.cii.isct.ac.jp/en/resource-limit).

- **Apptainer is the only container runtime.** FAQ: "Docker cannot be used with TSUBAME4.0." Podman, rootless Docker, Enroot, Pyxis and the NVIDIA container toolkit are not mentioned anywhere in the docs or software list (treat as absent **[unverified: run `which podman enroot`]**).
- `apptainer` is on PATH without `module load` (handbook examples run it directly on `[login]$`). The software list shows **Apptainer 1.2.5-1.el9** (page states update 2026/10/27) **[verify with `apptainer version`; the page may lag the RPM]**.
- Build flow documented in the handbook, run **on the login node**: `apptainer build -s ubuntu/ docker://ubuntu:latest` (sandbox) then
  `apptainer shell -B /gs -B /apps -B /home --nv -f -w ubuntu/`. Nothing prohibits building on compute nodes; given the 10-minute/4 GB login-node rule, large builds belong in a `qrsh`/`cpu_*` job.
- **Unprivileged user namespaces work; fakeroot is the root-mapped kind.** The documented output is
  `INFO: User not listed in /etc/subuid, trying root-mapped namespace` / `Using fakeroot command combined with root-mapped namespace`, and `id` inside shows uid 0.
  Consequences: `--fakeroot` builds from `docker://` work without root, but only a single UID is mapped (no subuid range), so `%post` steps that `chown` to other users or create system users may fail, and `fakeroot` (the LD_PRELOAD `faked` daemon) must link against the image's glibc.
- glibc caveat: host glibc 2.34 (RHEL 9). Images with glibc 2.28–2.33 (Ubuntu 18.10–20.04, RHEL/Rocky 8) fail with `fakeroot: error while starting the 'faked' daemon` / GLIBC errors; the experimental `module load apptainer-olderenv` swaps in RHEL-8-era fakeroot binaries (unsupported, may vanish). Older images (Debian bullseye etc.) may not be buildable with fakeroot at all.
- `--nv` is documented and works (warnings about missing nv files inside `--writable` sandboxes). Sandbox dirs need `-w`.
  `--writable-tmpfs`, `--containall`, `--no-home`, instances, `APPTAINER_CACHEDIR` are not discussed in the TSUBAME docs **[unverified on-site; standard Apptainer behaviour expected]**. Note the default cache is `~/.apptainer/cache` inside the 125 GiB home quota: set `APPTAINER_CACHEDIR`/`APPTAINER_TMPDIR` to group disk or `$T4TMPDIR`.
- Typical pattern (handbook + Harbor HPC users): build `.sif` from `docker://` or a Dockerfile-derived `.def`, cache under group disk, bind `/gs`, `/apps`, `/home` as needed. Building on a laptop/other host and copying the `.sif` avoids both the fakeroot/glibc problem and login-node limits.

## 4. Network

Source: 2026 seminar slide 67, [FAQ general](https://www.t4.cii.isct.ac.jp/docs/faq.en/general/), [jobs page](https://www.t4.cii.isct.ac.jp/docs/handbook.en/jobs/) (SSH, network applications).

- **Outbound internet is direct from both login and compute nodes** (SINET6, 100 Gbps); seminar shows `git clone` from GitHub and tells commercial-software users to reach external license servers directly. No proxy variables are documented. Compute nodes appear externally from NAT gateways **131.112.133.241 / .242** (may change without notice). So `pip`, Hugging Face downloads, and LLM API calls work from inside jobs **[rate/volume policy unverified]**; the handbook asks users not to individually download large databases.
- SSH into compute nodes is allowed **only for node_f jobs** (`qstat -j <id>` → `exec_host_list`); SSH sessions get gid `tsubame-users`, use `newgrp`. MIG state may linger on nodes you SSH into.
- Login nodes can open TCP connections to compute-node ports (documented recipe: note the hostname from `qrsh`, then `ssh -L 8888:<node>:<port>` for Jupyter). Compute-node-to-compute-node TCP (IPoIB/Ethernet) for a vLLM server is **[unverified]**: multi-node MPI jobs clearly communicate, but no doc states that two independent jobs can talk. Test with `qrsh` + `curl http://<node>:<port>` before designing around it.
- Apptainer shares the host network namespace; a vLLM server inside a container listens on the host's hostname/port directly.

## 5. Software

Source: [software env](https://www.t4.cii.isct.ac.jp/docs/handbook.en/software/), [freeware](https://www.t4.cii.isct.ac.jp/docs/handbook.en/freesoft/), [FAQ system_apps](https://www.t4.cii.isct.ac.jp/docs/faq.en/system_apps/), [software list](https://www.t4.cii.isct.ac.jp/en/applications).

- Environment Modules: `module avail | load | list | purge`. Current list (2026-10): `cuda/13.1.1` (driver 590.48; `cuda/12.3.2`, `cuda/12.8.0` appear in handbook examples), `cudnn/9.19`, `nccl/2.29`, `nvhpc`, `openmpi/5.0.x`, `python/3.14.10` (system python 3.9.18 without a module), `miniconda/26.9.3` (handbook shows 24.1.2), `tmux/3.3`, `spack/0.21.2`, `openjdk`, `R/4.4.0`.
- `pip install --user`, `python -m venv`, and conda envs in `$HOME` are the documented ways to install Python packages; the FAQ says to do installs **on a compute node** (`qrsh`/`iqrsh`), not the login node. pyenv is "not supported". `uv` is not mentioned (install it under `$HOME` yourself **[unverified]**). PyTorch/TensorFlow are "install in user environment".
- No TSUBAME 4.0-specific vLLM/Ollama write-ups were found (searched English and Japanese: "TSUBAME 4.0 apptainer", "TSUBAME4 vLLM", "TSUBAME 4.0 コンテナ"). Only the official handbook, FAQ, spec sheet and seminar slides mention Apptainer. Treat vLLM-on-TSUBAME as untested by the community.

## 6. Docker-centric agent harnesses on Apptainer clusters, and Harbor's HPC support

- **Harbor already ships a `singularity` environment** (`src/harbor/environments/singularity/`, registered as `EnvironmentType.SINGULARITY`, contributed under NVIDIA copyright). Mechanism: `singularity pull <cache>/<img>.sif docker://<image>` (file-locked cache, `singularity_image_cache_dir` kwarg) then
  `singularity exec --no-mount home --no-mount tmp --no-mount bind-paths --pwd <workdir> --writable-tmpfs --fakeroot --containall --pid -B <staging>:/staging <sif> bootstrap.sh`,
  which installs FastAPI/uvicorn in `/opt/harbor-server` inside the overlay and serves `/exec`, `/health`, `/shutdown` on a random **localhost TCP port** (host network, port-collision retry). `task.toml` must set `docker_image = "<name>"` or a path to a prebuilt `.sif`; docker-compose multi-service tasks are not supported by this backend. `--memory/--cpus` are deliberately not passed (no cgroups on HPC); limits are expected from the scheduler, plus a userspace PSS memory watchdog. Usage: `harbor trials start -p <task> --environment-type singularity --environment-kwarg singularity_image_cache_dir=/gs/bs/<grp>/sif`.
  It invokes the `singularity` binary name; on an Apptainer install this relies on the `singularity` compatibility symlink **[verify `which singularity` on TSUBAME]**.
- Open issues/PRs worth reading before relying on it: [#1712](https://github.com/harbor-framework/harbor/issues/1712) default `--no-mount bind-paths` strips `/etc/resolv.conf` → no DNS in container; [#1713](https://github.com/harbor-framework/harbor/issues/1713) 60 s health-check timeout too short for first bootstrap (apt + pip inside the overlay); [#3350](https://github.com/harbor-framework/harbor/issues/3350) 600 s exec cap; [#3351](https://github.com/harbor-framework/harbor/issues/3351) orphaned FUSE helpers degrade start-up across a run; [#3391](https://github.com/harbor-framework/harbor/issues/3391) `~/.bash_profile` clobbering; [#3526](https://github.com/harbor-framework/harbor/issues/3526) no-network mode impossible with a TCP control port (proposes a Unix socket in `/staging`).
  [PR #2950](https://github.com/harbor-framework/harbor/pull/2950) "Add apptainer support" (open, 2026-08) supersedes the singularity env: SIF cache, decoupled server/executor across nodes, multi-node Slurm workers that poll for jobs, offline mode via proxies (built for OpenThoughts-Agent RL). [PR #2910](https://github.com/harbor-framework/harbor/pull/2910) (ZIH Capella, Slurm + Lustre, Apptainer 1.5) documents field problems directly relevant to us: tmux Unix sockets on Lustre hang forever (put sockets on node-local `/tmp`); on Apptainer 1.5 every process spawned by an `apptainer exec instance://` is killed when that exec exits, so a long-lived "anchor" exec must hold the tmux server; fakeroot `%post` fails on old-glibc images (work-around: import base with `apptainer build docker://`, run Dockerfile `RUN` steps under `unshare -r` into a separate read-only overlay); `build_timeout_sec` (600 s default) is hit when SIFs are not pre-cached; SIF cache path must be configurable per cluster filesystem. [PR #1696](https://github.com/harbor-framework/harbor/pull/1696) adds an Enroot backend (not applicable, no Enroot on TSUBAME); [PR #3622](https://github.com/harbor-framework/harbor/pull/3622) (ABCI) shows a site whose `--nv --fakeroot` combination is rejected, another thing to test here.
- General Apptainer constraints ([networking docs](https://apptainer.org/docs/user/latest/networking.html)): containers share the host network namespace by default; `--net --network bridge/portmap` is root/admin-granted only; unprivileged users get only `--network none`. Hence no Docker-style port mapping: every service (vLLM, Harbor's exec server, task-internal servers) must pick a distinct host port, and sandbox isolation relies on filesystem options (`--containall --no-home --writable-tmpfs`, explicit `-B`) rather than network isolation. OpenHands' Apptainer sandbox follows the same pattern (host networking, `host_port`, cached SIFs in `~/.cache/apptainer`). I found no supported docker-compose→Apptainer converter; compose services become separate `apptainer instance start`/`exec` processes on the same host sharing `localhost`.

## Implications for our design

1. **Images**: build each task image to `.sif` off-cluster (laptop/CI/`prg`) with `apptainer build`, or on a `cpu_*` qrsh job, never on login nodes; store under group disk (`/gs/bs/<grp>/sif`, cheap, 0.5 pt/TB-month) and point `singularity_image_cache_dir` and `APPTAINER_CACHEDIR` there (home is only 125 GiB). Pre-build everything; the 600 s Harbor build timeout and fakeroot/glibc failures make on-the-fly `docker://` pulls on the cluster a bad default. Keep base images glibc ≥ 2.34 where we control them.
2. **Job shape**: one `qsub` job = one sandbox-host running N Harbor trials in parallel (Harbor's own concurrency), with the agent process and the Apptainer sandboxes on the same node. With a 30-running-job weekday cap and the "bundle short tasks" rule, pack many tasks per job (e.g. node_q/node_h per job, tens of trials each) rather than one array task per benchmark task.
3. **vLLM**: simplest is the same job on `node_f` (4 × H100 94 GB) with vLLM in one Apptainer process on `localhost:8000` and sandboxes on the remaining cores; this needs no inter-node networking and node_f is also the only type with SSH access for debugging. A separate vLLM job serving several sandbox jobs requires verifying compute-node-to-compute-node TCP first; if it works, exchange the hostname via a file on `/gs/fs` (`${JOB_ID}.vllm_host`) and gate sandbox jobs with `-hold_jid`.
4. **24 h wall clock**: no extension. Make the driver resumable: persist per-task results to group disk as each trial finishes, skip completed trials on restart, and submit chained jobs (`-hold_jid`) or re-queue from a cron-free driver running inside a job (cron is prohibited). Request `h_rt` honestly: unused requested time still costs 0.1×.
5. **Scratch and Lustre**: put Harbor's trial dirs, tmux sockets, Apptainer tmp/overlays on `$T4TMPDIR` (node NVMe) and sync results to `/gs/bs` at the end; Unix sockets on Lustre hang and thousands of small files hurt the MDS.
6. **Harbor backend**: start from the `singularity` env (or rebase PR #2950), with fixes for DNS (`singularity_no_mount=home,tmp` to keep `/etc/resolv.conf`, or bind it), longer health-check timeout, configurable exec cap, and the anchored tmux server. Harbor's `--containall --no-home --fakeroot --writable-tmpfs` already gives filesystem isolation; accept that network isolation is impossible (issue #3526) and that tasks sharing a node share `localhost` ports.
7. **Budget**: at ≈0.8 pt per fully-used node_f-hour, a 24 h node_f job ≈ 19 pt; node_q ≈ 4.8 pt/day. Verify point price for our user category before sizing.
8. **Verify on the login node before coding**: `apptainer version`, `which singularity`, `apptainer exec --nv --fakeroot --writable-tmpfs --containall docker://ubuntu:24.04 id`, `qrsh -l node_q=1` then `curl` between two nodes, `module avail python uv`, and `cat /proc/sys/user/max_user_namespaces`.

## Sample `qsub` skeleton

```bash
#!/bin/bash
#$ -cwd
#$ -l node_f=1
#$ -l h_rt=23:50:00
#$ -N yuka-bench
#$ -j y
#$ -o /gs/bs/GROUP/yuka/logs/$JOB_ID.out
# submit with: qsub -g GROUP run_batch.sh

set -euo pipefail
module purge
module load cuda/12.8.0            # pick the version matching the vLLM image

export GRP=/gs/bs/GROUP/yuka
export APPTAINER_CACHEDIR=$GRP/apptainer-cache
export APPTAINER_TMPDIR=$T4TMPDIR/apptainer-tmp
export HF_HOME=$GRP/hf
export RUN_DIR=$T4TMPDIR/run; mkdir -p "$RUN_DIR" "$APPTAINER_TMPDIR"

# 1. vLLM on this node (host network; port must be unique on the node)
apptainer exec --nv -B $GRP,$T4TMPDIR $GRP/sif/vllm.sif \
  python -m vllm.entrypoints.openai.api_server \
    --model $HF_HOME/models/OUR_MODEL --tensor-parallel-size 4 --port 8000 \
    > "$RUN_DIR/vllm.log" 2>&1 &
VLLM_PID=$!
until curl -sf http://localhost:8000/v1/models >/dev/null; do sleep 10; done

# 2. Harbor driver (resumable: skips tasks already present in $GRP/results)
export OPENAI_BASE_URL=http://localhost:8000/v1 OPENAI_API_KEY=dummy
uv run harbor run --dataset OUR_DATASET --agent OUR_AGENT --model openai/OUR_MODEL \
  --env singularity --ek singularity_image_cache_dir=$GRP/sif \
  --ek singularity_no_mount=home,tmp \
  --n-concurrent 16 --jobs-dir "$RUN_DIR/jobs" --resume-from $GRP/results || true

# 3. Stage results out before T4TMPDIR is wiped
rsync -a "$RUN_DIR/jobs/" $GRP/results/
kill $VLLM_PID || true
```
(Flag names for `harbor run` concurrency/resume are illustrative; check the installed Harbor CLI.)
