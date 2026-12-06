#!/bin/bash
# Repeats on prg of the jpatch `sequences` calibration (no points). Queues itself behind the Qwen3.5-9B run:
#   0. wait      until scripts/prg/model9b.sh and scripts/prg/size.sh have ended (both leave the 27B server up) and
#                no harbor run is left
#   1. server    make sure Yuka's 27B server is the one that is up (the 9B one is stopped if it was left running)
#   2. repeats   prg-jpatch-seq-rep.yaml: both scaffolds continue the 20 hand-offs after `merge`, three attempts each
#   3. analysis  analysis/prg-jpatch-seq-rep: the repeats pooled with the calibration's runs (four per agent-written
#                hand-off and successor, eight on the human one)
# Only Yuka's own servers are stopped or started (`yuka serve`); nothing else on the GPU is touched.
# One cell at a time. Resumable. Writes build/jpatch_seq_rep.done when the analysis has been written.
#   setsid -f nohup scripts/prg/jpatch_seq_rep.sh > logs/jpatch_seq_rep.out 2>&1 < /dev/null
set -uo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.local/bin:$PATH"
PROFILE=${PROFILE:-prg-rtx5090-sglang}; SMALL=${SMALL_PROFILE:-prg-rtx5090-sglang-qwen3.5-9b}; N=${N_CONCURRENT:-2}
MODEL=qwen3.8-27b-nvfp4-rmed; EXP=prg-jpatch-seq-rep
DERIVED=tasks/derived/tsubame-strat-budget-jpatch-seq
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*"; }
run_cell(){  # $1 = experiment, $2 = cell name
  local c="configs/harbor/generated/$1/$2.yaml"
  [ -f "$c" ] || { log "missing $c"; exit 1; }
  if [ -d "jobs/$2" ]; then log "resume $2"; uv run harbor job resume -p "jobs/$2" > "logs/$2.log" 2>&1
  else log "run $2"; uv run harbor run -c "$c" -n "$N" -y > "logs/$2.log" 2>&1; fi
  log "  rc=$? $(/usr/bin/grep -E '^\s+[0-9]+/[0-9]+ ' "logs/$2.log" | tail -1)"
}
mkdir -p logs build; rm -f build/jpatch_seq_rep.done
[ -d "$DERIVED" ] || { log "missing $DERIVED (rsync it from the laptop)"; exit 1; }

log "waiting for the size runs (scripts/prg/size*.sh) to end"
while pgrep -f 'scripts/prg/(model9b|size|size2|size3|size4)\.sh' >/dev/null; do sleep 60; done
while pgrep -f '^uv run harbor' >/dev/null; do sleep 30; done
[ -f build/model9b.done ] && log "the 9B run finished" || log "the 9B run ended without build/model9b.done (see logs/model9b.out)"

uv run yuka serve stop -p "$SMALL" >/dev/null 2>&1
uv run yuka serve start -p "$PROFILE" --wait >/dev/null || { log "the 27B server did not start"; uv run yuka serve logs -p "$PROFILE" | tail -n 25; exit 1; }
eval "$(uv run yuka serve env -p "$PROFILE")"
case "$YUKA_MODEL" in *Qwen3.8-27B*) ;; *) log "unexpected model $YUKA_MODEL: not running the repeats against it"; exit 1;; esac
log "serving $YUKA_MODEL at $YUKA_BASE_URL; hand-off tasks: $(ls "$DERIVED" | /usr/bin/grep -c __from-) ($(ls "$DERIVED" | /usr/bin/grep -c '__human__') human)"

uv run yuka matrix "configs/experiments/$EXP.yaml" --out "configs/harbor/generated/$EXP" --no-print-commands >/dev/null || { log "matrix failed"; exit 1; }
for agent in mswea terminus2; do run_cell "$EXP" "${EXP}__${agent}__${MODEL}__vanilla"; done

uv run yuka analyze jobs/prg-jpatch-seq-succ__* jobs/prg-jpatch-seq-human__* jobs/${EXP}__* --out analysis/prg-jpatch-seq-rep --no-tools \
  --manifest configs/harbor/generated/prg-jpatch-seq-succ/manifest.json --manifest configs/harbor/generated/prg-jpatch-seq-human/manifest.json \
  --manifest "configs/harbor/generated/$EXP/manifest.json" \
  --task-root tasks/chains --task-root tasks/dev --task-root "$DERIVED" 2>&1 | tail -n 1
date > build/jpatch_seq_rep.done
log "done: analysis/prg-jpatch-seq-rep/report.md"
