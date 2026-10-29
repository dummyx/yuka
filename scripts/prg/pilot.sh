#!/bin/bash
# Full pilot on prg: matrix on chains -> hand-off compile -> successor runs -> analysis.
# Idempotent: Harbor skips trials that already have results, so re-running resumes.
set -uo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.local/bin:$PATH"
PROFILE=${PROFILE:-prg-rtx5090-sglang}; N=${N_CONCURRENT:-2}
log(){ echo "[$(date +%H:%M:%S)] $*"; }
uv run yuka serve start -p "$PROFILE" --wait >/dev/null || { uv run yuka serve logs -p "$PROFILE"; exit 1; }
eval "$(uv run yuka serve env -p "$PROFILE")"

log "1/4 matrix on chains"
uv run yuka matrix configs/experiments/prg-sglang.yaml --out configs/harbor/generated/prg-sglang --no-print-commands
for c in configs/harbor/generated/prg-sglang/*.yaml; do
  name=$(basename "$c" .yaml)
  if [ -d "jobs/$name" ]; then log "resume $name"; uv run harbor job resume -p "jobs/$name" > "logs/$name.log" 2>&1
  else log "run $name"; uv run harbor run -c "$c" -n "$N" -y > "logs/$name.log" 2>&1; fi
  log "  -> $(/usr/bin/grep -E '^\s+[0-9]+/[0-9]+ ' "logs/$name.log" | tail -1)"
done

log "2/4 hand-off compile"
[ -d jobs/prg-oracle__oracle__none__vanilla ] || uv run harbor run -c configs/harbor/generated/prg-oracle/prg-oracle__oracle__none__vanilla.yaml -n "$N" -y > logs/oracle.log 2>&1
uv run yuka handoff compile --out tasks/derived/pilot --manifest configs/harbor/generated/prg-sglang/manifest.json \
  --job jobs/prg-oracle__oracle__none__vanilla $(for d in jobs/prg-sglang__*; do echo --job "$d"; done)
log "  derived tasks: $(ls -d tasks/derived/pilot/*/ | wc -l)"

log "3/4 successor runs"
uv run yuka matrix configs/experiments/prg-sglang-successors.yaml --out configs/harbor/generated/prg-sglang-successors --no-print-commands
for c in configs/harbor/generated/prg-sglang-successors/*.yaml; do
  name=$(basename "$c" .yaml)
  if [ -d "jobs/$name" ]; then log "resume $name"; uv run harbor job resume -p "jobs/$name" > "logs/$name.log" 2>&1
  else log "run $name"; uv run harbor run -c "$c" -n "$N" -y > "logs/$name.log" 2>&1; fi
  log "  -> $(/usr/bin/grep -E '^\s+[0-9]+/[0-9]+ ' "logs/$name.log" | tail -1)"
done

log "4/4 analyze"
uv run yuka analyze jobs/prg-oracle__oracle__none__vanilla jobs/prg-sglang__* jobs/prg-sglang-successors__* \
  --out analysis/pilot --manifest configs/harbor/generated/prg-sglang/manifest.json \
  --manifest configs/harbor/generated/prg-sglang-successors/manifest.json --manifest configs/harbor/generated/prg-oracle/manifest.json
log "done: analysis/pilot/report.md"
