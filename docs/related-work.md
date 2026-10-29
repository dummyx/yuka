# Related work (as of 2026-10-28)

Synthesised from three fresh surveys in `docs/research/` (benchmarks landscape; code-quality
and trajectory metrics; TSUBAME execution) and from the September 2026 landscape note of
the earlier Yuka toolkit (`docs/research/prior-2026-09-coding-agent-landscape.md`). arXiv ids
are given so claims can be checked; items the surveys could not verify are marked.

## 1. What coding-agent benchmarks measure today

**Issue resolution is saturated and audited.** SWE-bench Verified sits at ≈96% on
aggregators; the field moved to harder/fresher sets (SWE-bench Pro, 1,865 tasks, ≤23% under
a standardised harness; SWE-rebench V2, 32k tasks / 20 languages with a Harbor-hosted
monthly leaderboard; SWE-bench Live; Multi-SWE-bench; SWE-PolyBench) and to feature-level
work (FeatBench 29.9%, FeatureBench 11% for Claude 4.5 Opus at ICLR 2026, NoCode-bench,
SWE-Dev, SWE-Lancer with end-to-end tests). Audits show pass@1 is an upper bound:
SWE-Bench+ (2410.06992) finds ~33% solution leakage / ~31% weak tests; PatchDiff (2503.15223,
ICSE'26) shows 7.8% of "correct" patches fail developer tests; UTBoost (2506.09289) flags
~170 erroneous patches on Lite/Verified each.

**Terminal-Bench 2.0 / Harbor is the de-facto substrate.** The TB 2.0 paper (2601.11868)
kept 89 of 229 crowd-sourced tasks after oracle-pass / no-op-fail / LLM / adversarial-agent
checks and ~3 reviewer-hours per task, evaluated 6 agents × ~16–21 models (32k trials), and
reports that the model usually matters more than the scaffold but scaffold swings up to 2×
exist; best open-weight model was 35.7% vs 62.9% for Codex CLI + GPT-5.2. Harbor (Apache-2.0,
v0.25) hosts 26 adapted benchmarks, ATIF trajectories, multi-step tasks, trajectory loading
across agents, RewardKit judges and a Singularity backend, all of which Yuka reuses.

**Scaffold and run-to-run variance are first-class confounders.** A 2026 position paper
(2606.17799) cites a 20-point Terminal-Bench spread for a fixed Opus 4.6 across harnesses and
calls for per-submission non-model ablations plus maintainability grading; "Same Model,
Different Harness" shows F2P moving 28%→49% from context compaction alone; "Identical Runs,
Different Results" (6 agents × 6 open-weight models × 52 runs) finds run-to-run variance
exceeding between-pair differences and >20× cost spread. A harness-design factorial
(2609.20804, per the September note) finds that planning and action-space effects reverse
with model strength. Repeats and reporting variance are therefore mandatory in Yuka.

**Usage-strategy studies exist one axis at a time.** AGENTS.md/context files: Gloaguen et
al. (2602.11988) no success gain and +20% cost; Lulla et al. (2601.20404) −28.6% runtime;
Khatri (2607.27250) null. Tool surface (2607.10569), agentic review loops (SWE-Review,
2607.06065), TDD prompting (workshop paper, no numbers). No scaffold × model × strategy
factorial was found, and none on open-weight models.

## 2. Evaluating the code, not just the tests

* **Patch shape vs. gold.** RECAP (2608.13292): across 28 SWE-bench Verified systems agent
  patches carry +122% total changes, +81% net lines and +44% cyclomatic complexity vs
  developer patches. Chen & Jiang (2410.12468): passing patches often touch different
  files/functions than the gold patch. A Spread–Novelty–Centrality profile (2609.01271)
  characterises how patches sit in the repo.
* **Security and smells.** Sajadi et al. (2507.02976): Semgrep+Bandit+CodeQL majority vote
  shows LLM/agent fixes introduce new vulnerabilities far more often than developers.
  Sonar's "Coding Personalities of Leading LLMs" (SonarQube over 4,442 tasks) profiles
  per-model issue mixes. GitClear 2025 (211M lines): cloned lines 8.3%→12.3%, moved lines
  25%→<10%. "Investigating the Smells of LLM Generated Code" (2510.03029): +63% smells
  vs professional references (Java). METR's RCT found experienced developers 19% slower
  with AI tools; Uplevel (observational) reports +41% bugs with Copilot access.
* **LLM judges on code are biased.** CodeJudgeBench (2507.10535): 26 judge models, verdicts
  shift with the authoring model; "Bias in the Loop": prompt cues flip rankings;
  self-preference work shows judges are >50% more likely to wrongly pass their own family's
  output and ensembling is insufficient. Test quality is measured with mutation score
  (TestGenEval 18.8%; SWE-Mutation).
* **Tooling.** radon/lizard/multimetric/rust-code-analysis for complexity and MI across
  languages (tree-sitter or Pygments based ones are language-agnostic), SonarQube/PMD/
  CodeScene for smells and hotspots, Semgrep/CodeQL/Bandit for security, MutPy/mutmut for
  mutation testing. Yuka's `analysis/code.py` implements the cheap, dependency-light subset
  and leaves hooks for Ruff and Bandit.

## 3. Evaluating the trajectory

* **Benchmarks and datasets for judging traces**: Agent-as-a-Judge (DevAI, ~90% agreement
  with humans), TRAIL (148 traces, 30 from SWE-bench; best model 11%), AgentRewardBench
  (side-effect and repetitiveness labels), Who&When (failure attribution, 14.2% step
  accuracy), RootSE (102 SWE trajectories with the decisive error step), SWE-PRM
  (NeurIPS'25; loop/redundancy taxonomy; 40→50.6% with a process reward model).
* **Trajectory anatomies**: Bouzenia & Pradel (ASE'25, 120 trajectories; repeated-identical
  -action anti-patterns), "Beyond Final Code" (2503.12374, ICSE'26, 3,977 trajectories, also
  finds harness validation flaws), "Failure as a Process" (2607.09510: 1,794 Terminal-Bench
  trajectories; decisive error at median step 7 of 27, first observable at ~16; 82% keep
  running after lock-in; 26% fabricate success). OpenHands' StuckDetector thresholds
  (4 identical action/observation pairs, 3 consecutive errors, 6-step ping-pong) are usable
  as offline rules and are what Yuka's `stuck_flags` implement.
* **Efficiency**: HAL (ICLR'26, 21,730 rollouts; cost/token Pareto, more reasoning often
  hurts), SWE-Effi (effort-vs-outcome curves), "How Do AI Agents Spend Your Money" (input
  tokens dominate, 30× variance). Terminal-Bench/Harbor report cost-vs-score Pareto fronts.
* **Reward hacking**: ImpossibleBench (ICLR'26) and Hodoscope (2604.11072) catalogue
  assertion edits, special-casing and hidden-state tricks; hiding tests cuts hacking to ~0.
  Harbor's `analyze` rubric and the TB 2.0 adversarial agent target the same behaviours.

## 4. Closest work to cross-agent maintainability

* **CodeThread – "Is Agent Code Less Maintainable Than Human Code?"** (2606.21804, Jun–Sep
  2026). Two-step PR chains over SWE-bench Verified/Multilingual/Pro and FeatBench (1,377
  instances, 10 languages, 4 models in SWE-agent). Agents resolve fewer follow-up tasks on
  *agent-written* predecessor code than on human code: up to −13.1 points (refactoring
  −8.2 on average, bug fixes −4.1). Static metrics (CC, cognitive complexity, Halstead) do
  **not** predict the gap; input-validation/error-handling drift (OR 1.83) and code size do.
  **The same model writes both steps.** Mixed A→B pairings, human-on-agent and longer
  chains are explicitly left open.
* **ChainSWE** (2607.02606): 100 chronological bug chains (304 bugs) — per-bug accuracy
  58.9% with the oracle prior state vs 36.5% when the agent builds on its own earlier fixes;
  ~48% of downstream failures are "chain errors"; memory barely helps.
* **SWE-CI**: 100 tasks, EvoScore + zero-regression rate; only Claude Opus exceeds 0.5
  zero-regression; LLM code beats humans on Pylint but trails on maintainability index.
* **SlopCodeBench / EvoClaw**: agents erode their *own* code across iterations (erosion in
  77% of trajectories; 2.3× more verbose than human repos; quality prompts cut initial slop
  but not the degradation rate). SWE-Chain, SWE-EVO and RoadmapBench are further
  evolution-style sets.
* **Hand-off benchmarks** (Handoff Debt 2606.02875; Handoff Tax 2608.24358; HSC-Bench
  2610.36523 released 27 Oct 2026; SWE-Touch) transfer *mid-trajectory state* between
  models: structured hand-off state cuts successor events 20–59% and tokens 42–63%;
  escalation to a stronger model recovers less than half of the quality gap. They study
  resuming an unfinished task, not maintaining finished code.
* **Adjacent**: CodeScene's "AI-friendly code" work links human-oriented Code Health to LLM
  edit safety; truck-factor/expertise models break under GenAI contributions (SBES 2025);
  self-preference bias of judges (above) is the evaluation-side analogue of the question.

**Gap Yuka targets.** No found study measures an agent-A-writes → agent-B-maintains matrix
with a human control row, across scaffolds, open-weight models and usage strategies; none
reports outcome, trajectory, code quality and downstream maintainability jointly; and it is
unknown which (if any) cheap quality metrics predict downstream maintainability, since the
one study that checked (CodeThread) found the classic ones do not.

## 5. HPC execution

No community write-ups on Harbor or vLLM on TSUBAME 4.0 exist (EN+JA). Harbor's own
`singularity` environment (exec server over HTTP, `--writable-tmpfs --fakeroot --containall
--pid`) plus open issues #1712/#1713/#3350/#3351 and PRs #2950 (full Apptainer env with
Slurm workers, SIF cache, offline mode) and #2910 (ZIH Capella fixes for tmux sockets on
Lustre and exec-spawned processes on Apptainer 1.5) are the reference points; details and
the verified TSUBAME facts are in `docs/tsubame.md`.
