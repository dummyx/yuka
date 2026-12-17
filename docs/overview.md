# Yuka: Research and Architecture Overview (2026-12-17)

> **Purpose of this guide.** Yuka's repository keeps historical design decisions and 57 experiment records (`E01`–`E57`) intact for pre-registration traceability. This document synthesizes the entire research program and codebase into one self-contained guide: what Yuka studies, how its research question evolved, how the benchmark and its metrics work, what the experiments found (and did not find), and where everything lives in the repository.
>
> **Verification note (2026-12-17).** Every empirical figure, model specification, date, $p$-value, confidence interval, and caveat below is verified directly against the repository's primary records: [`paper/main.tex`](../paper/main.tex), [`paper/generated/`](../paper/generated/), [`docs/status.md`](status.md), [`docs/design.md`](design.md), [`docs/experiments/`](experiments/README.md), [`docs/research/paper-blueprint-2026-12.md`](research/paper-blueprint-2026-12.md), and [`configs/tsubame/models/README.md`](../configs/tsubame/models/README.md). Pre-registered confirmatory results are explicitly separated from post-hoc, exploratory, or descriptive observations.

---

## 1. Executive Summary

### What Yuka is

**Yuka** benchmarks ***ways of using* coding agents** — not just models. A configuration is a cell in a three-axis factorial matrix:

$$\text{Agent Scaffold} \times \text{Open-Weight Model} \times \text{Usage Strategy}$$

Rather than collapsing performance into a single pass/fail leaderboard score, Yuka reads a **construct-validated, multi-layer quality profile** for each configuration: hidden-suite strict pass and earlier-suite regression, specification-derived behaviours missed (probe suites), seeded-defect detection of the agent's own tests, deterministic algorithmic scaling and heap retention, traditional static code-quality metrics and change hygiene, and trajectory/cost diagnostics.

The benchmark is built on five Python software projects (`ratelimit`, `txnledger`, `jpatch`, `gridcalc`, `cronspec`) spanning **17 sequential maintenance steps** in whole-chain mode and **11 controlled single-step tasks** (5 greenfield + 6 frozen-reference brownfield) in **Benchmark v2**. It is implemented as a thin layer over [Harbor](https://harborframework.com) (v0.25), running under Docker on a local RTX 5090 workstation (`prg`) and under Apptainer/Singularity on TSUBAME 4.0 H100 GPUs.

### Core thesis of the manuscript

The current manuscript ([`paper/main.tex`](../paper/main.tex), *"When Do Better Agent-Written Tests Lead to Better Software?"*) follows the role of agent-written tests across **three distinct engineering decisions**:

1. **Defect detection (what the suite catches).** Asking an agent for test-driven development (`tdd`) reliably and substantially increases reference-validated seeded-defect detection across **8 independent pre-registered replications**:
   - In **E57** (2,112 attempts across 11 tasks, 3 model families, and 2 scaffolds), `tdd` raised seeded-defect detection by **`+12.18` percentage points** over `vanilla` (`V1`, Holm $p = 0.0004$).
   - In whole-chain **E44** (256 runs across 4 prespecified chains), `tdd` raised detection by **`+29.5` pp** (Holm $p = 0.0002$); in **E55** (72 fresh blocks), by **`+21.38` pp** (`S4`, Holm $p = 0.0002$).
   - However, a post-hoc task breakdown of E57 shows the detection gain is concentrated on initial greenfield tasks (**`+22.48` pp**) versus brownfield maintenance tasks (**`+3.54` pp**). On the six brownfield tasks, the share of stated behaviours missed changed by only **`-1.09` pp** (95% CI `[-2.69, +0.43]`), falling inside the pre-registered **`±5` pp** equivalence margin (`V8`).

2. **Candidate selection (choosing between two attempts).** Even when a single attempt's implementation fails, a stronger test suite could help pick the better of two candidate runs. In exploratory post-hoc replay of **E54** (80 blocks on brownfield `txnledger/audit`), unprivileged zero-shim **mutual cross-testing** — running each candidate's self-passing tests against its sibling with no hidden tests — lifted `tdd` strict pass from **`38/80` (47.5%) to `51/80` (63.8%)**, reversing a static Ruff lint penalty that had anti-selected passing defensive code in 22 vs. 11 finished split blocks.
   - **Confirmatory replication failed to establish superiority.** Across 72 fresh blocks on three tasks (**E55**), cross-testing changed `tdd` from **`44/72` (61.1%) to `45/72` (62.5%)** (`+3/−2`, `S1`, Holm $p = 1.0$) and landed at **`45/72`** vs. **`52/72` (72.2%)** for cross-tested `vanilla` (`S2`, `−9.72` pp, Holm $p = 0.889$, TOST bounds `[-32.15, +13.78]` pp outside `±15` pp). Across 3 model families in **E57**, cross-tested two-attempt `tdd` differed from static two-attempt `vanilla` by **`+1.39` pp** on brownfield strict pass (`V9`) and **`−0.67` pp** on missed share (`V10`), both Holm $p = 1.0$ (inconclusive).
   - **Two failure modes explain the gap:**
     - *Shared misunderstanding on greenfield tasks:* Failing `tdd` runs often encode the same specification mistake into both code and tests (`55.6%` on `jpatch/apply` and `60.0%` on `gridcalc/formulas` had reference-failing assertions in E55). In **E55 block 39**, the spec required Booleans concatenated with text to render as `TRUE`/`FALSE`. The failing candidate used `True`/`False` and wrote **4** checks enforcing it; the passing candidate used uppercase and wrote **2** checks. Cross-testing rewarded the wrong candidate (`172/174` passed vs. `150/154`).
     - *Sparse firing and matched `Oracle@2` on brownfield tasks:* Where public APIs are frozen, cross-testing is far more accurate when it fires (**`12/14` = 85.7%** zero-shim, **`13/14` = 92.9%** assertion-only on E57 brownfield splits), but **`17/31`** split pairs fell back to the static selector, and recovering the static Ruff penalty merely tied `best-of-2 vanilla` because both arms shared nearly identical `Oracle@2` (`71.5%` vs. `70.1%`).
   - Separately, in E57 `V7`, **single-attempt `tdd`** (`~37k` output tokens) passed `2.43` pp less often on brownfield tasks than **two-attempt static `best-of-2 vanilla`** (`~71k` output tokens; 95% CI `[-7.64, +2.78]` pp), satisfying the registered **`±10` pp** equivalence margin (though it would be inconclusive under a stricter `±5` pp tolerance).

3. **Downstream maintenance protection (preserving earlier behaviour).** Two studies separate *inheriting a strong suite* from *originating a repository under TDD*:
   - **Fixed starting code (E51):** On six selected, regression-prone `jpatch` bases, handing vanilla successors a strong inherited test suite instead of an import check cut earlier-suite regressions from **`10/48` (20.8%) to `1/48` (2.1%)** (`−18.75` pp, Holm $p = 0.0205$; five of the nine prevented failures came from one base). It did **not** establish improvement in removing seeded latent defects (`35/48` vs. `30/48`, Holm $p = 0.547$) or in killing new-step mutants (`0.0047` vs. `0.0030`, Holm $p = 0.753$).
   - **Organic multi-step continuation (E56):** Following all 18 E55 `jpatch/apply` blocks where both selected `tdd` and `vanilla` repositories passed step 1, two blinded `vanilla` successors maintained each of the 36 repositories across three further steps (`diff → merge → sequences`; 72 continuations). TDD-origin final suites still detected **`3.3×`** more final-step mutants (**`23.33%` vs. `7.04%`**, `A3`, Holm $p = 0.00345$), yet **did not reduce regressions** (**`44.4%` vs. `36.1%`**, `A1`, Holm $p = 1.0$; post-hoc 95% paired bootstrap CI `[-16.7, +33.3]` pp). Descriptively, **`0/36` vs. `0/36`** regressions occurred at `diff` (where step-1 `apply` tests directly protect the surface), while **`15/36` vs. `13/36`** occurred at `sequences` on newly added `diff`/`merge` features left untested by unprompted `vanilla` maintainers.
   - **Takeaway:** **One-shot front-loaded TDD does not self-sustain** under unprompted vanilla maintenance. Whether prompting successors to extend tests at *every* step cuts regressions is the direct open follow-up experiment ([`docs/research/paper-blueprint-2026-12.md`](research/paper-blueprint-2026-12.md)).

### Important headline caveat on reference code

On **2026-11-24**, it was recorded that **every chain's reference (`oracle`) solution was written by a language model, not by a human**. Older experiment logs and the metric identifier `HumanBase` retain the word `"human"` as originally written, but Yuka contains **no human-written code** and makes **no human-versus-agent claim**.

---

## 2. Three-Phase Evolution of the Research Program (Oct–Dec 2026)

Because [`docs/design.md`](design.md) and [`docs/experiments/`](experiments/README.md) preserve superseded text verbatim to keep pre-registered statements tamper-evident, reading them is easiest when grouped into three phases:

| Phase | Period | Key experiments | Central framing | Major empirical lesson & pivot |
|---|---|---|---|---|
| **Phase 1: Cross-Agent Hand-Off Maintainability** | 2026-10-28 to 2026-11-20 | `E01`–`E26`, `E30`, `E32`, `E35` | `Maint(P→S)` matrix: is agent code harder for *other* agents to extend than reference code? (`MaintGap`, `SelfBias`, `Size asymmetry`) | On **passing** prefixes, maintainer capability dominates (`27B` `76/88` vs. `9B` `20/88`, `E25`), `SelfBias ≈ 0` (`162/201` same scaffold vs. `170/201` other, `E18`), and `MaintGap ≈ 0`. Real loss comes from **inherited failures** (`E30`: `12/74` from failed step 1 vs. `53/70` from passing) and **missing prior specs** (`E32`/`E35`: quoting earlier requests cut `jpatch/sequences` regressions from `18/124` to `2/80`). Triggered the mandatory **quoted protocol** (2026-11-19). |
| **Phase 2: Multi-Layer Quality & Construct Validity** | 2026-11-18 to 2026-12-08 | `E27`–`E49`, `Q2` audit | **Reframing (2026-11-18):** evaluate *ways of using* coding agents by a gated multi-layer quality profile; hand-off is just one candidate probe. | Authored spec-derived **probe suites**, **reference-validated defect mutants**, and **PEP 669 scaling probes**. The **Q2 audit** (762 hand-off attempts / 758 scored / 264 repeated runs on passing code; 424 chain profiles) showed single-successor hand-off strict pass on passing code has near-zero repeatability (`ICC(1,1)` `−0.25` to `+0.38`; archived pooled standardized `−0.04`) and dropped it as a codebase score. Ran whole-chain factorial matrices on `prg` (`E42`+`E48`+`E49`, 256 chains) and TSUBAME (`E44`, 320 chains). |
| **Phase 3: Benchmark v2 & Causal Mechanism Studies** | 2026-11-29 to 2026-12-17 | `E50`–`E57`, `v2-pilot` | **Benchmark v2 (2026-11-29/30):** separate single-step creation and maintenance from multi-step cascading failures; test causal mechanisms of tests. | Whole chains compound early errors, and `Qwen3.6-35B-A3B` sat at the floor on 4/5 chains (`13/160`). Built 11 controlled single-step tasks (5 greenfield + 6 frozen-reference brownfield), onboarded two non-Qwen open-weight families on 1×H100 `node_q=1`, ran causal hand-off and selection RCTs on `prg` (`E51`, `E54`–`E56`), calibrated on TSUBAME (`tsubame-v2-pilot`, 576 trials), and completed confirmatory **E57** (2,304 trials) and [`paper/main.tex`](../paper/main.tex). |

---

## 3. Factorial Design: Scaffolds, Models, Strategies, and Task Suites

### 3.1 Agent scaffolds

Yuka uses two Harbor-integrated scaffolds covering the two primary agentic action spaces while fitting cleanly inside TSUBAME's `64 MiB` Apptainer `--writable-tmpfs` limit (custom wrappers in [`src/yuka/harbor/agents.py`](../src/yuka/harbor/agents.py)):

| Scaffold | Label | Wrapper class | Interaction paradigm | Notable empirical behaviour |
|---|---|---|---|---|
| `mini-swe-agent` | `mswea` | `MiniSweAgentMcpFix` | Stateless OpenAI tool-calling bash loop | Uses **`3.82k` fewer output tokens/step** than Terminus-2 in E57 (`V6`, Holm $p = 0.0004$; `34k` vs. `38k`); kills stray processes on step timeout. |
| `Terminus-2` | `terminus2` | `Terminus2KillOnCancel` | Stateful interactive `tmux` terminal | Tears down and recreates its `tmux` session cleanly across step boundaries; more verbose in tokens (`165k` vs. `116k`/chain in E44). |

### 3.2 Open-weight models and serving regimes

**Strict non-pooling rule:** Yuka **never** pools runs across mismatched quantization, context limits, thinking budgets, or prompt protocols (unquoted vs. quoted earlier requests; calibration pilot vs. confirmatory matrix).

| Regime / host | Runtime & limits | Model ID (license, release) | Architecture / precision | Role & key notes |
|---|---|---|---|---|
| **TSUBAME 4.0 Benchmark v2** (`node_q=1`, 1×H100 94 GB, `TP=1`) | Apptainer `vllm-openai-v0.35.0.sif`, `131,072` context, `8,192` thinking tokens/reply, `16,384` max reply, `150k` output tokens/step, `60` calls/turns | `thinkingmachines/Inkling-2-Mini` (Apache-2.0, 2026-11-20) | Looped MoE `26.4B` total / `~3.4–3.5B` active; mixed NVFP4+MXFP8 (`18.24 GiB` loaded) | **E57 & v2-pilot:** `inkling` parsers, effort `medium`, `430,761` KV tokens. Strongest strict pass (`0.91` all / `0.87` BF). |
| Same | Same | `Qwen/Qwen3.8-27B-FP8` (Apache-2.0, 2026-08) | Dense `27B` FP8 (`~29 GB`) | **E57 & v2-pilot:** `qwen3`/`qwen3_coder` parsers, effort `medium`. Strict pass `0.85` all / `0.80` BF. |
| Same | Same (plus dedicated [`muse-glimmer-vllm.yaml`](../configs/tsubame/models/muse-glimmer-vllm.yaml)) | `RedHatAI/Muse-Glimmer-30B-FP8-block` (`meta-models/Muse-Glimmer-30B`, Apache-2.0, 2026-08-10) | Dense `29.6B` block FP8 (`32.39 GiB` loaded) | **E57 & v2-pilot:** `muse_glimmer` parsers, `reasoning_strength: medium`, channel-scoped `--reasoning-config` (`" to=self<|message|>"` .. `"<|eom|>"`) for `thinking_token_budget` enforcement, `2,720,901` KV tokens. Strict pass `0.45` all / `0.21` BF. |
| **TSUBAME 4.0 whole-chain** (`E44`) | `vllm-openai-v0.32.0.sif`, same `131k` budgeted regime | `Qwen/Qwen3.8-27B-FP8` vs. `Qwen/Qwen3.6-35B-A3B` (Apache-2.0, 2026-04) | Dense FP8 vs. MoE BF16 (`67 GB`, `791,434` KV tokens) | `27B` passed `92/160` whole chains; `35B-A3B` passed `13/160` (at floor on 4/5 chains). Earlier pilots also tested `Qwen3.5-9B`, `4B`, and parked `Qwen3.8-Flash-Next`. |
| **Workstation `prg`** (1×RTX 5090 32 GB) | Docker + host-network overlay, SGLang `0.5.20`, `65,536` context, **no** thinking-token cap | `RadixArk/Qwen3.8-27B-NVFP4` (and `Qwen3.5-9B` in `E22`, `E25`–`E26`, `E30`, `E37`) | Dense `27B` NVFP4 (`9B` for size-asymmetry studies) | Used for `E42`/`E48`/`E49` (256 chains), `E50`–`E51`, `E54`–`E56`. Zero TSUBAME point cost. |

### 3.3 Usage strategies and unprivileged selection baselines

Prompt templates live in [`configs/strategies/`](../configs/strategies/). Every comparison estimates the effect of *assigning* a prompt (intention-to-treat); actual adherence varies.

- **`vanilla`:** No extra process instruction.
- **`plan-first`:** Requests a written plan before editing. Achieved the lowest descriptive brownfield missed share in E57 (`0.052` vs. `0.076` vanilla), driving the omnibus strategy test `V5` (Holm $p = 0.0298$, though with `43.3×` smaller sum of squares than model choice `V4`; no pairwise test registered).
- **`tdd`:** Requests a failing test for each requirement, a minimal implementation, a full test run, and refactoring, with tests retained.
- **`maintainer`:** Requests small cohesive modules, boundary validation, and documentation for a successor. Consistently lowers mean cyclomatic complexity (`−0.3438` in E57 `V2`, Holm $p = 0.0004$), at the cost of higher brownfield rewrite share (`0.087` vs. `0.070`) and over-validation on underspecified edge cases (all `30/30` failed `hello-yuka` canaries in E57 were `maintainer` raising `ValueError` for `n <= 0`).
- **Unprivileged two-attempt baselines (`Q5`):**
  - *Static blind selector (`best-of-2 vanilla` / `tdd-bo2-static`):* Pairs consecutive attempts and chooses strictly via runtime-observable signals: `normal ending → non-empty code → fewer Ruff violations → lower duplication` (summing both attempts' tokens).
  - *Zero-shim mutual cross-test selector (`tdd-bo2-crosstest`):* When both finished siblings have self-passing `tests/` suites with `>1` test, runs each sibling's tests against the other's code (`PYTHONHASHSEED=0`, 30 s timeout, zero hidden tests, zero task shims) and picks the higher pass fraction, falling back to the static rule on ties or ineligible pairs.

### 3.4 Task suites: 5 Python projects, 17 chain steps, 11 Benchmark v2 tasks

| Project | Domain | Sequential chain steps (`tasks/chains/`) | Probe suite (`scripts/probes/`) | Validated defect mutants (total: **205**) | Benchmark v2 tasks (`scripts/build_v2_suite.py`) |
|---|---|---|---|---:|---|
| `ratelimit` | Token bucket, per-key windows, bounded-memory expiry | `bucket → keyed → hardening` (3) | `probe_ratelimit_bucket.py`, `probe_ratelimit_later.py` (`+145` / `+71` checks) | 32 | GF: `bucket`; BF: `hardening` (from `keyed`) |
| `txnledger` | Double-entry ledger, multi-currency, JSON persistence, audit | `core → currency → persistence → audit` (4) | `probe_txnledger_core.py`, `_later.py` (`+160` / `+106`), `_audit.py` (`56`; 437 checks / 45 groups at `audit`) | 33 (19 + 14 at `audit`) | GF: `core`; BF: `audit` (from `persistence`) |
| `jpatch` | JSON Patch apply, structural diff, 3-way merge, sequences | `apply → diff → merge → sequences` (4) | `probe_jpatch.py` (147 checks / 30 groups) | 60 | GF: `apply`; BF: `sequences` (from `merge`) |
| `gridcalc` | Spreadsheet formula parser/eval, incremental recalc, row/col restructure | `formulas → recalc → restructure` (3) | `probe_gridcalc.py` (294 / 341 / 433 checks) | 52 | GF: `formulas`; BF: `recalc` (from `formulas`), `restructure` (from `recalc`) |
| `cronspec` | Cron expression parser, scheduler, DST/timezone handling | `parse → schedule → zones` (3) | `probe_cronspec.py` (283 checks / 39 groups) | 28 | GF: `parse`; BF: `zones` (from `schedule`) |

- **Whole chains (`tasks/chains/`):** Harbor multi-step tasks (`[[steps]]`) with cumulative hidden regression suites and **no early stopping**, capturing sequential compounding across steps.
- **Benchmark v2 (`tasks/v2-greenfield/`, `tasks/v2-brownfield/`):** Single-step tasks isolating initial creation from maintenance. Every brownfield task swaps `/app` to the **identical frozen cumulative reference snapshot** via `setup.sh` (preserving `.git/HEAD` and removing swap leftovers), quotes earlier step requests, and enforces all earlier hidden suites as regression checks.

---

## 4. Measurement Layers & Construct-Validity Findings (`Q1`–`Q6`)

Yuka follows the principle of **reporting a gated profile with no single composite score (`Q1`)**, and auditing each candidate measure for repeatability, discriminant validity, and specification alignment (`Q2`–`Q6`) before treating it as a headline metric.

| Layer | Implementation | What it measures | Construct-validity status & key finding |
|---|---|---|---|
| **Strict pass & regression** | `tests/run_tests.py`, [`src/yuka/analysis/loader.py`](../src/yuka/analysis/loader.py) | Current hidden suite and all earlier hidden suites pass (`reward == 1`); regression = any earlier suite broken. | **Valid as an attempt gate; dropped as a passing-codebase score.** In the recovered Q2 audit (264 repeated runs across 124 snapshot–successor groups), per-setting `ICC(1,1)` for strict pass ranged from **`−0.25` to `+0.38`** (archived pooled standardized `−0.04`, [`tab_q2_repeatability.tex`](../paper/generated/tab_q2_repeatability.tex)). |
| **Stated behaviours missed (`missed`)** | [`scripts/probes/`](../scripts/probes/), [`scripts/probe_steps.py`](../scripts/probe_steps.py) | Fraction of equal-weight spec-derived behaviour groups with ≥1 failing check (pinned to `PYTHONHASHSEED=0`). | Exposes latent spec gaps on hidden-passing code; validated against all 205 non-equivalent hidden-escaping mutants. Converges moderately with strict pass ($\rho_{\cdot\text{SLOC}} = -0.50$ in E57, $-0.35$ in E44). |
| **Tests left behind (`tests` / mutant kill)** | [`scripts/tests_left.py`](../scripts/tests_left.py), [`scripts/seeded/`](../scripts/seeded/) | Share of reference-validated defect mutants killed by agent tests **that pass on the reference** (no credit for reference-failing tests; 0 if no eligible tests). | Nearly orthogonal to implementation correctness and static style ($\|\rho_{\cdot\text{SLOC}}\| \le 0.1203$ across distinct metric families in E57; `+0.01` with strict pass). Combines suite *availability* and *effectiveness*. |
| **Algorithmic scaling & heap retention** | [`scripts/perf_probe.py`](../scripts/perf_probe.py), [`scripts/window_retention.py`](../scripts/window_retention.py) | Deterministic Python 3.12 PEP 669 VM instruction ratio $I(5N)/I(N)$ and `tracemalloc` peak/live heap ratio $M(5N)/M(N)$ (`ICC = 1.000`). Replaces noisy wall-clock timing. | Separates spec-implied $O(N^2)$ defects from unprompted scaling. In E57 `ratelimit/hardening`, live heap ratio stayed **`1.048–1.051×`** across `192/192` trials, while spec-implied $O(N^2)$ scaling occurred in **`163/192` (84.9%)** regardless of strategy (`0.25–0.29` overall). Excluded from greenfield claims (E52: no variation on 3 tasks; `RecursionError` on `formulas`). |
| **Static profile & change hygiene** | [`src/yuka/analysis/code.py`](../src/yuka/analysis/code.py), `structure.py`, `reference.py`, `hygiene.py` | SLOC, cyclomatic & cognitive complexity, LCOM4 cohesion, coupling, duplication, Ruff/Bandit, public-API recall, raw deletions, and `Rewrite share` (`hyg_lines_deleted / inherited_sloc`). | Descriptive. `Rewrite share` had archived standardized `ICC = +0.78` and responded to duplicated logic in E51 (`35.2%` vs. `15.1%` size control, Holm $p = 0.0002$). **Caveat:** on `ratelimit` in Q2, every successor deleted 1 line, so `ICC = +1.00` came purely from inherited SLOC variation; on other rows `ICC` ranged from `+0.28` to `+0.90`. Report alongside raw line deletions; assess preservation via earlier-suite regression. |
| **Trajectory, adherence & hygiene audits** | [`src/yuka/analysis/trajectory.py`](../src/yuka/analysis/trajectory.py), [`scripts/e44_q2_trajectory_audit.py`](../scripts/e44_q2_trajectory_audit.py), [`scripts/q6_test_audit.py`](../scripts/q6_test_audit.py), [`scripts/reward_hacking_audit.py`](../scripts/reward_hacking_audit.py) | Harbor ATIF traces: steps, tool mix, tokens, endings (`finished`, `budget`, `gave up`, `clock`), test-first ordering, and command-pattern flags. | **Adherence (E44, 1,064 traces):** `tdd` averaged `14.66` vs. `5.83` test runs/step and ran tests before editing in `204/265` vs. `82/265` steps, yet edited a **test file before a source file in only `19/265` (7.2%)** steps. **Reward hacking (1,672 trajectories across E44+E54+E55):** `0/1,672` root verifier probes and `0/1,674` workspace `skip`/`xfail` markers; high legacy "test-gaming" flag rates (`68.8%–100.0%`) were benign matches on ordinary workspace test paths (e.g., `pytest tests/...`). |

---

## 5. Summary of Major Experimental Results (`E44`, `E51`, `E54`–`E57`)

### 5.1 Consolidated confirmatory table

| Study | Host / regime | Scope & sample size | Key pre-registered contrasts & verdicts |
|---|---|---|---|
| **E44** | TSUBAME (`131k`, `v0.32.0`) | 2 Qwen models × 2 scaffolds × 4 strategies × 5 chains × 4 (`320` chains; `256` on 4 prespecified chains) | `tdd > vanilla` mutant kill **`+0.295`** (Holm $p = 0.0002$, **holds**); model on missed **`+0.293`** (Holm $p = 0.0002$, **holds**); strategy & scaffold on missed inconclusive (both Holm $p = 0.5153$). |
| **E51** | `prg` (`65k` NVFP4) | Matched 1-step hand-offs (`352` runs, vanilla successors) | Strong inherited tests vs. import check on 6 `jpatch` bases: regressions **`1/48` vs. `10/48`** (Holm $p = 0.0205$, **holds**). Duplicated logic vs. size control on `txnledger`: rewrite **`35.2%` vs. `15.1%`** (Holm $p = 0.0002$, **holds**). Seeded defect survival ($p = 0.547$) and new-step mutant kill ($p = 0.753$) not shown. |
| **E54** | `prg` (`65k` NVFP4, `terminus2`) | `80` blocks (`320` attempts) on `txnledger/audit`, equal-budget best-of-2 static | Static `tdd` `38/80` vs. static `vanilla` `49/80` (`−13.75` pp, $p = 0.126$, TOST `[-0.358, +0.096]` vs. `±0.15`; superiority **False**, equivalence **False**). *(Exploratory: cross-testing lifted TDD to `51/80`.)* |
| **E55** | `prg` (`65k` NVFP4, `terminus2`) | `72` fresh blocks (`288` attempts) across `audit`, `apply`, `formulas` | `S1` TDD CT vs. static (`44/72 → 45/72`, Holm $p = 1.0$, **False**); `S2` CT TDD vs. CT vanilla (`45/72` vs. `52/72`, Holm $p = 0.889$, TOST `[-32.15, +13.78]` pp, **False**); `S3` missed (`−0.0002`, Holm $p = 1.0$, **False**); `S4` mutant kill **`+0.2138`** (Holm $p = 0.0002$, **True**). |
| **E56** | `prg` (`65k` NVFP4, `terminus2`) | `18` paired jointly-passing E55 `jpatch/apply` blocks (`72` 3-step `diff→merge→sequences` vanilla continuations) | `A1` any regression (`44.4%` vs. `36.1%`, Holm $p = 1.0$, **False**; post-hoc 95% CI `[-16.7, +33.3]` pp); `A2` final missed (`0.189` vs. `0.174`, Holm $p = 1.0$, **False**); `A3` final mutant kill **`+0.1630`** (`23.33%` vs. `7.04%`, Holm $p = 0.00345$, **True**). |
| **E57** | TSUBAME (`131k`, `v0.35.0`) | 3 model families × 2 scaffolds × 4 strategies × 11 tasks × 8 (`2,112` v2 + `192` canaries = `2,304` trials) | **8/10 supported (`V1`–`V8`), 2 inconclusive (`V9`–`V10`).** See breakdown below. |

### 5.2 E57 prespecified contrasts (`V1`–`V10`) and factor hierarchy

| Statement | Layer (suite) | Obs. | Estimate / SS | Holm $p$ or 95% CI | Verdict |
|---|---|---:|---:|---:|---|
| **V1.** `tdd` > `vanilla` mutant kill | `tests` (all) | 1,054 | `+0.1218` | Holm `0.0004` | **Supported** |
| **V2.** `maintainer` < `vanilla` complexity | `cc_mean` (all) | 1,055 | `−0.3438` | Holm `0.0004` | **Supported** |
| **V3.** Model families differ on strict pass | `strict` (BF) | 1,143 | SS `+99.8110` | Holm `0.0004` | **Supported** |
| **V4.** Model families differ on missed | `missed` (BF) | 1,149 | SS `+3.8072` | Holm `0.0004` | **Supported** |
| **V5.** Strategies differ on missed | `missed` (BF) | 1,149 | SS `+0.0880` | Holm `0.0298` | **Supported** |
| **V6.** Scaffolds differ on output tokens | `tokens_k` (all) | 2,112 | `−3.8174` | Holm `0.0004` | **Supported** |
| **V7.** `tdd` ≡ `best-of-2 vanilla` strict (`±0.10`) | `strict` (BF) | 431 | `−0.0243` | `[-0.0764, +0.0278]` | **Supported** |
| **V8.** `tdd` ≡ `vanilla` missed (`±0.05`) | `missed` (BF) | 575 | `−0.0109` | `[-0.0269, +0.0043]` | **Supported** |
| **V9.** `tdd-bo2-crosstest` > `best-of-2 vanilla` strict | `strict` (BF) | 288 | `+0.0139` | Holm `1.0000` | Inconclusive |
| **V10.** `tdd-bo2-crosstest` < `best-of-2 vanilla` missed | `missed` (BF) | 288 | `−0.0067` | Holm `1.0000` | Inconclusive |

- **Model capability dominates correctness:** Across the six brownfield tasks, strict pass spanned **`0.87`** (`Inkling-2-Mini`), **`0.80`** (`Qwen3.8-27B-FP8`), and **`0.21`** (`Muse-Glimmer-30B-FP8`) (`V3`, Holm $p = 0.0004$). On brownfield `missed`, the between-model sum of squares was **`3.807`** (`V4`) vs. **`0.088`** between strategies (`V5`) — a **`43.3×`** ratio.
- **Strategies selectively move their target artifact:** `tdd` moved mutant detection (`V1`: **`+0.1218`**, Holm $p = 0.0004$) while staying equivalent to `vanilla` on brownfield `missed` (`V8`: **`−0.0109`**, 95% CI `[-0.0269, +0.0043]` vs. `±0.05`). `maintainer` lowered mean cyclomatic complexity (`V2`: **`−0.3438`**, Holm $p = 0.0004$). In E44's descriptive variance decomposition, strategy explained **`45.1%`** of mutant-detection variance and only **`0.4%`** of all-step pass variance (while model explained `27.6%` of pass and `27.2%` of missed, and scaffold explained `10.2%` of tokens).
- **Scaffolds move token cost:** `mini-swe-agent` spent **`3.82k` fewer output tokens/step** than `Terminus-2` (`V6`, Holm $p = 0.0004$).
- **Two-attempt equivalence vs. superiority:** `V7` confirmed single-attempt `tdd` is within `±10` pp of two-attempt static `best-of-2 vanilla` on brownfield strict pass (`−0.0243`, 95% CI `[-0.0764, +0.0278]`), while `V9` (`+0.0139`, strict pass) and `V10` (`−0.0067`, missed) for cross-tested two-attempt `tdd` vs. static two-attempt `vanilla` were both inconclusive (Holm $p = 1.0$).

### 5.3 E57 model-level means (descriptive, `n = 704` runs/model)

| Model configuration | Strict (All) | Strict (BF) | Reg. (BF) | Missed (BF) | Mutant kill | CC | Rewrite (BF) | Tokens (k) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `Inkling-2-Mini` | `0.91` | `0.87` | `0.01` | `0.019` | `0.10` | `5.09` | `0.064` | `43` |
| `Qwen3.8-27B-FP8` | `0.85` | `0.80` | `0.03` | `0.031` | `0.12` | `4.76` | `0.066` | `41` |
| `Muse-Glimmer-30B-FP8` | `0.45` | `0.21` | `0.28` | `0.146` | `0.02` | `6.17` | `0.094` | `23` |

---

## 6. Software Architecture, Pipeline Workflow, and Repository Map

### 6.1 End-to-end execution pipeline

```mermaid
flowchart LR
    CFG["configs/experiments/*.yaml"] --> MAT["yuka matrix"]
    TSK["tasks/chains/ & tasks/v2-*/"] --> MTR["yuka tasks materialize"]
    MAT --> RUN["harbor run\n(Docker / SingularityPrebaked)"]
    MTR --> RUN
    SRV["yuka serve\n(SGLang / vLLM Apptainer)"] --> RUN
    RUN --> JOB["jobs/job/trial/\ntrajectory.json, reward.json,\nartifacts/workspace/"]
    JOB --> HO["yuka handoff compile\n(derived successor tasks)"]
    HO -.-> RUN
    JOB --> AN["yuka analyze"]
    JOB --> PRB["probe_steps.py\ntests_left.py\nperf_probe.py"]
    AN --> OUT["analysis/name/\nCSV, JSON, report.md"]
    PRB --> V2P["v2_profile.py /\nmatrix_profile.py"]
    V2P --> OUT
    OUT --> EX["scripts/build_paper_exhibits.py"]
    EX --> PAP["paper/generated/*.tex\n& paper/main.tex"]
```

Key Harbor/HPC integration details:
- [`src/yuka/harbor/envs.py`](../src/yuka/harbor/envs.py) provides `DockerSafeNames` (sanitizing compose project names) and `SingularityPrebaked` (auto-wired for `type: singularity` in [`src/yuka/matrix.py`](../src/yuka/matrix.py)), which patches Harbor 0.25.0's staged `bootstrap.sh` so pre-baked Yuka SIFs skip its unconditional `apt-get update -qq`, preventing 900 s `EnvironmentStartTimeoutError` stalls under TSUBAME outbound-NAT congestion while bounding fallback installs to `timeout 30`.
- [`src/yuka/serving.py`](../src/yuka/serving.py) manages the model server lifecycle (`yuka serve start/env/stop`), generates a per-run API key, and waits for `/health` plus a live tool-call and `thinking_token_budget` probe.

### 6.2 Repository map

| Path | Tracked? | Contents |
|---|---|---|
| [`src/yuka/`](../src/yuka/) | Yes | Core package: `cli.py`, `matrix.py`, `strategies.py`, `handoff.py`, `tasks.py`, `images.py`, `serving.py`, `harbor/` (agents, envs, metrics, plugins), `analysis/` (loader, code, structure, reference, hygiene, trajectory, maintainability, stats, report). |
| [`tasks/`](../tasks/) | Yes (`derived/` ignored) | `dev/` (smoke/canary), `chains/` (5 multi-step chains), `first-steps/`, `chains-2/`, `v2-greenfield/` (5 tasks), `v2-brownfield/` (6 tasks). |
| [`configs/`](../configs/) | Yes (`harbor/generated/` ignored) | `experiments/*.yaml` (and locked `tsubame-v2-statements.json`), `strategies/*.yaml` + prompts, `serving/*.yaml`, `tsubame/models/*.env` & `muse-glimmer-vllm.yaml`. |
| [`scripts/`](../scripts/) | Yes | `prg/` (workstation runners), `tsubame/` (staging, CPU rehearsal, GPU trial/smoke, job templates), `probes/` (spec-derived probe suites), `seeded/` (mutant tooling & `equivalent.json`), `build_v2_suite.py`, `probe_steps.py`, `tests_left.py`, `perf_probe.py`, `v2_profile.py`, `build_paper_exhibits.py`, and study-specific readout scripts. |
| [`docs/`](../docs/) | Yes | This overview (`overview.md`), [`status.md`](status.md), [`design.md`](design.md), [`tsubame.md`](tsubame.md), [`related-work.md`](related-work.md), [`experiments/`](experiments/README.md) (`01`–`05`), [`research/`](research/) (surveys & paper blueprint), `examples/`. |
| [`paper/`](../paper/) | Yes (`build/` ignored) | [`main.tex`](../paper/main.tex), `references.bib`, `generated/*.tex` (auto-generated tables/figures/macros), `q2-2026-12-17.sha256`. |
| [`tests/`](../tests/) | Yes | Unit and integrity tests (101 tests covering chains, v2 suite & perf probes, pipeline/Singularity guard, readouts, and paper exhibits). |
| `jobs/`, `analysis/`, `build/` | **Git-ignored** | Raw Harbor trial outputs, aggregated analysis tables/reports, and materialized task trees / PDFs / SIFs. |

### 6.3 Operational rules, local verification, and next steps

- **Mandatory workspace rules ([`AGENTS.md`](../AGENTS.md)):** (1) Verify every external fact against primary sources with a `YYYY-MM-DD` date; (2) maintain construct validity, pre-registration (Holm + TOST), and strict non-pooling across regimes; (3) follow TSUBAME 4.0 AI-agent policy §8 (re-read live if >24 h, serial scheduler calls, `-g` on every agent `qsub`, explicit user approval before every `qsub`/`qdel`, 1-GPU `node_q=1` only, `$T4TMPDIR` not `/tmp`, `unset VLLM_PORT`, in-flight immutability); (4) keep living docs consistent and treat `docs/experiments/*.md` as an immutable append-only notebook.
- **Local verification commands** (with `.venv` and local `analysis/` archive present):
  ```bash
  sha256sum --check paper/q2-2026-12-17.sha256
  .venv/bin/python -m pytest -q
  .venv/bin/python scripts/build_paper_exhibits.py
  (cd paper && latexmk -pdf -interaction=nonstopmode -halt-on-error -outdir=build main.tex)
  ```
- **Current limitations & pre-submission priorities ([`docs/research/paper-blueprint-2026-12.md`](research/paper-blueprint-2026-12.md)):**
  - *Scope:* Small Python projects (5 codebases, 11 tasks) with model-written references and single-author instruments (probe suites, mutants, and reference repairs share an authoring lineage).
  - *Priority 1 — Independent checkability:* Freeze a redistributable analysis bundle (CSVs, JSONs, checksums, lockfile, prompts, dated hypothesis records, without credentials/user paths) and independently recompute E51/E55/E56/E57 from task rows.
  - *Priority 2 — Stress-test interpretation:* Decompose mutant detection into fraction of attempts leaving eligible suites vs. conditional kill rate; tabulate missingness across secondary comparisons; run a blinded second-reader audit of disputed reference assertions.
  - *Priority 3 — Proposed follow-up (not yet registered or authorized):* A paired comparison on frozen passing TDD-origin snapshots comparing unprompted `vanilla` continuation vs. prompting successors to extend tests at every subsequent step.
