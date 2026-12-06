#!/bin/bash
# Calibration on prg of the six Benchmark v2 brownfield tasks (no points). Design and the read-out fixed before the
# run: configs/experiments/prg-v2-brown-r1.yaml.
#   1. oracle   configs/experiments/prg-v2-oracle.yaml: the reference must score 1 on all six tasks in the container
#   2. rounds   prg-v2-brown-r1, -r2: both scaffolds x four strategies, two attempts each, round 2 in reverse
# The suite tasks/v2-brownfield is built on the laptop (scripts/build_v2_suite.py --verify) and synced here; this
# script does not build it. The analysis runs on the laptop. Only Yuka's own server is started (`yuka serve`); a
# server that is already up is used as it is. Resumable. Writes build/v2_brown.done when both rounds have run.
#   setsid -f nohup scripts/prg/v2_brown.sh > logs/v2_brown.out 2>&1 < /dev/null
set -uo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.local/bin:$PATH"
PROFILE=${PROFILE:-prg-rtx5090-sglang}; N=${N_CONCURRENT:-2}
MODEL=qwen3.8-27b-nvfp4-rmed
ROUNDS=${ROUNDS:-"prg-v2-brown-r1 prg-v2-brown-r2"}
SUITE=tasks/v2-brownfield
ORACLE=jobs/prg-v2-oracle__oracle__none__vanilla
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*"; }
run_cell(){  # $1 = experiment, $2 = cell name, $3 = trials in flight
  local c="configs/harbor/generated/$1/$2.yaml"
  [ -f "$c" ] || { log "missing $c"; exit 1; }
  if [ -d "jobs/$2" ]; then log "resume $2"; uv run harbor job resume -p "jobs/$2" > "logs/$2.log" 2>&1
  else log "run $2"; uv run harbor run -c "$c" -n "${3:-$N}" -y > "logs/$2.log" 2>&1; fi
  log "  rc=$? $(/usr/bin/grep -E '^\s+[0-9]+/[0-9]+ ' "logs/$2.log" | tail -1)"
}
oracle_ok(){
  python3 - "$ORACLE" <<'PY'
import glob, json, os, sys
rewards = {f.split("/")[-5]: json.load(open(f)).get("reward") for f in glob.glob(sys.argv[1] + "/*/steps/*/verifier/reward.json")}
# the swap to the reference snapshot must leave /app a git repository (the image's baseline commit), as in a chain
git = {w.split("/")[-5]: os.path.isfile(w + "/.git/HEAD") for w in glob.glob(sys.argv[1] + "/*/steps/*/artifacts/workspace")}
print("oracle step rewards:", sorted(rewards.items()), "| workspaces that are git repositories:", sum(git.values()), "of", len(git))
sys.exit(0 if len(rewards) == 6 and all(r == 1 for r in rewards.values()) and len(git) == 6 and all(git.values()) else 1)
PY
}
mkdir -p logs build; rm -f build/v2_brown.done
while pgrep -f '^uv run harbor' >/dev/null; do log "a harbor run is still going, waiting"; sleep 60; done

n=0
for t in "$SUITE"/*__from-*__reference; do
  /usr/bin/grep -q "For reference, th" "$t"/steps/*/instruction.md || { log "$t has no quoted earlier request"; exit 1; }
  [ -x "$t"/steps/*/workdir/setup.sh ] || { log "$t has no setup.sh"; exit 1; }
  n=$((n + 1))
done
[ "$n" -eq 6 ] || { log "expected 6 tasks in $SUITE, found $n (sync it from the laptop)"; exit 1; }
log "suite: $n tasks in $SUITE"

if [ -d "$ORACLE" ] && oracle_ok >/dev/null; then log "oracle already passed"; else
  uv run yuka matrix configs/experiments/prg-v2-oracle.yaml --out configs/harbor/generated/prg-v2-oracle \
    --no-print-commands >/dev/null || { log "matrix failed (oracle)"; exit 1; }
  run_cell prg-v2-oracle "$(basename "$ORACLE")" 1
fi
log "$(oracle_ok)" || true
oracle_ok >/dev/null || { log "oracle did not get reward 1 in a git repository on all six tasks: not calibrating a broken suite"; exit 1; }

uv run yuka serve start -p "$PROFILE" --wait >/dev/null || { log "the 27B server did not start"; uv run yuka serve logs -p "$PROFILE" | tail -n 25; exit 1; }
eval "$(uv run yuka serve env -p "$PROFILE")"
case "$YUKA_MODEL" in *Qwen3.8-27B*) ;; *) log "unexpected model $YUKA_MODEL: not running against it"; exit 1;; esac
log "serving $YUKA_MODEL at $YUKA_BASE_URL; $(nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader)"

for exp in $ROUNDS; do
  uv run yuka matrix "configs/experiments/$exp.yaml" --out "configs/harbor/generated/$exp" --no-print-commands >/dev/null || { log "matrix failed ($exp)"; exit 1; }
  if [[ "$exp" == *-r1 || "$exp" == *-r3 ]]; then order="mswea__vanilla terminus2__tdd mswea__plan-first terminus2__maintainer mswea__tdd terminus2__vanilla mswea__maintainer terminus2__plan-first"
  else order="terminus2__plan-first mswea__maintainer terminus2__vanilla mswea__tdd terminus2__maintainer mswea__plan-first terminus2__tdd mswea__vanilla"; fi   # even rounds in reverse
  for cell in $order; do
    run_cell "$exp" "${exp}__${cell%%__*}__${MODEL}__${cell##*__}"
  done
done
date > build/v2_brown.done
log "done: $(for exp in $ROUNDS; do printf 'jobs/%s__* ' "$exp"; done)"
