#!/bin/bash
#$ -cwd
#$ -l gpu_1=1
#$ -l h_rt=00:03:00
#$ -N yuka-tp1trial
#$ -j y
#$ -o logs/
# Free 3-minute "trial run" (submit WITHOUT -g: 0.00 pt, <=3 min, <=2 resource units; the USER submits it, an
# AI agent never does: the TSUBAME AI-agent policy requires -g on every agent submission, see docs/tsubame.md):
# proves that Qwen3.6-35B-A3B (71.9 GB BF16, staged at $MODELS_DIR/Qwen3.6-35B-A3B) boots under
# TP=1 on a single H100 (`node_q=1`), reports the exact KV cache GiB and token capacity, and passes
# `yuka serve`'s tool-call + `thinking_token_budget: 8192` readiness probe before spending points.
#   qsub scripts/tsubame/job_gpu_trial_tp1.sh
set -uo pipefail
module purge 2>/dev/null || true
source "${YUKA_ENV_FILE:-$HOME/yuka/configs/tsubame.env}"
cd "$YUKA_REPO"
source "$YUKA_REPO/configs/tsubame/models/qwen3.6-35b-a3b-tp1.env"
export PATH="$HOME/.local/bin:$PATH"
export RAYON_NUM_THREADS=8 UV_CONCURRENT_DOWNLOADS=8 UV_CONCURRENT_INSTALLS=8
export TMPDIR=${T4TMPDIR:?T4TMPDIR unset: run this only as a job on a compute node (AI-agent policy: never /tmp)}
export YUKA_SERVE_DIR="$TMPDIR/yuka-serve"
export YUKA_SERVE_SCRATCH="$TMPDIR/yuka-serve-scratch"
mkdir -p "$APPTAINER_CACHEDIR" "$APPTAINER_TMPDIR" logs

echo "node $(hostname) job ${JOB_ID:-?} start $(date)  CUDA_VISIBLE_DEVICES=${CUDA_VISIBLE_DEVICES:-unset}"
nvidia-smi --query-gpu=name,memory.total,memory.used,driver_version --format=csv || true

if [ ! -f "$VLLM_MODEL/config.json" ]; then
  echo "MISSING staged weights at $VLLM_MODEL/config.json; run job_build_sifs.sh first"
  exit 2
fi

cleanup() {
  "$YUKA_REPO/.venv/bin/yuka" serve stop -p "$YUKA_SERVE_PROFILE" >/dev/null 2>&1 || true
  echo "job end $(date)"
}
trap cleanup EXIT

timeout 172 "$YUKA_REPO/.venv/bin/yuka" serve start -p "$YUKA_SERVE_PROFILE" --wait || {
  rc=$?
  echo "serve start failed rc=$rc"
  grep -E "Loading model|Model loading took|Available KV cache|GPU KV cache|Capturing CUDA|Starting vLLM|Application startup|ERROR|RuntimeError|OutOfMemory" \
    "$YUKA_SERVE_DIR/$YUKA_SERVE_PROFILE/server.log" 2>/dev/null | tail -n 40
  exit $rc
}

echo "=== TP=1 server ready $(date) ==="
grep -E "Model loading took|Available KV cache|GPU KV cache|Starting vLLM" \
  "$YUKA_SERVE_DIR/$YUKA_SERVE_PROFILE/server.log" || true
nvidia-smi --query-gpu=index,memory.used,memory.total,utilization.gpu --format=csv || true
cat "$YUKA_SERVE_DIR/$YUKA_SERVE_PROFILE/endpoint.json" 2>/dev/null || true
echo ""
echo "PASS: Qwen3.6-35B-A3B TP=1 ready and probed on node_q"
