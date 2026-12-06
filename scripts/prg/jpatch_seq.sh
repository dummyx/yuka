#!/bin/bash
# Calibration on prg of `sequences`, the fourth step appended to the jpatch chain (no points):
#   1. oracle      configs/experiments/prg-jpatch-seq-oracle.yaml: the reference must score 1 on all four steps
#   2. successors  prg-jpatch-seq-succ.yaml: both scaffolds continue the 20 hand-offs after `merge`, one attempt
#   3. human       prg-jpatch-seq-human.yaml: four more attempts per scaffold on the human hand-off
#   4. analysis    analysis/prg-jpatch-seq
# The hand-off set tasks/derived/tsubame-strat-budget-jpatch-seq is compiled on the laptop from the TSUBAME writer
# jobs (their job dirs are not on prg) and must be rsynced here first; this script does not compile it.
# One cell at a time. Resumable. Writes build/jpatch_seq.done when the analysis has been written.
#   setsid -f nohup scripts/prg/jpatch_seq.sh > logs/jpatch_seq.out 2>&1 < /dev/null
set -uo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.local/bin:$PATH"
PROFILE=${PROFILE:-prg-rtx5090-sglang}; N=${N_CONCURRENT:-2}
MODEL=qwen3.8-27b-nvfp4-rmed
ORACLE=jobs/prg-jpatch-seq-oracle__oracle__none__vanilla
DERIVED=tasks/derived/tsubame-strat-budget-jpatch-seq
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*"; }
run_cell(){  # $1 = experiment, $2 = cell name, $3 = trials in flight
  local c="configs/harbor/generated/$1/$2.yaml"
  [ -f "$c" ] || { log "missing $c"; exit 1; }
  if [ -d "jobs/$2" ]; then log "resume $2"; uv run harbor job resume -p "jobs/$2" > "logs/$2.log" 2>&1
  else log "run $2"; uv run harbor run -c "$c" -n "${3:-$N}" -y > "logs/$2.log" 2>&1; fi
  log "  rc=$? $(/usr/bin/grep -E '^\s+[0-9]+/[0-9]+ ' "logs/$2.log" | tail -1)"
}
mkdir -p logs build; rm -f build/jpatch_seq.done
[ -d "$DERIVED" ] || { log "missing $DERIVED (rsync it from the laptop)"; exit 1; }
log "hand-off tasks: $(ls "$DERIVED" | /usr/bin/grep -c __from-) ($(ls "$DERIVED" | /usr/bin/grep -c '__human__') human)"

uv run yuka matrix configs/experiments/prg-jpatch-seq-oracle.yaml --out configs/harbor/generated/prg-jpatch-seq-oracle \
  --no-print-commands >/dev/null || { log "matrix failed (oracle)"; exit 1; }
run_cell prg-jpatch-seq-oracle "$(basename "$ORACLE")" 1
python3 - "$ORACLE" <<'PY' || { log "oracle did not get reward 1 on every step: not calibrating a broken task"; exit 1; }
import glob, json, sys
rewards = [json.load(open(f)).get("reward") for f in glob.glob(sys.argv[1] + "/*/steps/*/verifier/reward.json")]
print("oracle step rewards:", rewards)
sys.exit(0 if len(rewards) == 4 and all(r == 1 for r in rewards) else 1)
PY

uv run yuka serve start -p "$PROFILE" --wait >/dev/null || { uv run yuka serve logs -p "$PROFILE"; exit 1; }
eval "$(uv run yuka serve env -p "$PROFILE")"
for exp in prg-jpatch-seq-succ prg-jpatch-seq-human; do
  uv run yuka matrix "configs/experiments/$exp.yaml" --out "configs/harbor/generated/$exp" \
    --no-print-commands >/dev/null || { log "matrix failed ($exp)"; exit 1; }
  for agent in mswea terminus2; do run_cell "$exp" "${exp}__${agent}__${MODEL}__vanilla"; done
done

uv run yuka analyze jobs/prg-jpatch-seq-succ__* jobs/prg-jpatch-seq-human__* "$ORACLE" --out analysis/prg-jpatch-seq --no-tools \
  --manifest configs/harbor/generated/prg-jpatch-seq-succ/manifest.json --manifest configs/harbor/generated/prg-jpatch-seq-human/manifest.json \
  --task-root tasks/chains --task-root tasks/dev --task-root "$DERIVED" 2>&1 | tail -n 1
date > build/jpatch_seq.done
log "done: analysis/prg-jpatch-seq/report.md"
