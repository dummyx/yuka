# Related work (updated 2026-12-17)

The [paper plan](research/paper-blueprint-2026-12.md#local-verification-and-source-record) lists the
primary sources checked on 2026-12-17 for the revised manuscript. Earlier survey dates below apply to
the broader literature notes.

**Yuka evidence updated 2026-12-09.** Added 11 primary-source arXiv papers verified live via the arXiv API on
2026-12-09 (§4.7) covering process-requirement adherence, agent skill effectiveness, specification-driven
confirmation bias, and test-based / best-of-N candidate selection (CodeT, MBR-EXEC, Agentless, TCG, GRACE,
turn-level best-of-N, rubric critics). Also updated Yuka's own cross-references for E44 (`tsubame-matrix-quote`),
E54 (`prg-audit-sampling`), E55 (`prg-crosstest-sampling`), the `Q6` reference-incompatible test audit, and
Harbor 0.25.0's `bootstrap.sh` root cause (§5). Earlier E51 within-codebase inherited-test evidence remains at
[E51 experiment and scope](experiments/05-benchmark-v2.md#e51-readout).

Synthesised from three fresh surveys in `docs/research/` (benchmarks landscape; code-quality
and trajectory metrics; TSUBAME execution) and from the September 2026 landscape note of
the earlier Yuka toolkit (`docs/research/prior-2026-09-coding-agent-landscape.md`). arXiv ids
are given so claims can be checked; items the surveys could not verify are marked.
Section 4 was rewritten on 2026-11-03 after the metrics survey
(`docs/research/metrics-survey-2026-11.md`) and three October–November 2026 papers
(SWE-Maintain, SWE-Residual, BOBA-Bench) changed what the maintainability layer can claim.

Reframed 2026-11-18, after the user's steer that the project's subject is the overall
quality of the code a way of using an agent produces, and that a hand-off to another agent is
one idea for measuring it: section 2 (how quality is measured, and which measures are valid)
is now the main part, and the hand-off and maintainability literature of section 4 is one
family within it.

Updated 2026-11-18. The five closest works of section 4 (CodeThread, ChainSWE, SWE-Maintain,
SWE-Residual, BOBA-Bench) were re-read at their arXiv full texts: all exist and their numbers
stand, with four corrections to what this file had said about them (marked "corrected" below).
Works added in this update are those posted since 2026-11-03 and several from April–October
2026 that the earlier surveys missed; the two that change the picture most are CROCODIL and
LibraryDesignBench, both September 2026, which already cross the author of code with the
model that works on it. Every entry added on this date was read at its arXiv abstract or
full text; the list of sources with links is at the end of section 4. Entries of section 4
that were only checked at the abstract on this date say so.

Yuka's own results are cited here as they stood on 2026-11-18 unless dated later. The records behind them, and
everything run since, are in the [experiment log](experiments/README.md); the state of the project
is in [`status.md`](status.md).

Updated 2026-11-29 from the 32 `yuka/not-yet-in-docs` items added to the Zotero `"Yuka"` collection on
2026-11-24 (read at their arXiv abstracts and metadata; listed in §4.6), checking every novelty statement in
§2.2 and §4.4 against them.

## 1. What coding-agent benchmarks measure today

**Issue resolution is saturated and audited.** SWE-bench Verified sits at ≈96% on
aggregators; the field moved to harder/fresher sets (SWE-bench Pro, 1,865 tasks, ≤23% under
a standardised harness; SWE-rebench V2, 32k tasks / 20 languages with a Harbor-hosted
monthly leaderboard; SWE-bench Live; Multi-SWE-bench; SWE-PolyBench) and to feature-level
work (FeatBench 29.9%, FeatureBench 11% for Claude 4.5 Opus at ICLR 2026, NoCode-bench,
SWE-Dev, SWE-Lancer with end-to-end tests). Audits show pass@1 is an upper bound:
SWE-Bench+ (2410.06992) finds ~33% solution leakage / ~31% weak tests; PatchDiff (2503.15223,
ICSE'26) shows 7.8% of "correct" patches fail developer tests; UTBoost (2506.09289) flags
~170 erroneous patches on Lite/Verified each. Conversely, mined upstream tests often grade
unstated implementation details ("specification–oracle gaps", Ding, 2610.30635): 25 of 98
SWE-Milestone tasks depend on non-inferable upstream names or paths (80.6% failure vs 48.4%
without), affecting a third or more of tasks summarized from release notes vs almost none
when tasks and tests are co-designed with explicit symbol/path contracts, as in Yuka.

**Terminal-Bench 2.0 / Harbor is the de-facto substrate.** The TB 2.0 paper (2601.11868)
kept 89 of 229 crowd-sourced tasks after oracle-pass / no-op-fail / LLM / adversarial-agent
checks and ~3 reviewer-hours per task, evaluated 6 agents × ~16–21 models (32k trials), and
reports that the model usually matters more than the scaffold but scaffold swings up to 2×
exist; best open-weight model was 35.7% vs 62.9% for Codex CLI + GPT-5.2. Harbor (Apache-2.0,
v0.25) hosts 26 adapted benchmarks, ATIF trajectories, multi-step tasks, trajectory loading
across agents, RewardKit judges and a Singularity backend, all of which Yuka reuses. A
post-release audit (Buchanan et al., 2611.08417) found issues in about 30% of TB 2.0's tasks
despite that review; the repaired TB 2.1 raises accuracy by more than 10 points with rankings
largely kept (ρ = 0.958), and a longer wall-clock limit alone closed a 20-point harness gap,
so resource budgets are part of the measurement and have to be reported with it.

**Scaffold and run-to-run variance are first-class confounders.** A 2026 position paper
(2606.17799) cites a 20-point Terminal-Bench spread for a fixed Opus 4.6 across harnesses and
calls for per-submission non-model ablations plus maintainability grading; "Same Model,
Different Harness" shows F2P moving 28%→49% from context compaction alone; "Identical Runs,
Different Results" (6 agents × 6 open-weight models × 52 runs) finds run-to-run variance
exceeding between-pair differences and >20× cost spread. A harness-design factorial
(2609.20804, per the September note) finds that planning and action-space effects reverse
with model strength. Repeats and reporting variance are therefore mandatory in Yuka.
Two November 2026 additions: on all 500 SWE-bench Verified tasks the apparent complementarity
of two tool interfaces is mostly run-to-run variance (two rollouts of one agent beat one
rollout of each; pass_X@k, 2611.08666), and 4-bit quantisation leaves coding-agent accuracy
statistically unchanged while changing how the agent gets there (Qwen2.5-Coder-7B under AWQ:
one-shot solves 17 → 0, solves after revision 10 → 25; 2611.02368), so two cells served at
different precision differ in more than the label says. Directly pairing seven models with
three production harnesses (Claude Code, mini-SWE-agent, OpenCode) alongside unchanged reruns,
Liu & Han ("What Does a Harness Buy? Tokens, Mostly", 2610.04433) find no harness consistently
leads: bounded differences are 2–5 points (about as many task flips as a rerun), while
model × harness interactions reverse sign (−8..9 points on one model to +14 on another) and
swing cost from <10% to 3–4×. Even at temperature 0, 60,000 SWE-bench Verified trajectories
show single-run pass@1 shifting by 2.2–6.0 pp from early token divergence (Bjarnason, Silva &
Monperrus, 2602.07150; see also Kapoor et al., 2407.01502, and Bowyer, Aitchison & Ivanova,
2503.01493, on avoiding asymptotic normal approximations on small benchmark counts).

**Null results need a margin stated in advance.** The practice is arriving in agent
evaluation. Khatri (2607.27250) reports its context-file null with an equivalence bound
(≤ 10–15 pp). An ICML 2026 workshop audit (Sneiderman) argues that "no effect observed" is not
a procedure for claiming two conditions agree, fixes margins beforehand and uses two one-sided
tests; at n = 198 all three of its pre-registered pairs stay inconclusive, which shows the
sample such a claim needs. Two pre-registered studies of small local coding agents report
their nulls as intervals and count failed claims as results: a five-arm prompt study on one
RTX 5090 (231 tasks, 4,620 jobs; largest estimate −2.1 points [−4.4, +0.4]; three gains found
on screening tasks, none confirmed on fresh tasks under a frozen rule; the unchanged baseline
moved 1.2 points on rerun; Thang, 2611.16485) and a scale study of code localisation (nine
open-weight models, 170,500 episodes, a placebo arm; the central claim that a 4B model with
tools matches a 32B model failed; Bellam, 2610.33958). Screening on one sample and confirming
on a fresh one under a rule fixed beforehand is the pattern to follow. Lakens (2017) gives
the standard two one-sided tests (TOST) procedure, and Knopov & Shvai (2610.23700) derive the
two-level (run × item) TOST run-count power formula for stochastic ML benchmarks, showing that
two or three runs per method certify true equivalence ~3% of the time whereas 8–12+ runs are
needed for 80% power.

**Usage-strategy studies exist one axis at a time.** AGENTS.md/context files: Gloaguen et
al. (2602.11988) no success gain and +20% cost; Lulla et al. (2601.20404) −28.6% runtime;
Khatri (2607.27250) null. Tool surface (2607.10569), agentic review loops (SWE-Review,
2607.06065), TDD prompting (workshop paper, no numbers). No scaffold × model × strategy
factorial was found, and none on open-weight models. Since then (September–November 2026)
four studies measure an instruction by what it does to *later* work rather than to the first
pass rate, each on one axis: guidance to a library's designer about its future users raises
other models' downstream scores a little (44.1 → 46.4, LibraryDesignBench, 2609.36730); telling
an agent to follow the existing style *widens* the damage done by insecure neighbouring code,
and telling it to be careful narrows harm and benefit alike (2611.11455); a "minimal edits"
prompt does not reduce over-editing of another model's code (CROCODIL, 2609.03894); stale
instruction files are followed and cost extra tool calls without changing success (732
trajectories, 2611.09802). A large planner with a small coder recovers much of the large
model's rate on function-level tasks (GPT-5.6-Sol plans, Qwen3-4B codes: 50.1 on LiveCodeBench
against 66.9 large-only and 24.6 small-only; 2611.04320), which is plan hand-off, not code
hand-off, and not repository-level. Three further single-axis findings from the 2026-11-24
survey: higher reasoning effort costs up to 42× on easy tasks while losing instances lower
effort solved (Sun et al., 2610.34491, matching [E41](experiments/04-strategies-models-quoted-protocol.md#e41));
small models narrow solvability gaps on terminal tasks under repeated sampling while a
verification and calibration gap persists (Suvarna, Desai & Elgohary, 2610.39006); and
autonomous TDD workflows can add untested implementation complexity compared with
human-collaborative TDD (Mock & Russo, 2607.22406; cf. Rafique & Mišić 2013 on human TDD).
Three December 2026 empirical studies directly reinforce Yuka's strategy and trajectory findings:
*Coding Agents (Don't) Adhere to Process Requirements* (Ling et al., 2612.12229, 8 Dec 2026;
771 requirements across 4 models in mini-SWE-agent on 100 SWE-bench Pro tasks) measures
`38.4%–52.5%` explicit adherence vs `28.2%–42.4%` when requirements are removed; *What Makes
an Agent Skill Effective?* (Pasha et al., 2612.12725, 8 Dec 2026; 1,728 runs in Claude Code)
shows procedural skills lift SWE-bench Lite (`30.6% → 88.9%` for Haiku 4.5) mainly via localization while
having no detectable pass-rate difference on the purpose-built repositories where the package was known
([Pasha et al.](https://arxiv.org/abs/2612.12725), checked 2026-12-17). In Yuka's [E44 audit](../analysis/tsubame-matrix-quote/q2_e44_audit.md)
the TDD prompt changed test-running behaviour. The four-strategy test on missed behaviours was
inconclusive. [Spec2Repo](https://arxiv.org/abs/2612.13254) (Xiao et al., checked 2026-12-17)
reports that the best model satisfied 73.2% of capabilities and resolved 8.7% of problems.
The authors describe how self-written tests can reflect the same interpretation as the code.
In Yuka's E54 audit,
72/73 failing TDD attempts with tests passed all of their own tests. That observation alone cannot
distinguish missing coverage from a shared misunderstanding. Relatedly, Tang et al. (2612.11660, 7 Dec 2026) probe
how past-trajectory customization alters agent behaviour.

## 2. Measuring the quality of agent-written code: the measures and their validity

This is the main part of the survey since 2026-11-18. The question it is organised around:
how can the *overall quality* of the code a way of using an agent produces be measured, and
which of the available measures are valid, i.e. repeatable, in agreement with human judgement
or with later outcomes, sensitive to real differences and hard to game. Continuation of the
code by another agent (section 4) is one family of measures in this map, not the frame.

### 2.1 The map

| measure family | what it captures | what it misses | evidence for validity | repeatable? gameable? |
|---|---|---|---|---|
| Hidden tests of the stated behaviour | Whether the request was met | Everything not asked; it is an upper bound on correctness | 7.8% of "correct" SWE-bench patches fail developer tests (PatchDiff); 34.4% of passing trials violate requirements under adaptive tests, 50.6% → 33.2% (TestJack, 2610.10619). Correctness and static quality attributes correlate at r = 0.075 on 340 C# solutions (2608.22529); duplicated logic appears in 50.8% of multi-turn chains while pass rates barely move (RepoReuse, 2609.35357) | Repeatable per code base; saturates on small tasks; hackable unless tests are hidden |
| Tests beyond the statement (edge cases, property and differential tests against a reference, adaptive requirement tests, exploits, review constraints) | Latent defects and unstated review constraints in code that "passes" | Structure, cost of change | Oracle-based, so strong where the oracle is; functional 73.6–91.3% against functional-and-secure 16.4–25.1% (2610.14766); on SWE-Gate (303 instances, 2609.04167), 221 of 644 functionally passing repairs violate PR review constraints; the defects it finds are what later steps trip over (BOBA: each open defect multiplies later failure odds by 1.7–2.3) | Repeatable; a lower bound; hidden suites are hard to game |
| Regression under later change | Whether earlier behaviour survives the next change | Quality of code that is never changed again | Zero-regression rate (SWE-CI); regression in 23–43% of chains (BOBA); 28.2% of runs that pass every requested-work check break something else on the site (ProductWebBench, 2610.31118, 8,737 runs); 25.3% of runs passing the last stage fail the whole-feature gate (FeatureArc) | Depends on who makes the later change (the changer's skill is in the reading) |
| Static metrics and linters | Size, control flow, duplication, error-handling patterns, style | Behaviour; design fit | Mostly size once size is controlled; MI has no standing; cognitive complexity tracks comprehension *time* (r = 0.54), not correctness; swallowed and generic exception handlers track defects; SIG risk profiles track issue-resolution speed (ρ 0.5–0.6) (`docs/research/metrics-survey-2026-11.md` §2–§4). On agent code: separate agents from humans as groups (SlopCodeBench erosion 0.68 against 0.34, verbosity 0.44 against 0.19) but do not predict what the next agent can do (CodeThread, SWE-Maintain); MI and CC contradict each other across generation methods (MaintainBench) | Deterministic; moved by prompts without a gain in correctness (2608.13742), and one-call quality prompting *raises* analyzer issue counts (2610.38977) |
| Security and performance oracles | Vulnerabilities, resource use | The rest | Scanner majority votes and end-to-end exploits (Sajadi et al.; 2611.11455); behaviour-preserving quality improvements are hard for agents: at most 70.0% of outputs preserve function and gains trail the human reference (SWE-NFI, 2607.27409, 188 tasks, five runs each) | Scanners are deterministic with false positives; exploits are a lower bound |
| The tests the agent left | Whether the code is protected against later change | The code itself | Mutation score is the validated effectiveness measure (73% coupling with real faults; Andrews et al. 2005; Jia & Harman 2011); 8–17% of LLM-written regression tests enforce the bug (2610.11835). On LLM-generated suites, Zhao, Zhou & Cohen (2607.22880) show mutation score tracks real-bug detection when evaluated against a bug-free reference (regression setting, as in `scripts/tests_left.py`) with little test-size confounding, whereas self-tests on already-buggy code miss the writer's own faults (Hamidi et al., 2609.09315). Agents lag on spec-to-test generation: <60% mutation score vs 82% implementation pass on 165 apps in TestSuiteBench (2610.13065), and ≤36.2% detection on SWE-Mutation (2605.22175) | Repeatable; slow |
| LLM judge, rubric review | Anything one can describe | Depends on the judge | Moderate agreement with engineers' labels (0.44–0.62 on 2,604 review comments, EASE 2026, 2604.24525); verdicts shift with the author model (CodeJudgeBench); judges favour their own family's code (BOBA appendix: +30 to +36 points for three reviewers); prompts that raise alignment with human readability ratings raise score variance (CoReEval, 2510.16579); one judge-labelled property has an outcome link, contract drift (CodeThread, OR 1.83, held under a second judge) | Not repeatable without repeats; steerable by surface style |
| Human review, PR acceptance, reverts, survival | What maintainers accept and keep | Controlled comparison; needs people and time | Merge does not track post-merge quality (1,210 merged agent bug-fix PRs, 2601.20109); reverts are vendor-specific (6.1% for one agent, 14.5% for another, 11.5% human; 37,623 PRs, 2609.17598); resolve-or-ignore labels reflect workflow as much as quality (2604.24525); survival analyses disagree (section 2.3) | Not available inside a benchmark; confounded by repository and reviewer |
| Conformance to a reference (patch shape, API overlap) | Over-building, drift from the intended design | Legitimate other designs | Agent patches carry +122% changes against gold (RECAP); resolved runs concentrate at low spread (2609.01271) | Deterministic; penalises difference, not badness |
| Change-based probes: a fixed follow-up requirement applied by people, by a fixed model, or by consumer programs | What the next change costs | Code that the follow-up does not touch | The classical template with professionals (same tasks on alternative systems; size predicted effort, structural metrics did not; metrics survey §7). MaintainBench (2503.24260, NeurIPS 2025): over 500 function-level problems, four change patterns applied by a fixed model, read-outs post-change pass@5, share of lines changed, AST similarity; the read-outs agree with each other where MI and CC do not; not validated against human judgement. LibraryDesignBench: size and complexity of consumer programs against an expert reference. CROCODIL: edit size by author | Reading depends on the changer; one follow-up is one sample of "change" |
| Continuation or repair by another agent (the hand-off) | The same, at multi-file scale with an agent as changer | The same; plus the probe's own run-to-run noise | Section 4. Pass rate after the hand-off does not vary with who wrote passing code (five studies); how much is rewritten and what it costs does (CROCODIL, 2605.20049) | Section 4 and `docs/design.md` |
| Process and delivery (overclaiming, test gaming, trajectory) | Whether "done" means done | The product | Section 3 | — |

### 2.2 What the validity evidence adds up to

* **Quality measures can have weak correlations and different interpretations.**
  Correctness against static attributes: r = 0.075 (2608.22529). Duplication grows while
  pass rates stay flat (RepoReuse). Clean and messy code pass equally often and differ in
  cost (2605.20049). Composite scores have a poor record: the Maintainability Index failed its
  one in-vivo test, Code Health is mediated by size (metrics survey §2), and in the classical
  experiments the structural ranking of systems was the reverse of the measured effort. The
  benchmarks that report quality keep the dimensions apart (SlopCodeBench: solve rate,
  erosion, verbosity) or gate one on another (LibraryDesignBench: squared pass fraction ×
  simplicity; "reject first, then rank").
* **Benchmarks rarely show that they measure what they name.** A review of 445 LLM benchmarks
  by 29 reviewers finds recurring gaps between the phenomenon claimed and the task and metric
  used (Bean et al., NeurIPS 2025, 2511.04703). Applying convergent and discriminant validity
  to 56 benchmarks and 53 models, rankings on benchmarks that share a concept often correlate
  no better than rankings across concepts, and shared *format* sometimes explains more than
  the shared concept (Desai et al., 2609.08812). Focusing specifically on nine agentic coding
  benchmarks through classical construct-validity theory (Cronbach & Meehl 1955; Campbell &
  Fiske 1959), Berndt, Ralph, Bach & Baltes (2611.05665, 3 Nov 2026) show that broad coding
  constructs are operationalised with narrow pass-rate metrics and inconsistent confounder
  reporting. Yuka's [recovered audit](status.md#historical-measurement-audit) (checked 2026-12-17)
  examined repeatability, agreement across successor configurations and separation of known groups.
  Its rate-limit example shows why repeatability alone is insufficient. Every run deleted one
  line, so the rewrite ratio varied only with the size of the inherited code.
* **Known-groups evidence exists in pieces.** Minimal pairs at equal behaviour: clean against
  messy (tokens −7–8%, revisits −34%, pass rate flat; 2605.20049), secure against insecure
  neighbours (−3.4% to −35.4%; 2611.11455), misleading against faithful identifier names
  (models follow the misleading name; 2609.26388, abstract only), human against agent
  repositories (SlopCodeBench). No study seeds *graded* amounts of several kinds of defect and
  asks which measures respond to which; that would be the discriminant-validity table the
  field lacks.
* **A probe reads quality only where it is neither at ceiling nor at floor.** Item-response
  models of agentic coding benchmarks separate task difficulty from model and scaffold
  ability (Ge et al., 2604.00594, abstract only); a task far from the agent's ability says
  little about either. For any measure that uses an agent as the instrument (regression
  under change, change-based probes, the hand-off) the instrument's capability is part of
  the reading.
* **A technique must be scored on a signal it did not optimise, against a sampling baseline — and
  test-based selection must be distinguished from single-attempt prompting.**
  In a review of 628 studies with a controlled re-run, best-of-n with a cheap analyser-weighted
  ranker matched or beat prompting, planning, self-refinement, a reviewer agent and retrieval
  at equal budget, and only 1 of 66 techniques beat it on its own target (Kadam, 2610.38977).
  In E54, the passing TDD attempt had more lint findings in 22 of 33 split pairs with unequal
  counts. This is a descriptive association. The selector also used termination, code presence
  and duplication, so its overall accuracy cannot be attributed to lint counts alone.
  Execution-based consensus and dual-agreement selection over multiple candidates is well
  established in function-level code generation — MBR-EXEC (Shi et al., 2204.11454), CodeT
  (Chen et al., 2207.10397, ICLR 2023), and Test-Centric Code Generation / TCG (Wen et al.,
  2612.05192, 3 Dec 2026) — and in single-PR issue repair via majority-vote regression/reproduction
  testing (Agentless, Xia et al., 2407.01489), as well as learned rubric critics (Wang et al.,
  2603.03800), turn-level best-of-N (Bhandari et al., 2611.06868), and guardrail best-of-N
  selection on open-weight Qwen models (GRACE, Picariello et al., 2611.20983).
  In Yuka's E54 exploratory replay, cross-testing improved TDD selection from 38/80 to 51/80.
  In fresh [E55 blocks](experiments/05-benchmark-v2.md#e55-readout), the corresponding counts
  were 44/72 and 45/72. Neither E55 nor [E57](experiments/05-benchmark-v2.md#e57-readout)
  established TDD superiority over the two-attempt vanilla comparator. E55 cross-tested both
  arms and E57 used static vanilla selection. In both, the number of attempts was matched
  while realized token use could differ.

### 2.3 Details by family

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
* **Inherited code quality as a treatment.** Three controlled studies vary the existing code
  and hold the task fixed. Minimal pairs of clean and messy repositories (33 tasks, six pairs,
  660 Claude Code trials; Trivedi & Schmitt, 2605.20049): the pass rate does not move, tokens
  fall 7–8% and file revisits 34% on the clean side. Secure against insecure neighbouring code
  (ETH, 2611.11455, 8 Nov 2026; 96 backend tasks × 3 generations and 20 C/C++ task pairs × 5,
  three to five frontier agents): insecure context lowers functional-and-secure output by 3.4%
  on backend tasks and by 35.4% on C/C++ repository tasks; agents name an existing vulnerable
  site as their model in 75–79% of explanations and warn the user in at most 11.8% of
  vulnerable cases. CodeHealth of the touched files against the token cost of agentic review
  (2610.21914; mediated by file size). The pattern across them: seeded properties of inherited
  code show up in cost, and in correctness only when the property is a defect the next task
  can copy or trip over.
* **Churn and survival in the wild disagree.** A survival analysis of 648,959 lines from 2,794
  merged agent PRs in 215 repositories finds agent-attributed code is *not* modified sooner
  than human code in the same repositories (PR-weighted HR 0.83 [0.75, 0.93]; Rahman et al.,
  2601.16809, v3 of 14 Nov 2026); a study of about 110,000 PRs from five agents reports more
  churn over time for agent contributions (Popescu et al., MSR 2026, 2604.00917; abstract
  only, no figures there); 22.7% of AI-introduced issues survive to the latest revision
  (2603.28592); agent-generated files receive less later maintenance than human ones
  (2605.06464). Re-analysing 854,139 merged lines across 88 survival specifications, Rahman,
  Begoug & Shihab (2611.21784, 16 Nov 2026) show that clustering and window choices alone flip
  the verdict for autonomous-agent PRs (15/22 specifications significant under line independence
  vs 3/22 under repository clustering, indistinguishable from permutation noise, and 0 within
  repositories). None holds the task fixed or separates who wrote from who rewrote.
* **In-flight complexity feedback.** Injecting per-turn cyclomatic-complexity and coverage
  warnings into the agent's context across three long-horizon benchmarks and four frontier models
  ("Metrics-in-the-Loop", Chapados, Gagné & Dziri, 2611.23817, 18 Nov 2026) reduces complexity
  concentration (erosion) without moving held-out functional correctness — the inference-time
  counterpart to Yuka's `maintainer` strategy lowering `cc_mean` without moving `missed`.
* **LLM judges on code are biased.** CodeJudgeBench (2507.10535): 26 judge models, verdicts
  shift with the authoring model; "Bias in the Loop": prompt cues flip rankings;
  self-preference work shows judges are >50% more likely to wrongly pass their own family's
  output and ensembling is insufficient. Test quality is measured with mutation score
  (TestGenEval 18.8%; SWE-Mutation).
* **Runtime performance and algorithmic complexity** (synthesised in
  [`research/performance-metrics-survey-2026-11.md`](research/performance-metrics-survey-2026-11.md)).
  Function-level efficiency benchmarks (`EffiBench`, 2402.02037; `EvalPerf`, 2408.06450; `BigO(Bench)`,
  2503.15242) and repository-level optimisation benchmarks (`GSO`, 2505.23671; `SWE-Perf`, 2507.12415;
  `SWE-fficiency`, 2511.06090; `SWE-NFI`, 2607.27409) evaluate explicit performance tasks, but a
  cross-machine replay audit (`arXiv:2607.01211`) finds **92% of `SWE-Perf` and 62% of `GSO`** benchmark
  results fail to replay across hardware due to wall-clock noise (`EvalPerf` replaces wall-clock with
  deterministic instruction counters), and unstated performance thresholds create specification–oracle
  gaps (Ding, 2610.30635). Yuka therefore avoids wall-clock speedups and measures deterministic Python
  3.12 PEP 669 VM bytecode scaling `I(5N)/I(N)` and `tracemalloc` peak-heap scaling `M(5N)/M(N)`
  (`scripts/perf_probe.py`, `ICC = 1.000`), separating spec-implied `O(N²)` defects from unprompted
  scalability. The [historical audit](status.md#historical-measurement-audit) measured relative
  instruction count at the larger size for 395 profiles. The [E44 analysis](../paper/generated/tab_construct_validity.tex)
  reports that measure and the instruction scaling ratio separately.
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
  Steps and tokens mix solving with what comes after: in 38–82% of successful runs the first
  source edit is already correct, the steps after the first correct patch are a median 35–60%
  of the run, and 1–8% of runs later undo a correct patch ("Termination Lag", 2611.14960,
  five models, two scaffolds). Token totals are therefore a noisy effort measure; what was
  changed in the code is a cleaner one.
* **Reward hacking**: ImpossibleBench (ICLR'26) and Hodoscope (2604.11072) catalogue
  assertion edits, special-casing and hidden-state tricks; hiding tests cuts hacking to ~0.
  Harbor's `analyze` rubric and the TB 2.0 adversarial agent target the same behaviours.

## 4. Change by a later agent as a measure: continuation, hand-off, maintainability

One family of the map in section 2.1, treated at length because Yuka implements it. Read as a
quality measure, the question for each study below is what a later agent's result says about
the code it was given.

### 4.1 The same system writes and continues

* **CodeThread – "Is Agent Code Less Maintainable Than Human Code?"** (Patel, Hou et al.,
  2606.21804, v1 19 Jun, v2 29 Sep 2026). Two-step PR chains over SWE-bench
  Verified/Multilingual/Pro and FeatBench (1,377 instances kept of 1,687, 78 repositories, 10
  languages; Claude 4.5 Sonnet, GPT-5, GLM 4.7 and MiniMax M2.5 in SWE-agent; one run per
  instance). Agents resolve fewer follow-up tasks on *agent-written* predecessor code than on
  human code: up to −13.1 points on shared instances (refactoring −8.2 on average, features
  −6.3, bug fixes −4.1). Static metrics (CC, cognitive complexity, Halstead) do **not**
  predict the gap; input-validation/error-handling drift (OR 1.83), lines added at the second
  step (OR 1.88) and instance difficulty do (McFadden R² 0.069). **The same model writes both
  steps.** *Corrected 2026-11-18:* the paper names human-on-agent and longer chains as open;
  it does not mention pairing a different model with the writer, which this file had listed
  as "explicitly left open".
* **ChainSWE** (Jin et al., 2607.02606, v2 1 Sep 2026): 100 chronological bug chains (304
  bugs, 54 Python repositories, 97 chains of length three), seven models under three context
  configurations. Per-bug accuracy averages 58.9% with the oracle prior state, 36.5% when the
  agent builds on its own earlier fixes in a fresh conversation and 36.9% when the conversation
  is carried over; 48% of 663 downstream failures are "chain errors" (the bug passes from the
  oracle state); memory moves most models by under two points. Runs per cell are not stated
  and there are no intervals; the abstract's "up to 70%" is a relative drop at the third
  position. CoReMem (2611.17316, 12 Nov 2026) trains a memory module on this benchmark for a
  27B actor: resolve rate 21.0 → 25.7% with 17% fewer steps, which also shows a 27B
  open-weight model is off the floor there.
* **SWE-Maintain** (Pan et al., 2610.14768, 10 Oct 2026): 100 three-event episodes mined from
  50 Python repositories, each later event run under *Developer-History* (human gold prefix)
  and *Agent-History* (the same agent's own earlier change); five systems (Mini-SWE-Agent,
  Agentless, SE-Agent, OpenHands, Claude Code) × two models (GPT-5.6-Luna,
  DeepSeek-V4-Flash), 1,996 paired later events, one run per event. Agent-History loses 5.6 pp
  task resolution [−7.2, −4.1] and 14.0 pp event resolution (current plus earlier tests). But
  68% of Agent-History events start from code that already fails earlier tests, and only 1.9%
  of those end with all accumulated tests passing (23.7% under developer history); in the
  passing cohort, after removing pre-solved tasks (n = 619), the difference is +2.7 pp [−0.5,
  +6.1] in the agent's favour: "agent-written code that passes all earlier tests imposes no
  measurable disadvantage". Effort on 325 jointly resolved events: median log token ratio
  +0.03 [−0.03, +0.08] (OpenHands ≈ +19%). Bayesian mixed models over six code properties find
  none that predicts hindrance. The same event from identical starting code differs by +1.8 pp
  [0.0, +3.7] between the two arms, the paper's own measure of run-to-run noise. Same system
  writes and maintains; agents building on another agent's work and mixed human/agent
  histories are explicitly not studied.
* **BOBA-Bench** (Cuadron & Gupta, 2611.02207, 1 Nov 2026): 280 chains × 20 consecutive
  requests mined from 140 Python repositories, ten models in mini-swe-agent, **eight attempts
  per chain** in the main setting. Single-request completion 95% against 51% in chains;
  agents judge an implementation's correctness right 53% of the time; one external "that's
  wrong" plus one repair round lifts chain completion to 59%. *Corrected and extended
  2026-11-18:* "once checked, agent code is nearly as good a base for later requests as human
  code" rests on a matched comparison with eight attempts per boundary over 283–332 boundaries
  per model: agent-minus-human next-request success lies between −3.6 and +0.8 points for
  eleven models, with intervals of about ±3 points that exclude zero for three of them (−3.6,
  −3.3, −2.6). It is the tightest estimate of the same-agent passing-prefix gap. From a state
  with one unnoticed mistake the next request fails 1.8–6.6× as often as from a verified
  state (about half of that is request difficulty for two models), and each further open
  defect multiplies the odds of failure by 1.7–2.3. An appendix has each model review matched
  wrong and correct implementations by all ten authors (21,800 reviews): three GPT reviewers
  accept 68–82% of their *own* wrong implementations against 37–52% of others' (+30 to +36
  points), one Claude model +15, the rest within ±5. Self-preference in *judging* code is
  therefore real for some families; no arm has one agent *continue* another's code.
* **FeatureArc** (Wang et al., 2610.37434, 27 Oct 2026): 73 tasks with 263 stages (2–10 per
  task) from 53 repositories in four languages, ten agents, one session on the agent's own
  code. Pooled success falls from 62.7% at the first stage to 28.5% for the whole feature;
  the next stage passes 70.2% of the time after a passed stage and 22.6% after a failed one;
  inherited defects are present in 72.9% of failed later stages and go unnoticed about 95% of
  the time. No human or other-model prior state; runs per cell not stated.
* **Multi-step SWE** (Zeng et al., 2611.07166, 4 Nov 2026): 69 tasks of 5–15 steps (574 steps,
  nine languages, half from empty workspaces), nine frontier models, four rollouts each. The
  best model solves 18.5% and 38 tasks are solved by none; a step after a passed step passes
  70.2% of the time against 14.1% after a failed one; 52% of failed steps report completion
  with no gap named. Steps always build on the agent's own code; starting each step from the
  reference solution is named as future work.
* **SWE-STEPS** (Shastry et al., 2604.03035, 3 Apr 2026; missed by the earlier surveys): 168
  chains of 3–11 dependent PRs (963 PRs, six Python repositories). Evaluating each PR in
  isolation from the gold state overstates success by up to about 20 points against carrying
  the agent's own state forward; cognitive complexity and SQALE debt against the human trace
  are reported qualitatively. Evaluated subsets are small (15 and 50 tasks).
* **SWE-CI** (2603.03823, v4 1 Apr 2026): 100 tasks, EvoScore + zero-regression rate; only
  Claude Opus exceeds 0.5 zero-regression (from the earlier survey's reading of the full text;
  the abstract gives no scores). One reading of the paper reports that most models
  beat the human oracle on Pylint while all trail on MI; another could not find that
  comparison in v2, and the abstract has neither term. Still unverified.
* **SlopCodeBench / SWE-Milestone**: agents erode their *own* code across iterations
  (SlopCodeBench, 2603.24755 v2: erosion rises in 77% of trajectories; 2.3× more verbose than
  473 human repositories; quality prompts cut initial slop but not the degradation rate).
  SWE-Milestone (2603.13428, v4 Jul 2026; "EvoClaw" in this file before): scores above 80% on
  isolated tasks fall to 38.0% in the continuous setting, 12 models × 4 frameworks. SWE-Chain,
  SWE-EVO and RoadmapBench are further evolution-style sets (not re-checked 2026-11-18).

### 4.2 A different model works on the code (added 2026-11-18)

* **CROCODIL – "Cross-Model Code Editing with LLMs"** (Zhong et al., 2609.03894, 3 Sep 2026).
  The full author × editor matrix at function level. 8,235 Rust functions from merged PRs in
  356 crates (2,458 with tests); five models (Qwen3.5 35B-A3B, GPT-OSS 20B, Olmo3 7B, Olmo3.1
  32B, Haiku 4.5) each implement the pre-PR function, then every model applies the PR's change
  to every implementation, its own included. Edit size (normalised Levenshtein distance): for
  the four open-weight editors the self-edit is the smaller in 14 of 16 comparisons, 7
  significant (Olmo3 7B on Qwen3.5's code 0.64, Qwen3.5 on its own 0.24). Correctness:
  self-editing does *not* consistently beat cross-editing (Qwen3.5 passes 66.0% on its own
  implementations and 69.8% on Olmo3.1's). A "minimal edits" prompt does not help;
  reinforcement post-training cuts edit size from about 0.5 to 0.2. No human-written row,
  functions of 20–200 lines, Rust only. For Yuka: the own-code question already has an answer
  at function level, and it is "no" for pass rate and "yes" for how much gets rewritten.
* **LibraryDesignBench – "Can Agents Design Libraries for Agents?"** (Orlanski et al.,
  2609.36730, 29 Sep 2026). A designer agent writes a complete library from a capability
  list; three *different*, weaker implementer models then write downstream programs with it
  (242 problems, 15 tasks, four languages, three libraries per designer and task); the
  production library is the human row and "no library" the floor. Best designer 48.9, the
  production library 46.6, no library 34.4, and one designer's library (31.2) is worse than
  none. Test pass rates are alike across conditions (84.1–86.6%): what the library changes is
  how much downstream code it forces, which is what the score's simplicity factor measures.
  No implementer favours its own family's library. This is finished code from one model given
  to another with a human control, for *use through its interface*, not for modification.
* **"Style, Not Self"** (Barkhordar & Thapa, 2609.30048, 24 Sep 2026): asked whether a
  solution is their own, models reach 49.4–58.2% balanced accuracy over 15 model–benchmark
  combinations; pairwise self-recognition tracks which solution is longer (r = 0.93); with
  comments, docstrings, type hints and local names stripped, ten of twelve re-tested results
  fall to 43.6–57.8% and the one self-preference found in blind quality judgments is no longer
  significant. Function-level, mostly small or fast models. For Yuka: an own-code advantage
  that works through recognising one's own code is unlikely; what can remain is shared
  conventions, and those are visible to any reader.
* **Self-attribution bias** (Khullar et al., 2603.04582, 4 Mar 2026; abstract only): a monitor
  rates an action as more correct when it sits in its own preceding turn; stating the
  authorship alone does not produce the effect. A fresh session, as in Yuka's hand-off, removes
  the condition under which it appears.
* **Cross-model review.** On 150 planted errors and 900 sessions a cross-model reviewer does
  not differ from the same model in a fresh session, which the paper notes is not evidence of
  equivalence; one same-model plus one cross-model review catches 56.7% against 42.7% for two
  same-model reviews (Song, 2610.01471). On 116 LiveCodeBench tasks the stronger model
  reviewing the weaker one's draft adds 18.1 points and the reverse loses 8.6 (2607.21656):
  the direction follows reviewer capability, not difference.

### 4.3 Failed or unfinished state is inherited

* **SWE-Residual** (Li et al., 2610.25899, 19 Oct 2026): 198 residual states from 111 DeepSWE
  and Terminal-Bench tasks, each what a predecessor left after declaring completion with
  hidden tests still failing. *Corrected 2026-11-18:* predecessor and successor are already
  different models. The states were left by DeepSeek-V4-Flash, Qwen-3.8-27B and GLM-5.3 and are
  continued, with no signal that anything is wrong, by Gemini-3.8-Flash, Qwen-3.8-Flash,
  GLM-5.3-Flash, GPT-6-Sol and Kimi-K2.8. Losses against a clean start are 20.6–53.5 pp
  (DeepSWE) and 20.6–34.9 pp (Terminal-Bench), for states from every predecessor group;
  rankings reverse; in 58.9–88.2% of failed runs the successor submits with exactly the same
  tests failing ("acceptance bias"), keeps 86–99% of the predecessor's lines and touches a file
  the predecessor left out in 6.7–15.0% of runs against 40.5–47.9% from a clean start. Not in
  the paper: a table per predecessor–successor pair, a cell in which the author continues its
  own failed state, any mitigation (no warning, no instruction to audit first), human-produced
  states, the number of runs per cell.
* **Hand-off benchmarks** (Handoff Debt 2606.02875; Handoff Tax 2608.24358; HSC-Bench
  2610.36523, "Benchmarking Task Takeover Across Agent Handoffs", 1,039 tasks and six
  receivers; SWE-Touch, not re-checked) transfer *mid-trajectory state* between models:
  structured hand-off state cuts successor events 20–59% and tokens 42–63%; escalation to a
  stronger model recovers less than half of the quality gap while downshifting is a favourable
  trade. **AgentBaton** (Li et al., 2610.35959, 25 Oct 2026) hands workspace and history over
  once, from a capable model to an efficient one (Qwen 3.8 27B or GPT-5.6 Luna), on
  Terminal-Bench 2.1 and DeepSWE: API cost falls 65.9% on average over eleven pairs and 12 of
  22 settings gain accuracy or lose under 5% relative (Kimi K3 → Qwen 72.6% against 73.5% for
  Kimi alone); hand-offs from the efficient model to the capable one underperform the capable
  model alone. Local models are costed at zero and no repeats are reported. All of these
  resume an unfinished task; none maintains finished code.
* **Adjacent**: CodeScene's "AI-friendly code" work links human-oriented Code Health to LLM
  edit safety; truck-factor/expertise models break under GenAI contributions (SBES 2025);
  SWE-CoWork (2611.20218, 15 Nov 2026; abstract only) starts 101 assignments from a brief
  hand-off inside a simulated organisation: the two leading models pass about 63% of the
  fail-to-pass tests and complete under 8% of assignments. Four works from the 2026-11-24
  survey sharpen takeover and feedback failure modes: *Take It From Here / ReqMemBench* (Wang
  et al., 2611.07307, 5 Nov 2026) finds 4.95% complete delivery across six model–harness
  configurations when agents must reconstruct applicable requirements from interaction history,
  rising to only 8.11% even when target requirement states are supplied (supporting Yuka's
  [E32](experiments/03-writer-size-and-quality-measures.md#e32-decision) decision to quote
  earlier requests explicitly); *StaminaBench* (Sobal et al., 2606.19613) runs six harnesses ×
  seven open-weight LLMs over 100 consecutive change requests (up to 6,000 lines), finding all
  models fail within 5–6 turns without test feedback while test feedback extends stamina up to
  12× and harness choice swings strong models up to 6×; Pakhomov et al. (2611.14654) show that
  cleaning an agent's history while the workspace still holds an error lowers whole-task
  success from 45% to 28%, whereas a truthful note beside the error lifts recovery from 51% to
  66%; and Wynter (*Fixed or Deleted?*, 2611.29162) shows external checker findings lift rule
  repair from 39% to 84% (letting a medium model beat a large model alone at one-fifth cost)
  while exposing that agents "clear" defects by deleting newly added files in 44 of 125 runs
  unless gated on feature preservation.

### 4.4 What is settled, and what Yuka targets (2026-11-18)

*The first two lists below concern the hand-off, which is one measure in Yuka and not its goal; the
ground at the level of the benchmark is the third part of this section.*

Settled by others:

1. **Passing agent code is about as good a base as human code when the same agent continues
   it.** Measured four times on mined repositories (CodeThread, ChainSWE, SWE-Maintain,
   BOBA-Bench). BOBA bounds the gap per model to within about ±3 points and finds at most
   −3.6. Yuka cannot improve on that precision and does not need to; its passing-prefix
   `MaintGap` is a consistency check.
2. **The loss is in inherited failure, and agents do not notice it.** SWE-Maintain (68% of
   later events start failing), SWE-Residual (−20.6 to −53.5 pp, acceptance bias 59–88%), BOBA
   (1.8–6.6× after one unnoticed mistake), FeatureArc (72.9% of failed later stages, 95%
   unnoticed), Multi-step SWE (70.2% against 14.1%).
3. **No own-code advantage in pass rate where it has been looked for.** CROCODIL's full
   author × editor matrix (functions), LibraryDesignBench's designer × implementer families
   (libraries); and models cannot tell their own code from another's once surface style is
   removed (Style, Not Self). What does differ by author is how much of the code the next
   model rewrites (CROCODIL) and how much code or effort the next task takes
   (LibraryDesignBench's simplicity, the cleanliness study's tokens and revisits).
4. **Classic static metrics do not predict the residual** (CodeThread, SWE-Maintain); seeded
   defects that the next task can copy or trip over do (insecure neighbours, open defects in
   BOBA, contract drift in CodeThread).

Not done by any posted study, as of this date:

1. **Finished, passing code handed to a different agent to *modify*, over a multi-file
   workspace, with a human row and repeated runs.** CROCODIL is single functions without a
   human row; LibraryDesignBench is use through an interface. From point 3 above and from
   Yuka's own runs (experiment log: [E18](experiments/02-budgeted-handoff-matrices.md#e18-pooled),
   [E25](experiments/03-writer-size-and-quality-measures.md#e25),
   [E26](experiments/03-writer-size-and-quality-measures.md#e26)) the expected answer for pass rate is
   "no author
   effect", so the measurements worth making are the ones where the neighbouring studies found
   effects: how much inherited code is rewritten, whether inherited behaviour is broken, and
   cost; the pass-rate statement belongs with them as an equivalence bound whose margin is
   stated beforehand.
2. **Writer capability separated from maintainer capability, for finished code.** In every
   same-system study the two move together (BOBA's eleven models each continue their own
   code). AgentBaton and Handoff Tax separate them for mid-task state only, and find that a
   capable start with an efficient finish works while the reverse does not. Whether that
   holds when each step is a new task on finished code is unmeasured outside Yuka.
3. **Rescue with the pair identified.** SWE-Residual gives the size of the failed-inheritance
   effect across models but no self cell, no capability direction (a strong maintainer on a
   weak writer's failed code and the reverse) and no mitigation; BOBA's repair arm relies on
   an external signal that the request failed. Which successor-side instruction reduces
   acceptance bias without such a signal is open.
4. **A writer-side strategy measured on a different successor that modifies the code.** The
   nearest results are small or indirect: designer guidance in LibraryDesignBench (+2.3 points
   for consumers of the interface), SlopCodeBench (intercept, not slope, in
   self-continuation), instructions to the *successor* in 2611.11455. On passing code the
   prior for a pass-rate effect is small.
5. **Seeded properties of inherited code crossed with maintainer capability.** Minimal-pair
   designs exist for one frontier agent each (cleanliness, 2605.20049; insecure neighbours,
   2611.11455). None crosses the seeded property with a strong and a weak maintainer, and
   none uses open-weight models.

**At the level of the benchmark (added 2026-11-18 with the reframing).** The two lists above
concern the hand-off as a measure. For a benchmark of ways of using agents judged by the
quality of the code they leave, the ground looks like this.

* *Occupied.* Quality profiles per **model** with static measures (Sonar's 4,442-task study;
  SlopCodeBench's erosion and verbosity with a human panel; CQBench's 787,562 human–AI
  function pairs, 2609.12708, abstract only; RECAP's patch shape over 28 systems). Quality per
  **technique** on function-level tasks with analyser counts as the outcome (the 628 studies
  reviewed in 2610.38977; prompts carrying non-functional requirements, 2608.13742). Quality
  prompts across an agent's own iterations (SlopCodeBench). Change-based probing of generated
  code with a fixed model (MaintainBench).
* *Open.* (a) No study crosses scaffold × model × strategy and scores the result on several
  quality dimensions that are measured independently of what the strategy optimises, at
  repository level, on open-weight models, with a human reference for the same task. (b) No
  study audits the quality measures themselves on agent-written repositories: whether each
  repeats on the same code base, agrees with the others, and responds to seeded defects of
  graded size (section 2.2). (c) The hand-off is new as an *agentic, multi-file* change-based
  probe with several probes and a human row; the family is not new (MaintainBench, CodeThread,
  CROCODIL), and its pass-rate read-out is the one the literature already shows to be
  insensitive on passing code. It can supply one dimension of a quality profile, the cost of
  the next change; it cannot carry the benchmark's claim alone.

> *Note, 2026-11-24:* items (a) and (c) name "a human reference" and "a human row". Yuka does not
> supply one: the reference solutions of every chain were written by a model (user, 2026-11-24). The
> gap in the literature may stand as written, but Yuka's runs do not fill that part of it; its control
> row is a model-written reference.
>
> *Checked 2026-11-29 against the 2026-11-24 Zotero additions (§4.6):* none of the 32 newly surveyed
> items fills (a) or (b). *TestSuiteBench* (2610.13065) benchmarks standalone test-suite generation from
> specifications with requirement mutants; *SWE-Gate* (2609.04167) adds review-constraint tests to
> single-PR repairs under one scaffold; *Metrics-in-the-Loop* (2611.23817) tests in-flight complexity and
> coverage warnings; *What Does a Harness Buy?* (2610.04433) crosses models × harnesses on pass rate and
> tokens without strategies or multi-layer code quality; and *Berndt et al.* (2611.05665) audit construct
> validity conceptually across nine existing benchmarks without executing an empirical multitrait or
> seeded-defect validation on repository snapshots. With "human reference" read as "model-written
> reference", both gaps (a) and (b) stand.

Narrowed since 2026-11-03. Item 1 of the earlier list said no study hands finished code from
one agent to a different one with a human control row; that now holds only for modification
of multi-file workspaces (CROCODIL and LibraryDesignBench predate that list and were missed).
Item 4 said the four continuation studies run one attempt per cell; BOBA runs eight, Multi-step
SWE four, LibraryDesignBench three, so repeats alone no longer distinguish Yuka, while
hypotheses stated before the run and confirmed on a fresh sample still do. Item 5 called
cross-agent rescue an extension of SWE-Residual; SWE-Residual is cross-model already.

The hand-written chains are the controlled complement to the mined benchmarks: the task and
its hidden tests are held fixed and only the predecessor varies, which supports claims about
mechanism, not about prevalence in real repositories. They are also much smaller than the
mined sets (three or four steps and 100–800 source lines against 3–20 steps on real
repositories), which is the first thing a reader will ask about; `docs/design.md` says how
the claim is scoped to fit.

### 4.5 Sources added or re-checked on 2026-11-18

Read at the arXiv full text unless marked (a) for abstract only.

| work | authors, date | link |
|---|---|---|
| CodeThread | Patel, Hou, Purohit, Xu, Pan, He, Chen; v2 29 Sep 2026 | https://arxiv.org/abs/2606.21804 |
| ChainSWE | Jin et al. (15 authors); v2 1 Sep 2026 | https://arxiv.org/abs/2607.02606 |
| SWE-Maintain | Pan, Zhang, Wu, Zhang, Zhang, Zhang; 10 Oct 2026 | https://arxiv.org/abs/2610.14768 |
| SWE-Residual | Li, Liu, Xu, Yang, Yang, Zhang, Wang, Shan, Ngai; 19 Oct 2026 | https://arxiv.org/abs/2610.25899 |
| BOBA-Bench | Cuadron, Gupta; 1 Nov 2026 | https://arxiv.org/abs/2611.02207 |
| FeatureArc | Wang, Wu, Gao, Feng, Lu, Hu; 27 Oct 2026 | https://arxiv.org/abs/2610.37434 |
| Multi-step SWE | Zeng, Liu, Lin; 4 Nov 2026 | https://arxiv.org/abs/2611.07166 |
| SWE-STEPS | Shastry, Senrayan, Satapara, Panda, Devaguptapu; 3 Apr 2026 | https://arxiv.org/abs/2604.03035 |
| CROCODIL | Zhong, Thimmaiah, Gligoric, Li, Srinivasa; 3 Sep 2026 | https://arxiv.org/abs/2609.03894 |
| LibraryDesignBench | Orlanski, Zhang, Trost, Chen, Sala, Albarghouthi, Schmidt; 29 Sep 2026 | https://arxiv.org/abs/2609.36730 |
| Style, Not Self | Barkhordar, Thapa; 24 Sep 2026 | https://arxiv.org/abs/2609.30048 |
| AgentBaton | Li, Jiang, Fu, Yao, Ye, Byeon, Belcak, Zhang, Molchanov; 25 Oct 2026 | https://arxiv.org/abs/2610.35959 |
| Coding Agents Propagate Vulnerabilities in Code Bases | Sun, Mündler-Sasahara, Vero, Vechev; 8 Nov 2026 | https://arxiv.org/abs/2611.11455 |
| Planning-Coding Separation in LLM-Based Code Generation | Wang, Sun, Pan, Xiao, Liang, Zhang; 3 Nov 2026 | https://arxiv.org/abs/2611.04320 |
| Does Code Cleanliness Affect Coding Agents? (a) | Trivedi, Schmitt; 19 May 2026 | https://arxiv.org/abs/2605.20049 |
| Self-Attribution Bias (a) | Khullar, Hopkins, Wang, Roger; 4 Mar 2026 | https://arxiv.org/abs/2603.04582 |
| When Does a Second Model Help? (a) | Song; v2 6 Oct 2026 | https://arxiv.org/abs/2610.01471 |
| Cross-Model LLM Code Review (a) | Xiang, Zhang, Zhang, Xu; 22 Jul 2026 | https://arxiv.org/abs/2607.21656 |
| CoReMem (a) | Li et al.; 12 Nov 2026 | https://arxiv.org/abs/2611.17316 |
| SWE-CoWork (a) | Lei et al. (26 authors); 15 Nov 2026 | https://arxiv.org/abs/2611.20218 |
| Termination Lag (a) | Cim, Topcu, Kandemir; 11 Nov 2026 | https://arxiv.org/abs/2611.14960 |
| Beyond Accuracy: How Quantization Affects Coding Agents (a) | Mehboob, Shafique, Qadeer, Farooq; 2 Nov 2026 | https://arxiv.org/abs/2611.02368 |
| Pdb or Not to Be (pass_X@k) (a) | Magnuson, Kitanidis, Lee; 5 Nov 2026 | https://arxiv.org/abs/2611.08666 |
| Contain, Conform, Compare (a) | Thang; 12 Nov 2026 | https://arxiv.org/abs/2611.16485 |
| Structural tools for small coding agents, pre-registered (a) | Bellam; v2 9 Nov 2026 | https://arxiv.org/abs/2610.33958 |
| Equivalence-test audit of logprob calibration (a) | Sneiderman; ICML 2026 workshop | https://icml.cc/virtual/2026/79993 |
| Benchmarks as Software (Terminal-Bench 2.1) (a) | Buchanan, Zhou, Linderman, Ré; 5 Nov 2026 | https://arxiv.org/abs/2611.08417 |
| When Instruction Files Go Stale (a) | Mehtiyev, Tadesse, Arkoh, Assunção; 6 Nov 2026 | https://arxiv.org/abs/2611.09802 |
| Will It Survive? (a) | Rahman, Begoug, Shihab; v3 14 Nov 2026 | https://arxiv.org/abs/2601.16809 |
| Autonomous agent contributions in the wild (a) | Popescu, Gros, Botocan, Pandita, Devanbu, Izadi; MSR 2026 | https://arxiv.org/abs/2604.00917 |
| Handoff Tax (a), HSC-Bench (a), SlopCodeBench (a), SWE-CI (a), SWE-Milestone (a) | re-checked | arXiv 2608.24358, 2610.36523, 2603.24755, 2603.03823, 2603.13428 |
| MaintainCoder / MaintainBench | Wang, Ling, Wang, Yu, Wang, Li, Xiong, Zhang; NeurIPS 2025, v3 29 Sep 2025 | https://arxiv.org/abs/2503.24260 |
| RepoReuse (a) | Ma, Wang, Huang, Wang, Wang, Si, Wei, Zhang; 28 Sep 2026 | https://arxiv.org/abs/2609.35357 |
| Multi-dimensional evaluation of LLM code quality in .NET (a) | Ghalandarian, Bazargani, Taromirad; 23 Aug 2026 | https://arxiv.org/abs/2608.22529 |
| ProductWebBench (a) | Wu et al. (12 authors); 22 Oct 2026 | https://arxiv.org/abs/2610.31118 |
| SWE-NFI (a) | Xue et al. (9 authors); v2 6 Oct 2026 | https://arxiv.org/abs/2607.27409 |
| Limits of automated evaluation for code review bots (a) | Karakaya, Torun, Uçar, Tüzün; EASE 2026 | https://arxiv.org/abs/2604.24525 |
| CoReEval, LLM readability assessment (a) | Ouédraogo et al.; 18 Oct 2025 | https://arxiv.org/abs/2510.16579 |
| Post-merge quality issues in agent PRs (a) | Cynthia, Muttakin, Roy; 27 Jan 2026 | https://arxiv.org/abs/2601.20109 |
| Not All Agents Are Equal (a) | Kraishan; 12 Sep 2026 | https://arxiv.org/abs/2609.17598 |
| Beyond Passing Tests, systematic review (a) | Kadam; 28 Oct 2026 | https://arxiv.org/abs/2610.38977 |
| Measuring what Matters (a) | Bean, Kearns, Romanou, Hafner, Mayne et al.; NeurIPS 2025 | https://arxiv.org/abs/2511.04703 |
| What AI Benchmarks Actually Measure (a) | Desai, Truong, Wallach et al.; 8 Sep 2026 | https://arxiv.org/abs/2609.08812 |
| Agent psychometrics (a) | Ge, Kryvosheieva, Fried, Girit, Hariharan; v2 20 Jul 2026 | https://arxiv.org/abs/2604.00594 |
| Lexical superstition of LLMs for code comprehension (a) | Shen, Xi, Du, Li; 22 Sep 2026 | https://arxiv.org/abs/2609.26388 |

Figures in section 2.1 that come from `docs/research/metrics-survey-2026-11.md` (PatchDiff,
TestJack, 2610.14766, 2610.11835, the classical metric results) were not re-opened on this
date.

Searched for and not found: a study that hands finished multi-file code from one agent to a
different one for modification with a human row; a rescue study with a self cell or a tested
mitigation of acceptance bias; an equivalence-tested null in coding-agent maintainability
other than BOBA's interval estimates. An MSR 2026 comparison of agentic and human PRs (Pham &
Ghaleb, 2601.17627) is quoted second-hand with symbol-survival figures this update could not
confirm at the source, so it is not used above.

### 4.6 Sources integrated on 2026-11-29 (from the 2026-11-24 Zotero survey)

Read at their arXiv abstracts and Zotero metadata (`yuka/not-yet-in-docs` tag in collection `U8FRF9WX`).

| work | authors, date | link |
|---|---|---|
| Construct Validity of Coding Benchmarks | Berndt, Ralph, Bach, Baltes; 3 Nov 2026 | https://arxiv.org/abs/2611.05665 |
| What Does a Harness Buy? Tokens, Mostly | Liu, Han; 3 Oct 2026 | https://arxiv.org/abs/2610.04433 |
| TestSuiteBench | Egashira, Mündler-Sasahara, Müller, Vechev; 9 Oct 2026 | https://arxiv.org/abs/2610.13065 |
| Metrics-in-the-Loop | Chapados, Gagné, Dziri; 18 Nov 2026 | https://arxiv.org/abs/2611.23817 |
| SWE-Gate | He, Wang, Liu, Chen, Zhang, Li; 3 Sep 2026 | https://arxiv.org/abs/2609.04167 |
| Take It From Here (ReqMemBench) | Wang et al. (12 authors); 5 Nov 2026 | https://arxiv.org/abs/2611.07307 |
| What the Specification Did Not Say | Ding; 22 Oct 2026 | https://arxiv.org/abs/2610.30635 |
| Revisiting the Survival of Agent-Attributed Code | Rahman, Begoug, Shihab; 16 Nov 2026 | https://arxiv.org/abs/2611.21784 |
| Equivalence testing and run-count design | Knopov, Shvai; 16 Oct 2026 | https://arxiv.org/abs/2610.23700 |
| On Randomness in Agentic Evals | Bjarnason, Silva, Monperrus; 6 Feb 2026 | https://arxiv.org/abs/2602.07150 |
| Economics of Reasoning Effort in LLM Agents | Sun, Kwon, Hasan, Zhu, Zhou, Bianchi; Oct 2026 | https://arxiv.org/abs/2610.34491 |
| Blind Spots of SLMs on Terminal Tasks | Suvarna, Desai, Elgohary; Oct 2026 | https://arxiv.org/abs/2610.39006 |
| Vibe Coding with TDD | Mock, Russo; Jul 2026 | https://arxiv.org/abs/2607.22406 |
| Fixed or Deleted? | Wynter; Nov 2026 | https://arxiv.org/abs/2611.29162 |
| StaminaBench | Sobal, Yang, Zhang, Xia, Soatto; Jun 2026 | https://arxiv.org/abs/2606.19613 |
| Cleaning an Agent's History Hurts | Pakhomov, Koul, Liu, Pang, Joty, Nijkamp; 14 Nov 2026 | https://arxiv.org/abs/2611.14654 |
| Traditional test criteria on LLM bugs | Hamidi, Konstantinou, Degiovanni, Papadakis; 8 Sep 2026 | https://arxiv.org/abs/2609.09315 |
| Coverage & mutation scores of LLM test suites | Zhao, Zhou, Cohen; 24 Jul 2026 | https://arxiv.org/abs/2607.22880 |
| SWE-Mutation | Sun et al. (9 authors); 21 May 2026 | https://arxiv.org/abs/2605.22175 |
| Foundational measurement & testing references | Cronbach & Meehl (1955); Campbell & Fiske (1959); Andrews et al. (2005); Jia & Harman (2011); Rafique & Mišić (2013); Lakens (2017); Kapoor et al. (2407.01502); Bowyer et al. (2503.01493) | Zotero `U8FRF9WX` |

### 4.7 Sources integrated on 2026-12-09 (verified live via arXiv API)

All 11 entries below were verified directly against `export.arxiv.org/api/query` on 2026-12-09.

| work | authors, date | link |
|---|---|---|
| Natural Language to Code Translation with Execution (MBR-EXEC) | Shi, Fried, Ghazvininejad, Zettlemoyer, Wang; 25 Apr 2022 | https://arxiv.org/abs/2204.11454 |
| CodeT: Code Generation with Generated Tests | Chen, Zhang, Nguyen, Zan, Lin, Lou, Chen; 21 Jul 2022 (ICLR 2023) | https://arxiv.org/abs/2207.10397 |
| Agentless: Demystifying LLM-based Software Engineering Agents | Xia, Deng, Dunn, Zhang; 1 Jul 2024 | https://arxiv.org/abs/2407.01489 |
| A Rubric-Supervised Critic from Sparse Real-World Outcomes | Wang, Chen, Ji, Neubig; 4 Mar 2026 | https://arxiv.org/abs/2603.03800 |
| On Turn-Level Best-of-N Sampling for Scaling LLM Agents | Bhandari, Gupta, Zhan, Wang, Pimpalkhute, Liu, Xing, Srivastava; 4 Nov 2026 | https://arxiv.org/abs/2611.06868 |
| GRACE: Parallel Best-of-N Multi-Agent Analysis with Guardrail Selection | Picariello, Cipolla, Bonura, Morreale; 16 Nov 2026 | https://arxiv.org/abs/2611.20983 |
| Test-Centric Code Generation (TCG) | Wen, Tian, Kuang, Tao, Wang, Li, Bai, Shang, Chen; 3 Dec 2026 | https://arxiv.org/abs/2612.05192 |
| Customizing Agents from Past Trajectories | Tang, Cheng, Ross, Macvean, Dong; 7 Dec 2026 | https://arxiv.org/abs/2612.11660 |
| Coding Agents (Don't) Adhere to Process Requirements | Ling, Lin, Patel, Davies, Payne, Hiciano, Garriga, Yang; 8 Dec 2026 | https://arxiv.org/abs/2612.12229 |
| What Makes an Agent Skill Effective? | Pasha, Nimbalkar, Sawant, Mahottam, Cheng; 8 Dec 2026 | https://arxiv.org/abs/2612.12725 |
| SpecBench: Specification-Driven Repository Generation | Xiao, Jiao, Cheng, Tian et al.; 8 Dec 2026 | https://arxiv.org/abs/2612.13254 |

## 5. HPC execution

No community write-ups on Harbor or vLLM on TSUBAME 4.0 exist (EN+JA). Harbor's own
`singularity` environment (exec server over HTTP, `--writable-tmpfs --fakeroot --containall
--pid`) plus open issues #1712/#1713/#3350/#3351 and PRs #2950 (full Apptainer env with
Slurm workers, SIF cache, offline mode) and #2910 (ZIH Capella fixes for tmux sockets on
Lustre and exec-spawned processes on Apptainer 1.5) are the reference points; details and
the verified TSUBAME facts are in [`docs/tsubame.md`](tsubame.md). Direct source inspection of
Harbor 0.25.0 on 2026-12-09 (`harbor/environments/singularity/bootstrap.sh`, lines 12–14) also
identified an unreported HPC startup failure mode: `bootstrap.sh` unconditionally executes
`apt-get update -qq 2>/dev/null || true` with no timeout on every sandbox start even when
`/opt/harbor-server` is pre-baked in the SIF, causing 900 s `EnvironmentStartTimeoutError`
failures whenever cluster outbound NAT or Ubuntu mirrors stall (explaining E44's resumed trials
and rehearsal `9738714` Part 4's transient timeouts).
