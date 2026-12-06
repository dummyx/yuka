#!/bin/bash
# tdd against vanilla on the first gridcalc step alone, on prg (no points). See configs/experiments/prg-gridcalc-first-r1.yaml
# for the design and the statement written down before this ran. Oracle first (the one-step task must reward the
# reference with 1), then round 1 and round 2, the four cells of each alternating vanilla/tdd. The analysis (probes,
# mutants) runs on the laptop after the job dirs are fetched.
# Only Yuka's own servers are stopped or started (`yuka serve`); nothing else on the GPU is touched.
# Resumable. Writes build/gridcalc_first.done when both rounds have run.
#   setsid -f nohup scripts/prg/gridcalc_first.sh > logs/gridcalc_first.out 2>&1 < /dev/null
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
mkdir -p logs build; rm -f build/gridcalc_first.done
[ -f tasks/first-steps/gridcalc/task.toml ] || { log "tasks/first-steps/gridcalc is missing (scripts/prg/sync.sh from the laptop)"; exit 1; }
while pgrep -f '^uv run harbor' >/dev/null; do log "a harbor run is still going, waiting"; sleep 60; done

uv run yuka matrix configs/experiments/prg-gridcalc-first-oracle.yaml --out configs/harbor/generated/prg-gridcalc-first-oracle --no-print-commands >/dev/null || { log "matrix failed (oracle)"; exit 1; }
run_cell prg-gridcalc-first-oracle prg-gridcalc-first-oracle__oracle__none__vanilla
ok=$(python3 -c "import json,glob,sys; r=[json.load(open(p)) for p in glob.glob('jobs/prg-gridcalc-first-oracle__oracle__none__vanilla/gridcalc__*/result.json')]; print(int(bool(r) and all((x.get('verifier_result') or {}).get('rewards',{}).get('reward')==1 for x in r)))")
[ "$ok" = 1 ] || { log "the oracle is not rewarded 1 on the one-step task: stopping"; exit 1; }
log "oracle rewarded 1"

uv run yuka serve stop -p "$SMALL" >/dev/null 2>&1
uv run yuka serve start -p "$PROFILE" --wait >/dev/null || { log "the 27B server did not start"; uv run yuka serve logs -p "$PROFILE" | tail -n 25; exit 1; }
eval "$(uv run yuka serve env -p "$PROFILE")"
case "$YUKA_MODEL" in *Qwen3.8-27B*) ;; *) log "unexpected model $YUKA_MODEL: not running against it"; exit 1;; esac
log "serving $YUKA_MODEL at $YUKA_BASE_URL; $(nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader)"

for exp in prg-gridcalc-first-r1 prg-gridcalc-first-r2; do
  uv run yuka matrix "configs/experiments/$exp.yaml" --out "configs/harbor/generated/$exp" --no-print-commands >/dev/null || { log "matrix failed ($exp)"; exit 1; }
  if [ "$exp" = prg-gridcalc-first-r1 ]; then order="mswea__vanilla terminus2__tdd mswea__tdd terminus2__vanilla"
  else order="terminus2__vanilla mswea__tdd terminus2__tdd mswea__vanilla"; fi   # round 2 in reverse
  for cell in $order; do
    run_cell "$exp" "${exp}__${cell%%__*}__${MODEL}__${cell##*__}"
  done
done
date > build/gridcalc_first.done
log "done: jobs/prg-gridcalc-first-r1__* and jobs/prg-gridcalc-first-r2__*"
