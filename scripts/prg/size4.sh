#!/bin/bash
# Writer size, the code that did not pass, on prg (no points). See configs/experiments/prg-size4-succ-27b.yaml for the
# hypothesis, which was written down before this ran. Queues itself behind size3.sh:
#   0. wait      until scripts/prg/size3.sh has ended with build/size3.done and no harbor run is left
#   1. hand-offs every 9B first step on ratelimit and txnledger (writer jobs of prg-size, prg-size2, prg-size3) is
#                compiled with --min-reward -1 into tasks/derived/prg-size4; the ones that passed are then moved to
#                build/size4/passing (they are in prg-size2 / prg-size3 already), so the set holds failed ones only
#   2. 27B       27B server; prg-size4-succ-27b.yaml: every hand-off twice, mini-swe-agent
#   3. analysis  analysis/prg-size4; the 27B server is left running
# Only Yuka's own servers are stopped or started (`yuka serve`); nothing else on the GPU is touched. One cell at a
# time. Resumable. Writes build/size4.done when the analysis has been written.
#   setsid -f nohup scripts/prg/size4.sh > logs/size4.out 2>&1 < /dev/null
set -uo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.local/bin:$PATH"
BIG=${BIG_PROFILE:-prg-rtx5090-sglang}; SMALL=${SMALL_PROFILE:-prg-rtx5090-sglang-qwen3.5-9b}
M27=qwen3.8-27b-nvfp4-rmed; M9=qwen3.5-9b; N=${N_CONCURRENT:-2}; AGENTS=${AGENTS:-mswea}
DERIVED=tasks/derived/prg-size4; C3=build/size2/chains-3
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
  uv run yuka serve start -p "$1" --wait > logs/size4.serve.out 2>&1 || { log "server $1 did not start"; tail -n 5 logs/size4.serve.out; uv run yuka serve logs -p "$1" 2>/dev/null | tail -n 25; exit 1; }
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
  uv run yuka handoff compile "${args[@]}" --chains "$C3" --boundary 1 --min-reward -1 --out "$DERIVED" \
    --manifest "configs/harbor/generated/$exp/manifest.json" >> logs/size4-compile.log 2>&1
}
mkdir -p logs build build/size4/passing; rm -f build/size4.done

log "waiting for scripts/prg/size3.sh to end"
while pgrep -f 'scripts/prg/size3\.sh' >/dev/null; do sleep 60; done
[ -f build/size3.done ] || { log "size3.sh ended without build/size3.done: not starting (see logs/size3.out)"; exit 1; }
while pgrep -f '^uv run harbor' >/dev/null; do sleep 30; done
[ -d "$C3/ratelimit" ] && [ -d "$C3/txnledger" ] || { log "missing $C3 (three-step ratelimit and txnledger)"; exit 1; }

if [ ! -f build/size4.compiled ]; then
  : > logs/size4-compile.log
  compile prg-size-writer jobs/prg-size-writer__mswea__${M9}__vanilla jobs/prg-size-writer__terminus2__${M9}__vanilla \
    && compile prg-size2-writer-9b jobs/prg-size2-writer-9b__mswea__${M9}__vanilla jobs/prg-size2-writer-9b__terminus2__${M9}__vanilla \
    && compile prg-size3-writer-9b jobs/prg-size3-writer-9b__mswea__${M9}__vanilla jobs/prg-size3-writer-9b__terminus2__${M9}__vanilla \
    || { log "handoff compile failed (logs/size4-compile.log)"; exit 1; }
  # keep the failed first steps only: a hand-off whose first step passed is moved out of the set and out of its index
  python3 - "$DERIVED" build/size4/passing <<'PY' || { log "filtering the hand-off set failed"; exit 1; }
import collections, json, shutil, sys
from pathlib import Path
out, aside = Path(sys.argv[1]), Path(sys.argv[2])
index = json.loads((out / "index.json").read_text())
keep, moved, missed = [], 0, collections.Counter()
for e in index:
    pred = e["predecessor"]; r = (pred.get("rewards") or {}).get(pred["steps"][-1]) or {}
    if "9b" not in pred["label"]:
        sys.exit(f"unexpected writer {pred['label']} in {e['task']}")
    if r.get("reward", 0) >= 1:
        if (out / e["task"]).is_dir():
            if (aside / e["task"]).exists():
                shutil.rmtree(aside / e["task"])
            shutil.move(str(out / e["task"]), str(aside / e["task"]))
        moved += 1
    else:
        keep.append(e)
        short = (r.get("tests_total") or 0) - (r.get("tests_passed") or 0) if r.get("tests_total") else None
        missed[(e["chain"], "no test result" if short is None else ("1-3 short" if short <= 3 else ">3 short"))] += 1
(out / "index.json").write_text(json.dumps(keep, indent=2) + "\n")
print(f"failed first steps kept: {len(keep)}; passing ones moved to {aside}: {moved}")
for k, v in sorted(missed.items()):
    print(f"  {k[0]}: {v} ({k[1]})")
sys.exit(0 if keep else 1)
PY
  date > build/size4.compiled
fi
n=$(ls "$DERIVED" | /usr/bin/grep -c -- __from-)
log "hand-off tasks (failed 9B first steps): $n (ratelimit $(ls "$DERIVED" | /usr/bin/grep -c '^ratelimit__from-'), txnledger $(ls "$DERIVED" | /usr/bin/grep -c '^txnledger__from-'))"
# the 8 hex digits that end a task name identify the snapshot: none may also be in the sets of passing hand-offs
dup=$(comm -12 <(ls "$DERIVED" | /usr/bin/grep __from- | sed -E 's/.*__//' | sort) <(ls tasks/derived/prg-size2 tasks/derived/prg-size3 | /usr/bin/grep __from- | sed -E 's/.*__//' | sort) | tr '\n' ' ')
[ -z "$dup" ] || { log "snapshots also among the passing hand-offs: $dup: not starting"; exit 1; }

trap restore EXIT
serve "$BIG" "$SMALL" Qwen3.8-27B
gen prg-size4-succ-27b
jobs=()
for agent in $AGENTS; do
  run_cell prg-size4-succ-27b "prg-size4-succ-27b__${agent}__${M27}__vanilla"; jobs+=("jobs/prg-size4-succ-27b__${agent}__${M27}__vanilla")
done
uv run yuka analyze "${jobs[@]}" --out analysis/prg-size4 --no-tools --manifest configs/harbor/generated/prg-size4-succ-27b/manifest.json \
  --task-root "$C3" --task-root tasks/dev --task-root "$DERIVED" 2>&1 | tail -n 1
date > build/size4.done
log "done: analysis/prg-size4/report.md"
