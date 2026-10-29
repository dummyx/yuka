#!/bin/bash
# Real-model smoke on prg with Yuka's own SGLang server:
#   start server -> export endpoint/key -> matrix -> harbor run (hello-yuka) -> analyze
# Refuses to start the server when the GPU is held by another process (preflight).
set -euo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.local/bin:$PATH"
PROFILE=${PROFILE:-prg-rtx5090-sglang}
EXP=${EXP:-configs/experiments/prg-sglang-smoke.yaml}
uv run yuka serve start -p "$PROFILE" --wait
eval "$(uv run yuka serve env -p "$PROFILE")"
NAME=$(basename "$EXP" .yaml)
uv run yuka matrix "$EXP" --out "configs/harbor/generated/$NAME" --no-print-commands
for c in configs/harbor/generated/$NAME/*.yaml; do uv run harbor run -c "$c" -y; done
uv run yuka analyze jobs/${NAME}__* --out "analysis/$NAME" --manifest "configs/harbor/generated/$NAME/manifest.json"
sed -n 1,40p "analysis/$NAME/report.md"
echo "server still running; stop with: uv run yuka serve stop -p $PROFILE"
