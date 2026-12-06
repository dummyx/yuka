#!/bin/bash
# Qwen3.5-9B as a weaker maintainer on prg (no points). Queues itself behind the jpatch `sequences` calibration:
#   0. wait     until build/jpatch_seq.done exists (or WAIT_FOR is empty), and no harbor run is left
#   1. weights  /home/xie/models/Qwen3.5-9B must be complete (downloaded separately with `hf download`)
#   2. server   stop Yuka's 27B server, start the 9B one (configs/serving/prg-rtx5090-sglang-qwen3.5-9b.yaml)
#   3. canary   prg-model9b-smoke.yaml: hello-yuka with both scaffolds
#   4. pilot    prg-model9b-pilot.yaml: ten hand-offs after the first step, only for a scaffold whose canary scored 1
#   5. analysis analysis/prg-model9b-pilot
#   6. restore  stop the 9B server and start the 27B one again, whatever happened above
# Only Yuka's own servers are stopped (`yuka serve stop`); nothing else on the GPU is touched, and the 9B server is
# not started unless the profile's preflight finds the memory free.
# Resumable. Writes build/model9b.done when the analysis has been written.
#   setsid -f nohup scripts/prg/model9b.sh > logs/model9b.out 2>&1 < /dev/null
set -uo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.local/bin:$PATH"
BIG=${BIG_PROFILE:-prg-rtx5090-sglang}; SMALL=${SMALL_PROFILE:-prg-rtx5090-sglang-qwen3.5-9b}
WEIGHTS=${WEIGHTS:-/home/xie/models/Qwen3.5-9B}; WAIT_FOR=${WAIT_FOR-build/jpatch_seq.done}
MODEL=qwen3.5-9b; N=${N_CONCURRENT:-2}
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*"; }
run_cell(){  # $1 = experiment, $2 = cell name
  local c="configs/harbor/generated/$1/$2.yaml"
  [ -f "$c" ] || { log "missing $c"; return 1; }
  if [ -d "jobs/$2" ]; then log "resume $2"; uv run harbor job resume -p "jobs/$2" > "logs/$2.log" 2>&1
  else log "run $2"; uv run harbor run -c "$c" -n "$N" -y > "logs/$2.log" 2>&1; fi
  log "  rc=$? $(/usr/bin/grep -E '^\s+[0-9]+/[0-9]+ ' "logs/$2.log" | tail -1)"
}
restore(){
  uv run yuka serve stop -p "$SMALL" >/dev/null 2>&1
  if uv run yuka serve start -p "$BIG" --wait >/dev/null 2>&1; then log "27B server is back"; else log "27B server did NOT come back: uv run yuka serve logs -p $BIG"; fi
}
mkdir -p logs build; rm -f build/model9b.done

if [ -n "$WAIT_FOR" ]; then
  log "waiting for $WAIT_FOR"
  until [ -f "$WAIT_FOR" ]; do
    pgrep -f scripts/prg/jpatch_seq.sh >/dev/null || { log "the calibration runner is gone without $WAIT_FOR: not taking the GPU from an unknown state"; exit 1; }
    sleep 60
  done
fi
while pgrep -f '^uv run harbor' >/dev/null; do sleep 30; done

python3 - "$WEIGHTS" <<'PY' || { log "weights incomplete in $WEIGHTS"; exit 1; }
import hashlib, json, os, sys
# Complete = every shard of the index is there and has the SHA-256 that `hf download` recorded for it (second line of
# its .metadata file). Leftover *.incomplete files do not count: an interrupted first attempt leaves them behind even
# when a later attempt finished (2026-11-16).
root = sys.argv[1]
shards = sorted(set(json.load(open(os.path.join(root, "model.safetensors.index.json")))["weight_map"].values()))
missing = [s for s in shards if not os.path.isfile(os.path.join(root, s))]
size = sum(os.path.getsize(os.path.join(root, s)) for s in shards if s not in missing)
bad = []
for s in shards:
    meta = os.path.join(root, ".cache", "huggingface", "download", s + ".metadata")
    if s in missing or not os.path.isfile(meta):
        continue
    want = open(meta).read().split("\n")[1].strip().strip('"')
    h = hashlib.sha256()
    with open(os.path.join(root, s), "rb") as f:
        for block in iter(lambda: f.read(1 << 24), b""):
            h.update(block)
    if len(want) == 64 and h.hexdigest() != want:
        bad.append(s)
print(f"weights: {len(shards)} shards, {size / 1e9:.2f} GB, missing {missing}, hash mismatch {bad}")
sys.exit(1 if missing or bad else 0)
PY

log "stopping $BIG, starting $SMALL"
uv run yuka serve stop -p "$BIG" >/dev/null 2>&1; sleep 5
trap restore EXIT
if ! uv run yuka serve start -p "$SMALL" --wait > logs/model9b.serve.out 2>&1; then
  log "the 9B server did not start:"; tail -n 5 logs/model9b.serve.out; uv run yuka serve logs -p "$SMALL" 2>/dev/null | tail -n 25; exit 1
fi
eval "$(uv run yuka serve env -p "$SMALL")"
log "serving $YUKA_MODEL at $YUKA_BASE_URL; $(nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader)"

for exp in prg-model9b-smoke prg-model9b-pilot; do
  uv run yuka matrix "configs/experiments/$exp.yaml" --out "configs/harbor/generated/$exp" --no-print-commands >/dev/null || { log "matrix failed ($exp)"; exit 1; }
done
ran=""
for agent in mswea terminus2; do
  smoke="prg-model9b-smoke__${agent}__${MODEL}__vanilla"
  run_cell prg-model9b-smoke "$smoke"
  if python3 - "jobs/$smoke" <<'PY'
import glob, json, sys
rewards = [json.load(open(f)).get("reward") for f in glob.glob(sys.argv[1] + "/*/verifier/reward.json")]
print("canary rewards:", rewards)
sys.exit(0 if rewards and all(r == 1 for r in rewards) else 1)
PY
  then run_cell prg-model9b-pilot "prg-model9b-pilot__${agent}__${MODEL}__vanilla"; ran="$ran jobs/prg-model9b-pilot__${agent}__${MODEL}__vanilla"
  else log "canary failed for $agent: its pilot cell is skipped"; fi
done

# shellcheck disable=SC2086
uv run yuka analyze jobs/prg-model9b-smoke__* $ran --out analysis/prg-model9b-pilot --no-tools \
  --manifest configs/harbor/generated/prg-model9b-smoke/manifest.json --manifest configs/harbor/generated/prg-model9b-pilot/manifest.json \
  --task-root tasks/chains --task-root tasks/dev --task-root tasks/derived/tsubame-strat-budget --task-root tasks/derived/tsubame-strat-budget-gridcalc 2>&1 | tail -n 1
date > build/model9b.done
log "done: analysis/prg-model9b-pilot/report.md"
