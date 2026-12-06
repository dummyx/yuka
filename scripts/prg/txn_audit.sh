#!/bin/bash
# Calibration on prg of `audit`, the fourth step appended to the txnledger chain (no points):
#   1. oracle      configs/experiments/prg-txn-audit-oracle.yaml: the reference must score 1 on all four steps
#   2. successors  prg-txn-audit-succ.yaml: both scaffolds continue the 16 hand-offs after `persistence`, one attempt
#   3. human       prg-txn-audit-human.yaml: four more attempts per scaffold on the human hand-off
#   4. analysis    analysis/prg-txn-audit
# The hand-off set tasks/derived/tsubame-strat-budget-txn-audit is compiled on the laptop from the TSUBAME writer
# jobs (their job dirs are not on prg) and must be rsynced here first; this script does not compile it.
# One cell at a time. Resumable. Writes build/txn_audit.done when the analysis has been written.
#   setsid -f nohup scripts/prg/txn_audit.sh > logs/txn_audit.out 2>&1 < /dev/null
set -uo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.local/bin:$PATH"
PROFILE=${PROFILE:-prg-rtx5090-sglang}; N=${N_CONCURRENT:-2}
MODEL=qwen3.8-27b-nvfp4-rmed
ORACLE=jobs/prg-txn-audit-oracle__oracle__none__vanilla
DERIVED=tasks/derived/tsubame-strat-budget-txn-audit
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*"; }
run_cell(){  # $1 = experiment, $2 = cell name, $3 = trials in flight
  local c="configs/harbor/generated/$1/$2.yaml"
  [ -f "$c" ] || { log "missing $c"; exit 1; }
  if [ -d "jobs/$2" ]; then log "resume $2"; uv run harbor job resume -p "jobs/$2" > "logs/$2.log" 2>&1
  else log "run $2"; uv run harbor run -c "$c" -n "${3:-$N}" -y > "logs/$2.log" 2>&1; fi
  log "  rc=$? $(/usr/bin/grep -E '^\s+[0-9]+/[0-9]+ ' "logs/$2.log" | tail -1)"
}
mkdir -p logs build; rm -f build/txn_audit.done
[ -d "$DERIVED" ] || { log "missing $DERIVED (rsync it from the laptop)"; exit 1; }
log "hand-off tasks: $(ls "$DERIVED" | /usr/bin/grep -c __from-) ($(ls "$DERIVED" | /usr/bin/grep -c '__human__') human)"

uv run yuka matrix configs/experiments/prg-txn-audit-oracle.yaml --out configs/harbor/generated/prg-txn-audit-oracle \
  --no-print-commands >/dev/null || { log "matrix failed (oracle)"; exit 1; }
run_cell prg-txn-audit-oracle "$(basename "$ORACLE")" 1
python3 - "$ORACLE" <<'PY' || { log "oracle did not get reward 1 on every step: not calibrating a broken task"; exit 1; }
import glob, json, sys
rewards = [json.load(open(f)).get("reward") for f in glob.glob(sys.argv[1] + "/*/steps/*/verifier/reward.json")]
print("oracle step rewards:", rewards)
sys.exit(0 if len(rewards) == 4 and all(r == 1 for r in rewards) else 1)
PY

uv run yuka serve start -p "$PROFILE" --wait >/dev/null || { uv run yuka serve logs -p "$PROFILE"; exit 1; }
eval "$(uv run yuka serve env -p "$PROFILE")"
for exp in prg-txn-audit-succ prg-txn-audit-human; do
  uv run yuka matrix "configs/experiments/$exp.yaml" --out "configs/harbor/generated/$exp" \
    --no-print-commands >/dev/null || { log "matrix failed ($exp)"; exit 1; }
  for agent in mswea terminus2; do run_cell "$exp" "${exp}__${agent}__${MODEL}__vanilla"; done
done

uv run yuka analyze jobs/prg-txn-audit-succ__* jobs/prg-txn-audit-human__* "$ORACLE" --out analysis/prg-txn-audit --no-tools \
  --manifest configs/harbor/generated/prg-txn-audit-succ/manifest.json --manifest configs/harbor/generated/prg-txn-audit-human/manifest.json \
  --task-root tasks/chains --task-root tasks/dev --task-root "$DERIVED" 2>&1 | tail -n 1
date > build/txn_audit.done
log "done: analysis/prg-txn-audit/report.md"
