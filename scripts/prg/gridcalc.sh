#!/bin/bash
# Calibration of the gridcalc chain on prg, end to end against Yuka's own server:
#   1. oracle      configs/experiments/prg-gridcalc-oracle.yaml  (every step must be rewarded 1, else stop)
#   2. writers     configs/experiments/prg-gridcalc.yaml         (2 scaffolds, vanilla, 3 attempts)
#   3. hand-offs   yuka handoff compile -> tasks/derived/prg-gridcalc
#   4. successors  configs/experiments/prg-gridcalc-succ.yaml    (2 scaffolds, vanilla, 2 attempts)
#   5. analysis    analysis/prg-gridcalc
# One cell at a time. Resumable: a cell with a job dir is resumed, the hand-off set is compiled once.
# Writes build/gridcalc.done when the analysis has been written.
#   setsid -f nohup scripts/prg/gridcalc.sh > logs/gridcalc.out 2>&1 < /dev/null
set -uo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.local/bin:$PATH"
PROFILE=${PROFILE:-prg-rtx5090-sglang}; N=${N_CONCURRENT:-2}
MODEL=qwen3.8-27b-nvfp4-rmed
ORACLE=jobs/prg-gridcalc-oracle__oracle__none__vanilla
DERIVED=tasks/derived/prg-gridcalc
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*"; }
run_cell(){  # $1 = experiment, $2 = cell name, $3 = trials in flight
  local c="configs/harbor/generated/$1/$2.yaml"
  [ -f "$c" ] || { log "missing $c"; exit 1; }
  if [ -d "jobs/$2" ]; then log "resume $2"; uv run harbor job resume -p "jobs/$2" > "logs/$2.log" 2>&1
  else log "run $2"; uv run harbor run -c "$c" -n "${3:-$N}" -y > "logs/$2.log" 2>&1; fi
  log "  rc=$? $(/usr/bin/grep -E '^\s+[0-9]+/[0-9]+ ' "logs/$2.log" | tail -1)"
}
mkdir -p logs build; rm -f build/gridcalc.done

uv run yuka matrix configs/experiments/prg-gridcalc-oracle.yaml --out configs/harbor/generated/prg-gridcalc-oracle \
  --no-print-commands >/dev/null || { log "matrix failed (oracle)"; exit 1; }
run_cell prg-gridcalc-oracle "$(basename "$ORACLE")" 1
python3 - "$ORACLE" <<'PY' || { log "oracle did not get reward 1 on every step: not calibrating a broken task"; exit 1; }
import glob, json, sys
rewards = [json.load(open(f)).get("reward") for f in glob.glob(sys.argv[1] + "/*/steps/*/verifier/reward.json")]
print("oracle step rewards:", rewards)
sys.exit(0 if len(rewards) == 3 and all(r == 1 for r in rewards) else 1)
PY

uv run yuka serve start -p "$PROFILE" --wait >/dev/null || { uv run yuka serve logs -p "$PROFILE"; exit 1; }
eval "$(uv run yuka serve env -p "$PROFILE")"
uv run yuka matrix configs/experiments/prg-gridcalc.yaml --out configs/harbor/generated/prg-gridcalc \
  --no-print-commands >/dev/null || { log "matrix failed (writers)"; exit 1; }
writers=()
for agent in mswea terminus2; do
  name="prg-gridcalc__${agent}__${MODEL}__vanilla"
  run_cell prg-gridcalc "$name"; writers+=(--job "jobs/$name")
done

if [ ! -d "$DERIVED" ]; then
  uv run yuka handoff compile --job "$ORACLE" "${writers[@]}" \
    --manifest configs/harbor/generated/prg-gridcalc/manifest.json --out "$DERIVED" > logs/gridcalc-compile.log 2>&1 \
    || { log "handoff compile failed (logs/gridcalc-compile.log)"; exit 1; }
fi
log "hand-off tasks: $(ls "$DERIVED" | /usr/bin/grep -c __from-) ($(ls "$DERIVED" | /usr/bin/grep -c '__human__') human)"

uv run yuka matrix configs/experiments/prg-gridcalc-succ.yaml --out configs/harbor/generated/prg-gridcalc-succ \
  --no-print-commands >/dev/null || { log "matrix failed (successors)"; exit 1; }
for agent in mswea terminus2; do run_cell prg-gridcalc-succ "prg-gridcalc-succ__${agent}__${MODEL}__vanilla"; done

uv run yuka analyze jobs/prg-gridcalc-succ__* jobs/prg-gridcalc__* "$ORACLE" --out analysis/prg-gridcalc --no-tools \
  --manifest configs/harbor/generated/prg-gridcalc-succ/manifest.json --manifest configs/harbor/generated/prg-gridcalc/manifest.json \
  --task-root tasks/chains --task-root tasks/dev --task-root "$DERIVED" 2>&1 | tail -n 1
date > build/gridcalc.done
log "done: analysis/prg-gridcalc/report.md"
