#!/bin/bash
#$ -cwd
#$ -l cpu_16=1
#$ -l h_rt=01:30:00
#$ -N yuka-stage-v2
#$ -j y
#$ -o logs/
# Stage Benchmark v2 container + two non-Qwen open-weight model families on TSUBAME:
#   1. vllm/vllm-openai:v0.35.0 -> $SIF_DIR/vllm-openai-v0.35.0.sif (~8-10 GB; native Inkling-2-Mini + Muse-Glimmer)
#   2. thinkingmachines/Inkling-2-Mini (~20.2 GB, Apache-2.0)
#   3. RedHatAI/Muse-Glimmer-30B-FP8-block (~34.4 GB, Apache-2.0)
# Needs ~65 GB free under $HOME (125 GB quota; remove retired 67 GB Qwen3.6-35B-A3B first after E44 archival).
# Existing vllm-openai-v0.32.0.sif and Qwen3.8-27B-FP8 are untouched.
# Submit with explicit user OK: qsub -g tga-aca-bench scripts/tsubame/job_stage_v2_models.sh (~0.02-0.03 pt)
set -euo pipefail
module purge 2>/dev/null || true
source "${YUKA_ENV_FILE:-$HOME/yuka/configs/tsubame.env}"
export PATH="$HOME/.local/bin:$PATH"
export RAYON_NUM_THREADS=8 UV_CONCURRENT_DOWNLOADS=8 UV_CONCURRENT_INSTALLS=8
export TMPDIR=${T4TMPDIR:?T4TMPDIR unset: run this only as a job on a compute node (AI-agent policy: never /tmp)}
mkdir -p "$SIF_DIR" "$MODELS_DIR" "$HF_HOME" "$APPTAINER_CACHEDIR" "$APPTAINER_TMPDIR" logs

echo "node $(hostname) job ${JOB_ID:-?} start $(date)  T4TMPDIR=$T4TMPDIR"
df -h "$T4TMPDIR" | tail -n 1

VLLM_V35_SIF="$SIF_DIR/vllm-openai-v0.35.0.sif"
NEED_GB=0
[ ! -s "$VLLM_V35_SIF" ] && NEED_GB=$((NEED_GB + 10))
[ ! -f "$MODELS_DIR/Inkling-2-Mini/config.json" ] && NEED_GB=$((NEED_GB + 22))
[ ! -f "$MODELS_DIR/Muse-Glimmer-30B-FP8-block/config.json" ] && NEED_GB=$((NEED_GB + 36))
echo "Estimated additional home space needed: ~${NEED_GB} GB"
if command -v t4-user-info >/dev/null 2>&1; then
  t4-user-info disk home || true
fi

if [ ! -s "$VLLM_V35_SIF" ]; then
  echo "=== Pulling docker://vllm/vllm-openai:v0.35.0 -> $VLLM_V35_SIF ($(date)) ==="
  apptainer pull "$VLLM_V35_SIF.tmp" "docker://vllm/vllm-openai:v0.35.0"
  mv "$VLLM_V35_SIF.tmp" "$VLLM_V35_SIF"
else
  echo "skip $VLLM_V35_SIF (already exists)"
fi

for model in thinkingmachines/Inkling-2-Mini RedHatAI/Muse-Glimmer-30B-FP8-block; do
  dest="$MODELS_DIR/$(basename "$model")"
  if [ -f "$dest/config.json" ]; then
    echo "skip $model ($dest/config.json exists)"
  else
    echo "=== Downloading $model -> $dest ($(date)) ==="
    uvx --from huggingface_hub hf download "$model" --local-dir "$dest" --max-workers 8 >/dev/null
    test -f "$dest/config.json"
  fi
  du -sh "$dest"
done

ls -lh "$SIF_DIR" "$MODELS_DIR"
echo "PASS: Benchmark v2 container and models staged ($(date))"
