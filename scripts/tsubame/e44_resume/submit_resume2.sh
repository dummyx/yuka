#!/bin/bash
# E44 resume, second form. Run from ~/yuka/build/qsub/tsubame-matrix-quote-qwen3.6-35b-a3b-tp1/ on TSUBAME,
# only with the user's OK for this submission, and only after jobs 9637259 and 9637261 are deleted.
set -e
cd "$(dirname "$0")"
qsub -g tga-aca-bench tsubame-matrix-quote__qwen3.6-35b-a3b-tp1__mswea-resume2.sh
sleep 3   # >= 2 s between qsub calls (TSUBAME AI-agent policy)
qsub -g tga-aca-bench tsubame-matrix-quote__qwen3.6-35b-a3b-tp1__terminus2-resume2.sh
