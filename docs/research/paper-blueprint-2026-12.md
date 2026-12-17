# Yuka paper revision and submission plan

Updated 2026-12-17 · [Manuscript](../../paper/main.tex) · [Experiment index](../experiments/README.md) · [Exhibit generator](../../scripts/build_paper_exhibits.py)

## The argument

**When do better agent-written tests lead to better software?** Follow the role of tests through three decisions. Can it detect a defect? Can it identify the better of two candidate programs? Does it protect an earlier requirement during maintenance? The evidence is strongest for the first decision. The most useful downstream result comes from supplying tests while holding the starting code fixed.

The manuscript opens with the [spreadsheet specification](../../tasks/chains/gridcalc/steps/formulas/instruction.md) and E55 block 39. An implementation and its tests agreed on the wrong Boolean spelling. That example explains why a test that rejects another program can still be a bad guide to selection. It illustrates one failure mode. Its prevalence is unknown.

## What the evidence supports

All local references in this section were checked on 2026-12-17. The experiment numbers identify the original records. The decision to lead with TDD and the additional sensitivity summaries are post hoc.

| Question | Evidence to report | Limit on the claim |
|---|---|---|
| Does prompting change the tests? | [E57 V1](../../analysis/tsubame-v2/profile.md) estimates +12.18 percentage points in seeded-defect detection across 11 tasks. [E44](../experiments/04-strategies-models-quoted-protocol.md#e44-result-2026-12-08) gives a separate whole-chain comparison. | Detection includes both the availability and the effectiveness of reference-compatible tests. It cannot establish protection against naturally occurring bugs. |
| Does implementation quality move with it? | [V8](../../configs/experiments/tsubame-v2-statements.json) estimates −1.09 points in missed behaviour on six brownfield tasks, with a 95% interval of [−2.69, +0.43] inside ±5. [Task breakdown](../../paper/generated/tab_e57_tasks.tex) shows +3.54 points in detection on these same six tasks, versus +22.48 on the five initial tasks. | The task breakdown is descriptive. V5 compares all four strategies. The planning mean has no registered pairwise test. Small partial correlations give evidence of distinct measurements, without establishing independence. |
| Can tests select the better attempt? | [E54 and E55](../experiments/05-benchmark-v2.md#e55-readout) separate exploration from confirmation. E55 changed 44/72 to 45/72 within TDD. [E57 V9–V10](../experiments/05-benchmark-v2.md#e57-readout) did not establish superiority against two static-selected vanilla attempts. | E55 cross-tests both arms. E57 cross-tests TDD only. Equal attempts can use different token counts. A nonsignificant difference leaves equivalence open. V7 separately compares one TDD attempt with two vanilla attempts using a ±10 point margin. |
| Do inherited tests help? | [E51](../experiments/05-benchmark-v2.md#e51-readout) reduced earlier-suite regressions from 10/48 with an import check to 1/48 with strong tests. One of six selected bases accounts for five of the nine fewer failures. | The intervention supplied a suite on fixed code. It did not assign a TDD workflow. Rewrite share measures edit volume. |
| Does the advantage survive later work? | [E56](../experiments/05-benchmark-v2.md#e56-readout) compared 18 paired origins, each with two continuations per arm. End-state detection was 23.33% versus 7.04%. The regression difference was +8.33 points, with a post-hoc paired block bootstrap interval of [−16.7, +33.3] points. | Both selected origins had to pass. Code and tests vary together. All successors used vanilla. Neither the effect of continuous testing nor the cause of later regressions was identified. |

## Priorities before submission

### 1. Make the evidence independently checkable

**Q2 recovered on 2026-12-17.** The [archive manifest](../../paper/q2-2026-12-17.sha256) identifies all four audit files and twelve input tables. The [reconciliation](../status.md#historical-measurement-audit) distinguishes attempted, scored and repeated hand-offs and corrects fixed counts in the [historical report](../../analysis/q2-validity-audit/report.md). The [new descriptive table](../../paper/generated/tab_q2_repeatability.tex) uses the original one-way ICC formula separately by study, project and successor. The original cross-setting coefficients remain in the historical record. On the rate-limit task every run deleted one line, so the apparent repeatability of rewrite share comes entirely from inherited size.

**Next priority.** Verify the primary comparisons from the task rows before expanding the study.

- Freeze a small, redistributable analysis bundle with the exact CSV, JSON and Markdown inputs below, their checksums, software lockfile, task definitions, prompts, and dated hypothesis records. Exclude credentials and user paths. The repository ignores `analysis/` and `jobs/`. A checkout alone can compile the supplied tables but cannot recreate them from the original runs.
- Independently regenerate the E51 contrasts, E55 pair counts, E56 block means and E57 estimates. Check the rendered PDF against the source rows. Keep selected-attempt outcomes separate from diagnostic replays that require two observed rewards.
- Document the provenance and time of each hypothesis record. Use “specified before outcome inspection” where only the local notebook establishes timing. Preserve historical entries, including earlier interpretations.

**Done when** a clean checkout plus the frozen bundle regenerates all exhibits, and each abstract number has a source, denominator, comparison and independent check.

### 2. Stress-test the interpretation using existing runs

- **Completed in this revision.** The new task table reconciles V1 and V8 with the saved estimates. Leaving out one maintenance task at a time gives missed-share differences from −1.42 to −0.52 points. These are sensitivity estimates on six tasks, without new significance tests. The E56 regression interval resamples 18 paired differences, preserving the two continuations per origin. The point estimate is too imprecise to exclude useful benefit or substantial harm.
- **Next analysis.** Separate the fraction of attempts leaving eligible tests from detection conditional on having eligible tests. Report both by task and prompt, with a count of tests coupled to private APIs. Conditioning on writing a usable suite selects an outcome of the prompt, so keep this decomposition descriptive. It can show whether a gain mostly reflects more usable suites.
- **Completed for the main contrasts.** [Missing-score sensitivity](../../paper/generated/e57_missingness.tex) assigns each unobserved outcome 0 in one arm and 1 in the other, then reverses the assignment with the same selected attempts. The ranges in percentage points are +11.97 to +12.35 for V1, −2.43 to −2.08 for V7 and −1.10 to −0.75 for V8. These bound the point estimates, without re-testing equivalence. The 10 missing strict scores reflect seven verifier timeouts and three memory-limit errors. The four missing workspace scores include the three memory-limit errors plus a lost snapshot.
- **Still to check.** Tabulate missingness by arm and model for the remaining secondary comparisons. Explain the choice of margins in terms of tolerable losses per 100 changes. V7 would be inconclusive under a ±5 point margin. This illustration leaves the registered decision unchanged.
- Audit the oracle with a second reader blinded to model and arm. Map every disputed assertion to the exact requirement, run it on a separately written conforming implementation, and classify permissible alternatives, private API dependence and genuine contradictions. Publish the disputed examples and the adjudication rules. Keep the original scores and label any rescoring as sensitivity analysis.

**Done when** a reviewer can tell whether the central result depends on one project, missing outcomes, test availability or a reference-specific convention. Where a conclusion changes, narrow the text and report both estimates.

### 3. Decide whether a new experiment is worth running

**Recommendation.** Complete the first two steps before spending on generation. The present paper can ask what existing evidence supports. A claim about sustaining coverage needs a direct comparison. The design below is a proposal. No experiment has been registered or authorized.

1. Freeze passing TDD-origin snapshots before assigning successors. Include multiple projects with at least two remaining changes and verified earlier suites. Randomize order within each snapshot. Always start each arm from the same files, prompt history and tests.
2. Compare vanilla continuation after the initial TDD step with a prompt to extend tests at every subsequent step. Use the same model, scaffold, quoted requests, context and per-step caps. Include a two-attempt vanilla baseline using the existing blind selector. For the matched-budget comparison, give the repeated-prompt arm two attempts and the same selector. Record the one-attempt outcomes separately. Count both attempts' tokens and selection cost.
3. Define the primary outcome as any earlier-suite regression during a fixed horizon. Predict fewer regressions with repeated prompting. Also predict fewer regressions than matched-budget vanilla. Track missed behaviour, coverage of newly introduced requirements and tokens as secondary outcomes. The effect of a prompt is distinct from the effect of carrying a particular test file forward.
4. Before new outcomes, choose the smallest worthwhile absolute reduction and justify an equivalence margin in terms of tolerated regressions per 100 maintenance sequences. Simulate power over independent snapshots and plausible within-snapshot dependence. Lock the sample size, exclusions, missing-data bounds, seeds and stopping rule. If the feasible sample cannot resolve that effect, defer this study and keep the narrower claim.
5. Pre-register the two directional comparisons, within-snapshot paired permutations stratified by project, Holm control at 0.05 and a separately allocated TOST family with the justified margins. Average repeats within snapshot before inference. Keep every serving regime separate. Check repeatability, size-adjusted correlations and specification alignment before promoting any new measure to a headline result.

**Decision rule.** A supported contrast estimates the effect of the tested continuation policy. It cannot establish that continuous TDD is necessary. A wide interval leaves the question open. Broader claims about existing software require independently sourced repositories and changes held out from task and prompt design.

### 4. Prepare the review copy

Keep the spreadsheet example, task table and hand-off comparison in the main narrative. Put secondary diagnostic tables, full prompts, budgets, missingness and execution details in the appendix or artifact. Ask a reader unfamiliar with Yuka to identify the treatment, comparator and unit of analysis for each result. Finalize author information, venue format, data availability and any required disclosures once a venue is chosen.

## Local verification and source record

Checked 2026-12-17. From the repository root with the existing environment and saved analysis outputs, run

```bash
sha256sum --check paper/q2-2026-12-17.sha256
.venv/bin/python -m pytest -q tests/test_paper_exhibits.py
.venv/bin/python scripts/build_paper_exhibits.py
(cd paper && latexmk -pdf -interaction=nonstopmode -halt-on-error -outdir=build main.tex)
```

The local backup `build/yuka-q2-2026-12-17.zip` contains the 16 Q2 files and manifest. Both `analysis/` and `build/` are Git-ignored. Keep the ZIP with the private run archive. It contains original trial metadata and has not been screened for public release. The checksums identify the recovered copy as of 2026-12-17.

The saved Q2 summary renders the original report byte for byte with the [historical script](../../scripts/q2_validity_audit.py). The known-group estimates, 27 seeded variants and the two cohort-specific sampling summaries agree with recomputation. All 395 readable performance rows agree with the saved instruction and heap ratios and reference-relative work. These checks use saved tables. They do not rerun the probes or reproduce the historical combined estimates.

The exhibit generator reads these paths under `analysis/`. It does not generate new agent attempts or rerun the locked confirmatory analyses.

| Study | Saved inputs |
|---|---|
| Q2 hand-offs | `q2-validity-audit/summary.json` and `steps.csv` from `prg-size2`, `prg-size3`, `prg-size4`, `tsubame-succ2` and `tsubame-succ-gridcalc`. The repeated groups on passing code come from [E25](../experiments/03-writer-size-and-quality-measures.md#e25), [E26](../experiments/03-writer-size-and-quality-measures.md#e26) and [E16](../experiments/02-budgeted-handoff-matrices.md#e16). |
| E44 and workstation chains | `tsubame-matrix-quote/{profile,perf_chains}.csv`, `prg-matrix-quote-5chains/profile.csv`. The process counts in the text come from [the E44 audit](../../analysis/tsubame-matrix-quote/q2_e44_audit.md). |
| E51 and E56 | `prg-q3/report.{csv,md}`, `prg-organic-amortization/{blocks.csv,summary.json}`. E51 uses numeric binary fields. The generator verifies counts, means and differences before displaying the report's adjusted probabilities. E56 uses [the original bootstrap helper](../../scripts/organic_amortization_readout.py) with 10,000 draws and seed `20261212` for the new descriptive interval. |
| E44, E54 and E55 diagnostics | `q6-test-validity/{e44_tests.csv,e54_tests.csv,crosstest_mechanism.json}`, `reward-hacking-audit/summary.json`, `prg-crosstest-sampling/diagnostics.json`. The [E54](../../analysis/prg-audit-sampling/report.md) and [E55](../../analysis/prg-crosstest-sampling/report.md) statistical readouts take precedence over diagnostic replays. |
| E57 | `tsubame-v2/{profile.csv,summary.json}`. The [locked statement file](../../configs/experiments/tsubame-v2-statements.json) and [readout](../../scripts/v2_profile.py) define the contrasts. The [task table](../../paper/generated/tab_e57_tasks.tex) uses observed arm means for detection and averages six model-by-scaffold differences for missed share. |

Primary literature checked 2026-12-17 for the claims used in the revised draft, grouped by the question each source informs.

- Measurement and testing draw on [Bean et al.](https://arxiv.org/abs/2511.04703), [Aleithan et al.](https://arxiv.org/abs/2410.06992), [Ding](https://arxiv.org/abs/2610.30635), [Zhao et al.](https://arxiv.org/abs/2607.22880) and [Lakens](https://pubmed.ncbi.nlm.nih.gov/28736600/).
- Cost, harnesses and interventions draw on [Kapoor et al.](https://arxiv.org/abs/2407.01502), [Liu and Han](https://arxiv.org/abs/2610.04433), [Kadam](https://arxiv.org/abs/2610.38977), [Ling et al.](https://arxiv.org/abs/2612.12229) and [Chapados et al.](https://arxiv.org/abs/2611.23817).
- Selection and maintenance draw on [Shi et al.](https://arxiv.org/abs/2204.11454), [Chen et al.](https://arxiv.org/abs/2207.10397), [Wang et al.](https://arxiv.org/abs/2503.24260), [Orlanski et al.](https://arxiv.org/abs/2603.24755) and [Pan et al.](https://arxiv.org/abs/2610.14768).
