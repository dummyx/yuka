#!/bin/bash
# Seeded defects, the hand-off arm, on prg (no points). See configs/experiments/prg-seeded-succ-27b.yaml for what
# is seeded and for the statements written down before this ran. Queues itself behind jpatch_seq_rep.sh:
#   0. wait      until scripts/prg/jpatch_seq_rep.sh (and any size run) has ended and no harbor run is left
#   1. 27B       27B server; prg-seeded-succ-27b.yaml: the 27 seeded hand-offs, four attempts each, mini-swe-agent
#   2. analysis  analysis/prg-seeded; the 27B server is left running
# The hand-off tasks are built on the laptop (scripts/seeded/variants.py --tasks tasks/derived/prg-seeded) and
# copied here. Only Yuka's own servers are stopped or started (`yuka serve`); nothing else on the GPU is touched.
# One cell at a time. Resumable. Writes build/seeded.done when the analysis has been written.
#   setsid -f nohup scripts/prg/seeded.sh > logs/seeded.out 2>&1 < /dev/null
set -uo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.local/bin:$PATH"
BIG=${BIG_PROFILE:-prg-rtx5090-sglang}; SMALL=${SMALL_PROFILE:-prg-rtx5090-sglang-qwen3.5-9b}
M27=qwen3.8-27b-nvfp4-rmed; N=${N_CONCURRENT:-2}; AGENTS=${AGENTS:-mswea}
DERIVED=tasks/derived/prg-seeded; C3=build/size2/chains-3; EXP=prg-seeded-succ-27b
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
  uv run yuka serve start -p "$1" --wait > logs/seeded.serve.out 2>&1 || { log "server $1 did not start"; tail -n 5 logs/seeded.serve.out; uv run yuka serve logs -p "$1" 2>/dev/null | tail -n 25; exit 1; }
  eval "$(uv run yuka serve env -p "$1")"
  case "$YUKA_MODEL" in *$3*) ;; *) log "unexpected model $YUKA_MODEL for $1"; exit 1;; esac
  log "serving $YUKA_MODEL at $YUKA_BASE_URL; $(nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader)"
}
restore(){
  uv run yuka serve stop -p "$SMALL" >/dev/null 2>&1
  if uv run yuka serve start -p "$BIG" --wait >/dev/null 2>&1; then log "27B server is up"; else log "27B server did NOT come back: uv run yuka serve logs -p $BIG"; fi
}
mkdir -p logs build; rm -f build/seeded.done

log "waiting for scripts/prg/jpatch_seq_rep.sh and the size runs to end"
while pgrep -f 'scripts/prg/(jpatch_seq_rep|size|size2|size3|size4)\.sh' >/dev/null; do sleep 60; done
while pgrep -f '^uv run harbor' >/dev/null; do sleep 30; done
[ -d "$C3/ratelimit" ] && [ -d "$C3/txnledger" ] || { log "missing $C3 (three-step ratelimit and txnledger)"; exit 1; }
n=$(ls "$DERIVED" 2>/dev/null | /usr/bin/grep -c -- __from-)
[ "$n" -eq 27 ] || { log "expected 27 seeded hand-off tasks in $DERIVED, found $n (rsync them from the laptop)"; exit 1; }
log "hand-off tasks (seeded variants of the reference): $n (ratelimit $(ls "$DERIVED" | /usr/bin/grep -c '^ratelimit__from-'), txnledger $(ls "$DERIVED" | /usr/bin/grep -c '^txnledger__from-'))"

trap restore EXIT
serve "$BIG" "$SMALL" Qwen3.8-27B
gen "$EXP"
jobs=()
for agent in $AGENTS; do
  run_cell "$EXP" "${EXP}__${agent}__${M27}__vanilla"; jobs+=("jobs/${EXP}__${agent}__${M27}__vanilla")
done
uv run yuka analyze "${jobs[@]}" --out analysis/prg-seeded --no-tools --manifest "configs/harbor/generated/$EXP/manifest.json" \
  --task-root "$C3" --task-root tasks/dev --task-root "$DERIVED" 2>&1 | tail -n 1
date > build/seeded.done
log "done: analysis/prg-seeded/report.md"
