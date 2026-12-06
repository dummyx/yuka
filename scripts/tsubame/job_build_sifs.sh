#!/bin/bash
#$ -cwd
#$ -l cpu_16=1
#$ -l h_rt=02:00:00
#$ -N yuka-sif
#$ -j y
#$ -o logs/
# Stage everything a model run needs, on a compute node (login nodes cannot run mksquashfs and
# kill processes after 10 min): task tarballs -> SIF, the vLLM image, the model weights.
# Idempotent: existing SIFs/weights are skipped. cpu_16 = 36.8 GB RAM, 83 GiB local scratch,
# 0.06 pt/h; the 2 h request costs 0.1 x the unused time only.
set -euo pipefail
module purge 2>/dev/null || true
source "${YUKA_ENV_FILE:-$HOME/yuka/configs/tsubame.env}"
export PATH="$HOME/.local/bin:$PATH"
export RAYON_NUM_THREADS=8 UV_CONCURRENT_DOWNLOADS=8 UV_CONCURRENT_INSTALLS=8
mkdir -p "$SIF_DIR" "$MODELS_DIR" "$HF_HOME" "$APPTAINER_CACHEDIR" "$APPTAINER_TMPDIR"
echo "node $(hostname) job ${JOB_ID:-?} start $(date)  T4TMPDIR=${T4TMPDIR:-unset}"
df -h "${T4TMPDIR:?T4TMPDIR unset: run this only as a job on a compute node (AI-agent policy: never /tmp)}" | tail -n 1

for tar in "${TARS_DIR:-$YUKA_GS/tars}"/*.tar; do
  [ -e "$tar" ] || continue
  name=$(basename "$tar" .tar)
  if [ -s "$SIF_DIR/$name.sif" ] && [ -z "${REBUILD_SIFS:-}" ]; then echo "skip $name (exists; REBUILD_SIFS=1 to redo)"; continue; fi
  echo "building $name.sif"
  apptainer build --force "$SIF_DIR/$name.sif.tmp" "docker-archive://$tar"
  mv "$SIF_DIR/$name.sif.tmp" "$SIF_DIR/$name.sif"
done

if [ -z "${SKIP_VLLM_PULL:-}" ] && [ ! -s "$VLLM_SIF" ]; then
  echo "pulling vllm/vllm-openai:${VLLM_IMAGE_TAG}"
  apptainer pull "$VLLM_SIF.tmp" "docker://vllm/vllm-openai:${VLLM_IMAGE_TAG}"
  mv "$VLLM_SIF.tmp" "$VLLM_SIF"
fi
if [ -n "${PULL_SGLANG:-}" ] && [ ! -s "${SGLANG_SIF:-/nonexistent}" ]; then
  apptainer pull "$SGLANG_SIF" "docker://lmsysorg/sglang:${SGLANG_IMAGE_TAG:-v0.5.22}"
fi

for model in ${HF_MODELS:-${HF_MODEL:-}}; do
  dest="$MODELS_DIR/$(basename "$model")"
  if [ -f "$dest/config.json" ] && [ -z "${REDOWNLOAD_MODEL:-}" ]; then
    echo "skip model download ($dest exists)"
  else
    echo "downloading $model -> $dest $(date)"
    uvx --from huggingface_hub hf download "$model" --local-dir "$dest" --max-workers 8 >/dev/null
  fi
  du -sh "$dest"
done
ls -la "$SIF_DIR"
echo "done $(date)"
