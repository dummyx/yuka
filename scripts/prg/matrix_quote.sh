#!/bin/bash
# The strategy matrix on prg under the current protocol (no points): both scaffolds x four strategies on the whole
# ratelimit, txnledger and jpatch chains, earlier requests quoted. See configs/experiments/prg-matrix-quote-r1.yaml
# for the design and the statements written down before this ran. Waits for the effort run, materialises the
# quoted chains into build/tasks/chains-quoted, then two rounds of eight cells, round 2 in reverse. The analysis
# (probes, mutants, static) runs on the laptop. Only Yuka's own servers are stopped or started (`yuka serve`).
# Resumable. Writes build/matrix_quote.done when both rounds have run.
#   setsid -f nohup scripts/prg/matrix_quote.sh > logs/matrix_quote.out 2>&1 < /dev/null
# ROUNDS names the experiments to run (default: the first sample, rounds 1 and 2). The fresh sample of 2026-11-24
# (configs/experiments/prg-matrix-quote-r3.yaml) is rounds 3 and 4; odd rounds run the cells forward, even in reverse:
#   setsid -f nohup env ROUNDS="prg-matrix-quote-r3 prg-matrix-quote-r4" scripts/prg/matrix_quote.sh > logs/matrix_quote2.out 2>&1 < /dev/null
# The cronspec and gridcalc chains (2026-11-26, configs/experiments/prg-matrix-quote-cg-r1.yaml) run the same way:
#   setsid -f nohup env ROUNDS="prg-matrix-quote-cg-r1 prg-matrix-quote-cg-r2" scripts/prg/matrix_quote.sh > logs/matrix_quote_cg.out 2>&1 < /dev/null
set -uo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.local/bin:$PATH"
PROFILE=${PROFILE:-prg-rtx5090-sglang}; SMALL=${SMALL_PROFILE:-prg-rtx5090-sglang-qwen3.5-9b}; N=${N_CONCURRENT:-2}
MODEL=qwen3.8-27b-nvfp4-rmed
ROUNDS=${ROUNDS:-"prg-matrix-quote-r1 prg-matrix-quote-r2"}
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*"; }
run_cell(){  # $1 = experiment, $2 = cell name
  local c="configs/harbor/generated/$1/$2.yaml"
  [ -f "$c" ] || { log "missing $c"; exit 1; }
  if [ -d "jobs/$2" ]; then log "resume $2"; uv run harbor job resume -p "jobs/$2" > "logs/$2.log" 2>&1
  else log "run $2"; uv run harbor run -c "$c" -n "$N" -y > "logs/$2.log" 2>&1; fi
  log "  rc=$? $(/usr/bin/grep -E '^\s+[0-9]+/[0-9]+ ' "logs/$2.log" | tail -1)"
}
mkdir -p logs build; rm -f build/matrix_quote.done
while pgrep -f "scripts/prg/gridcalc_first_effort.sh" >/dev/null; do log "the effort run is still going, waiting"; sleep 600; done
while pgrep -f '^uv run harbor' >/dev/null; do log "a harbor run is still going, waiting"; sleep 60; done


uv run yuka serve stop -p "$SMALL" >/dev/null 2>&1
uv run yuka serve start -p "$PROFILE" --wait >/dev/null || { log "the 27B server did not start"; uv run yuka serve logs -p "$PROFILE" | tail -n 25; exit 1; }
eval "$(uv run yuka serve env -p "$PROFILE")"
case "$YUKA_MODEL" in *Qwen3.8-27B*) ;; *) log "unexpected model $YUKA_MODEL: not running against it"; exit 1;; esac
log "serving $YUKA_MODEL at $YUKA_BASE_URL; $(nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader)"

Q=build/tasks/chains-quoted
uv run yuka tasks materialize tasks/chains --out "$Q" >/dev/null || { log "materialize failed"; exit 1; }
for t in ratelimit/steps/keyed txnledger/steps/audit jpatch/steps/sequences cronspec/steps/zones gridcalc/steps/restructure; do
  /usr/bin/grep -q "For reference, th" "$Q/$t/instruction.md" || { log "$Q/$t has no quoted earlier request"; exit 1; }
done
if /usr/bin/grep -q "For reference, th" "$Q"/ratelimit/steps/bucket/instruction.md; then log "the first step quotes something, it must not"; exit 1; fi
log "quoted chains in $Q"

for exp in $ROUNDS; do
  uv run yuka matrix "configs/experiments/$exp.yaml" --out "configs/harbor/generated/$exp" --no-print-commands >/dev/null || { log "matrix failed ($exp)"; exit 1; }
  if [[ "$exp" == *-r1 || "$exp" == *-r3 ]]; then order="mswea__vanilla terminus2__tdd mswea__plan-first terminus2__maintainer mswea__tdd terminus2__vanilla mswea__maintainer terminus2__plan-first"
  else order="terminus2__plan-first mswea__maintainer terminus2__vanilla mswea__tdd terminus2__maintainer mswea__plan-first terminus2__tdd mswea__vanilla"; fi   # round 2 in reverse
  for cell in $order; do
    run_cell "$exp" "${exp}__${cell%%__*}__${MODEL}__${cell##*__}"
  done
done
date > build/matrix_quote.done
log "done: $(for exp in $ROUNDS; do printf 'jobs/%s__* ' "$exp"; done)"
