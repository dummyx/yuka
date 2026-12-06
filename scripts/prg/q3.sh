#!/bin/bash
# Matched hand-off pairs on prg (no points). Design and the statements made before the run:
# configs/experiments/prg-q3-ab-r1.yaml. Queues itself behind the v2 brownfield calibration (scripts/prg/v2_brown.sh):
#   0. wait     until scripts/prg/v2_brown.sh has ended and no harbor run is left
#   1. checks   every inherited test suite passes in the chain's container on the inherited code; the oracle
#               (prg-q3-oracle.yaml) scores 1 on every task, each in a git repository
#   2. runs     prg-q3-ab-r1 (mswea, terminus2), prg-q3-j-r1 (terminus2), prg-q3-ab-r2 (terminus2, mswea), prg-q3-j-r2
# The tasks (tasks/derived/prg-q3) are built on the laptop (scripts/seeded/q3_tasks.py) and copied here; the read-out
# (scripts/seeded/q3_eval.py) runs on the laptop. Only Yuka's own server is started (`yuka serve`); a server that is
# already up is used as it is. Resumable. Writes build/q3.done when every cell has run.
#   setsid -f nohup scripts/prg/q3.sh > logs/q3.out 2>&1 < /dev/null
set -uo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.local/bin:$PATH"
PROFILE=${PROFILE:-prg-rtx5090-sglang}; N=${N_CONCURRENT:-2}
MODEL=qwen3.8-27b-nvfp4-rmed
TASKS=tasks/derived/prg-q3; EXPECT=${EXPECT_TASKS:-24}
ORACLE=jobs/prg-q3-oracle__oracle__none__vanilla
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*"; }
run_cell(){  # $1 = experiment, $2 = cell name, $3 = trials in flight
  local c="configs/harbor/generated/$1/$2.yaml"
  [ -f "$c" ] || { log "missing $c"; exit 1; }
  if [ -d "jobs/$2" ]; then log "resume $2"; uv run harbor job resume -p "jobs/$2" > "logs/$2.log" 2>&1
  else log "run $2"; uv run harbor run -c "$c" -n "${3:-$N}" -y > "logs/$2.log" 2>&1; fi
  log "  rc=$? $(/usr/bin/grep -E '^\s+[0-9]+/[0-9]+ ' "logs/$2.log" | tail -1)"
}
oracle_ok(){
  python3 - "$ORACLE" "$EXPECT" <<'PY'
import glob, json, os, sys
n = int(sys.argv[2])
rewards = {f.split("/")[-5]: json.load(open(f)).get("reward") for f in glob.glob(sys.argv[1] + "/*/steps/*/verifier/reward.json")}
git = {w.split("/")[-5]: os.path.isfile(w + "/.git/HEAD") for w in glob.glob(sys.argv[1] + "/*/steps/*/artifacts/workspace")}
bad = sorted(k for k, r in rewards.items() if r != 1)
print(f"oracle: {sum(r == 1 for r in rewards.values())} of {len(rewards)} tasks rewarded 1 (expected {n}); git repositories {sum(git.values())} of {len(git)}" + (f"; not 1: {bad}" if bad else ""))
sys.exit(0 if len(rewards) == n and not bad and len(git) == n and all(git.values()) else 1)
PY
}
mkdir -p logs build; rm -f build/q3.done logs/q3.inherited-tests.txt

# CHECKS_ONLY=1 runs the two checks at once, beside a running experiment (no model, a few minutes of CPU), and stops
if [ -z "${CHECKS_ONLY:-}" ]; then
  if pgrep -f 'scripts/prg/[v]2_brown.sh' >/dev/null; then log "waiting for scripts/prg/v2_brown.sh to end"; fi
  while pgrep -f 'scripts/prg/[v]2_brown.sh' >/dev/null; do sleep 60; done
  while pgrep -f '^uv run harbor' >/dev/null; do sleep 30; done
fi

n=$(ls -d "$TASKS"/*__from-*__q3-* 2>/dev/null | wc -l)
[ "$n" -eq "$EXPECT" ] || { log "expected $EXPECT tasks in $TASKS, found $n (rsync them from the laptop)"; exit 1; }
log "tasks: $n in $TASKS"

# 1a. the inherited tests, in the container the agent will work in, on the inherited code: all must pass
bad=0
for t in "$TASKS"/*__from-*__q3-*; do
  chain=$(basename "$t"); chain=${chain%%__*}
  snap=$(echo "$t"/steps/*/workdir/.yuka_handoff/workspace)
  out=$(docker run --rm --network none -v "$(realpath "$snap")":/snap:ro "yuka-task-$chain:latest" \
        bash -c 'rm -rf /tmp/w && cp -a /snap /tmp/w && cd /tmp/w && python3 -m pytest -q -p no:cacheprovider tests 2>&1 | tail -n 1' 2>&1 | tail -n 1)
  case "$out" in *passed*) case "$out" in *failed*|*error*) bad=$((bad + 1)); log "inherited tests NOT clean in $(basename "$t"): $out";; esac;;
                 *) bad=$((bad + 1)); log "inherited tests NOT clean in $(basename "$t"): $out";; esac
  echo "$(basename "$t"): $out" >> logs/q3.inherited-tests.txt
done
[ "$bad" -eq 0 ] || { log "$bad task(s) with failing inherited tests in the container: not running"; exit 1; }
log "inherited tests pass in the container on all $n tasks (logs/q3.inherited-tests.txt)"

# 1b. oracle
if [ -d "$ORACLE" ] && oracle_ok >/dev/null; then log "oracle already passed"; else
  uv run yuka matrix configs/experiments/prg-q3-oracle.yaml --out configs/harbor/generated/prg-q3-oracle --no-print-commands >/dev/null || { log "matrix failed (oracle)"; exit 1; }
  run_cell prg-q3-oracle "$(basename "$ORACLE")" 2
fi
log "$(oracle_ok)"
oracle_ok >/dev/null || { log "the oracle gate failed: not running"; exit 1; }
[ -n "${CHECKS_ONLY:-}" ] && { log "checks only: stopping here"; exit 0; }

uv run yuka serve start -p "$PROFILE" --wait >/dev/null || { log "the 27B server did not start"; uv run yuka serve logs -p "$PROFILE" | tail -n 25; exit 1; }
eval "$(uv run yuka serve env -p "$PROFILE")"
case "$YUKA_MODEL" in *Qwen3.8-27B*) ;; *) log "unexpected model $YUKA_MODEL: not running against it"; exit 1;; esac
log "serving $YUKA_MODEL at $YUKA_BASE_URL; $(nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader)"

for exp in prg-q3-ab-r1 prg-q3-j-r1 prg-q3-ab-r2 prg-q3-j-r2; do
  uv run yuka matrix "configs/experiments/$exp.yaml" --out "configs/harbor/generated/$exp" --no-print-commands >/dev/null || { log "matrix failed ($exp)"; exit 1; }
  case "$exp" in
    prg-q3-ab-r1) order="mswea terminus2";;
    prg-q3-ab-r2) order="terminus2 mswea";;
    *) order="terminus2";;
  esac
  for agent in $order; do run_cell "$exp" "${exp}__${agent}__${MODEL}__vanilla"; done
done
date > build/q3.done
log "done: jobs/prg-q3-*"
