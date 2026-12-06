#!/bin/bash
# plan-first and maintainer against vanilla on the first gridcalc step alone, on prg (no points). See
# configs/experiments/prg-gridcalc-first-pm-r1.yaml for the design and the statements written down before this ran.
# Two rounds of six cells (two scaffolds x three strategies), strategies alternating, round 2 in reverse. The
# analysis (probes, mutants) runs on the laptop. Only Yuka's own servers are stopped or started (`yuka serve`).
# Resumable. Writes build/gridcalc_first_pm.done when both rounds have run.
#   setsid -f nohup scripts/prg/gridcalc_first_pm.sh > logs/gridcalc_first_pm.out 2>&1 < /dev/null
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
mkdir -p logs build; rm -f build/gridcalc_first_pm.done
[ -f tasks/first-steps/gridcalc/task.toml ] || { log "tasks/first-steps/gridcalc is missing (scripts/prg/sync.sh from the laptop)"; exit 1; }
while pgrep -f '^uv run harbor' >/dev/null; do log "a harbor run is still going, waiting"; sleep 60; done


uv run yuka serve stop -p "$SMALL" >/dev/null 2>&1
uv run yuka serve start -p "$PROFILE" --wait >/dev/null || { log "the 27B server did not start"; uv run yuka serve logs -p "$PROFILE" | tail -n 25; exit 1; }
eval "$(uv run yuka serve env -p "$PROFILE")"
case "$YUKA_MODEL" in *Qwen3.8-27B*) ;; *) log "unexpected model $YUKA_MODEL: not running against it"; exit 1;; esac
log "serving $YUKA_MODEL at $YUKA_BASE_URL; $(nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader)"

for exp in prg-gridcalc-first-pm-r1 prg-gridcalc-first-pm-r2; do
  uv run yuka matrix "configs/experiments/$exp.yaml" --out "configs/harbor/generated/$exp" --no-print-commands >/dev/null || { log "matrix failed ($exp)"; exit 1; }
  if [ "$exp" = prg-gridcalc-first-pm-r1 ]; then order="mswea__vanilla terminus2__plan-first mswea__maintainer terminus2__vanilla mswea__plan-first terminus2__maintainer"
  else order="terminus2__maintainer mswea__plan-first terminus2__vanilla mswea__maintainer terminus2__plan-first mswea__vanilla"; fi   # round 2 in reverse
  for cell in $order; do
    run_cell "$exp" "${exp}__${cell%%__*}__${MODEL}__${cell##*__}"
  done
done
date > build/gridcalc_first_pm.done
log "done: jobs/prg-gridcalc-first-pm-r1__* and jobs/prg-gridcalc-first-pm-r2__*"
