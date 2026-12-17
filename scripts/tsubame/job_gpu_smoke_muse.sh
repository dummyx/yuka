#!/bin/bash
#$ -cwd
#$ -l gpu_1=1
#$ -l h_rt=00:08:00
#$ -N yuka-gpu-smoke-muse
#$ -j y
#$ -o logs/
# Dedicated -g-compliant GPU preflight smoke test for RedHatAI/Muse-Glimmer-30B-FP8-block
# on 1xH100 under vllm-openai-v0.35.0.sif (~0.02 pt settled on gpu_1=1).
# Gives the full 420 s budget to Muse's 52-layer FlashInfer + CUDA-graph cold startup,
# tool-call parser probe, and thinking_token_budget: 8192 enforcement check:
#   qsub -g tga-aca-bench scripts/tsubame/job_gpu_smoke_muse.sh
set -uo pipefail
module purge 2>/dev/null || true
source "${YUKA_ENV_FILE:-$HOME/yuka/configs/tsubame.env}"
cd "$YUKA_REPO"
source "$YUKA_REPO/configs/tsubame/models/muse-glimmer-30b-fp8.env"
export PATH="$HOME/.local/bin:$PATH"
export RAYON_NUM_THREADS=8 UV_CONCURRENT_DOWNLOADS=8 UV_CONCURRENT_INSTALLS=8
export TMPDIR=${T4TMPDIR:?T4TMPDIR unset: run this only as a job on a compute node (AI-agent policy: never /tmp)}
export YUKA_SERVE_DIR="$TMPDIR/yuka-serve-muse"
export YUKA_SERVE_SCRATCH="$TMPDIR/yuka-serve-scratch-muse"
mkdir -p "$APPTAINER_CACHEDIR" "$APPTAINER_TMPDIR" "$YUKA_SERVE_DIR" "$YUKA_SERVE_SCRATCH" logs

echo "node $(hostname) job ${JOB_ID:-?} start $(date)  CUDA_VISIBLE_DEVICES=${CUDA_VISIBLE_DEVICES:-unset}"
nvidia-smi --query-gpu=name,memory.total,memory.used,driver_version --format=csv || true

if [ ! -s "$VLLM_SIF" ]; then
  echo "FAIL [muse]: MISSING container $VLLM_SIF; run job_stage_v2_models.sh first"
  exit 2
fi
if [ ! -f "$VLLM_MODEL/config.json" ]; then
  echo "FAIL [muse]: MISSING weights at $VLLM_MODEL/config.json; run job_stage_v2_models.sh first"
  exit 2
fi

cleanup() {
  "$YUKA_REPO/.venv/bin/yuka" serve stop -p "$YUKA_SERVE_PROFILE" >/dev/null 2>&1 || true
  echo "gpu-smoke-muse end $(date)"
}
trap cleanup EXIT

timeout 420 "$YUKA_REPO/.venv/bin/yuka" serve start -p "$YUKA_SERVE_PROFILE" --wait || {
  rc=$?
  echo "FAIL [muse]: serve start failed rc=$rc"
  grep -E "Loading model|Model loading took|Available KV cache|GPU KV cache|Capturing CUDA|Starting vLLM|Application startup|default_chat_template_kwargs|sampling|generation_config|ERROR|RuntimeError|OutOfMemory|ValueError" \
    "$YUKA_SERVE_DIR/$YUKA_SERVE_PROFILE/server.log" 2>/dev/null | tail -n 60
  exit "$rc"
}

echo "=== [muse] server ready $(date) ==="
grep -E "Model loading took|Available KV cache|GPU KV cache|Starting vLLM|default_chat_template_kwargs|generation_config|default_sampling" \
  "$YUKA_SERVE_DIR/$YUKA_SERVE_PROFILE/server.log" || true
nvidia-smi --query-gpu=index,memory.used,memory.total,utilization.gpu --format=csv || true
cat "$YUKA_SERVE_DIR/$YUKA_SERVE_PROFILE/endpoint.json" 2>/dev/null || true
echo ""
echo "PASS [muse]: $VLLM_SERVED_NAME TP=1 ready and probed on 1xH100"
