#!/bin/bash
# Submit the same job script N times, each held on the previous one, to span the 24 h limit.
#   submit_chain.sh <script.sh> <N>
# Serial, >= 2 s between qsub calls (TSUBAME AI-agent policy, docs/tsubame.md).
set -euo pipefail
SCRIPT=$1; N=${2:-2}; HOLD=""
for i in $(seq 1 "$N"); do
  [ "$i" -gt 1 ] && sleep 3
  out=$(qsub -g "${YUKA_GROUP:-tga-aca-bench}" ${HOLD:+-hold_jid $HOLD} "$SCRIPT")
  echo "$out"; HOLD=$(echo "$out" | awk '{print $3}' | cut -d. -f1)
done
