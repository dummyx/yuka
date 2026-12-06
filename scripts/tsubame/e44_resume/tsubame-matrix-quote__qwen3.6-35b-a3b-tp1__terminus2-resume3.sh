#!/bin/bash
#$ -cwd
#$ -l node_q=1
#$ -l h_rt=07:00:00
#$ -N yuka-tsubame-matrix-quote__qwen3.6-35b-a3b-tp1__terminus2-resume3
#$ -j y
#$ -o logs/
# E44: runs ONLY the trials of job 9624346 that never started (EnvironmentStartTimeoutError, 0 tokens,
# no agent output: 20 chains + 6 canaries over the 4 terminus2 cells). Replaces the first resume script
# (job 9637261), which rewrote only the cell-level base_url; Harbor 0.25.0 then refuses the cell
# ("Existing trial config does not match planned job config"). resume_prepare.py rewrites the stored
# address in the cell and in every trial config, keeps the originals under $JOBS_DIR/pre-resume-e44/,
# and lets Harbor confirm the cell before anything is removed. The cell's result.json stays in place
# (Harbor's own resume path: same job id). Concurrency, server profile and task build are those of
# job 9624346. Walltime from the measured chain times of that job (worst cell about 5 h at 2 in flight).
# Third form (2026-12-02): the second form (job 9640496) was refused in every cell by `harbor job resume`
# ("lock.json does not match the resolved job lock"): the cell's lock.json still held the old base_url.
# resume_prepare.py now rewrites that value in lock.json too and checks the lock exactly as job.run() does
# before anything starts (tested on copies of all eight cells, 2026-12-02). The failed attempt already removed
# the never-started trial dirs, so the filters match nothing now and Harbor runs the planned trials without a dir.
set -uo pipefail
module purge 2>/dev/null || true
source "$HOME/yuka/configs/tsubame.env"
cd "$YUKA_REPO"
MODEL_ENV="configs/tsubame/models/qwen3.6-35b-a3b-tp1.env"
[ -n "$MODEL_ENV" ] && source "$MODEL_ENV"
export PATH="$HOME/.local/bin:$PATH"
export RAYON_NUM_THREADS=8 UV_CONCURRENT_DOWNLOADS=8 UV_CONCURRENT_INSTALLS=8
mkdir -p "$APPTAINER_CACHEDIR" "$APPTAINER_TMPDIR" "$JOBS_DIR" logs
export TMPDIR=${T4TMPDIR:?T4TMPDIR unset: run this only as a job on a compute node (AI-agent policy: never /tmp)}
export HARBOR_TMPDIR="$YUKA_GS/tmp/harbor-${JOB_ID:-$$}"
mkdir -p "$HARBOR_TMPDIR"
echo "node $(hostname) job ${JOB_ID:-?} start $(date)  T4TMPDIR=${T4TMPDIR:-unset}  CUDA_VISIBLE_DEVICES=${CUDA_VISIBLE_DEVICES:-unset}  model=${VLLM_SERVED_NAME:-none}"
nvidia-smi --query-gpu=name,memory.total,memory.used --format=csv 2>/dev/null || true
df -h "$TMPDIR" | tail -n 1

EXPERIMENT="/home/6/un02636/yuka/configs/experiments/tsubame-matrix-quote.yaml"
CONFIG_DIR="configs/harbor/generated/tsubame-matrix-quote-qwen3.6-35b-a3b-tp1__terminus2"
JOB_NAMES=(tsubame-matrix-quote__terminus2__qwen3.6-35b-a3b-tp1__vanilla tsubame-matrix-quote__terminus2__qwen3.6-35b-a3b-tp1__plan-first tsubame-matrix-quote__terminus2__qwen3.6-35b-a3b-tp1__tdd tsubame-matrix-quote__terminus2__qwen3.6-35b-a3b-tp1__maintainer)
N_CONCURRENT=2
export YUKA_N_CONCURRENT=$N_CONCURRENT
PREPARE="$YUKA_REPO/build/qsub/tsubame-matrix-quote-qwen3.6-35b-a3b-tp1/resume_prepare.py"
BACKUP_DIR="$JOBS_DIR/pre-resume-e44"
FILTERS=(-f EnvironmentStartTimeoutError -f CancelledError)
[ -f "$PREPARE" ] || { echo "missing $PREPARE"; exit 1; }

export YUKA_SERVE_DIR="$TMPDIR/yuka-serve"
export YUKA_SERVE_SCRATCH="$TMPDIR/yuka-serve-scratch"
cleanup() {
  uv run yuka serve stop -p "$YUKA_SERVE_PROFILE" >/dev/null 2>&1 || true
  mkdir -p "$JOBS_DIR/serve-logs" && cp "$YUKA_SERVE_DIR/$YUKA_SERVE_PROFILE/server.log" "$JOBS_DIR/serve-logs/${JOB_ID:-nojob}__${YUKA_MODEL_LABEL:-model}.server.log" 2>/dev/null || true
  rm -rf "$HARBOR_TMPDIR"
  echo "job end $(date)"
}
trap cleanup EXIT

if [ -n "${VLLM_MODEL:-}" ]; then
  if [ -n "${HF_MODEL:-}" ] && [ ! -f "$VLLM_MODEL/config.json" ]; then
    echo "fetching $HF_MODEL -> $VLLM_MODEL (node-local) $(date)"
    mkdir -p "$VLLM_MODEL"
    HF_HUB_OFFLINE=0 uvx --from huggingface_hub hf download "$HF_MODEL" --local-dir "$VLLM_MODEL" --max-workers 16 >/dev/null || { echo "model download failed"; exit 1; }
    du -sh "$VLLM_MODEL"; echo "fetched $(date)"
  fi
  uv run yuka serve start -p "$YUKA_SERVE_PROFILE" --wait || { uv run yuka serve logs -p "$YUKA_SERVE_PROFILE" --n 80; exit 1; }
  eval "$(uv run yuka serve env -p "$YUKA_SERVE_PROFILE")"
  echo "server ready $(date): $YUKA_MODEL at $YUKA_BASE_URL"
  if [ -n "${VLLM_CHAT_TEMPLATE_KWARGS:-}" ]; then
    grep -m1 -o "'default_chat_template_kwargs': {[^}]*}" "$YUKA_SERVE_DIR/$YUKA_SERVE_PROFILE/server.log" \
      || { echo "VLLM_CHAT_TEMPLATE_KWARGS=$VLLM_CHAT_TEMPLATE_KWARGS is set but the server log shows no default_chat_template_kwargs; not running"; exit 1; }
  fi
fi
[ -n "${YUKA_BASE_URL:-}" ] || { echo "no YUKA_BASE_URL after serve start; not running"; exit 1; }

uv run yuka matrix "$EXPERIMENT" --out "$CONFIG_DIR" --no-print-commands >/dev/null || { echo "yuka matrix $EXPERIMENT failed; not running stale cell configs"; exit 1; }

run_cell() {
  local JOB_NAME=$1 rc
  echo "=== cell $JOB_NAME resume start $(date)"
  uv run python "$PREPARE" "$JOBS_DIR/$JOB_NAME" --base-url "$YUKA_BASE_URL" --backup-dir "$BACKUP_DIR" "${FILTERS[@]}" \
    || { echo "resume_prepare refused $JOB_NAME; cell left as it is"; return 1; }
  TMPDIR="$HARBOR_TMPDIR" uv run harbor job resume -p "$JOBS_DIR/$JOB_NAME" "${FILTERS[@]}"; rc=$?
  uv run python "$PREPARE" "$JOBS_DIR/$JOB_NAME" --check-after "${FILTERS[@]}" || rc=$((rc ? rc : 3))
  uv run yuka analyze "$JOBS_DIR/$JOB_NAME" --out "$JOBS_DIR/analysis/$JOB_NAME" --no-tools --manifest "$CONFIG_DIR/manifest.json" || true
  echo "=== cell $JOB_NAME resume end $(date) rc=$rc"
  return $rc
}

status=0
pids=()
for JOB_NAME in "${JOB_NAMES[@]}"; do
  run_cell "$JOB_NAME" > "logs/$JOB_NAME.${JOB_ID:-nojob}.log" 2>&1 &
  pids+=($!)
done
for i in "${!pids[@]}"; do
  wait "${pids[$i]}"; rc=$?
  [ $rc -ne 0 ] && status=$rc
  echo "cell ${JOB_NAMES[$i]} finished rc=$rc (log: logs/${JOB_NAMES[$i]}.${JOB_ID:-nojob}.log)"
  grep -h "^resume_prepare:" "logs/${JOB_NAMES[$i]}.${JOB_ID:-nojob}.log"
  grep -E "^\s+[0-9]+/[0-9]+ " "logs/${JOB_NAMES[$i]}.${JOB_ID:-nojob}.log" | tail -n 1
done
exit $status
