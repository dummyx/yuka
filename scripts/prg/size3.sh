#!/bin/bash
# Writer size on txnledger, fresh sample, on prg (no points). See configs/experiments/prg-size3-writer-9b.yaml for
# the hypothesis, which was written down before this ran. Queues itself behind size2.sh:
#   0. wait      until scripts/prg/size2.sh has ended with build/size2.done and no harbor run is left
#   1. chains    scripts/prefix_chains.py: txnledger cut to one step (writers) and to three steps (hand-offs)
#   2. writers   27B server: prg-size3-writer-27b.yaml (7 attempts per scaffold); 9B server: prg-size3-writer-9b.yaml (16)
#   3. hand-offs passing first steps are compiled into tasks/derived/prg-size3 (new code bases only; a snapshot that
#                is also in tasks/derived/prg-size2 is reported)
#   4. 27B       27B server; prg-size3-succ-27b.yaml: every hand-off twice, mini-swe-agent
#   5. analysis  analysis/prg-size3; the 27B server is left running
# Only Yuka's own servers are stopped or started (`yuka serve`); nothing else on the GPU is touched. One cell at a
# time. Resumable. Writes build/size3.done when the analysis has been written.
#   setsid -f nohup scripts/prg/size3.sh > logs/size3.out 2>&1 < /dev/null
set -uo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.local/bin:$PATH"
BIG=${BIG_PROFILE:-prg-rtx5090-sglang}; SMALL=${SMALL_PROFILE:-prg-rtx5090-sglang-qwen3.5-9b}
M27=qwen3.8-27b-nvfp4-rmed; M9=qwen3.5-9b; N=${N_CONCURRENT:-2}; AGENTS=${AGENTS:-mswea}
DERIVED=tasks/derived/prg-size3; C1=build/size3/chains-1; C3=build/size3/chains-3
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
  uv run yuka serve start -p "$1" --wait > logs/size3.serve.out 2>&1 || { log "server $1 did not start"; tail -n 5 logs/size3.serve.out; uv run yuka serve logs -p "$1" 2>/dev/null | tail -n 25; exit 1; }
  eval "$(uv run yuka serve env -p "$1")"
  case "$YUKA_MODEL" in *$3*) ;; *) log "unexpected model $YUKA_MODEL for $1"; exit 1;; esac
  log "serving $YUKA_MODEL at $YUKA_BASE_URL; $(nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader)"
}
restore(){
  uv run yuka serve stop -p "$SMALL" >/dev/null 2>&1
  if uv run yuka serve start -p "$BIG" --wait >/dev/null 2>&1; then log "27B server is up"; else log "27B server did NOT come back: uv run yuka serve logs -p $BIG"; fi
}
compile(){  # $1 = experiment whose manifest names the writers, rest = job dirs
  local exp=$1 args=(); shift
  for j in "$@"; do [ -d "$j" ] && args+=(--job "$j"); done
  [ ${#args[@]} -gt 0 ] || { log "no job dirs for $exp"; return 1; }
  uv run yuka handoff compile "${args[@]}" --chains "$C3" --boundary 1 --out "$DERIVED" \
    --manifest "configs/harbor/generated/$exp/manifest.json" >> logs/size3-compile.log 2>&1
}
count(){ ls "$DERIVED" | /usr/bin/grep -c -- "$1"; }
mkdir -p logs build; rm -f build/size3.done

log "waiting for scripts/prg/size2.sh to end"
while pgrep -f 'scripts/prg/size2\.sh' >/dev/null; do sleep 60; done
[ -f build/size2.done ] || { log "size2.sh ended without build/size2.done: not starting (see logs/size2.out)"; exit 1; }
while pgrep -f '^uv run harbor' >/dev/null; do sleep 30; done

uv run python scripts/prefix_chains.py tasks/chains "$C1" 1 txnledger >/dev/null || { log "prefix chains (1) failed"; exit 1; }
uv run python scripts/prefix_chains.py tasks/chains "$C3" 3 txnledger >/dev/null || { log "prefix chains (3) failed"; exit 1; }

trap restore EXIT
if [ ! -f build/size3.compiled ]; then
  serve "$BIG" "$SMALL" Qwen3.8-27B
  gen prg-size3-writer-27b
  for agent in mswea terminus2; do run_cell prg-size3-writer-27b "prg-size3-writer-27b__${agent}__${M27}__vanilla"; done
  serve "$SMALL" "$BIG" Qwen3.5-9B
  gen prg-size3-writer-9b
  for agent in mswea terminus2; do run_cell prg-size3-writer-9b "prg-size3-writer-9b__${agent}__${M9}__vanilla"; done
  : > logs/size3-compile.log
  compile prg-size3-writer-27b jobs/prg-size3-writer-27b__mswea__${M27}__vanilla jobs/prg-size3-writer-27b__terminus2__${M27}__vanilla \
    && compile prg-size3-writer-9b jobs/prg-size3-writer-9b__mswea__${M9}__vanilla jobs/prg-size3-writer-9b__terminus2__${M9}__vanilla \
    || { log "handoff compile failed (logs/size3-compile.log)"; exit 1; }
  date > build/size3.compiled
fi
log "hand-off tasks: $(count __from-) ($(count 27b) 27B-written, $(count 9b) 9B-written)"
# the 8 hex digits that end a task name identify the snapshot: one that is also in the first sample is not new
dup=$(comm -12 <(ls "$DERIVED" | /usr/bin/grep __from- | sed -E 's/.*__//' | sort) <(ls tasks/derived/prg-size2 | /usr/bin/grep __from- | sed -E 's/.*__//' | sort) | tr '\n' ' ')
log "snapshots also in tasks/derived/prg-size2: ${dup:-none}"

serve "$BIG" "$SMALL" Qwen3.8-27B
gen prg-size3-succ-27b
jobs=()
for agent in $AGENTS; do
  run_cell prg-size3-succ-27b "prg-size3-succ-27b__${agent}__${M27}__vanilla"; jobs+=("jobs/prg-size3-succ-27b__${agent}__${M27}__vanilla")
done
uv run yuka analyze "${jobs[@]}" --out analysis/prg-size3 --no-tools --manifest configs/harbor/generated/prg-size3-succ-27b/manifest.json \
  --task-root "$C3" --task-root tasks/dev --task-root "$DERIVED" 2>&1 | tail -n 1
uv run python scripts/size_table.py analysis/prg-size3/steps.csv --out analysis/prg-size3/size.md > /dev/null 2>&1 || log "size_table.py failed"
date > build/size3.done
log "done: analysis/prg-size3/size.md"
