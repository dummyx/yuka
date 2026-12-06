#!/bin/bash
#$ -cwd
#$ -l gpu_1=1
#$ -l h_rt=00:03:00
#$ -N yuka-gputrial
#$ -j y
#$ -o logs/
# Free "trial run" (submit WITHOUT -g; the USER submits it, an AI agent never does, per the TSUBAME AI-agent policy;
# no points, <=3 min, <=2 resource units): proves that the
# vLLM SIF sees the H100 through `apptainer exec --nv` before any node_q/node_f points are spent.
#   qsub scripts/tsubame/job_gpu_trial.sh
set -uo pipefail
module purge 2>/dev/null || true
source "${YUKA_ENV_FILE:-$HOME/yuka/configs/tsubame.env}"
echo "node $(hostname) job ${JOB_ID:-?} $(date)  CUDA_VISIBLE_DEVICES=${CUDA_VISIBLE_DEVICES:-unset}"
nvidia-smi --query-gpu=name,memory.total,memory.used,driver_version --format=csv || true
echo "--- inside $VLLM_SIF"
mkdir -p "$T4TMPDIR/h" "$T4TMPDIR/t"
timeout 150 apptainer exec --nv --home "$T4TMPDIR/h:/root" -B "$T4TMPDIR/t:/tmp" "$VLLM_SIF" python3 - <<'PY'
import torch, vllm
print("vllm", vllm.__version__, "torch", torch.__version__, "cuda", torch.version.cuda)
print("cuda available", torch.cuda.is_available(), torch.cuda.device_count(), torch.cuda.get_device_name(0))
x = torch.randn(4096, 4096, device="cuda", dtype=torch.float16); print("matmul ok", float((x @ x).sum()) != 0)
PY
echo "exit=$?"
