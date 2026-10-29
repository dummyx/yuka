#!/bin/bash
#$ -cwd
#$ -l cpu_16=1
#$ -l h_rt=01:00:00
#$ -N yuka-sif
#$ -j y
#$ -o logs/
# Convert docker-archive tarballs (rsynced from prg: build/tars/*.tar) and pull public
# images into $SIF_DIR. Must run on a compute node: login nodes cannot run mksquashfs.
set -euo pipefail
source "${YUKA_ENV_FILE:-$HOME/yuka/configs/tsubame.env}"
mkdir -p "$SIF_DIR" "$APPTAINER_CACHEDIR" "$APPTAINER_TMPDIR"
for tar in "${TARS_DIR:-$YUKA_GS/tars}"/*.tar; do
  [ -e "$tar" ] || continue
  name=$(basename "$tar" .tar)
  [ -s "$SIF_DIR/$name.sif" ] && { echo "skip $name (exists)"; continue; }
  echo "building $name.sif"
  apptainer build --force "$SIF_DIR/$name.sif.tmp" "docker-archive://$tar"
  mv "$SIF_DIR/$name.sif.tmp" "$SIF_DIR/$name.sif"
done
# vLLM server image (public) - pinned tag, pulled once (SKIP_VLLM_PULL=1 to skip)
if [ -z "${SKIP_VLLM_PULL:-}" ] && [ ! -s "$VLLM_SIF" ]; then
  apptainer pull "$VLLM_SIF" "docker://vllm/vllm-openai:${VLLM_IMAGE_TAG:-v0.11.0}"
fi
if [ -n "${PULL_SGLANG:-}" ] && [ ! -s "${SGLANG_SIF:-/nonexistent}" ]; then
  apptainer pull "$SGLANG_SIF" "docker://lmsysorg/sglang:${SGLANG_IMAGE_TAG:-latest}"
fi
ls -la "$SIF_DIR"
