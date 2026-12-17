#!/bin/bash
#$ -cwd
#$ -l gpu_1=1
#$ -l h_rt=00:08:00
#$ -N yuka-gpu-smoke-v2
#$ -j y
#$ -o logs/
# Bundled -g-compliant GPU preflight smoke test for Benchmark v2 (Inkling-2-Mini + Muse-Glimmer-30B-FP8)
# on 1xH100 under vllm-openai-v0.35.0.sif (~0.02 pt settled on gpu_1=1; starts in ~10-15 s backfill).
# Complies with TSUBAME AI-agent policy §8.7 (always pass -g; bundle short <5 min tasks into one job):
#   qsub -g tga-aca-bench scripts/tsubame/job_gpu_smoke_v2.sh
set -uo pipefail
module purge 2>/dev/null || true
source "${YUKA_ENV_FILE:-$HOME/yuka/configs/tsubame.env}"
cd "$YUKA_REPO"
export PATH="$HOME/.local/bin:$PATH"
export RAYON_NUM_THREADS=8 UV_CONCURRENT_DOWNLOADS=8 UV_CONCURRENT_INSTALLS=8
export TMPDIR=${T4TMPDIR:?T4TMPDIR unset: run this only as a job on a compute node (AI-agent policy: never /tmp)}
mkdir -p "$APPTAINER_CACHEDIR" "$APPTAINER_TMPDIR" logs

echo "node $(hostname) job ${JOB_ID:-?} start $(date)  CUDA_VISIBLE_DEVICES=${CUDA_VISIBLE_DEVICES:-unset}"
nvidia-smi --query-gpu=name,memory.total,memory.used,driver_version --format=csv || true

smoke_one() {
  local model_env="$1" tag="$2"
  echo ""
  echo "============================================================"
  echo "=== SMOKE START: $tag ($model_env) $(date)"
  echo "============================================================"
  (
    set -uo pipefail
    source "$YUKA_REPO/$model_env"
    export YUKA_SERVE_DIR="$TMPDIR/yuka-serve-$tag"
    export YUKA_SERVE_SCRATCH="$TMPDIR/yuka-serve-scratch-$tag"
    mkdir -p "$YUKA_SERVE_DIR" "$YUKA_SERVE_SCRATCH"

    if [ ! -s "$VLLM_SIF" ]; then
      echo "FAIL [$tag]: MISSING container $VLLM_SIF; run job_stage_v2_models.sh first"
      exit 2
    fi
    if [ ! -f "$VLLM_MODEL/config.json" ]; then
      echo "FAIL [$tag]: MISSING weights at $VLLM_MODEL/config.json; run job_stage_v2_models.sh first"
      exit 2
    fi

    cleanup_sub() {
      "$YUKA_REPO/.venv/bin/yuka" serve stop -p "$YUKA_SERVE_PROFILE" >/dev/null 2>&1 || true
      echo "=== SMOKE STOP: $tag $(date)"
    }
    trap cleanup_sub EXIT

    timeout 220 "$YUKA_REPO/.venv/bin/yuka" serve start -p "$YUKA_SERVE_PROFILE" --wait || {
      rc=$?
      echo "FAIL [$tag]: serve start failed rc=$rc"
      grep -E "Loading model|Model loading took|Available KV cache|GPU KV cache|Capturing CUDA|Starting vLLM|Application startup|default_chat_template_kwargs|sampling|generation_config|ERROR|RuntimeError|OutOfMemory|ValueError" \
        "$YUKA_SERVE_DIR/$YUKA_SERVE_PROFILE/server.log" 2>/dev/null | tail -n 60
      exit "$rc"
    }

    echo "=== [$tag] server ready $(date) ==="
    grep -E "Model loading took|Available KV cache|GPU KV cache|Starting vLLM|default_chat_template_kwargs|generation_config|default_sampling" \
      "$YUKA_SERVE_DIR/$YUKA_SERVE_PROFILE/server.log" || true
    nvidia-smi --query-gpu=index,memory.used,memory.total,utilization.gpu --format=csv || true
    cat "$YUKA_SERVE_DIR/$YUKA_SERVE_PROFILE/endpoint.json" 2>/dev/null || true
    echo ""
    echo "PASS [$tag]: $VLLM_SERVED_NAME TP=1 ready and probed on 1xH100"
  )
}

FAILS=0
smoke_one "configs/tsubame/models/inkling-2-mini.env" "inkling" || FAILS=$((FAILS + 1))
smoke_one "configs/tsubame/models/muse-glimmer-30b-fp8.env" "muse" || FAILS=$((FAILS + 1))

echo ""
echo "gpu-smoke-v2 end $(date): $FAILS failure(s)"
[ "$FAILS" -eq 0 ]
