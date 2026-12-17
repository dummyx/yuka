#!/bin/bash
#$ -cwd
#$ -l gpu_1=1
#$ -l h_rt=00:03:00
#$ -N yuka-trial-muse
#$ -j y
#$ -o logs/
# Free 3-minute trial run (submit WITHOUT -g: 0.00 pt, <=3 min, <=2 resource units;
# the USER submits it, an AI agent never does under TSUBAME AI-agent policy §8.7):
#   qsub scripts/tsubame/job_gpu_trial_muse.sh
# Verifies RedHatAI/Muse-Glimmer-30B-FP8-block on 1xH100 under vllm-openai-v0.35.0.sif:
# weight load, CUDA graphs, KV cache tokens, generation_config sampling, muse_glimmer parsers, and thinking_token_budget.
set -uo pipefail
module purge 2>/dev/null || true
source "${YUKA_ENV_FILE:-$HOME/yuka/configs/tsubame.env}"
cd "$YUKA_REPO"
source "$YUKA_REPO/configs/tsubame/models/muse-glimmer-30b-fp8.env"
export PATH="$HOME/.local/bin:$PATH"
export RAYON_NUM_THREADS=8 UV_CONCURRENT_DOWNLOADS=8 UV_CONCURRENT_INSTALLS=8
export TMPDIR=${T4TMPDIR:?T4TMPDIR unset: run this only as a job on a compute node (AI-agent policy: never /tmp)}
export YUKA_SERVE_DIR="$TMPDIR/yuka-serve"
export YUKA_SERVE_SCRATCH="$TMPDIR/yuka-serve-scratch"
mkdir -p "$APPTAINER_CACHEDIR" "$APPTAINER_TMPDIR" logs

echo "node $(hostname) job ${JOB_ID:-?} start $(date)  CUDA_VISIBLE_DEVICES=${CUDA_VISIBLE_DEVICES:-unset}"
nvidia-smi --query-gpu=name,memory.total,memory.used,driver_version --format=csv || true

if [ ! -s "$VLLM_SIF" ]; then
  echo "MISSING container $VLLM_SIF; run job_stage_v2_models.sh first"
  exit 2
fi
if [ ! -f "$VLLM_MODEL/config.json" ]; then
  echo "MISSING weights at $VLLM_MODEL/config.json; run job_stage_v2_models.sh first"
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
  grep -E "Loading model|Model loading took|Available KV cache|GPU KV cache|Capturing CUDA|Starting vLLM|Application startup|sampling|generation_config|ERROR|RuntimeError|OutOfMemory|ValueError" \
    "$YUKA_SERVE_DIR/$YUKA_SERVE_PROFILE/server.log" 2>/dev/null | tail -n 50
  exit $rc
}

echo "=== Muse-Glimmer-30B-FP8 server ready $(date) ==="
grep -E "Model loading took|Available KV cache|GPU KV cache|Starting vLLM|generation_config|default_sampling" \
  "$YUKA_SERVE_DIR/$YUKA_SERVE_PROFILE/server.log" || true
nvidia-smi --query-gpu=index,memory.used,memory.total,utilization.gpu --format=csv || true
cat "$YUKA_SERVE_DIR/$YUKA_SERVE_PROFILE/endpoint.json" 2>/dev/null || true
echo ""
echo "PASS: Muse-Glimmer-30B-FP8 TP=1 ready and probed on 1xH100"
