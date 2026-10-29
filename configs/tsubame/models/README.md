# Model environments for TSUBAME runs

One file per model, sourced by `scripts/tsubame/job_harbor.sh` after `configs/tsubame.env`
(`qsub -v YUKA_MODEL_ENV=configs/tsubame/models/<name>.env`, or baked in by `yuka tsubame plan
--model-env`). They set the Hugging Face id, where the weights live (persistent `$MODELS_DIR`, or
node-local `$T4TMPDIR` for weights that do not fit the quota), the served name, tensor parallel,
context length and the resource type the model needs. `YUKA_MODEL_LABEL` becomes part of the
Harbor job names, so one experiment file (`configs/experiments/tsubame-smoke.yaml`) serves every
model.

| file | model | weights | where | resource |
|---|---|---|---|---|
| qwen3.8-27b-fp8 | Qwen/Qwen3.8-27B-FP8 | 31 GB | persistent | node_q (TP 1); node_f with VLLM_TP=4 only for high concurrency |
| qwen3.8-flash-next-fp8 | Qwen/Qwen3.8-Flash-Next-FP8 | 186 GB | node-local per job | node_f (TP 4) |
| qwen3.5-9b | Qwen/Qwen3.5-9B | 18 GB | persistent | node_q |
| qwen3.5-4b | Qwen/Qwen3.5-4B | 8 GB | persistent | node_q |
