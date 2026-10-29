#!/bin/bash
#$ -cwd
#$ -l __RESOURCE__
#$ -l h_rt=__WALLTIME__
#$ -N yuka-__JOB_NAME__
#$ -j y
#$ -o logs/
# One Harbor job (= one matrix cell) per allocation. Re-submitting the same script resumes
# the job: Harbor skips trials whose results.json already exists. Chain allocations with
# `qsub -hold_jid <prev>` to get past the 24 h wall-time limit.
set -uo pipefail
source "__ENV_FILE__"
export PATH="$HOME/.local/bin:$PATH"
export RAYON_NUM_THREADS=8 UV_CONCURRENT_DOWNLOADS=8 UV_CONCURRENT_INSTALLS=8
module load cuda/12.8.0 2>/dev/null || true
mkdir -p "$APPTAINER_CACHEDIR" "$APPTAINER_TMPDIR" "$JOBS_DIR" logs
export TMPDIR=${T4TMPDIR:-/tmp}            # tmux sockets / staging on node-local NVMe, not Lustre
cd "$YUKA_REPO"

CONFIG="__CONFIG__"
EXPERIMENT="__EXPERIMENT__"
JOB_NAME="__JOB_NAME__"
N_CONCURRENT=__N_CONCURRENT__

# Yuka-owned model server inside this allocation (profile from configs/tsubame.env).
export YUKA_SERVE_DIR="$TMPDIR/yuka-serve"      # node-local: pid/key/log never touch Lustre
cleanup() { uv run yuka serve stop -p "$YUKA_SERVE_PROFILE" >/dev/null 2>&1 || true; }
trap cleanup EXIT

if grep -q "model_name" "$CONFIG"; then
  uv run yuka serve start -p "$YUKA_SERVE_PROFILE" --wait || { uv run yuka serve logs -p "$YUKA_SERVE_PROFILE"; exit 1; }
  eval "$(uv run yuka serve env -p "$YUKA_SERVE_PROFILE")"
  # the job config was generated with ${YUKA_BASE_URL:-...} defaults; regenerate for this node
  uv run yuka matrix "$EXPERIMENT" --out "$(dirname "$CONFIG")" --no-print-commands >/dev/null
fi

if [ -d "$JOBS_DIR/$JOB_NAME" ]; then
  echo "resuming $JOB_NAME"
  uv run harbor job resume -p "$JOBS_DIR/$JOB_NAME"
else
  uv run harbor run -c "$CONFIG" --jobs-dir "$JOBS_DIR" --job-name "$JOB_NAME" -n "$N_CONCURRENT" -y
fi
status=$?
# Partial analysis after every allocation so results are usable even if later ones fail.
uv run yuka analyze "$JOBS_DIR/$JOB_NAME" --out "$JOBS_DIR/analysis/$JOB_NAME" --no-tools || true
exit $status
