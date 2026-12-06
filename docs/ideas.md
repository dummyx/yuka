# Ideas and research questions

> **Reading guide (2026-11-24).** Written between 2026-10-28 and 2026-11-03, under the framing in
> which the hand-off (cross-agent maintainability) was the project's claim. Since 2026-11-18 the
> project is read as a benchmark of ways of using coding agents judged by the overall quality of the
> code they produce, with the hand-off as one candidate measure
> ([`design.md`, "Reframing"](design.md#reframing-2026-11-18)). The ideas below are kept as written.
> The hypotheses H1 to H4 of section A.1 are the ones the experiment records up to 2026-11-17 cite
> ("H2 is not supported", "H4 has not been tested at all"); they are not the proposals H1 to H7 of
> `design.md`. Section G at the end lists which ideas were run.
> The "human" row of these ideas was never realised: the reference solutions of every chain were
> written by a model (user, 2026-11-24), so read "human" below as "reference".

(As framed until 2026-11-18.) The project's novelty claim is the **cross-agent maintainability** layer; everything else is
careful engineering around existing substrates. Since 2026-11-03 the claim is stated as the
factorial (who wrote × who maintains × how each was told to work, on open-weight models with
repeats) rather than as "agent code is less maintainable", which CodeThread, ChainSWE,
SWE-Maintain and BOBA-Bench have measured and found small on passing prefixes; see
`docs/design.md` ("What Yuka claims") and `docs/related-work.md` §4. This note brainstorms
how to make that claim sharp, what to measure alongside it, and which follow-ups the
infrastructure enables.

## A. Sharpening the headline metric

1. **The full hand-off matrix with a human control row.** CodeThread measured only
   `Maint(A→A)` vs `Maint(human→A)`. Yuka measures `Maint(P→S)` for all P, S in
   {agents} ∪ {human}, which separates three things that are confounded today:
   *code that is hard to maintain* (low row mean: `MaintGap(P)` high), *successors that are
   fragile to inherited code* (`Robustness(S)`), and *idiosyncratic code* (`SelfBias(P)`:
   only its author can continue it). Hypotheses: (H1) `MaintGap` is larger for weaker
   open-weight models and for strategies that optimise for passing tests quickly;
   (H2) `SelfBias` is positive for most agents, i.e. agent code is "write-only" for others
   more than for itself; (H3) strategies aimed at the *next* developer (`maintainer`,
   `self-review`) reduce `MaintGap` even when they do not raise step-1 pass rates;
   (H4) a small maintainer continues a large writer's code worse than the reverse.
   H2–H4 are the pre-registered primary contrasts; H1's passing-prefix version is expected
   to be a few points (SWE-Maintain: +2.7 pp [−0.5, +6.1] in the agent's favour on frontier
   writers) and is reported as a replication.
2. **Session vs. code.** Harbor's `--resume-trajectory` lets the same agent continue
   with its conversation intact; the derived task starts a fresh session on the same code.
   `SessionCont(A) − Maint(A→A)` is the value of memory; if it is large, "maintainability"
   of agent code is partly the agent remembering what it meant, which is exactly what is
   lost at hand-off to a human team.
3. **Cost of maintenance, not only success.** `CostTax(P→S)` (tokens/steps relative to
   human code) captures the common case where a successor succeeds but needs twice the
   exploration. Report Pareto fronts (HAL style) per predecessor.
4. **Longer chains and compounding.** With 3-step chains, boundary 2 asks whether damage
   accumulates (`Maint` after two agent steps vs after one agent step vs human/human).
   ChainSWE's 58.9→36.5 drop is the self-continuation analogue; the cross-agent version is
   unmeasured.
5. **Fix the denominator.** Only hand off from predecessors that passed (default), but
   also report the "pass-anyway" matrix: can a strong successor rescue a failed
   predecessor step while doing its own? That is the realistic "inherit a half-done PR"
   scenario, and relates to the Handoff Debt/Tax line of work. SWE-Residual (2610.25899)
   shows this is the large effect (−20 to −54 pp, with 59–88% acceptance bias), so it is the
   second experiment, not a side table: outcomes are rescue rate and acceptance bias per
   (P, S).

## B. Which quality metrics predict maintainability?

CodeThread found classic complexity metrics do not predict the downstream gap. Yuka logs
~60 code/hygiene signals per step and the matrix gives a downstream outcome per
predecessor snapshot, so this becomes a measured question (`predictors.json`). Candidates
that are *not* classic complexity and worth testing first:

* **Change hygiene**: scratch files left, baseline tests modified, dependency drift,
  self-churn, diff size relative to the reference solution.
* **Interface drift**: public symbol count and API surface relative to the reference;
  "defensive bloat" (input-validation/error-handling density, which CodeThread found
  predictive). *Implemented 2026-11-01*: `ref_api_recall`/`ref_api_precision`/
  `ref_api_signature_mismatch`, `ref_similarity`, `ref_sloc_ratio`, `code_defensive_density`,
  `code_swallowed_exceptions`.
* **Readability proxies**: docstring/annotation coverage, naming (identifier length and
  dictionary-word ratio), comment ratio, duplication. *Implemented 2026-11-01*:
  `code_identifier_length_mean`, `code_single_letter_ratio`, `code_naming_pep8_ratio`,
  `code_dictionary_word_ratio`, `code_magic_number_density`.
* **Design structure** (*implemented 2026-11-01*): cognitive complexity, LCOM4 cohesion,
  god classes, import fan-in/fan-out and cycles, third-party imports, largest file. All of
  these are in `PREDICTOR_METRICS`, so `predictors.json` ranks them as soon as a matrix
  with enough predecessors exists (n ≥ 8).
* **Test quality** of agent-written tests: mutation score against the hidden suite's
  mutants (add `mutmut` in the verifier image as an optional reward dimension).
* **Trajectory-derived**: rework ratio and edit/test cycles of the predecessor as a proxy
  for "understood its own design".

A cheap, predictive subset would be directly useful to practitioners as a merge gate.

## C. Strategies worth adding to the matrix

* **Context files** (`AGENTS.md`) generated by the predecessor for the successor: does an
  agent-written handover note recover `MaintGap`? (Links to HSC-Bench's structured state.)
* **Reviewer-in-the-loop**: a second agent reviews before the step is "done" (SWE-Review
  style); measure the effect on the matrix, not only on pass rate.
* **Budget-constrained** runs (step limits, token caps): does pressure increase `MaintGap`?
* **Model-size pairs**: large predecessor / small successor and vice versa, all open-weight,
  to see whether a small model can maintain a big model's code (cost-saving deployment
  pattern) or only the reverse.
* **Human-written vs. agent-written tests as the hand-off contract**: hand off with or
  without the predecessor's own tests present.

## D. Trajectory-side ideas

* **Overclaiming rate** (claims success in the final message but the hidden suite fails)
  per cell; "Failure as a Process" reports 26% fabricated success on Terminal-Bench.
* **Lock-in step**: approximate the decisive-error step by replaying hidden tests against
  per-edit snapshots (needs a snapshot-per-edit plugin; Harbor PR #1868 proposes per-tool-call
  snapshots). Then compare strategies by *how early* they go wrong.
* **Exploration before editing** as a predictor of downstream maintainability of the
  successor's own change: do agents that read more produce more maintainable code?
* **Test-gaming surface**: edits to visible tests, `pytest -k`/`--deselect`, writes to the
  verifier directory; cheap to flag, and strategies may shift it.

## E. Benchmark-construction ideas

* **Chains from real history**: mine repositories for commit triples (feature → dependent
  feature → fix) with tests, the way CodeThread/ChainSWE did, and emit them in Yuka's chain
  format with `environment/repo` + per-step suites; the hand-off compiler then works as is.
* **Multi-language chains** (TypeScript, Go) to test whether `MaintGap` is language-
  dependent; `lizard` already supplies complexity for those.
* **LLM/agent judges as an extra reward dimension** via RewardKit, with a *panel* of
  open-weight judges from different families and per-judge reporting to control
  self-preference bias; validate against the matrix outcome rather than human ratings.
* **Harbor Hub publication**: the chain and derived datasets are plain Harbor datasets; the
  matrix can be a Hub leaderboard dimension.

## F. Threats to validity to design around

* Run-to-run variance exceeds many effects: ≥3 attempts per cell, bootstrap CIs, report
  per-chain breakdowns.
* Hidden-test overfitting of the *tasks*: keep the local simulation checks (suite fails
  before/passes after reference; previous reference fails next suite) and run `harbor check`.
* Instruction leakage of the predecessor identity: the hand-off note says "another
  developer", never which agent; test with and without the note.
* Serving nondeterminism (vLLM batching): fix seeds where supported, log server config.
* Small task count: the pilot has two chains (four since 2026-11-01, when `cronspec` and
  `jpatch` were added; no paid run has used them yet); the hand-off matrix multiplies trials
  but not chains, so conclusions are about these codebases until the mined chains land.
  [Added 2026-11-24: there are five chains since gridcalc was written (2026-11-13), and paid runs
  have used cronspec and jpatch since the strategy pass of 2026-11-02; see the index of the
  [experiment log](experiments/README.md).]

## G. Which of these were run (added 2026-11-24)

Pointers into the experiment log. What each run showed, and its limits, is in the section named,
not here.

| idea | records |
|---|---|
| A.1 the hand-off matrix with a human row; H2 (`SelfBias`) and H3 (strategies) | [E08](experiments/01-first-runs.md#e08), [E09](experiments/02-budgeted-handoff-matrices.md#e09), [E12](experiments/02-budgeted-handoff-matrices.md#e12), [E14](experiments/02-budgeted-handoff-matrices.md#e14), [E18](experiments/02-budgeted-handoff-matrices.md#e18) |
| A.1 H4 and C "model-size pairs" | [E20](experiments/02-budgeted-handoff-matrices.md#e20), [E22](experiments/02-budgeted-handoff-matrices.md#e22), [E24](experiments/03-writer-size-and-quality-measures.md#e24), [E25](experiments/03-writer-size-and-quality-measures.md#e25), [E26](experiments/03-writer-size-and-quality-measures.md#e26) |
| A.3 cost of maintenance (`CostTax`) | [E09](experiments/02-budgeted-handoff-matrices.md#e09), [E12](experiments/02-budgeted-handoff-matrices.md#e12) |
| A.5 hand-offs from predecessors that did not pass | [E30](experiments/03-writer-size-and-quality-measures.md#e30), [E32](experiments/03-writer-size-and-quality-measures.md#e32) |
| B which code metrics predict what the next agent can do | [E25](experiments/03-writer-size-and-quality-measures.md#e25) (exploratory part), [E27](experiments/03-writer-size-and-quality-measures.md#e27) |
| B test quality of agent-written tests, by mutants | [E28](experiments/03-writer-size-and-quality-measures.md#e28), [E31](experiments/03-writer-size-and-quality-measures.md#e31), [E34](experiments/04-strategies-models-quoted-protocol.md#e34), [E36](experiments/04-strategies-models-quoted-protocol.md#e36) |
