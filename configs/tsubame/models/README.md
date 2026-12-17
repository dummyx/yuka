# Model environments for TSUBAME runs (updated 2026-12-17)

E44 completed cleanly on 2026-12-06 (`qwen3.8-27b-fp8-rmed` and `qwen3.6-35b-a3b-tp1`; [E44 result](../../../docs/experiments/04-strategies-models-quoted-protocol.md#e44-result-2026-12-08)). [E57](../../../docs/experiments/05-benchmark-v2.md#e57-readout) finished on 2026-12-17 with three deployed configurations on `node_q=1` (`TP=1`) — `Qwen3.8-27B-FP8`, `thinkingmachines/Inkling-2-Mini` and `RedHatAI/Muse-Glimmer-30B-FP8-block`. Model contrasts include differences in deployed precision and configuration. The [paper plan](../../../docs/research/paper-blueprint-2026-12.md) documents their scope.

One file per model, sourced by `scripts/tsubame/job_harbor.sh` after `configs/tsubame.env`
(select the model file with `yuka tsubame plan --model-env`). They set the Hugging Face id,
where the weights live (persistent `$MODELS_DIR`, or
node-local `$T4TMPDIR` when `$HOME`'s 125 GB quota is full), the served name, tensor parallel,
context length, model-specific vLLM parser flags, and the resource type. `YUKA_MODEL_LABEL` becomes
part of the Harbor job names, so one experiment file serves every model without mixing precisions or
reasoning settings.

## Active 1-GPU (`node_q=1`, `TP=1`, `131,072` context) models

| file | model (release, license) | weights | container (`VLLM_SIF`) | parsers & notes |
|---|---|---|---|---|
| `qwen3.8-27b-fp8-rmed.env` | `Qwen/Qwen3.8-27B-FP8` (2026-08, Apache-2.0; dense) | 29 GB FP8 | `vllm-openai-v0.32.0.sif` | `qwen3` / `qwen3_coder`, effort `medium`, `thinking_token_budget: 8192`; staged |
| `qwen3.6-35b-a3b-tp1.env` | `Qwen/Qwen3.6-35B-A3B` (2026-04, Apache-2.0; MoE) | 67 GB BF16 | `vllm-openai-v0.32.0.sif` | `qwen3` / `qwen3_coder`, `thinking_token_budget: 8192`; **791,434 KV tokens** measured on 1×H100 (job 9618209); staged |
| `inkling-2-mini.env` | `thinkingmachines/Inkling-2-Mini` (2026-11-20, Apache-2.0; looped MoE 26.4B-A3.4B) | ~20 GB NVFP4+MXFP8 | `vllm-openai-inkling-2-mini.sif` (from `vllm/vllm-openai:inkling-2-mini`; the recipe asks for `vllm >= 0.35.0`, unreleased on 2026-12-02) | `inkling` / `inkling`, effort `medium` (template `reasoning_effort`, `0.7`; default `high`, `0.9`); stage after E44 finishes and verify with free `job_gpu_trial_tp1.sh` |
| `muse-glimmer-30b-fp8.env` | `RedHatAI/Muse-Glimmer-30B-FP8-block` (`meta-models/Muse-Glimmer-30B`, 2026-08-10, Apache-2.0; 29.6B dense) | ~34 GB FP8 | `vllm-openai-v0.32.0.sif` (`vllm >= 0.28.0`) | `muse_glimmer` / `muse_glimmer`, `--generation-config auto`, `image: 0`; effort through the template variable `reasoning_strength` (set to `medium`; default `high`), not `reasoning_effort`; stage after E44 finishes |
| `muse-glimmer-30b.env` | `meta-models/Muse-Glimmer-30B` (2026-08-10, Apache-2.0; 29.6B dense) | ~60 GB BF16 | `vllm-openai-v0.32.0.sif` (`vllm >= 0.28.0`) | BF16 variant of Muse-Glimmer-30B, effort as in the FP8 file; swap inactive weights before persistent staging (`$HOME` 125 GB quota) |

### Re-checked against primary sources on 2026-12-02

Read on 2026-12-02: the model cards and `chat_template.jinja` / `generation_config.json` of
`thinkingmachines/Inkling-2-Mini`, `RedHatAI/Muse-Glimmer-30B-FP8-block` and `meta-models/Muse-Glimmer-30B` on
huggingface.co; `recipes.vllm.ai/thinkingmachines/Inkling-2-Mini` and `recipes.vllm.ai/meta-models/Muse-Glimmer-30B`;
the vLLM blog post of 2026-11-20 on Inkling 2 Mini; the tag list of `vllm/vllm-openai` on Docker Hub; the vLLM
release page; the reasoning-output and tool-calling pages of `docs.vllm.ai`.

- **Confirmed.** All repositories are public and Apache-2.0. Inkling-2-Mini: released 2026-11-20, 26.4B total and
  3.4B active (the recipe says 3.5B), one 19.5 GB weight file (20.2 GB repository), NVFP4 + MXFP8, H100 named as
  verified hardware; the recipe caps the context at 262,144 on H100 (Yuka serves 131,072). Muse-Glimmer-30B: released
  2026-08-10, about 29.6B dense, context 131,072+; the FP8-block repository is 34.4 GB. Parser names and
  `--generation-config auto` are as in the files. The image tags `vllm/vllm-openai:inkling-2-mini` (pushed
  2026-11-20) and `vllm/vllm-openai:muse-glimmer` (updated 2026-11-23) exist.
- **Corrected.** The Muse-Glimmer templates read `reasoning_strength` and have no `reasoning_effort` variable; both
  Muse files asked for `{"reasoning_effort": "medium"}`, which the template would have ignored (served at `high`).
  They now set `reasoning_strength`. Nothing was run with the old value.
- **Open before any paid run** (each is settled by the free trial job, which the user submits):
  1. *Which effort level per model.* The Muse recipe recommends `high` or `xhigh` for coding and agentic work;
     Inkling's default is `high`; the 27B runs at `medium` and the 35B-A3B at its template default. The level of each
     model is part of the v2 run's design and is fixed in its record before the run.
  2. *The thinking budget.* The vLLM documentation says `thinking_token_budget` needs `--reasoning-config`; the
     profile passes none and the probe has confirmed enforcement only for the two Qwen models. The trial's probe line
     decides for Inkling and Muse.
  3. *The Muse container.* The recipe names `vllm >= 0.28.0`, the FP8 card the image `vllm/vllm-openai:muse-glimmer`;
     the staged SIF is v0.32.0. The newest vLLM release is v0.34.0 and none of its notes read here names Muse Glimmer
     or Inkling, so whether v0.32.0 carries the `muse_glimmer` parsers is not known until the trial starts the server.
  4. *The Inkling container is a pre-release build.* The recipe asks for `vllm >= 0.35.0`, "not released yet", and
     otherwise a nightly; the named tag is the reproducible choice, and the SIF built from it is the record.
  5. *Sampling.* `generation_config.json` gives temperature 1.0 for Inkling and temperature 1.0, top_p 0.95,
     top_k 64 for Muse (the Muse recipe says not to run greedy). `inkling-2-mini.env` does not set
     `VLLM_GENERATION_CONFIG`; which sampling values reach each model is to be read from the trial's server log.
  6. *Tool calls with Inkling.* Its card says the model "is less reliable than larger models at following detailed
     instructions" when using tools; the canary and the tool probe of the trial are the first check.

## Historical / parked configs

| file | model | weights | resource | status |
|---|---|---|---|---|
| `qwen3.8-27b-fp8.env` | `Qwen/Qwen3.8-27B-FP8` | 29 GB | `node_q` | unbudgeted `xhigh` default used up to 2026-11-09 (superseded by `-rmed`) |
| `qwen3.6-35b-a3b.env` | `Qwen/Qwen3.6-35B-A3B` | 67 GB | `node_h` (`TP=2`) | retired 2026-11-29 after `node_h` 128 h starvation (superseded by `-tp1`) |
| `qwen3.8-flash-next-fp8.env` | `Qwen/Qwen3.8-Flash-Next-FP8` | 186 GB | `node_f` (`TP=4`) | parked (exceeds 125 GB `$HOME` quota without paid group disk) |
| `qwen3.5-9b.env`, `qwen3.5-4b.env` | `Qwen/Qwen3.5-9B`, `Qwen/Qwen3.5-4B` (2026-02) | 18 GB, 8 GB | `node_q` | used only in initial Oct/Nov runs; weights removed from `$HOME/yuka-gs` on 2026-11-29 |
