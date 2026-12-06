#!/bin/bash
# Writer size x maintainer size on prg, second form (no points): who wrote step one {human, Qwen3.8-27B, Qwen3.5-9B}
# x who continues {27B, 9B}, on ratelimit and txnledger, hand-off after the first step, two successor steps. See
# configs/experiments/prg-size2-writer-9b.yaml for the design and for why the first form (size.sh) was stopped.
#   0. wait      until scripts/prg/model9b.sh and scripts/prg/size.sh have ended and no harbor run is left
#   1. chains    scripts/prefix_chains.py: the two chains cut to one step (writers) and to three steps (hand-offs)
#   2. oracle    prg-size2-oracle.yaml: the reference must score 1 on the six steps of the cut chains
#   3. writers   27B server: prg-size2-writer-27b.yaml (four attempts); 9B server: prg-size2-writer-9b.yaml (six)
#   4. hand-offs passing first steps are compiled into tasks/derived/prg-size2: the new writer jobs and the 9B's
#                first-form writer jobs (jobs/prg-size-writer__*), next to the human and prg-strat-budget hand-offs
#                that were compiled on the laptop
#   5. 27B       27B server; prg-size2-succ-27b.yaml (every hand-off twice) and prg-size2-human-27b.yaml (human, 4 more)
#   6. 9B        9B server;  prg-size2-succ-9b.yaml and prg-size2-human-9b.yaml
#   7. analysis  analysis/prg-size2 (also written after stage 5); the 27B server is left running
# Successor cells run for the scaffolds in $AGENTS (default: mswea). Only Yuka's own servers are stopped or started
# (`yuka serve`); nothing else on the GPU is touched. One cell at a time. Resumable: a cell with a job dir is
# resumed, the hand-offs are compiled once. Writes build/size2.done when the last analysis has been written.
#   setsid -f nohup scripts/prg/size2.sh > logs/size2.out 2>&1 < /dev/null
set -uo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.local/bin:$PATH"
BIG=${BIG_PROFILE:-prg-rtx5090-sglang}; SMALL=${SMALL_PROFILE:-prg-rtx5090-sglang-qwen3.5-9b}
M27=qwen3.8-27b-nvfp4-rmed; M9=qwen3.5-9b; N=${N_CONCURRENT:-2}; AGENTS=${AGENTS:-mswea}
DERIVED=tasks/derived/prg-size2; ORACLE=jobs/prg-size2-oracle__oracle__none__vanilla; C1=build/size2/chains-1; C3=build/size2/chains-3
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*"; }
run_cell(){  # $1 = experiment, $2 = cell name, $3 = trials in flight
  local c="configs/harbor/generated/$1/$2.yaml"
  [ -f "$c" ] || { log "missing $c"; return 1; }
  if [ -d "jobs/$2" ]; then log "resume $2"; uv run harbor job resume -p "jobs/$2" > "logs/$2.log" 2>&1
  else log "run $2"; uv run harbor run -c "$c" -n "${3:-$N}" -y > "logs/$2.log" 2>&1; fi
  log "  rc=$? $(/usr/bin/grep -E '^\s+[0-9]+/[0-9]+ ' "logs/$2.log" | tail -1)"
}
gen(){ uv run yuka matrix "configs/experiments/$1.yaml" --out "configs/harbor/generated/$1" --no-print-commands >/dev/null || { log "matrix failed ($1)"; exit 1; }; }
serve(){  # $1 = profile to serve, $2 = the other profile, $3 = pattern the served model name must match
  uv run yuka serve stop -p "$2" >/dev/null 2>&1; sleep 5
  uv run yuka serve start -p "$1" --wait > logs/size2.serve.out 2>&1 || { log "server $1 did not start"; tail -n 5 logs/size2.serve.out; uv run yuka serve logs -p "$1" 2>/dev/null | tail -n 25; exit 1; }
  eval "$(uv run yuka serve env -p "$1")"
  case "$YUKA_MODEL" in *$3*) ;; *) log "unexpected model $YUKA_MODEL for $1"; exit 1;; esac
  log "serving $YUKA_MODEL at $YUKA_BASE_URL; $(nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader)"
}
restore(){
  uv run yuka serve stop -p "$SMALL" >/dev/null 2>&1
  if uv run yuka serve start -p "$BIG" --wait >/dev/null 2>&1; then log "27B server is up"; else log "27B server did NOT come back: uv run yuka serve logs -p $BIG"; fi
}
analyse(){
  local manifests=() jobs=()
  for m in configs/harbor/generated/prg-size2-succ-*/manifest.json configs/harbor/generated/prg-size2-human-*/manifest.json; do [ -f "$m" ] && manifests+=(--manifest "$m"); done
  for j in jobs/prg-size2-succ-* jobs/prg-size2-human-*; do [ -d "$j" ] && jobs+=("$j"); done
  uv run yuka analyze "${jobs[@]}" --out analysis/prg-size2 --no-tools "${manifests[@]}" \
    --task-root "$C3" --task-root tasks/dev --task-root "$DERIVED" 2>&1 | tail -n 1
}
compile(){  # $1 = experiment whose manifest names the writers, rest = job dirs
  local exp=$1 args=(); shift
  for j in "$@"; do [ -d "$j" ] && args+=(--job "$j"); done
  [ ${#args[@]} -gt 0 ] || { log "no job dirs for $exp"; return 1; }
  uv run yuka handoff compile "${args[@]}" --chains "$C3" --boundary 1 --out "$DERIVED" \
    --manifest "configs/harbor/generated/$exp/manifest.json" >> logs/size2-compile.log 2>&1
}
count(){ ls "$DERIVED" | /usr/bin/grep -c -- "$1"; }
mkdir -p logs build; rm -f build/size2.done

log "waiting for scripts/prg/model9b.sh and scripts/prg/size.sh to end"
while pgrep -f 'scripts/prg/(model9b|size)\.sh' >/dev/null; do sleep 60; done
while pgrep -f '^uv run harbor' >/dev/null; do sleep 30; done

uv run python scripts/prefix_chains.py tasks/chains "$C1" 1 ratelimit txnledger >/dev/null || { log "prefix chains (1) failed"; exit 1; }
uv run python scripts/prefix_chains.py tasks/chains "$C3" 3 ratelimit txnledger >/dev/null || { log "prefix chains (3) failed"; exit 1; }
[ -f "$DERIVED/index.json" ] || { log "missing $DERIVED (rsync it from the laptop)"; exit 1; }
log "hand-off tasks from the laptop: $(count __from-) ($(count __human__) human, $(count 27b) 27B-written)"

gen prg-size2-oracle
run_cell prg-size2-oracle "$(basename "$ORACLE")" 1
python3 - "$ORACLE" <<'PY' || { log "oracle did not get reward 1 on every step of the cut chains"; exit 1; }
import glob, json, sys
rewards = [json.load(open(f)).get("reward") for f in glob.glob(sys.argv[1] + "/*/steps/*/verifier/reward.json")]
print("oracle step rewards:", rewards)
sys.exit(0 if len(rewards) == 6 and all(r == 1 for r in rewards) else 1)
PY

trap restore EXIT
# -- writers: 27B, then 9B ------------------------------------------------------------------------------------
if [ ! -f build/size2.compiled ]; then
  serve "$BIG" "$SMALL" Qwen3.8-27B
  gen prg-size2-writer-27b
  for agent in mswea terminus2; do run_cell prg-size2-writer-27b "prg-size2-writer-27b__${agent}__${M27}__vanilla"; done
  serve "$SMALL" "$BIG" Qwen3.5-9B
  gen prg-size2-writer-9b
  for agent in mswea terminus2; do run_cell prg-size2-writer-9b "prg-size2-writer-9b__${agent}__${M9}__vanilla"; done
  : > logs/size2-compile.log
  compile prg-size2-writer-27b jobs/prg-size2-writer-27b__mswea__${M27}__vanilla jobs/prg-size2-writer-27b__terminus2__${M27}__vanilla \
    && compile prg-size2-writer-9b jobs/prg-size2-writer-9b__mswea__${M9}__vanilla jobs/prg-size2-writer-9b__terminus2__${M9}__vanilla \
    && compile prg-size-writer jobs/prg-size-writer__mswea__${M9}__vanilla jobs/prg-size-writer__terminus2__${M9}__vanilla \
    || { log "handoff compile failed (logs/size2-compile.log)"; exit 1; }
  date > build/size2.compiled
fi
log "hand-off tasks: $(count __from-) ($(count __human__) human, $(count 27b) 27B-written, $(count 9b) 9B-written)"
for chain in ratelimit txnledger; do
  log "  $chain: 27B-written $(ls "$DERIVED" | /usr/bin/grep "^$chain" | /usr/bin/grep -c 27b), 9B-written $(ls "$DERIVED" | /usr/bin/grep "^$chain" | /usr/bin/grep -c 9b)"
done

# -- successors: 27B, then 9B ---------------------------------------------------------------------------------
serve "$BIG" "$SMALL" Qwen3.8-27B
gen prg-size2-succ-27b; gen prg-size2-human-27b
for agent in $AGENTS; do
  run_cell prg-size2-succ-27b "prg-size2-succ-27b__${agent}__${M27}__vanilla"
  run_cell prg-size2-human-27b "prg-size2-human-27b__${agent}__${M27}__vanilla"
done
analyse; log "interim analysis written (27B successors)"

serve "$SMALL" "$BIG" Qwen3.5-9B
gen prg-size2-succ-9b; gen prg-size2-human-9b
for agent in $AGENTS; do
  run_cell prg-size2-succ-9b "prg-size2-succ-9b__${agent}__${M9}__vanilla"
  run_cell prg-size2-human-9b "prg-size2-human-9b__${agent}__${M9}__vanilla"
done
analyse
date > build/size2.done
log "done: analysis/prg-size2/report.md"
