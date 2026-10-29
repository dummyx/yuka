#!/bin/bash
#$ -cwd
#$ -l cpu_8=1
#$ -l h_rt=00:40:00
#$ -N yuka-oracle-chains
#$ -j y
#$ -o logs/
# CPU-only check of the chain tasks under Harbor's singularity backend (multi-step tasks, shared
# verifier, workspace artifacts) plus the two sandbox properties the model run depends on:
# DNS inside the sandbox mount setup, and the pre-baked mini-swe-agent toolchain. 0.03 pt/h.
set -uo pipefail
module purge 2>/dev/null || true
source "${YUKA_ENV_FILE:-$HOME/yuka/configs/tsubame.env}"
export PATH="$HOME/.local/bin:$PATH"
export RAYON_NUM_THREADS=8 UV_CONCURRENT_DOWNLOADS=8 UV_CONCURRENT_INSTALLS=8
export TMPDIR=${T4TMPDIR:-/tmp}
export HARBOR_TMPDIR="$YUKA_GS/tmp/harbor-${JOB_ID:-$$}"   # Harbor staging on Lustre: XFS inode reuse breaks fakeroot (see docs/tsubame.md)
mkdir -p "$HARBOR_TMPDIR"; trap 'rm -rf "$HARBOR_TMPDIR"' EXIT
mkdir -p "$APPTAINER_CACHEDIR" "$APPTAINER_TMPDIR" "$JOBS_DIR" logs
cd "$YUKA_REPO"
echo "node $(hostname) job ${JOB_ID:-?} start $(date)"
SIF="$SIF_DIR/yuka-task-hello-yuka.sif"

echo "--- sandbox DNS with Harbor's default mounts (home,tmp,bind-paths suppressed) vs keeping bind-paths"
for nm in "home,tmp,bind-paths" "home,tmp"; do
  args=(); for part in ${nm//,/ }; do args+=(--no-mount "$part"); done
  if apptainer exec "${args[@]}" --writable-tmpfs --fakeroot --containall --pid "$SIF" getent hosts pypi.org >/dev/null 2>&1; then
    echo "DNS ok      with --no-mount $nm"; else echo "DNS BROKEN  with --no-mount $nm"; fi
done
echo "--- pre-baked mini-swe-agent in the image"
apptainer exec --no-mount home,tmp --writable-tmpfs --fakeroot --containall --pid "$SIF" \
  bash -c 'export PATH=/root/.local/bin:$PATH; id -u; command -v mini-swe-agent && /root/.local/share/uv/tools/mini-swe-agent/bin/python -c "import mcp.types; from importlib.metadata import version; print(\"mini-swe-agent\", version(\"mini-swe-agent\"), \"mcp ok\")"'
echo "--- overlay headroom (sessiondir max size)"
apptainer exec --no-mount home,tmp --writable-tmpfs --fakeroot --containall --pid "$SIF" \
  bash -c 'dd if=/dev/zero of=/root/probe bs=1M count=40 2>&1 | tail -n 1; rm -f /root/probe'

echo "--- materialise datasets against $SIF_DIR"
uv run yuka tasks materialize tasks/dev --out build/tasks/dev --sif-dir "$SIF_DIR"
uv run yuka tasks materialize tasks/chains --out build/tasks/chains --sif-dir "$SIF_DIR"
echo "--- harbor singularity backend: oracle on both chains"
TMPDIR="$HARBOR_TMPDIR" uv run harbor run -p build/tasks/chains -a oracle -e singularity \
  --ek singularity_image_cache_dir="$SIF_DIR" --ek singularity_no_mount="${SANDBOX_NO_MOUNT:-home,tmp}" \
  --jobs-dir "$JOBS_DIR" --job-name oracle-chains-singularity -n 2 -y
find "$JOBS_DIR"/oracle-chains-singularity -name reward.json | sort | while read -r f; do echo "$f: $(cat "$f")"; done
find "$JOBS_DIR"/oracle-chains-singularity -path "*artifacts/workspace" -maxdepth 5 -type d | head -n 6
echo "done $(date)"
