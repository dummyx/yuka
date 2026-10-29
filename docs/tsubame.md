# Running Yuka on TSUBAME 4.0

Facts verified on 2026-10-28 from `login1` (user `un02636`, group `tga-aca-bench`, 160 points
balance; group disk not yet allocated) and from the user guide
(https://www.t4.cii.isct.ac.jp/docs/, see `docs/research/tsubame4-execution.md`):

* **No Docker.** Apptainer 1.4.0 is on `PATH` (`/usr/bin/apptainer`, `singularity` alias).
  `allow setuid = yes`, overlay/underlay enabled, no `/etc/subuid` entry for users, so
  `--fakeroot` runs in the root-mapped single-user mode. Harbor's `singularity` environment
  uses `exec --writable-tmpfs --fakeroot --containall --pid`.
* **Login nodes cannot build images**: `apptainer pull docker://alpine` fails in
  `mksquashfs` ("Failed to create thread", `ulimit -u` is 150) and processes are killed after
  10 min / 4 GB. Everything heavy, including the Harbor orchestrator, runs inside `qsub` jobs.
* **Compute nodes have direct internet** (no proxy), so `apptainer pull`, `pip`, and
  Hugging Face downloads work inside jobs. Login nodes also reach GitHub/PyPI/HF.
* Scheduler is Altair Grid Engine: `qsub -g tga-aca-bench -l node_f=1 -l h_rt=23:50:00`.
  Resource types seen: `node_f/h/q/o`, `gpu_1`, `gpu_h`, `cpu_4/8/16/40/80/160`. Hard 24 h limit;
  chain allocations with `-hold_jid`. Node-local NVMe is `$T4TMPDIR`.
* System Python is 3.9; Harbor needs ≥ 3.12 → `uv` installs a managed interpreter in `$HOME`.
* Home quota is 125 GB. Put SIFs, model weights, HF cache and job outputs on group disk
  (`/gs/bs/tga-aca-bench/yuka`, HDD Lustre; purchase units first) and keep run-time sockets
  and staging on `$T4TMPDIR` (tmux sockets on Lustre are known to hang).

## One-time setup

```bash
# laptop: copy the repo (git clone on the login node also works)
rsync -az --exclude .venv --exclude jobs --exclude build ./ tsubame:~/yuka/
ssh tsubame 'bash ~/yuka/scripts/tsubame/setup_home.sh'          # uv, python 3.12, harbor 0.25, yuka venv
```

`setup_home.sh` writes `configs/tsubame.env` from the example. While no group disk is
allocated it points `YUKA_GS` at `$HOME/yuka-gs` (done on 2026-10-28); switch it to
`/gs/bs/tga-aca-bench/yuka` once the group buys storage, since model weights and job
outputs will not fit in the 125 GB home quota. Login nodes cap a user at ~150 threads, so
the scripts set `RAYON_NUM_THREADS`/`UV_CONCURRENT_*` small; `uv` crashes otherwise.

## Images

Task images are built with Docker on `prg`, exported as tarballs and converted to SIF on a
TSUBAME compute node (the conversion needs `mksquashfs`, which login nodes block):

```bash
# prg: build
ssh prg 'cd ~/yuka-bench && uv run yuka images build'
# laptop: relay prg -> laptop -> tsubame (prg has no route to TSUBAME), gzip in flight
bash scripts/images/relay_to_tsubame.sh                        # all yuka-task-* images, or name some
# tsubame (login node): tars -> SIF on a compute node, plus vllm-openai pull (SKIP_VLLM_PULL=1 to skip)
ssh tsubame 'cd ~/yuka && qsub -g tga-aca-bench scripts/tsubame/job_build_sifs.sh'
```

Alternative when a registry is available: push `yuka-task-*` to GHCR and let
`job_build_sifs.sh` pull them; or let Harbor convert at run time by leaving a registry name
in `docker_image` (the cache dir is file-locked, so concurrent trials are safe).

Then pin the datasets to the SIFs (derived hand-off datasets reuse the chain image, so they
only need materialising, never rebuilding):

```bash
uv run yuka tasks materialize tasks/chains --out build/tasks/chains --sif-dir /gs/bs/tga-aca-bench/yuka/sif
uv run yuka tasks materialize tasks/derived/pilot --out build/tasks/derived-pilot --sif-dir /gs/bs/tga-aca-bench/yuka/sif
```

## Smoke test (cheapest first)

```bash
qsub -g tga-aca-bench scripts/tsubame/job_smoke.sh      # cpu_4, 30 min: internet, fakeroot, Harbor+singularity+oracle
```

It pulls `python:3.12-slim`, runs the oracle on `tasks/dev/hello-public`, and, if the custom
SIF exists, on `hello-yuka`. Check `logs/yuka-smoke.o*` and the printed `reward.json` lines.

## Full runs

One Harbor job (= one matrix cell) per allocation. The job script runs
`yuka serve start -p $YUKA_SERVE_PROFILE --wait` (vLLM or SGLang from a SIF with `--nv`,
tensor-parallel over the node's 4×H100, localhost:8000, generated API key, state on
`$T4TMPDIR`), exports the endpoint with `yuka serve env`, regenerates the cell's config, and
runs Harbor with `n_concurrent` trials; Apptainer shares the host network, so agents in the
sandboxes reach `http://127.0.0.1:8000/v1` directly (Harbor auto-allowlists the base URL).
Model weights: `huggingface-cli download <model> --local-dir $MODELS_DIR/<name>` inside a
compute job (internet available), then set `VLLM_MODEL` to that directory in `tsubame.env`.

```bash
uv run yuka matrix configs/experiments/tsubame-pilot.yaml
uv run yuka tsubame plan configs/harbor/generated/tsubame-pilot/manifest.json --out build/qsub/tsubame-pilot \
    --resource node_f=1 --walltime 23:50:00 --n-concurrent 8
bash build/qsub/tsubame-pilot/submit_all.sh                     # or submit_chain.sh <script> 2 for >24 h cells
```

Re-submitting a cell's script resumes it (`harbor job resume -p`), and each allocation ends
with `yuka analyze` on that job so partial results are always available under
`$JOBS_DIR/analysis/<job>`. Download `$JOBS_DIR` to the laptop for the full analysis.

Sizing: a `node_f` hour is ≈1 point at full use; a 30B-A3B MoE in vLLM serves 8–16
concurrent agents comfortably; 70B+ dense models need `--tensor-parallel-size 4` on a
single node_f, or split the matrix into fewer concurrent trials.

## Known Harbor/Apptainer issues to watch

* Harbor's singularity environment resolves the container working directory from the
  task's `environment/Dockerfile` `WORKDIR` and otherwise uses `/app`; it ignores
  `[environment].workdir` in `task.toml`. Prebuilt-image tasks therefore need a Dockerfile
  declaring a `WORKDIR` that exists in the image (see `tasks/dev/hello-public/environment/`),
  or an image that contains `/app`. Verified on 2026-10-28: a `python:3.12-slim` task failed
  with `chdir /app: no such file or directory` until the Dockerfile was added.

From Harbor issues #1712 (DNS stripped under `--containall`), #1713 (60 s health timeout),
#3350 (600 s exec cap), #3351 (FUSE orphans) and PR #2950 (full Apptainer env with Slurm
workers): if `bootstrap.sh` fails to install `uvicorn/fastapi`, the base image already
pre-bakes `/opt/harbor-server`, so prefer custom images over public ones for real runs;
if exec-spawned processes die early, pin Apptainer behaviour with `--pid` (already set).
