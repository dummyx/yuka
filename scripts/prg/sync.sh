#!/bin/bash
# Sync this repo to the prg staging box (keeps the old ~/yuka toolkit untouched).
set -euo pipefail
HOST=${1:-prg}
DEST=${2:-'~/yuka-bench'}
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
# Leading slashes anchor the patterns to the repo root (a bare "analysis" would also skip src/yuka/analysis).
rsync -az --delete --exclude /.git --exclude /.venv --exclude /jobs --exclude /build --exclude '*.sif' --exclude '*.tar' \
  --exclude /tasks/derived --exclude /datasets --exclude /analysis --exclude /logs --exclude '/pilot*' --exclude /configs/harbor/generated \
  "$ROOT/" "$HOST:$DEST/"
echo "synced -> $HOST:$DEST"
