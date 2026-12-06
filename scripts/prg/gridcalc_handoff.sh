#!/bin/bash
# Does the writer's way of use show up after a hand-off? On prg (no points). See
# configs/experiments/prg-gridcalc-first-succ.yaml for the design and the statements written down before this ran.
# The 27B with Terminus-2 does `recalc` on the 28 passing first steps of prg-gridcalc-first-r1/-r2, two attempts.
# The analysis (probes) runs on the laptop. Only Yuka's own servers are stopped or started (`yuka serve`).
# Resumable. Writes build/gridcalc_handoff.done when the cell has run.
#   setsid -f nohup scripts/prg/gridcalc_handoff.sh > logs/gridcalc_handoff.out 2>&1 < /dev/null
set -uo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.local/bin:$PATH"
PROFILE=${PROFILE:-prg-rtx5090-sglang}; SMALL=${SMALL_PROFILE:-prg-rtx5090-sglang-qwen3.5-9b}; N=${N_CONCURRENT:-2}
MODEL=qwen3.8-27b-nvfp4-rmed
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*"; }
run_cell(){  # $1 = experiment, $2 = cell name
  local c="configs/harbor/generated/$1/$2.yaml"
  [ -f "$c" ] || { log "missing $c"; exit 1; }
  if [ -d "jobs/$2" ]; then log "resume $2"; uv run harbor job resume -p "jobs/$2" > "logs/$2.log" 2>&1
  else log "run $2"; uv run harbor run -c "$c" -n "$N" -y > "logs/$2.log" 2>&1; fi
  log "  rc=$? $(/usr/bin/grep -E '^\s+[0-9]+/[0-9]+ ' "logs/$2.log" | tail -1)"
}
mkdir -p logs build; rm -f build/gridcalc_handoff.done
while pgrep -f '^uv run harbor' >/dev/null; do log "a harbor run is still going, waiting"; sleep 60; done


uv run yuka serve stop -p "$SMALL" >/dev/null 2>&1
uv run yuka serve start -p "$PROFILE" --wait >/dev/null || { log "the 27B server did not start"; uv run yuka serve logs -p "$PROFILE" | tail -n 25; exit 1; }
eval "$(uv run yuka serve env -p "$PROFILE")"
case "$YUKA_MODEL" in *Qwen3.8-27B*) ;; *) log "unexpected model $YUKA_MODEL: not running against it"; exit 1;; esac
log "serving $YUKA_MODEL at $YUKA_BASE_URL; $(nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader)"

n=$(ls tasks/derived/prg-gridcalc-first-handoff | /usr/bin/grep -c -- __from-)
[ "$n" -eq 28 ] || { log "expected 28 hand-off tasks, found $n (rsync tasks/derived/prg-gridcalc-first-handoff from the laptop)"; exit 1; }
/usr/bin/grep -q "For reference, this was the previous request" tasks/derived/prg-gridcalc-first-handoff/*/steps/recalc/instruction.md || { log "the hand-offs have no quote"; exit 1; }
exp=prg-gridcalc-first-succ
uv run yuka matrix "configs/experiments/$exp.yaml" --out "configs/harbor/generated/$exp" --no-print-commands >/dev/null || { log "matrix failed ($exp)"; exit 1; }
run_cell "$exp" "${exp}__terminus2__${MODEL}__vanilla"
date > build/gridcalc_handoff.done
log "done: jobs/prg-gridcalc-first-succ__terminus2__${MODEL}__vanilla"
