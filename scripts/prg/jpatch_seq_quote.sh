#!/bin/bash
# Quoted earlier requests on jpatch `sequences`, on prg (no points). See configs/experiments/prg-jpatch-seq-quote-r1.yaml
# for the design and the statements written down before this ran. Terminus-2 only, four cells in the order
# quote-r1, none-r1, quote-r2, none-r2 (so that drift shows), then the analysis.
# Only Yuka's own servers are stopped or started (`yuka serve`); nothing else on the GPU is touched.
# Resumable. Writes build/jpatch_seq_quote.done when the analysis has been written.
#   setsid -f nohup scripts/prg/jpatch_seq_quote.sh > logs/jpatch_seq_quote.out 2>&1 < /dev/null
set -uo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.local/bin:$PATH"
PROFILE=${PROFILE:-prg-rtx5090-sglang}; SMALL=${SMALL_PROFILE:-prg-rtx5090-sglang-qwen3.5-9b}; N=${N_CONCURRENT:-2}
MODEL=qwen3.8-27b-nvfp4-rmed
QUOTE=tasks/derived/tsubame-strat-budget-jpatch-seq-quote; NONE=tasks/derived/tsubame-strat-budget-jpatch-seq
log(){ echo "[$(date '+%m-%d %H:%M:%S')] $*"; }
run_cell(){  # $1 = experiment, $2 = cell name
  local c="configs/harbor/generated/$1/$2.yaml"
  [ -f "$c" ] || { log "missing $c"; exit 1; }
  if [ -d "jobs/$2" ]; then log "resume $2"; uv run harbor job resume -p "jobs/$2" > "logs/$2.log" 2>&1
  else log "run $2"; uv run harbor run -c "$c" -n "$N" -y > "logs/$2.log" 2>&1; fi
  log "  rc=$? $(/usr/bin/grep -E '^\s+[0-9]+/[0-9]+ ' "logs/$2.log" | tail -1)"
}
mkdir -p logs build; rm -f build/jpatch_seq_quote.done
for d in "$QUOTE" "$NONE"; do
  n=$(ls "$d" 2>/dev/null | /usr/bin/grep -c -- __from-)
  [ "$n" -eq 20 ] || { log "expected 20 hand-off tasks in $d, found $n (rsync them from the laptop)"; exit 1; }
done
/usr/bin/grep -q "For reference, these were the previous requests" "$QUOTE"/*/steps/sequences/instruction.md || { log "$QUOTE has no quotes"; exit 1; }
if /usr/bin/grep -lq "For reference" "$NONE"/*/steps/sequences/instruction.md; then log "$NONE has quotes, it must not"; exit 1; fi
while pgrep -f '^uv run harbor' >/dev/null; do log "a harbor run is still going, waiting"; sleep 60; done

uv run yuka serve stop -p "$SMALL" >/dev/null 2>&1
uv run yuka serve start -p "$PROFILE" --wait >/dev/null || { log "the 27B server did not start"; uv run yuka serve logs -p "$PROFILE" | tail -n 25; exit 1; }
eval "$(uv run yuka serve env -p "$PROFILE")"
case "$YUKA_MODEL" in *Qwen3.8-27B*) ;; *) log "unexpected model $YUKA_MODEL: not running against it"; exit 1;; esac
log "serving $YUKA_MODEL at $YUKA_BASE_URL; $(nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader)"

jobs=(); manifests=()
for exp in prg-jpatch-seq-quote-r1 prg-jpatch-seq-none-r1 prg-jpatch-seq-quote-r2 prg-jpatch-seq-none-r2; do
  uv run yuka matrix "configs/experiments/$exp.yaml" --out "configs/harbor/generated/$exp" --no-print-commands >/dev/null || { log "matrix failed ($exp)"; exit 1; }
  run_cell "$exp" "${exp}__terminus2__${MODEL}__vanilla"
  jobs+=("jobs/${exp}__terminus2__${MODEL}__vanilla"); manifests+=(--manifest "configs/harbor/generated/$exp/manifest.json")
done
uv run yuka analyze "${jobs[@]}" --out analysis/prg-jpatch-seq-quote --no-tools "${manifests[@]}" \
  --task-root tasks/chains --task-root "$QUOTE" --task-root "$NONE" 2>&1 | tail -n 1
date > build/jpatch_seq_quote.done
log "done: analysis/prg-jpatch-seq-quote/report.md"
