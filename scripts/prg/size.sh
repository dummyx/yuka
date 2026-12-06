#!/bin/bash
# Writer size x maintainer size on prg (no points): who wrote step one {human, Qwen3.8-27B, Qwen3.5-9B} x who
# continues {27B, 9B}, five chains, hand-off after the first step, one successor step. See
# configs/experiments/prg-size-writer.yaml for the design.
#   0. wait      until scripts/prg/model9b.sh has ended and no harbor run is left
#   1. chains    scripts/prefix_chains.py: the chains cut to one step (writers) and to two steps (hand-offs)
#   2. oracle    prg-size-oracle.yaml: the reference must score 1 on both steps of all five cut chains
#   3. writers   9B server; prg-size-writer.yaml: both scaffolds write the first step, four attempts
#   4. hand-offs the 9B's passing first steps are compiled into tasks/derived/prg-size, next to the human and
#                27B-written hand-offs that were compiled on the laptop (the TSUBAME job dirs are not on prg)
#   5. 27B       27B server; prg-size-succ-27b.yaml (every hand-off twice) and prg-size-human-27b.yaml (human, 4 more)
#   6. 9B        9B server;  prg-size-succ-9b.yaml and prg-size-human-9b.yaml
#   7. analysis  analysis/prg-size (also written after stage 5); the 27B server is left running
# Successor cells run for the scaffolds in $AGENTS (default: mswea). Only Yuka's own servers are stopped or started
# (`yuka serve`); nothing else on the GPU is touched. One cell at a time. Resumable: a cell with a job dir is
# resumed, the 9B hand-offs are compiled once. Writes build/size.done when the last analysis has been written.
#   setsid -f nohup scripts/prg/size.sh > logs/size.out 2>&1 < /dev/null
set -uo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.local/bin:$PATH"
BIG=${BIG_PROFILE:-prg-rtx5090-sglang}; SMALL=${SMALL_PROFILE:-prg-rtx5090-sglang-qwen3.5-9b}
M27=qwen3.8-27b-nvfp4-rmed; M9=qwen3.5-9b; N=${N_CONCURRENT:-2}; AGENTS=${AGENTS:-mswea}
DERIVED=tasks/derived/prg-size; ORACLE=jobs/prg-size-oracle__oracle__none__vanilla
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
  uv run yuka serve start -p "$1" --wait > logs/size.serve.out 2>&1 || { log "server $1 did not start"; tail -n 5 logs/size.serve.out; uv run yuka serve logs -p "$1" 2>/dev/null | tail -n 25; exit 1; }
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
  for m in configs/harbor/generated/prg-size-*/manifest.json; do manifests+=(--manifest "$m"); done
  for j in jobs/prg-size-*; do [ -d "$j" ] && jobs+=("$j"); done
  uv run yuka analyze "${jobs[@]}" --out analysis/prg-size --no-tools "${manifests[@]}" \
    --task-root build/chains-prefix/2 --task-root tasks/dev --task-root "$DERIVED" 2>&1 | tail -n 1
}
count(){ ls "$DERIVED" | /usr/bin/grep -c -- "$1"; }
mkdir -p logs build; rm -f build/size.done

log "waiting for scripts/prg/model9b.sh to end"
while pgrep -f scripts/prg/model9b.sh >/dev/null; do sleep 60; done
while pgrep -f '^uv run harbor' >/dev/null; do sleep 30; done

uv run python scripts/prefix_chains.py tasks/chains build/chains-prefix/1 1 >/dev/null || { log "prefix chains (1) failed"; exit 1; }
uv run python scripts/prefix_chains.py tasks/chains build/chains-prefix/2 2 >/dev/null || { log "prefix chains (2) failed"; exit 1; }
[ -f "$DERIVED/index.json" ] || { log "missing $DERIVED (rsync it from the laptop)"; exit 1; }
log "hand-off tasks from the laptop: $(count __from-) ($(count __human__) human, $(count 27b) 27B-written)"

gen prg-size-oracle
run_cell prg-size-oracle "$(basename "$ORACLE")" 1
python3 - "$ORACLE" <<'PY' || { log "oracle did not get reward 1 on every step of the cut chains"; exit 1; }
import glob, json, sys
rewards = [json.load(open(f)).get("reward") for f in glob.glob(sys.argv[1] + "/*/steps/*/verifier/reward.json")]
print("oracle step rewards:", rewards)
sys.exit(0 if len(rewards) == 10 and all(r == 1 for r in rewards) else 1)
PY

trap restore EXIT
# -- writers (9B) ---------------------------------------------------------------------------------------------
if [ ! -f build/size.compiled ]; then
  serve "$SMALL" "$BIG" Qwen3.5-9B
  gen prg-size-writer
  writers=()
  for agent in mswea terminus2; do
    name="prg-size-writer__${agent}__${M9}__vanilla"; run_cell prg-size-writer "$name"; writers+=(--job "jobs/$name")
  done
  uv run yuka handoff compile "${writers[@]}" --chains build/chains-prefix/2 --boundary 1 --out "$DERIVED" \
    --manifest configs/harbor/generated/prg-size-writer/manifest.json > logs/size-compile.log 2>&1 \
    || { log "handoff compile failed (logs/size-compile.log)"; exit 1; }
  date > build/size.compiled
fi
log "hand-off tasks: $(count __from-) ($(count __human__) human, $(count 27b) 27B-written, $(count 9b) 9B-written)"
for chain in cronspec gridcalc jpatch ratelimit txnledger; do log "  $chain: 9B-written $(ls "$DERIVED" | /usr/bin/grep "^$chain" | /usr/bin/grep -c 9b)"; done

# -- successors: 27B, then 9B ---------------------------------------------------------------------------------
serve "$BIG" "$SMALL" Qwen3.8-27B
gen prg-size-succ-27b; gen prg-size-human-27b
for agent in $AGENTS; do
  run_cell prg-size-succ-27b "prg-size-succ-27b__${agent}__${M27}__vanilla"
  run_cell prg-size-human-27b "prg-size-human-27b__${agent}__${M27}__vanilla"
done
analyse; log "interim analysis written (27B successors)"

serve "$SMALL" "$BIG" Qwen3.5-9B
gen prg-size-succ-9b; gen prg-size-human-9b
for agent in $AGENTS; do
  run_cell prg-size-succ-9b "prg-size-succ-9b__${agent}__${M9}__vanilla"
  run_cell prg-size-human-9b "prg-size-human-9b__${agent}__${M9}__vanilla"
done
analyse
date > build/size.done
log "done: analysis/prg-size/report.md"
