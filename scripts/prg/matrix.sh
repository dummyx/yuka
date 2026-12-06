#!/bin/bash
# Budgeted hand-off matrix on prg, end to end against Yuka's own server:
#   1. writer pass   configs/experiments/prg-strat-budget.yaml  (2 scaffolds x 4 strategies, 3 chains)
#   2. hand-offs     yuka handoff compile -> tasks/derived/prg-strat-budget  (human row from the oracle job)
#   3. successors    configs/experiments/prg-succ-budget.yaml   (2 scaffolds, vanilla)
#   4. analysis      analysis/prg-matrix
# One cell at a time. Resumable: a cell with a job dir is resumed, the hand-off set is compiled once.
# Writes build/matrix.done when the analysis has been written.
#   setsid -f nohup scripts/prg/matrix.sh > logs/matrix.out 2>&1 < /dev/null
set -uo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.local/bin:$PATH"
PROFILE=${PROFILE:-prg-rtx5090-sglang}; N=${N_CONCURRENT:-2}
MODEL=qwen3.8-27b-nvfp4-rmed
ORACLE=${ORACLE_JOB:-jobs/tsubame-rehearsal-oracle__oracle__none__vanilla}
DERIVED=tasks/derived/prg-strat-budget
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*"; }
run_cell(){  # $1 = experiment, $2 = cell name
  local c="configs/harbor/generated/$1/$2.yaml"
  [ -f "$c" ] || { log "missing $c"; exit 1; }
  if [ -d "jobs/$2" ]; then log "resume $2"; uv run harbor job resume -p "jobs/$2" > "logs/$2.log" 2>&1
  else log "run $2"; uv run harbor run -c "$c" -n "$N" -y > "logs/$2.log" 2>&1; fi
  log "  rc=$? $(/usr/bin/grep -E '^\s+[0-9]+/[0-9]+ ' "logs/$2.log" | tail -1)"
}
mkdir -p logs build; rm -f build/matrix.done
[ -f "$ORACLE/result.json" ] || { log "missing oracle job $ORACLE"; exit 1; }
uv run yuka serve start -p "$PROFILE" --wait >/dev/null || { uv run yuka serve logs -p "$PROFILE"; exit 1; }
eval "$(uv run yuka serve env -p "$PROFILE")"

uv run yuka matrix configs/experiments/prg-strat-budget.yaml --out configs/harbor/generated/prg-strat-budget \
  --no-print-commands >/dev/null || { log "matrix failed (writers)"; exit 1; }
writers=()
for strategy in vanilla plan-first tdd maintainer; do
  for agent in mswea terminus2; do
    name="prg-strat-budget__${agent}__${MODEL}__${strategy}"
    run_cell prg-strat-budget "$name"; writers+=(--job "jobs/$name")
  done
done

if [ ! -d "$DERIVED" ]; then
  uv run yuka handoff compile --job "$ORACLE" "${writers[@]}" \
    --manifest configs/harbor/generated/prg-strat-budget/manifest.json --out "$DERIVED" > logs/matrix-compile.log 2>&1 \
    || { log "handoff compile failed (logs/matrix-compile.log)"; exit 1; }
fi
log "hand-off tasks: $(ls "$DERIVED" | /usr/bin/grep -c __from-) ($(ls "$DERIVED" | /usr/bin/grep -c '^cronspec__') cronspec, excluded)"

uv run yuka matrix configs/experiments/prg-succ-budget.yaml --out configs/harbor/generated/prg-succ-budget \
  --no-print-commands >/dev/null || { log "matrix failed (successors)"; exit 1; }
for agent in mswea terminus2; do run_cell prg-succ-budget "prg-succ-budget__${agent}__${MODEL}__vanilla"; done

uv run yuka analyze jobs/prg-succ-budget__* jobs/prg-strat-budget__* "$ORACLE" --out analysis/prg-matrix --no-tools \
  --manifest configs/harbor/generated/prg-succ-budget/manifest.json --manifest configs/harbor/generated/prg-strat-budget/manifest.json \
  --task-root tasks/chains --task-root tasks/dev --task-root "$DERIVED" 2>&1 | tail -n 1
date > build/matrix.done
log "done: analysis/prg-matrix/report.md"
