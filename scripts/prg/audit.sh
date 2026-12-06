#!/bin/bash
# Audit experiment on prg (no points). See configs/experiments/prg-audit-sa.yaml for the design and for the
# statements written down before this ran. Queues itself behind seeded.sh:
#   0. wait      until scripts/prg/seeded.sh (and jpatch_seq_rep.sh, the size runs) has ended, no harbor run is left
#   1. 27B       27B server; three cells in this order, each the same 50 hand-offs twice, mini-swe-agent:
#                prg-audit-sa (earlier request quoted + told to check and fix), prg-audit-s (earlier request quoted),
#                prg-audit-a (told to audit and fix)
#   2. analysis  analysis/prg-audit-<version> after each cell; the 27B server is left running
# The tasks are built on the laptop (scripts/audit_tasks.py) and copied here. Only Yuka's own servers are stopped or
# started (`yuka serve`); nothing else on the GPU is touched. One cell at a time. Resumable. Writes
# build/audit.done when the last analysis has been written.
#   setsid -f nohup scripts/prg/audit.sh > logs/audit.out 2>&1 < /dev/null
set -uo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.local/bin:$PATH"
BIG=${BIG_PROFILE:-prg-rtx5090-sglang}; SMALL=${SMALL_PROFILE:-prg-rtx5090-sglang-qwen3.5-9b}
M27=qwen3.8-27b-nvfp4-rmed; N=${N_CONCURRENT:-2}; AGENT=${AGENT:-mswea}; ARMS=${ARMS:-sa s a}; C3=build/size2/chains-3
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*"; }
run_cell(){  # $1 = experiment, $2 = cell name
  local c="configs/harbor/generated/$1/$2.yaml"
  [ -f "$c" ] || { log "missing $c"; return 1; }
  if [ -d "jobs/$2" ]; then log "resume $2"; uv run harbor job resume -p "jobs/$2" > "logs/$2.log" 2>&1
  else log "run $2"; uv run harbor run -c "$c" -n "$N" -y > "logs/$2.log" 2>&1; fi
  log "  rc=$? $(/usr/bin/grep -E '^\s+[0-9]+/[0-9]+ ' "logs/$2.log" | tail -1)"
}
gen(){ uv run yuka matrix "configs/experiments/$1.yaml" --out "configs/harbor/generated/$1" --no-print-commands >/dev/null || { log "matrix failed ($1)"; exit 1; }; }
serve(){  # $1 = profile to serve, $2 = the other profile, $3 = pattern the served model name must match
  uv run yuka serve stop -p "$2" >/dev/null 2>&1; sleep 5
  uv run yuka serve start -p "$1" --wait > logs/audit.serve.out 2>&1 || { log "server $1 did not start"; tail -n 5 logs/audit.serve.out; uv run yuka serve logs -p "$1" 2>/dev/null | tail -n 25; exit 1; }
  eval "$(uv run yuka serve env -p "$1")"
  case "$YUKA_MODEL" in *$3*) ;; *) log "unexpected model $YUKA_MODEL for $1"; exit 1;; esac
  log "serving $YUKA_MODEL at $YUKA_BASE_URL; $(nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader)"
}
restore(){
  uv run yuka serve stop -p "$SMALL" >/dev/null 2>&1
  if uv run yuka serve start -p "$BIG" --wait >/dev/null 2>&1; then log "27B server is up"; else log "27B server did NOT come back: uv run yuka serve logs -p $BIG"; fi
}
mkdir -p logs build; rm -f build/audit.done

log "waiting for scripts/prg/seeded.sh, jpatch_seq_rep.sh and the size runs to end"
while pgrep -f 'scripts/prg/(seeded|jpatch_seq_rep|size|size2|size3|size4)\.sh' >/dev/null; do sleep 60; done
while pgrep -f '^uv run harbor' >/dev/null; do sleep 30; done
[ -d "$C3/ratelimit" ] && [ -d "$C3/txnledger" ] || { log "missing $C3 (three-step ratelimit and txnledger)"; exit 1; }
for arm in $ARMS; do
  n=$(ls "tasks/derived/prg-audit-$arm" 2>/dev/null | /usr/bin/grep -c -- __from-)
  [ "$n" -eq 50 ] || { log "expected 50 hand-off tasks in tasks/derived/prg-audit-$arm, found $n (rsync them from the laptop)"; exit 1; }
done

trap restore EXIT
serve "$BIG" "$SMALL" Qwen3.8-27B
for arm in $ARMS; do
  exp="prg-audit-$arm"; cell="${exp}__${AGENT}__${M27}__vanilla"
  gen "$exp"
  run_cell "$exp" "$cell"
  uv run yuka analyze "jobs/$cell" --out "analysis/$exp" --no-tools --manifest "configs/harbor/generated/$exp/manifest.json" \
    --task-root "$C3" --task-root tasks/dev --task-root "tasks/derived/$exp" 2>&1 | tail -n 1
  log "done: analysis/$exp/report.md"
done
date > build/audit.done
log "all done: analysis/prg-audit-{sa,s,a}"
