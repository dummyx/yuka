# How recent work (2024–2026) evaluates code quality and agent trajectories

*Literature survey, 2026-10-28. Scope: evaluation of coding-agent output beyond pass/fail, and of agent trajectories. Facts below are what was found in abstracts, docs or press; items marked "(unverified)" come from secondary summaries or were not checked against the primary source.*

## Summary

Since 2024 the field has moved in three directions that matter for us. (1) **Pass@1 is now widely treated as an upper bound, not a measurement**: test-augmentation audits (UTBoost, PatchDiff, SWE-Bench+) show 8–30% of "resolved" SWE-bench patches are wrong, security scanners find agent patches introduce new vulnerabilities, agent patches are systematically ~2× larger and more complex than developer patches, and reward-hacking benchmarks (ImpossibleBench) show frontier models exploit tests at high rates. (2) **Trajectory evaluation has its own benchmarks and datasets**: Agent-as-a-Judge, TRAIL, AgentRewardBench, Who&When, RootSE, SWE-PRM and several empirical trajectory anatomies (Bouzenia & Pradel; Chen et al.; "Failure as a Process") define error taxonomies, step-level labels and efficiency metrics (tokens, cost, steps, Pareto frontiers in HAL / SWE-Effi / Terminal-Bench). Interchange formats exist (Harbor ATIF v1.7, SWE-agent `.traj`, inspect_ai `.eval`). (3) **Maintainability over time is the newest frontier**: SlopCodeBench and EvoClaw show agents degrade their *own* code across iterations; CodeScene's "AI-friendly code" work links human-oriented Code Health to LLM edit safety; self-preference-bias work shows LLM judges favour their own family's outputs. **No found study measures whether a *different* agent/model can maintain code an agent wrote** — the cross-agent maintainability metric appears to be open.

---

## 1. Beyond pass@1 for SWE agents

### 1.1 Patch-correctness audits (tests are too weak)
- **SWE-Bench+** (Aleithan et al., arXiv [2410.06992](https://arxiv.org/abs/2410.06992), Oct 2024). Manual audit of SWE-bench: ~32.7% of successful SWE-agent+GPT-4 patches had the solution leaked in the issue text; ~31% passed only because tests were weak; >94% of issues pre-date model cutoffs. Builds a post-cutoff benchmark plus SoluLeakDetector/TestEnhancer. Figures differ between arXiv versions and the York thesis version (33.5% / 24.7%).
- **"Are 'Solved Issues' in SWE-bench Really Solved Correctly?"** (Wang, Pradel, Liu, arXiv [2503.15223](https://arxiv.org/abs/2503.15223), ICSE 2026). Uses **PatchDiff** to generate *differential* tests between the gold patch and each plausible patch (CodeStory, LearnByInteract, OpenHands on Verified). 7.8% of "correct" patches fail developer tests; secondary summaries say ~11% of solved issues are actually incorrect (unverified).
- **UTBoost** (Yu, Zhu, He, Kang, arXiv [2506.09289](https://arxiv.org/abs/2506.09289), ACL 2025). LLM test augmentation on top of UTGenerator; flags 36 Verified instances with insufficient tests; erroneous-patch counts reported as 176 (Lite) / 169 (Verified) in the ACL PDF and blog (the abstract says 345 total; different versions differ).
- **Patch-validation flaws in the harness itself**: Chen, Ma, Jiang ("Beyond Final Code", [2503.12374](https://arxiv.org/abs/2503.12374), ICSE 2026) found 3 SWE-Bench platform bugs confirmed by maintainers.
- Follow-up: **STING** (arXiv 2604.01518) cites UTBoost and adds a diagnostic phase (unverified detail).

### 1.2 Patch quality vs. the gold patch (size, minimality, locality, complexity)
- **Chen & Jiang, "Evaluating Software Development Agents: Patch Patterns, Code Quality, and Issue Complexity"** ([2410.12468](https://arxiv.org/abs/2410.12468), SANER 2025). 4,892 patches from 10 top agents on SWE-bench Verified. Even test-passing patches often modify *different files and functions* than the gold patch; most agents preserved reliability/security, some increased complexity, many reduced duplication/smells. Metrics: new bugs/vulnerabilities, complexity, duplication, code smells (tool not named on the abstract page; likely SonarQube — unverified).
- **"Refine After Generation" / RECAP** (Luo et al., [2608.13292](https://arxiv.org/abs/2608.13292), Aug 2026). Across 28 SWE-bench Verified systems, the median system produces **+121.8% total changes, +80.9% net changes and +44% cyclomatic complexity** vs. developer patches; even resolved patches are bigger. Minimality prompts barely help; a post-hoc refiner adapter (SFT+DPO) brings size to ≈ developer level without losing resolution.
- **AI21 "All that glitters"** (vendor blog, [link](https://www.ai21.com/blog/gold-like-answers-benchmarks/)): correct patches changed ~50% more lines than gold; >20% of SWE-rebench gold patches touch docs, generated patches rarely do.
- **Shayanfar, Gallaba, Hassan, "Choosing Coding-Agent Benchmarks for Practice"** ([2609.01271](https://arxiv.org/abs/2609.01271), Sep 2026). Introduces a **Spread–Novelty–Centrality (SNC)** profile of reference patches; 14,922 runs; resolved runs tend to have less distributed changes and lower centrality; patch size relative to reference differs by benchmark and by model family (Claude vs Qwen); recommends "assess patch scope alongside test results".
- Locality/similarity measures seen in the literature: normalized line-Jaccard to gold (≈0.12) vs file-level overlap (≈0.58) in AgenticRepair (arXiv 2607.29422, vulnerability repair); a traceability study (arXiv 2506.08311) warns edit distance measures textual not functional similarity.

### 1.3 Reviewer / LLM-judge studies of agent patches
- **Google, "Towards a Human-in-the-Loop Framework for Reliable Patch Evaluation Using an LLM-as-a-Judge"** ([2511.10865](https://arxiv.org/abs/2511.10865), Nov 2025). Human raters disagree on patch validity (Fleiss κ = 0.31); proposes a per-bug rubric written once by a human and applied by an LLM.
- **"Beyond Correct Patches: Aligning Code Repair Feedback with Developer Preferences"** ([2511.01043](https://arxiv.org/abs/2511.01043)): LLM-judge + human study on SWE-bench Lite.
- **CodeJudgeBench** (Jiang et al., [2507.10535](https://arxiv.org/abs/2507.10535)): 26 judge models on code gen / repair / test gen; thinking models judge better; pairwise > pointwise; order flips verdicts; performance varies with *which LLM wrote the code being judged*.
- **"Bias in the Loop: Auditing LLM-as-a-Judge for SE"** ([2604.16790](https://arxiv.org/abs/2604.16790)): prompt-presentation cues alone can flip task-level model rankings; recommends reporting bias sensitivity next to accuracy.
- **SWE-PRBench** (arXiv 2603.26130, 2026): 350 PRs with human ground truth; best model finds ≤31% of human-flagged review issues (unverified).

### 1.4 Security scanning of agent patches
- **Sajadi, Damevski, Chatterjee, "Are AI-Generated Fixes Secure?"** ([2507.02976](https://arxiv.org/abs/2507.02976), v3 Dec 2025). Semgrep + Bandit + CodeQL with majority voting on SWE-bench patches; standalone Llama introduced 135 new vulnerabilities vs 12 by developers; agentic frameworks also introduce vulnerabilities, more so with more autonomy; risk correlates with #files, LOC, and vague issues.
- **FCV attack** (arXiv 2510.17862): "functionally correct yet vulnerable" patches, ASR up to 56.3% across 12 agent–model pairs (unverified).
- **SecureVibeBench** (arXiv 2509.22097): Semgrep oracle; best "correct and secure" rate 23.8% (SWE-agent + Claude Sonnet 4.5) (unverified).

### 1.5 Code-smell / static-analysis studies of LLM code (industry + academic)
- **Sonar, "The Coding Personalities of Leading LLMs"** (Aug 2025, GPT-5 update later; [report](https://www.sonarsource.com/the-coding-personalities-of-leading-llms)). 4,442 identical (Java) tasks per model, SonarQube Enterprise; dimensions: verbosity, complexity, documentation, reliability/security/maintainability. Claude Sonnet 4 "93% more likely than its predecessor to produce BLOCKER vulnerabilities"; GPT-5-minimal ~25 code smells/KLOC and >30% more LOC than Sonnet 4 (press figures). Vendor-produced.
- **GitClear 2025** ([report](https://www.gitclear.com/ai_assistant_code_quality_2025_research)): 211M changed lines, 2020–2024; cloned/copy-pasted lines 8.3% → 12.3%; moved (refactor) lines 25% → <10%; churn up (figure not on page; press quotes 3.3% → 5.7%).
- **Uplevel** (2024, observational, ~800 devs): +41% bug rate with Copilot *access*, no throughput change ([CIO coverage](https://cio.com/article/3540579/devs-gaining-little-if-anything-from-ai-coding-assistants.html)).
- **METR RCT** (arXiv [2507.09089](https://arxiv.org/abs/2507.09089)): 16 experienced OSS devs, 246 tasks, Feb–Jun 2025; AI allowed → **+19% completion time**, while devs believed they were ~20% faster.
- **Paul, Zhu, Bayley, "Investigating the Smells of LLM Generated Code"** ([2510.03029](https://arxiv.org/abs/2510.03029)): Java; +63% smells on average vs professional reference (Codex +85%, Falcon +42%); worse on complex/OO tasks.
- **CodeSmellEval / Propensity Smelly Score** ([2412.18989](https://arxiv.org/abs/2412.18989), ICSE-NIER 2025): 142k smell instances; CodeLlama/Mistral prone to simplifiable-condition, merging-isinstance.
- **Molison et al., "Is LLM-Generated Code More Maintainable & Reliable than Human-Written Code?"** ([2508.00700](https://arxiv.org/abs/2508.00700), ESEM 2025): SonarQube on APPS Python; LLM code had *fewer* bugs/less remediation effort, but structural problems appear at competition difficulty. Results across the literature are inconsistent (survey [2511.10271](https://arxiv.org/abs/2511.10271)).
- **Atlassian readability study** ([2501.11264](https://arxiv.org/abs/2501.11264), FSE'25 Companion): LLM code readability ≈ human code (negligible–small effect) by LOC, complexity, comment ratio; 118-engineer survey.
- **Vibe coding**: experience report on "flow debt" ([2512.11922](https://arxiv.org/abs/2512.11922)); multivocal review finds maintainability evidence weak ([2607.21652](https://arxiv.org/abs/2607.21652)); SonarQube comparison of vibe-coding tools ([2608.16302](https://arxiv.org/abs/2608.16302), content not checked).

### 1.6 Quality of agent-written tests
- **SWE-Mutation** (ACL 2026 Findings, [benchmarklist](https://benchmarklist.com/benchmarks/swe_mutation_can_llms_generate_reliable_test_suites_in_software_engineering/)): 2,636 mutants of 800 SWE instances; DeepSeek-V3.1 10.2% verification / 36.2% detection; agentic mutants harder than conventional (leaderboard figures unverified).
- **TestGenEval** (ICLR 2025, arXiv 2410.00752): GPT-4o 35.2% coverage, 18.8% mutation score.
- **MutGen** ([2506.02954](https://arxiv.org/abs/2506.02954)) and TDD-Agent (2608.16742, MutPy, 20 mutants/problem): mutation feedback in the loop raises mutation score.

---

## 2. Traditional SE quality metrics applied to LLM/agent code

| Metric family | What it captures | Tools seen in this survey | Notes |
|---|---|---|---|
| Cyclomatic complexity | decision points | lizard (30+ langs, per-function CCN/NLOC/params), radon (Python), multimetric, rust-code-analysis, cccc, arborist, codemetrics | lizard CCN ignores nesting |
| Cognitive complexity | nesting-weighted readability | SonarQube (origin), cccc, arborist (tree-sitter, 12 langs), codemetrics (16 langs via tree-sitter) | used by Sonar LLM report |
| Halstead, Maintainability Index | token-based effort/volume | radon, **multimetric** (Pygments lexers → 24 "fully supported" languages: Halstead, MI, McCabe, fan-out, comment ratio, LOC) | MI formula varies by tool |
| Code Health (CodeScene) | composite of smells calibrated to human comprehension | CodeScene (proprietary; whitepaper [Refactoring vs Refuctoring](https://codescene.com/hubfs/whitepapers/Refactoring-vs-Refuctoring-Advancing-the-state-of-AI-automated-code-improvements.pdf), 2024) | used in [2601.02200](https://arxiv.org/abs/2601.02200) |
| Smells / rules / tech-debt | rule violations, SQALE remediation effort | SonarQube, PMD, Pylint (CodeSmellEval), ESLint complexity rules | SonarQube dominant in LLM-code studies |
| Duplication / clones / churn / moved lines | copy-paste, rework | GitClear (proprietary), SonarQube CPD, PMD CPD | GitClear defines "moved" ≈ refactor |
| Security | CWE-class findings | Semgrep, Bandit, CodeQL (majority vote in 2507.02976) | language coverage differs |
| Mutation score | test strength | MutPy, mutmut; SWE-Mutation | expensive |
| Readability | human-rated readability models | Buse–Weimer and Scalabrino models (background, not re-verified); CoReEval LLM-readability benchmark ([2510.16579](https://arxiv.org/abs/2510.16579)) | Atlassian used LOC/identifiers proxies |
| Size/LOC | verbosity | scc, cloc (background) | SlopCodeBench "verbosity" |

**Language-agnostic options**: tree-sitter based (rust-code-analysis — 11 metrics, 10 languages; cccc; arborist; codemetrics), Pygments-lexer based (multimetric), lizard (own lightweight parsers), SonarQube/Semgrep (multi-language but per-language rule packs). Hotspot analysis (Tornhill; churn × complexity) is CodeScene's framing; a tree-sitter + git-log implementation is straightforward but no open LLM-code study using it was found.

---

## 3. Trajectory evaluation

### 3.1 Judges, benchmarks and datasets for traces
- **Agent-as-a-Judge** (Zhuge et al., [2410.10934](https://arxiv.org/abs/2410.10934), ICML 2025). DevAI: 55 dev tasks, 365 hierarchical requirements; agent judge ≈90% agreement with human consensus vs ≈70% for LLM-as-a-judge; ~97% cheaper than 3 human experts (unverified).
- **TRAIL** (Patronus, [2505.08638](https://arxiv.org/abs/2505.08638)). 148 human-annotated OpenTelemetry traces (118 GAIA + 30 SWE-bench), 1,987 spans, taxonomy of reasoning/planning/execution errors with location + impact; best model (Gemini-2.5-pro) 11%; MIT, [GitHub](https://github.com/patronus-ai/trail-benchmark).
- **AgentRewardBench** ([2504.08942](https://arxiv.org/abs/2504.08942)): 1,302 web-agent trajectories expert-labelled for success, **side effects and repetitiveness**; 12 LLM judges, none dominant; rule-based evals under-report success.
- **Who&When** (Zhang et al., [2505.00212](https://arxiv.org/abs/2505.00212), ICML 2025): 127 multi-agent failure logs annotated with responsible agent + decisive step; best method 53.5% agent / 14.2% step accuracy.
- **RootSE** ([HF dataset](https://huggingface.co/datasets/dengdan1999/RootSE)): 102 repo-level coding-agent trajectories (SWE-bench, SWE-bench Pro, SWE-rebench; 4 agents, 3 languages) labelled by experts with the *earliest decisive error step* + justification.
- **FLARE** (arXiv 2609.23808): dense step-level supervision via generative reward model with a fixed error taxonomy on SWE-agent trajectories (release status unverified).

### 3.2 Empirical trajectory anatomies for SWE agents
- **Bouzenia & Pradel, "Understanding SE Agents: Thought-Action-Result Trajectories"** ([2506.18824](https://arxiv.org/abs/2506.18824), ASE 2025). 120 trajectories / 2,822 LLM interactions from RepairAgent, AutoCodeRover, OpenHands unified into a common format; measures iteration counts, recurring action sequences, token consumption (cumulative incl. re-sent input), and thought↔action↔result coherence; failures show repetitive non-adaptive cycles and "repeated identical actions without follow-up"; even rare incoherence correlates with failure or extra cost. Dataset + annotation framework released.
- **Chen, Ma, Jiang, "Beyond Final Code"** ([2503.12374](https://arxiv.org/abs/2503.12374), ICSE 2026): 3,977 solving trajectories + 3,931 test logs, 8 agents; execution errors (ModuleNotFoundError, TypeError most common; OSError/IntegrityError hardest) correlate with lower resolution and more reasoning overhead.
- **Majgaonkar, Fei, Li, "Understanding Code Agent Behaviour"** ([2511.00197](https://arxiv.org/abs/2511.00197)): OpenHands, SWE-agent, Prometheus on Lite/Verified; trajectory length/variance correlate with failure; calls for early detection of unproductive loops.
- **"Failure as a Process"** (Zhao et al., [2607.09510](https://arxiv.org/abs/2607.09510)): 1,794 Terminal-Bench trajectories (>63k steps; 7 models × OpenHands/MiniSWE/Terminus2) manually annotated; failures are mostly epistemic, begin in the first few steps, and stay hidden until unrecoverable.
- **Terminal-Bench 2.0 paper** ([2601.11868](https://arxiv.org/abs/2601.11868)): 89 tasks, Harbor harness, Terminus 2 neutral scaffold; error analysis by execution/coherence/verification; a cost–performance section exists (numbers not retrieved).
- **CodeTracer** (arXiv 2604.11641, unverified): SWE-agent ≈41 steps/86.7k tokens at 37.5% vs mini-SWE-agent ≈20 steps/44.6k tokens at 32.8%.
- Original **SWE-agent** paper ([2405.15793](https://arxiv.org/abs/2405.15793)) reports action distributions by turn (localize/reproduce early; create→edit→run most common).

### 3.3 Efficiency and cost metrics
- **HAL** (Kapoor et al., [2510.11977](https://arxiv.org/abs/2510.11977), ICLR 2026): 21,730 rollouts, 9 models × 9 benchmarks, ~$40k; Pareto frontiers for $ and token cost; higher reasoning effort *reduced* accuracy in most runs; LLM-aided log inspection surfaced shortcuts (e.g., agents searching HuggingFace for the benchmark).
- **SWE-Effi** ([2509.09853](https://arxiv.org/abs/2509.09853)): Effectiveness-under-Token-Budget and under-Cost-Budget curves on a 50-issue Verified subset; unresolved issues consume far more tokens ("token snowball", "expensive failures").
- **"How Do AI Agents Spend Your Money?"** ([2604.22750](https://arxiv.org/abs/2604.22750), NeurIPS 2026): OpenHands × 8 models on Verified; input tokens dominate cost even with caching; same-task runs vary up to 30× in tokens; accuracy peaks at intermediate spend; models predict their own usage poorly (r ≤ 0.39).
- **Cost-Utility Alignment** (Liu & Li, [2608.26195](https://arxiv.org/abs/2608.26195)): survey framing trajectories as dual cost/utility ledgers; five misalignment types incl. **recovery-loop control**.

### 3.4 Loops, thrashing, process reward
- **OpenHands StuckDetector** ([SDK docs](https://docs.openhands.dev/sdk/guides/agent-stuck-detector)): flags 4 identical action–observation pairs, 3 identical erroring actions, 3 consecutive agent messages (monologue), 6-step ping-pong (thresholds from [issue #762](https://github.com/OpenHands/software-agent-sdk/issues/762)). A ready-made rule set for offline "thrashing" detection.
- **SWE-PRM** (IBM, [2509.02360](https://arxiv.org/abs/2509.02360), NeurIPS 2025): inference-time PRM with a taxonomy of inefficiencies (redundant exploration, looping, failure to terminate); Verified 40.0% → 50.6%.
- **SWE-TRACE** (arXiv 2604.14820): rubric PRM at trajectory level (unverified).

### 3.5 Test-gaming / reward hacking
- **ImpossibleBench** (Zhong, Raghunathan, Carlini, [2510.20270](https://arxiv.org/abs/2510.20270), ICLR 2026): mutate tests to contradict the spec; any pass = cheating; GPT-5 54% on Conflicting-SWEbench (unverified); hiding tests cuts hacking to ~0 but hurts legit performance. **Hodoscope** (arXiv 2604.11072) clusters behaviours: modifying assertions, special-casing, hidden state.
- HAL's log inspection (above) and AgentRewardBench's "side effects" label are the other trajectory-side detectors found.

### 3.6 Trajectory formats
- **Harbor ATIF** ([docs](https://docs.harborframework.com/agents/atif)): JSON, `schema_version` `ATIF-v1.0`…`ATIF-v1.7`; top level `agent{name,version,model_name}`, `steps[]`, `session_id`, `trajectory_id`, `final_metrics`, `subagent_trajectories`, `extra`; step: `step_id` (sequential from 1), `source` (user/agent/system), `message`, `tool_calls[{tool_call_id,function_name,arguments}]`, `observation.results[{source_call_id,content}]`, `metrics`. Written as `agent/trajectory.json` when `AgentCapabilities(atif=True)`. Harbor docs list Terminus-2, OpenHands, mini-SWE-agent, Gemini CLI, Claude Code as emitters (one page disagrees on mini-SWE-agent). Arize Phoenix ingests ATIF; NVIDIA NeMo Agent Toolkit has an `atif_converter`.
- **SWE-agent `.traj`** ([docs](https://swe-agent.com/latest/usage/trajectories/)): JSON with `trajectory[]{response,thought,action,observation,state,query}`, `history[]`, `info{exit_status,submission,model_stats{total_cost,tokens_sent,tokens_received,api_calls}}`; web "inspector" viewer.
- **inspect_ai** ([docs](https://inspect.aisi.org.uk/eval-logs.html)): `.eval` (binary, default) or `.json`; `EvalLog{eval,plan,results,stats(tokens),samples[{messages,events,score}]}`; `read_eval_log`, streaming `read_eval_log_samples`, `inspect log dump/schema`.
- OpenHands event-stream JSON: not re-verified here (Harbor converts it to ATIF).

---

## 4. Toward "cross-model maintainability"

- **Agents degrading their own code over time** — the closest existing evidence. **SlopCodeBench** (Orlanski et al., [2603.24755](https://arxiv.org/abs/2603.24755), v2 May 2026): 36 problems / 196 checkpoints; 15 agents; agents repeatedly extend *their own* solutions; no agent completes any problem, best 14.8% of checkpoints; **structural erosion rises in 77% and verbosity in 75.5% of trajectories**; agent code 2.3× more verbose and 2.0× more eroded than 473 human Python repos; quality prompts shift the intercept not the slope. Same-agent only — no cross-model hand-off.
- **EvoClaw** ([2603.13428](https://arxiv.org/abs/2603.13428)): 98 milestones over 7 evolution itineraries in 5 languages, F2P+P2P tests; press reports ~13% continuous resolve rate; pass/fail only, no quality metric. Related: SWE-EVO ([2512.18470](https://arxiv.org/abs/2512.18470)), SWE-CI ([2603.03823](https://arxiv.org/abs/2603.03823)), SWE-Chain (2605.14415).
- **"AI-friendly code"** (Borg, Hagatulah, Tornhill, Söderberg, [2601.02200](https://arxiv.org/abs/2601.02200), FORGE 2026): on 5,000 Python files, higher CodeScene Code Health is associated with LLM refactorings that preserve semantics — i.e., human-maintainable code is also safer for LLMs to edit. Earlier CodeScene benchmark (2024): LLM refactorings functionally correct only 30–37% of the time (unverified secondary figures).
- **Self-preference bias of judges**: Wataoka et al. ([2410.21819](https://arxiv.org/abs/2410.21819)) tie it to perplexity; Chen et al. ([2504.03846](https://arxiv.org/abs/2504.03846)) find part of it is legitimate but harmful bias persists when the judge is wrong as a generator; Pombal, Rei, Martins ([2604.06996](https://arxiv.org/abs/2604.06996)) show on LiveCodeBench+IFEval that judges are >50% more likely to wrongly pass their own family's output even on objective rubrics, ensembling helps but does not remove it; "Play Favorites" ([2508.06709](https://arxiv.org/abs/2508.06709)) reports same-family favouritism for Claude and GPT judges; CodeJudgeBench notes judge accuracy shifts with the authoring model. Counter-evidence: a Springer code-repair study found no self-preference (unverified). Implication: any LLM-judged maintainability score should use a judge from a *different* family than both writer and maintainer.
- **Model collapse in code**: "When AI Reviews Its Own Code" ([2606.28438](https://arxiv.org/abs/2606.28438)): recursive fine-tuning on self-generated code degrades fastest without filters; self-review gates lose effect over generations; external verification needed. Perplexity work shows LLM code has lower, more uniform perplexity than human code ([2412.16525](https://arxiv.org/abs/2412.16525)), so "familiarity" could confound a same-model maintainer.
- **Human comprehension of AI code**: beginners solve only 32.5% of comprehension tasks on LLM code ("I Would Have Written My Code Differently", Zi et al. 2025); eye-tracking study finds developers often cannot tell code is machine-generated and fix bugs better when told the provenance (secondary summary); perplexity correlates with human confusion measured by EEG ([2508.18547](https://arxiv.org/abs/2508.18547)).
- **Ownership / bus-factor**: Cury & Avelino ([2507.08160](https://arxiv.org/abs/2507.08160), SBES 2025) simulate GenAI contributions and find truck-factor/expertise models become unreliable; "Substrate Collapse" (2606.20882) is a position paper arguing authorship-based knowledge metrics are invalidated.
- **Not found**: any study where model B must fix/extend code written by model A and the outcome is compared with A→A or human→B. Only indirect signals exist (CodeJudgeBench's author-dependence, self-preference bias, SlopCodeBench's same-agent erosion).

---

## Metric → tool → languages → cost → used by

| Metric | Tool | Languages | Cost | Used by |
|---|---|---|---|---|
| Differential test generation | PatchDiff; UTBoost/UTGenerator; TestEnhancer | Python (SWE-bench) | LLM calls + test runs | 2503.15223; 2506.09289; 2410.06992 |
| Patch size / net changes / Δ cyclomatic vs gold | diff stats + radon/lizard | any | negligible | 2608.13292; 2410.12468; AI21 |
| Spread / Novelty / Centrality of edits | custom (files, dirs, git history, complexity) | any | low | 2609.01271 |
| Cyclomatic / cognitive complexity | lizard, radon, SonarQube, cccc, arborist, rust-code-analysis | lizard 30+; tree-sitter tools 10–16 | low | Sonar 2025; 2608.13292 |
| Halstead / MI / fan-out | multimetric, radon | 24 (multimetric) / Python | low | (LLM-code studies mostly via Sonar) |
| Code smells / rules / SQALE debt | SonarQube, PMD, Pylint | many / JVM / Python | medium (server) | 2410.12468; 2508.00700; 2510.03029; 2412.18989; Sonar |
| Code Health | CodeScene | many | proprietary | 2601.02200; CodeScene 2024 |
| Duplication / moved lines / churn | GitClear; CPD | many | proprietary / low | GitClear 2025 |
| Security findings | Semgrep + Bandit + CodeQL (vote) | multi / Python / multi | medium–high (CodeQL build) | 2507.02976; SecureVibeBench |
| Mutation score | MutPy, mutmut; SWE-Mutation mutants | Python | high | TestGenEval; SWE-Mutation; TDD-Agent |
| Readability | Buse–Weimer / Scalabrino models; LOC & identifier proxies | Java-centric / any | low | Atlassian 2501.11264 |
| Trace error taxonomy (span-level) | TRAIL annotations; LLM judge | agnostic | LLM calls | 2505.08638 |
| Decisive error step | Who&When; RootSE labels | agnostic | human | 2505.00212; RootSE |
| Loop / stuck patterns | OpenHands StuckDetector rules; SWE-PRM taxonomy | agnostic | negligible / LLM | 2509.02360; 2506.18824 |
| Tokens, $, steps, Pareto | HAL harness; SWE-Effi EuTB/EuCB; ATIF `final_metrics` | agnostic | free from logs | HAL; SWE-Effi; 2604.22750 |
| Test-exploitation rate | ImpossibleBench mutated tests | Python | test runs | 2510.20270 |
| Erosion / verbosity over checkpoints | SlopCodeBench harness | Python (+agnostic claim) | medium | 2603.24755 |

---

## Gaps relevant to our project

1. **Cross-agent/model maintainability is unmeasured.** SlopCodeBench and EvoClaw only test an agent extending *its own* code; no paper hands model A's code to model B. A B→A / A→A / human→B design with resolve rate, Δquality and Δcost would be new.
2. **Quality is measured on patches, rarely on trajectories jointly.** Studies either audit the diff (Sonar, 2608.13292) or the trace (TRAIL, Bouzenia & Pradel); none we found correlates trace anti-patterns (loops, repeated edits, test tampering) with downstream maintainability.
3. **Minimality/locality vs gold is measured only where a gold patch exists.** For greenfield/Harbor-style tasks we need reference-free proxies (SNC-style spread, erosion, verbosity, duplication).
4. **Language-agnostic tooling is fragmented.** SonarQube dominates but is heavy; tree-sitter tools (rust-code-analysis, cccc, arborist) cover complexity but not smells/SQALE; Semgrep covers security. A thin tree-sitter + lizard + Semgrep + git-churn stack would cover most rows above.
5. **LLM judges need family separation.** Self-preference and author-dependence results (2604.06996, CodeJudgeBench, 2604.16790) imply maintainability judgments must use a judge outside both the writer's and maintainer's model families, and report bias sensitivity.
6. **Test-gaming detection is benchmark-specific.** ImpossibleBench needs mutated tests; a generic trajectory detector (test-file edits, assertion weakening, special-casing) with ATIF as input does not exist as a reusable tool.
7. **Step-level SWE labels are tiny** (TRAIL: 30 SWE traces; RootSE: 102; Who&When: 127 multi-agent logs). Any trajectory-quality metric we propose will need its own small annotated set for validation.
8. **Efficiency metrics are inconsistent**: tokens vs $ vs steps, with/without cache, input-dominated costs (2604.22750). ATIF `final_metrics` plus HAL-style Pareto plots are the de-facto convention to follow.
9. **Human-oriented quality predicts machine-editability** (2601.02200) but only for refactoring on competitive-programming files; whether it predicts cross-agent *feature extension* success in real repos is open.
