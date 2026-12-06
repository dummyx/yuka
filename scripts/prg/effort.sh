#!/bin/bash
# Reasoning-effort comparison on prg (configs/experiments/prg-effort.yaml): both arms for mini-swe-agent, then
# both for Terminus-2, one cell at a time against Yuka's own server. Resumable: a cell with a job dir is resumed.
# Writes build/effort.done when the analysis has been written.
#   setsid -f nohup scripts/prg/effort.sh > logs/effort.out 2>&1 < /dev/null
set -uo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.local/bin:$PATH"
PROFILE=${PROFILE:-prg-rtx5090-sglang}; N=${N_CONCURRENT:-2}
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*"; }
mkdir -p logs build; rm -f build/effort.done
uv run yuka serve start -p "$PROFILE" --wait >/dev/null || { uv run yuka serve logs -p "$PROFILE"; exit 1; }
eval "$(uv run yuka serve env -p "$PROFILE")"
for effort in medium xhigh; do
  YUKA_EFFORT=$effort uv run yuka matrix configs/experiments/prg-effort.yaml \
    --out "configs/harbor/generated/prg-effort-$effort" --no-print-commands >/dev/null || { log "matrix failed for $effort"; exit 1; }
done
for agent in mswea terminus2; do
  for effort in medium xhigh; do
    name="prg-effort-${effort}__${agent}__qwen3.8-27b-nvfp4-r${effort}__vanilla"
    c="configs/harbor/generated/prg-effort-$effort/$name.yaml"
    [ -f "$c" ] || { log "missing $c"; exit 1; }
    if [ -f "jobs/$name/result.json" ] && [ ! -f "jobs/$name/lock.json" ]; then log "done already: $name"; continue; fi
    if [ -d "jobs/$name" ]; then log "resume $name"; uv run harbor job resume -p "jobs/$name" > "logs/$name.log" 2>&1
    else log "run $name"; uv run harbor run -c "$c" -n "$N" -y > "logs/$name.log" 2>&1; fi
    log "  rc=$? $(/usr/bin/grep -E '^\s+[0-9]+/[0-9]+ ' "logs/$name.log" | tail -1)"
  done
done
uv run yuka analyze jobs/prg-effort-* --out analysis/prg-effort --no-tools \
  --manifest configs/harbor/generated/prg-effort-medium/manifest.json --manifest configs/harbor/generated/prg-effort-xhigh/manifest.json \
  --task-root tasks/chains --task-root tasks/dev --task-root tasks/derived/tsubame-strat-run3 2>&1 | tail -n 1
date > build/effort.done
log "done: analysis/prg-effort/report.md"
