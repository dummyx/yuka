#!/bin/bash
#$ -cwd
#$ -l cpu_4=1
#$ -l h_rt=00:30:00
#$ -N yuka-smoke
#$ -j y
#$ -o logs/
# Cheapest possible end-to-end check of Harbor's singularity backend on a compute node:
# pulls python:3.12-slim (internet is available on compute nodes), runs the oracle on the
# public-image smoke task, then the oracle on the custom-image smoke task if its SIF exists.
set -uo pipefail
module purge 2>/dev/null || true
source "${YUKA_ENV_FILE:-$HOME/yuka/configs/tsubame.env}"
export PATH="$HOME/.local/bin:$PATH"
export RAYON_NUM_THREADS=8 UV_CONCURRENT_DOWNLOADS=8 UV_CONCURRENT_INSTALLS=8
export TMPDIR=${T4TMPDIR:?T4TMPDIR unset: run this only as a job on a compute node (AI-agent policy: never /tmp)}
export HARBOR_TMPDIR="$YUKA_GS/tmp/harbor-${JOB_ID:-$$}"   # Harbor staging on Lustre: XFS inode reuse breaks fakeroot (see docs/tsubame.md)
mkdir -p "$HARBOR_TMPDIR"; trap 'rm -rf "$HARBOR_TMPDIR"' EXIT
mkdir -p "$APPTAINER_CACHEDIR" "$APPTAINER_TMPDIR" "$SIF_DIR" logs
cd "$YUKA_REPO"
echo "node: $(hostname)  apptainer: $(apptainer --version)  T4TMPDIR=$T4TMPDIR"
echo "--- internet from compute node"; curl -s -m 10 -o /dev/null -w "%{http_code}\n" https://pypi.org/simple/
echo "--- fakeroot + writable-tmpfs + pid on compute node"
apptainer exec --fakeroot --writable-tmpfs --containall --pid docker://python:3.12-slim sh -c 'id; touch /opt/x && echo overlay-writable; python3 --version'
echo "--- harbor singularity backend: public-image task, oracle"
TMPDIR="$HARBOR_TMPDIR" uv run harbor run -p tasks/dev -i hello-public -a oracle -e singularity \
  --ek singularity_image_cache_dir="$SIF_DIR" --jobs-dir "$JOBS_DIR" --job-name smoke-singularity-public -n 1 -y
if [ -s "$SIF_DIR/yuka-task-hello-yuka.sif" ]; then
  echo "--- harbor singularity backend: custom-image task, oracle"
  uv run yuka tasks materialize tasks/dev --out build/tasks/dev --sif-dir "$SIF_DIR"
  TMPDIR="$HARBOR_TMPDIR" uv run harbor run -p build/tasks/dev -i hello-yuka -a oracle -e singularity \
    --ek singularity_image_cache_dir="$SIF_DIR" --jobs-dir "$JOBS_DIR" --job-name smoke-singularity-custom -n 1 -y
fi
find "$JOBS_DIR"/smoke-singularity-* -name reward.json -exec sh -c 'echo "$1: $(cat "$1")"' _ {} \;
