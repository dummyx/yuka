# Serving environments

`yuka serve` runs the inference server the agents talk to (see `src/yuka/serving.py`,
profiles in `configs/serving/`).

* `sglang-0.5.20-linux-x86_64-py312.lock.txt` – hash-locked SGLang 0.5.20 environment
  (torch 2.13 + CUDA 13, FlashInfer) verified on the RTX 5090 by the September toolkit.
  `yuka serve install --profile prg-rtx5090-sglang` recreates it with
  `uv pip sync --require-hashes`; the profile defaults to the already-installed copy at
  `/home/xie/yuka/.venv-sglang`.
* `sglang.in` – the single top-level requirement the lock was compiled from.

On TSUBAME the server runs from a SIF (`vllm/vllm-openai` or `lmsysorg/sglang`) inside the
allocation; see `configs/serving/tsubame-*.yaml` and `docs/tsubame.md`.
