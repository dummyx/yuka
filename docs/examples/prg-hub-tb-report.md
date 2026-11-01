# Harbor Hub slice on prg: six Terminal-Bench CPU-only tasks (2026-11-01)

Purpose: check that Yuka's scaffold setup and single-step analysis work on external Harbor Hub
tasks, at zero cluster cost. Config: `configs/experiments/prg-hub-tb.yaml` (mini-swe-agent 2.4.6,
step limit 60, Qwen3.8-27B-NVFP4 on Yuka's SGLang server on the RTX 5090, one request at a time,
task timeouts x6). Dataset: `terminal-bench/terminal-bench-cpu-only` (63 tasks, TB 4.0 era),
downloaded with `harbor datasets download ... -o datasets` on prg. Wall time 1 h 15 min.

| task | reward | hidden tests | end of trajectory | input / output tokens |
|---|---|---|---|---|
| html-js-filter | 0 | – | `ContextWindowExceededError` (65 577 > 65 536) | 417k / 60k |
| interleaved-vigenere | 0 | – | `ContextWindowExceededError` | 1 055k / 50k |
| production-planning | 0 | – | `ContextWindowExceededError` after 4 min | 210k / 13k |
| session-window-debug | 0 | 3 / 7 | `RepeatedFormatError`: three answers in a row hit the 8 192 output-token cap without a tool call | 594k / 61k |
| sound-change-cascade | 0 | – | `ContextWindowExceededError` | 538k / 43k |
| wal-recovery-ordering | 0 | **93 / 97** | submitted at step 24 after its own tests printed ALL PASS | 738k / 38k |

Readings:

1. **The scaffold works on Hub tasks**: task images (`python:*-slim`) pull, mini-swe-agent installs
   at trial start, the host-network overlay reaches the server, verifiers run, trajectories and
   workspaces are collected. Harbor warns that the overlay is not applied to separate verifier
   containers; these tasks do not need it.
2. **Our prg configs lied about the context window.** The prg profile serves `context-length:
   65536`, but every prg experiment config declared `max_tokens: 131072 / max_input_tokens:
   120000` (copied from the TSUBAME profile, which really serves 131072). mini-swe-agent has no
   context compaction, so four of six trials died at ~65.5k input tokens. The chain tasks never
   got near that, which is why the pilots did not show it. Fixed: the prg configs now declare
   65536 / 57344. Terminus-2 compacts from `model_info.max_tokens`, so the honest value matters
   for it as well.
3. **A 27B open model is not hopeless on TB 4.0 tasks**: wal-recovery-ordering passed 93 of 97
   hidden tests in 24 steps (the 4 failures are ordering invariants under concurrent commits).
4. **Reasoning-length cap**: session-window-debug's agent produced three consecutive answers that
   exhausted 8 192 output tokens without reaching a bash call; mini-swe-agent aborts on the third.
   For reasoning models the output cap should be larger, or thinking should be bounded.
5. **Read verifier messages carefully**: session-window-debug's four failures all say
   "privilege-dropped worker did not report success". That is the task's own harness wording for
   *any* failing test (each test runs in a forked child dropped to `nobody`; the three passing
   tests went through the same path), so it is a genuine 3 / 7 partial solution, not a sandbox
   limitation on prg.

## What `yuka analyze` sees on Hub tasks

`uv run yuka analyze jobs/prg-hub-tb__mswea__qwen3.8-27b__vanilla --task-root datasets/terminal-bench-cpu-only --no-tools`
(prg, `analysis/hub-tb/`):

| layer | result |
|---|---|
| outcome | 6 trials, mean reward 0, 4 with exceptions, mean 636k tokens and 628 agent-seconds per trial |
| trajectory | loads: 16.8 agent steps on average, rework ratio 1.11, error rate 0.13, no test runs detected, one overclaim flag (html-js-filter claimed progress right before the context overflow) |
| near misses | empty: Terminal-Bench verifiers write `verifier/ctrf.json` (e.g. 93 / 97 for wal-recovery-ordering), not Yuka's `reward.json` with `step_pass_frac` |
| code quality, design, reference distance | empty: Hub tasks do not declare Yuka's `/app -> workspace` artifact, so no workspace snapshot is collected, and there is no cumulative reference solution to compare against |

Two small loader changes would close most of this gap: read `ctrf.json` summaries as a fallback
for pass fractions, and let the experiment config add the workspace artifact (or snapshot the
agent container's working directory) for tasks that do not declare it.

Conclusion: Hub tasks are usable as a single-step external check of scaffolds and models, with
the context-length and output-cap settings corrected. They do not provide chains, so the
hand-off metrics still need Yuka's own tasks (or an issue-to-chain conversion, see
`docs/ideas.md`).
