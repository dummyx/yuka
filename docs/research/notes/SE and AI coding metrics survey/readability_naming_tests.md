# Metrics for readability, understandability, naming, documentation, API quality, error handling and test-suite quality: definitions and empirical validity

Scope note: classical empirical SE literature 2000–2024. LLM-generated-code papers are out of scope except where a classical finding was re-tested on agent code. Verification status is marked per claim: items tagged **[not fetched this session; from training knowledge]** carry a DOI/URL I am confident in but did not open; treat their numbers as needing a spot-check. Items tagged **[could not verify]** should not be cited without checking.

Terminology used throughout for the benchmark designer:
- **AST-only**: computable from a Python workspace snapshot with `ast`/tokenizer, no execution.
- **Needs execution**: requires running tests, a type checker over the full environment, or mutation runs.
- Effect-size vocabulary where papers use Kendall τ: none τ<0.1, small 0.1–0.3, medium 0.3–0.5, strong >0.5 (Peitek et al. use exactly this scale, see below).

---

## Key question 1: Readability models and the readability ≠ understandability critique

### Takeaway
Snippet-level readability models (Buse & Weimer 2008/2010; Posnett et al. 2011; Scalabrino et al. 2016/2018; Mi et al. 2018–2022) predict *human readability ratings* of 100–600 short snippets with ~80–85% accuracy and are cheap (AST/token-level), but the one study that tested whether such metrics (121 of them, including readability and complexity) predict *actual* understanding found that **none did** individually and combined models were "far from" practical. fMRI work (Peitek et al. 2021) shows McCabe has no correlation with any cognitive-load measure, while size/vocabulary metrics (LOC, Halstead volume) and data-flow (DepDegree) show only small-to-medium correlations.

### Cited Findings

**Buse & Weimer (ISSTA 2008 → TSE 2010, "Learning a metric for code readability")**
- Data: 120 human annotators rated 100 Java snippets on a 5-point readability scale; the paper's own contribution list names "a survey of 120 human annotators on 100 code snippets" — [Buse & Weimer TSE 2010 preprint](https://web.eecs.umich.edu/%7Eweimerw/p/weimer-tse2010-readability-preprint.pdf)
- A secondary source states the model was built from ~25 surface code features (per-line averages/maxima of identifier length, line length, number of identifiers, keywords, blank lines, comments, parentheses, etc.) — [Reassessing Java Code Readability Models, arXiv 2401.14936](https://arxiv.org/pdf/2401.14936). The exact feature list is in the preprint; I did not open it. **[not fetched this session]**
- Validation: the authors "show that this metric correlates strongly with three measures of software quality", one being FindBugs defect counts (negative correlation) — [arXiv 2401.14936 summary](https://arxiv.org/pdf/2401.14936); the primary is the TSE preprint above.
- Confound: the model is fit to *perceived* readability of short snippets by largely student annotators, not to comprehension performance.

**Posnett, Hindle & Devanbu (MSR 2011, "A simpler model of software readability")**
- Three features only: Halstead volume, token entropy, and lines of code; it "outperformed" the Buse–Weimer model on the Buse–Weimer data — [Reassessing Java Code Readability Models](https://arxiv.org/pdf/2401.14936); venue/pages MSR 2011 pp. 73–82 — [dblp entry for Posnett](https://dblp.uni-trier.de/pid/18/8127.html)
- The model is "based on size and code entropy", with the authors calling it the "improved Halstead model"; for a given size, higher entropy goes with higher readability — [UAlberta thesis repository copy / summary](https://era.library.ualberta.ca/items/6cd47dd5-d33b-4108-be2d-cb3e7e4ec4ca)
- Cheapness: fully token-level; trivially computable on Python.

**Dorn (2012, "A general software readability model", UVA MCS thesis)**
- From training knowledge: ~5,000 participants, snippets in Java, Python and CUDA, adds visual/spatial features (indentation, alignment, syntax-highlighting colour distribution). **[could not verify this session; no fetch]**

**Scalabrino, Linares-Vásquez, Oliveto, Poshyvanyk (ICPC 2016 "Improving code readability models with textual features" → JSEP 2018 "A comprehensive model for code readability", doi 10.1002/smr.1958)**
- New textual features: comments-and-identifiers consistency, identifier terms in dictionaries, narrow-meaning identifiers, textual coherence, comments readability, number of meanings — [JSEP'18 preprint](https://www.cs.wm.edu/~denys/pubs/JSEP'18-ReadabilityPaper.pdf)
- Textual features improve accuracy of a textual-only model "up to 3%" and of the comprehensive structural+textual model "about 3%"; a model with all features "achieves a significantly higher accuracy as compared with all the other state-of-the-art models" — [JSEP'18 preprint](https://www.cs.wm.edu/~denys/pubs/JSEP'18-ReadabilityPaper.pdf)
- Evaluated on "600 code snippets manually evaluated (in terms of readability) by 5K+ people" — [JSEP'18 preprint](https://www.cs.wm.edu/~denys/pubs/JSEP'18-ReadabilityPaper.pdf)
- A later user of the classifier reports Comments Readability, Textual Coherence and Number of Concepts as the three most important textual features — [arXiv 2507.05289](https://arxiv.org/pdf/2507.05289)

**Mi et al. deep-learning readability models**
- DeepCRM (IST 2018, Mi, Keung, Xiao, Mensah, Gao): three ConvNets over integer-matrix encodings of source; "improvement in accuracy ranging from 2.4% to 17.2%" over five baselines incl. Buse–Weimer and Posnett — [CityU scholars record](https://scholars.cityu.edu.hk/en/publications/improving-code-readability-classification-using-convolutional-neu/)
- 2022 JSS follow-up (Mi, Hao, Ou, Ma): RGB-matrix visual + token semantic + character structural features into BERT+CNN+BiLSTM; "average accuracy reaches 85.3%" — [BJUT IR record](https://ir.bjut.edu.cn/item/333508)
- Confound: all trained on the same few hundred human-rated snippets; gains are within-distribution.

**Readability vs understandability — Scalabrino, Bavota, Vendome, Linares-Vásquez, Oliveto, Poshyvanyk (ASE 2017 "Automatically assessing code understandability: how far are we?" → TSE 2021, doi 10.1109/TSE.2019.2901468). Note: the journal version is TSE (vol. 47, 2021), not EMSE.**
- 121 metrics: 105 code-related, 11 documentation-related, 5 developer-related — [TSE'19 preprint](https://www.cs.wm.edu/~denys/pubs/TSE'19-Understandability.pdf)
- TSE version: 63 participants, each understanding up to eight Java snippets, 444 evaluations; ASE'17 version: 46 participants, 324 evaluations; IEEE DataPort lists 396 evaluations from 57 developers on 50 snippets — [TSE'19 preprint](https://www.cs.wm.edu/~denys/pubs/TSE'19-Understandability.pdf); [ASE'17 preprint](https://www.cs.wm.edu/~denys/pubs/ASE'17-Readability.pdf); [IEEE DataPort](https://ieee-dataport.org/node/974). The counts differ by version; cite the TSE numbers.
- **Precise result**: "none of the 121 experimented metrics is able to capture code understandability, not even the ones assumed to assess quality attributes apparently related, such as code readability and complexity." Combined models "showed some improvements, but their effectiveness is still far from making them suitable for practical applications" — [TSE'19 preprint](https://www.cs.wm.edu/~denys/pubs/TSE'19-Understandability.pdf); commentary at [neverworkintheory](https://neverworkintheory.org/2021/10/05/three-papers-on-readability.html)
- Understandability was operationalised with proxies such as perceived binary understandability (PBU), time needed for perceived understandability (TNPU), actual understandability (AU, from verification questions) and timed actual understandability (TAU) **[proxy names from training knowledge; not re-verified this session]**.

**Peitek, Apel, Parnin, Brechmann, Siegmund (ICSE 2021, "Program comprehension and code complexity metrics: an fMRI study")** — full text extracted this session.
- 19 participants, short Java snippets; participants "solved 72 % of the tasks correctly" — [PAP+21 PDF](https://www.se.cs.uni-saarland.de/publications/docs/PAP+21.pdf)
- Behavioural: "McCabe has no correlation to neither response time nor correctness. LOC, Halstead, and DepDegree all show a small correlation with response time and a medium correlation with correctness." — [PAP+21 PDF](https://www.se.cs.uni-saarland.de/publications/docs/PAP+21.pdf)
- Neural: "McCabe shows no correlation with the strength of brain activation or generic cognitive load. LOC, Halstead, and DepDegree show small to medium correlations"; LOC medium with BA 21; Halstead and DepDegree small with BA 44/45 and medium with BA 6, BA 21, BA 39; for deactivation (default-mode network) LOC and Halstead medium, DepDegree small, McCabe none — [PAP+21 PDF](https://www.se.cs.uni-saarland.de/publications/docs/PAP+21.pdf)
- Subjective complexity: "only low correlations, with McCabe showing no correlation and the other metrics a small correlation only" — [PAP+21 PDF](https://www.se.cs.uni-saarland.de/publications/docs/PAP+21.pdf)
- Abstract-level conclusion: "a code's textual size drives programmers' attention, and vocabulary size burdens programmers' working memory"; results "provide neuro-scientific evidence supporting warnings of prior research questioning the validity of code complexity metrics" — [PAP+21 PDF](https://www.se.cs.uni-saarland.de/publications/docs/PAP+21.pdf)
- They additionally explored 41 further metrics (8 vocabulary, 12 control-flow, 0 data-flow among them); vocabulary-based metrics are the ones that "show a strong correlation" with cognitive load; replication package at [brains-on-code GitHub](https://github.com/brains-on-code/fMRI-complexity-metrics-icse2021)
- Correlation scale used: Kendall τ, none <0.1, small 0.1–0.3, medium 0.3–0.5, strong >0.5 — [PAP+21 PDF](https://www.se.cs.uni-saarland.de/publications/docs/PAP+21.pdf)

**Wyrich, Bogner, Wagner (ACM CSUR 2023, "40 years of designing code comprehension experiments")**
- Systematic mapping of 95 code-comprehension experiments 1979–2019; catalogues design options and deficiencies; five action items for the community — [arXiv 2206.11102](https://arxiv.org/pdf/2206.11102); [ACM CSUR 56(4) art. 106](https://www.se.cs.uni-saarland.de/publications/docs/wyrich202340.pdf)

**Feigenspan / Siegmund on measurement**
- Feigenspan et al. (ICPC 2012) "Measuring programming experience" and Siegmund et al. (ICSE 2014) first fMRI study of comprehension are the standard references for *how* to measure comprehension (self-estimated experience as best predictor; fMRI activation in BA 6/21/40/44/47). **[from training knowledge; not fetched this session]**

### Inferences
- For a cheap, validated-against-humans readability score on Python, the Posnett triple (Halstead volume, token entropy, LOC) is the best effort/evidence ratio: three token-level features that beat a 25-feature model and overlap with exactly the metric classes (size, vocabulary) that the fMRI study found to track cognitive load.
- Treat any readability model as a *perceived readability* measure. The Scalabrino 2017/2021 result means it should not be reported as "understandability"; use it as one input and validate it against the benchmark's own downstream signal (e.g., success of a second agent extending the code).
- McCabe cyclomatic complexity should not be a primary understandability proxy; it had zero correlation in both the behavioural and neural data. Data-flow (DepDegree-like: count of def-use dependencies per statement) is a better-motivated candidate and is AST-computable in Python with a simple def-use pass.

### Gaps
- I did not retrieve the exact Buse–Weimer feature table or the exact Spearman/accuracy numbers (training recollection: ~80% agreement with human mean rating); check the TSE 2010 preprint.
- Posnett 2011 exact AUC numbers not retrieved.
- Dorn 2012 could not be verified.
- Peitek's per-metric table of the 41 extra metrics (which exactly reached "strong") is in Fig./Table of the PDF and the GitHub Metrics.md; not transcribed.

---

## Key question 2: Identifier naming

### Takeaway
Controlled experiments consistently show full-word identifiers beat single letters (Lawrie 2006/2007: full words best, often indistinguishable from abbreviations; Hofmeister 2017: words 19% faster to comprehend than letters or abbreviations, no letters-vs-abbreviations difference). Static naming-flaw detectors (Butler 2009/2010; Arnaoudova linguistic anti-patterns) correlate with FindBugs warnings and are judged poor practice by 51–69% of developers, but no study links them causally to defects or maintenance cost.

### Cited Findings

**Lawrie, Morrell, Feild, Binkley (ICPC 2006 "What's in a name? A study of identifiers"; journal version ISSE 2007 "Effective identifier names for comprehension and memory", doi 10.1007/s11334-007-0031-2)**
- >100 programmers described 12 functions written with three identifier "levels": single letters, abbreviations, full words — [Springer ISSE 2007](https://link.springer.com/article/10.1007/s11334-007-0031-2)
- "full-word identifiers lead to the best comprehension; however, in many cases, there is no statistical difference between using full words and abbreviations"; "well-chosen abbreviations may be preferable in some situations since identifiers with fewer syllables are easier to remember" — [Springer ISSE 2007](https://link.springer.com/article/10.1007/s11334-007-0031-2); the 2006 ICPC paper is at [IEEE Xplore 1631100](https://ieeexplore.ieee.org/document/1631100)
- Later work found single-letter names less memorable despite being shortest — [Feitelson group, NameRecall ICPC 2022](https://www.cse.huji.ac.il/~feit/papers/NameRecall22ICPC.pdf)

**Hofmeister, Siegmund, Holt (SANER 2017 → EMSE, "Shorter identifier names take longer to comprehend")** — full text extracted this session.
- Design: online controlled experiment; participants found and corrected a defect in six code snippets whose identifiers were rewritten as letters, abbreviations or words; 221 started, 135 completed, 63 records excluded for data quality (72 analysed) — [HoSeHo17 PDF](https://www.se.cs.uni-saarland.de/publications/docs/HoSeHo17.pdf)
- Result (verbatim): "words lead to, on average, 19% faster comprehension speed compared to letters and abbreviations, but we did not find a significant difference in speed between letters and abbreviations" — [HoSeHo17 PDF](https://www.se.cs.uni-saarland.de/publications/docs/HoSeHo17.pdf)
- Control hypothesis: naming style had no effect on locating *syntactic* errors (the effect is specific to semantic comprehension) — [HoSeHo17 PDF](https://www.se.cs.uni-saarland.de/publications/docs/HoSeHo17.pdf)
- Related: Schankin et al. (ICPC 2018) found descriptive compound names led to finding a semantic defect ~14% faster — [ICPC 2018 program](https://conf.researchr.org/event/icpc-2018/icpc-2018-technical-research-descriptive-compound-identifier-names-improve-source-code-comprehension); a Scanniello et al. 2017 study reportedly found no effort difference between abbreviated and full names — [neverworkintheory summary](https://neverworkintheory.org/2021/08/09/abbreviated-vs-full-names.html) (contradicting evidence; effect may depend on task).

**Butler, Wermelinger, Yu, Sharp (WCRE 2009 "Relating identifier naming flaws and code quality", doi 10.1109/WCRE.2009.50; extended CSMR 2010 "Exploring the influence of identifier names on code quality")**
- Eleven Java identifier-naming guidelines (from Relf 2004); "statistically significant associations between the identifier names violating at least one guideline and code quality issues reported by a static analysis tool" (FindBugs) — secondhand via [Hilton, "Science on naming"](https://hilton.org.uk/blog/science-on-naming) and [arXiv 2505.18444](https://arxiv.org/pdf/2505.18444). Effect sizes not retrieved. **[primary not fetched]**
- Confound: FindBugs warnings are themselves a proxy, not defects.

**Arnaoudova, Di Penta, Antoniol (EMSE 2016, 21(1):104–158, "Linguistic antipatterns: what they are and how developers perceive them")**
- 17 linguistic anti-patterns (LAs) — inconsistencies between name, documentation and behaviour, e.g. "getter that sets", "is-method returning non-boolean", "validation method not confirming" **[LA list from training knowledge]**
- Survey: 30 external and 14 internal developers; LAs perceived as poor practice by "69 % and 51 % of the external and internal developers, respectively" — [Polytechnique Montréal record](https://publications.polymtl.ca/34761); thesis reports 10% of pointed-out LA instances were removed by developers — [Arnaoudova thesis 2014](https://publications.polymtl.ca/1517/1/2014_VeneraArnaoudova.pdf)
- Follow-up extended LAs to API understandability/readability — [UNB thesis record](https://unbscholar.lib.unb.ca/handle/1882/38328)

**Deissenboeck & Pizka (SQJ 2006 "Concise and consistent naming"); Caprile & Tonella (WCRE 1999/ICSM 2000 identifier restructuring)**
- Deissenboeck & Pizka define *conciseness* (name denotes exactly the concept) and *consistency* (one concept, one name; no homonyms/synonyms) with a formal concept-identifier mapping; Caprile & Tonella propose lexicon standardisation and grammar for identifiers. **[from training knowledge; not fetched this session; no effect sizes exist to my knowledge—both are definitional/tool papers]**

**Vocabulary / dictionary-word approaches**
- Scalabrino 2018's "identifier terms in dictionaries" and "number of meanings" features are the validated instantiation of dictionary-word ratio (see KQ1) — [JSEP'18 preprint](https://www.cs.wm.edu/~denys/pubs/JSEP'18-ReadabilityPaper.pdf)
- Lanza/Marinescu-style "linguistic quality" metrics: I found no validated metric under that name. **[could not verify]**
- Recent naming-quality tooling (e.g., IDEAL/Nominal-style POS-tagging of identifiers, Newman et al.): the 2025 arXiv on closed-syntactic-category words in names is representative — [arXiv 2505.18444](https://arxiv.org/pdf/2505.18444); naming-practice survey of OO projects — [JSERD](https://journals-sol.sbc.org.br/index.php/jserd/article/view/2582). No defect-validation.
- Agent-code re-test: a 2021 arXiv survey "How Developers Choose Names" is human-only — [arXiv 2103.07487](https://arxiv.org/pdf/2103.07487); I found no classical-naming-metric study re-run on AI code in scope.

### Inferences
- Cheapest validated naming proxy for Python: fraction of identifiers (excluding loop indices and conventional `i,j,k,_`) that split into dictionary words (via camel/snake splitting + wordlist) and the fraction that are single letters. Both are AST-only and the single-letter penalty has the strongest experimental support (Lawrie, Hofmeister).
- Mean identifier length is a bad proxy: Lawrie found abbreviations ≈ words; Hofmeister found no abbreviations-vs-letters difference. Measure *wordness*, not length.
- Linguistic anti-patterns (name/behaviour mismatch, e.g. `get_x` with side effects, `is_x` returning non-bool) are AST-detectable in Python for a subset (return-type inference needed for others) and are the only naming metric with a documentation-consistency angle; but their evidence is perception-only.

### Gaps
- No study I found gives effect sizes linking naming flaws to real defects or to maintenance time on whole projects; the chain is naming → comprehension speed (snippets) and naming → FindBugs warnings only.
- Butler 2009/2010 primary text and odds ratios not retrieved.

---

## Key question 3: Comments and documentation

### Takeaway
Comment *density* (code/comment ratio, Garcia & Granja-Alvarez 1996) is cheap but weakly validated and criticised for ignoring comment purpose; the stronger evidence is for comment *quality* dimensions (Steidl et al. 2013: consistency, completeness, coherence with code, usefulness) and for comment-code *inconsistency* as a defect signal (iComment; 2024 work on comment-inconsistency and bug introduction). Evidence that comment ratio predicts maintainability is mixed.

### Cited Findings

**Steidl, Hummel, Juergens (ICPC 2013, "Quality analysis of source code comments")**
- Quality model with four criteria: "consistency throughout the project, completeness of system documentation, coherence with source code, and usefulness to the reader"; ML classification of comments into categories for Java and C/C++ — [Teamscale PDF](https://teamscale.com/hubfs/26978363/Publications/2013-quality-analysis-of-source-code-comments.pdf)
- Seven categories (copyright, header, member, inline, section, code, task) per later surveys — [Survey of automatic comment generation, arXiv 1907.10863](https://arxiv.org/pdf/1907.10863); the authors also "investigate the similarity relation between source code and comments" (coherence computed as term overlap between a member comment and the member name) — [Teamscale PDF](https://teamscale.com/hubfs/26978363/Publications/2013-quality-analysis-of-source-code-comments.pdf)
- Validation: expert-review agreement on categorisation and on usefulness heuristics (e.g. short member comments that restate the method name are "not useful"); no defect or maintenance-time validation **[characterisation from training knowledge]**.

**Comment density and maintainability**
- Garcia & Granja-Alvarez (1996) proposed the code/comment ratio; Pascarella, Bruntink & Bacchelli (2019) note it "focuses only on the presence or absence of comments, omitting the possibility of using comments with different purposes" so a high ratio can overstate readability/maintainability — [Pascarella et al. 2019 via Scribd copy](https://www.scribd.com/document/493150169/Pascarella2019-Article-ClassifyingCodeCommentsInJavaS)
- Mixed evidence: a Japanese study of Eclipse upgrades found more comments associated with more maintainability for middle/large code (LOC ≥ 67) but *higher frequency of comment descriptions corresponded to lower maintainability* — [IEICE abstract](https://ken.ieice.org/ken/paper/20070724oAWr/eng/); a 2005 fuzzy-model paper simply assumes comment ratio improves maintainability — [Academia.edu record](https://www.academia.edu/83384433/Measurement_of_Software_Maintainability_Using_a_Fuzzy_Model)
- Agent-code re-test: a 2026 arXiv study of five autonomous coding agents reports median comment ratio of added code: Copilot 0.065, Claude Code 0.076, Cursor 0.042, while median Codex, Devin and human diffs contain no comment lines — [arXiv 2609.17598](https://arxiv.org/pdf/2609.17598) (density differs by agent; I did not confirm whether the paper relates it to maintenance outcomes)

**Comment–code co-evolution and inconsistency**
- Fluri, Würsch, Gall (WCRE 2007 "Do code and comments co-evolve?"): comments and code co-change frequently but newly added code is rarely commented at introduction time. **[from training knowledge; not fetched]**
- Tan et al. iComment (SOSP 2007): NLP rules on lock/call comments found 60 comment-code inconsistencies (bugs or bad comments) in Linux, Mozilla, Wine, OpenSolaris. **[from training knowledge; not fetched]**
- 2024 evidence: "Investigating the impact of code comment inconsistency on bug introducing" (arXiv 2409.10781) and "Are your comments outdated?" (arXiv 2403.00251) continue this line — [arXiv 2409.10781](https://arxiv.org/pdf/2409.10781); [arXiv 2403.00251](https://arxiv.org/pdf/2403.00251). Exact effect sizes not extracted.

**Documentation-related metrics and understanding**
- Scalabrino et al.'s 11 documentation-related metrics (comment density, comment readability, methods-with-comments ratio, etc.) were among the 121 metrics that **did not** individually correlate with actual understanding — [TSE'19 preprint](https://www.cs.wm.edu/~denys/pubs/TSE'19-Understandability.pdf)
- Comments Readability was one of the three most important textual features in the Scalabrino readability model — [arXiv 2507.05289](https://arxiv.org/pdf/2507.05289)

**Docstring coverage tooling**
- `interrogate` measures the fraction of modules/classes/functions with docstrings (AST-only); `pydocstyle` checks PEP 257 docstring conventions — [interrogate docs](https://interrogate.readthedocs.io/); [pydocstyle docs](http://www.pydocstyle.org/) **[tool URLs from training knowledge]**. No empirical validation of docstring coverage against maintenance outcomes found.

**API documentation quality**
- Found no classical metric with defect validation; the literature (e.g. Robillard 2009 "What makes APIs hard to learn?", Uddin & Robillard 2015 "How API documentation fails") is qualitative/survey-based. **[from training knowledge; not fetched]**

### Inferences
- Comment density alone is not a defensible proxy. A cheaper and better-motivated AST-only trio: (a) docstring coverage of *public* functions/classes (interrogate), (b) a coherence check — docstring/comment shares at least one stem with the function name or parameter names (Steidl's coherence idea), (c) a "restating comment" penalty when the docstring is just the function name re-spaced.
- Comment-code inconsistency detection is the only comment metric with a defect link, but needs semantic analysis; a cheap approximation is parameter-name mismatch between docstring `:param`/Args sections and the signature (AST-only).

### Gaps
- No quantitative effect size for comment ratio vs maintainability from a primary source; Garcia & Granja-Alvarez 1996 not retrievable online.
- Fluri 2007 and Tan 2007 numbers unverified this session.

---

## Key question 4: API and interface quality

### Takeaway
API usability metrics exist (Clarke's cognitive dimensions, Scheller & Kühn's API Concepts Framework, Rama & Kak's structural measures, SIG unit interfacing) but their validation is against usability-study ratings, not defects. Stability/breaking-change metrics (Raemaekers et al.) are well-quantified on Maven (~30% of releases break binary compatibility). Type-annotation evidence is strong and convergent: ~15% of real, shipped bugs in both JavaScript (Gao et al. 2017) and Python (Khan et al. 2021/22) would have been caught by a type checker.

### Cited Findings

**Cognitive dimensions and automated usability metrics**
- Clarke (Microsoft) adapted the Cognitive Dimensions framework to API usability (abstraction level, learning style, working framework, progressive evaluation, consistency, role expressiveness, etc.) — [Clarke, Dr. Dobb's 2004](https://jacobfilipp.com/DrDobbs/articles/DDJ/2004/0405/0405j/0405j.htm); [Clarke & Becker PPIG 2003](https://ppig.org/papers/2003-ppig-15th-clarke/)
- Scheller & Kühn (IST 61:145–162, 2015) "Automated measurement of API usability: The API Concepts Framework": "an automated, objective usability measure based on evaluating the API structure as well as API usage examples", derived from two usability studies plus literature review — [TU Wien dissertation](https://repositum.tuwien.at/handle/20.500.12708/3858)
- Rama & Kak (SPE 45(1):75–110, 2015) "Some structural measures of API usability": metrics for parameter-list properties, runs of same-type parameters, consistency of return types across similarly named methods, consistent grouping of methods — [Purdue PDF](https://engineering.purdue.edu/RVL/Publications/RamaKakAPIQ_SPE.pdf); related Infosys patent — [US8656365](https://patents.google.com/patent/US8656365)
- Systematic mapping of API usability evaluation methods (Rauf et al.) — [Open University ORO](https://oro.open.ac.uk/61584)

**SIG maintainability model — unit interfacing**
- Heitlager, Kuipers, Visser (QUATIC 2007) "A practical model for measuring maintainability"; "unit interfacing" = distribution of parameter counts per unit, with risk categories (roughly ≤2 low, 3–4 moderate, 5–6 high, >6 very high in later SIG model versions). **[thresholds from training knowledge; could not verify this session]**

**API stability / breaking changes — Raemaekers, van Deursen, Visser (SCAM 2014 → JSS 2017 "Semantic versioning and impact of breaking changes in the Maven repository")**
- "a little over 1/3d of the major releases introduces binary incompatibilities", a very similar figure for minor releases; "Around 30% of the releases introduce breaking changes", slightly decreasing over time; patch releases break compatibility in ~1/4 of cases; >86,000 public methods removed in minor releases without deprecation — [van Deursen blog](https://avandeursen.com/tag/semantic-versioning/); [TU Delft repository PDF](https://repository.tudelft.nl/file/File_0dcad613-199d-4868-8e64-c9f31d0e1e90)
- Measured by binary compatibility (Clirr); the earlier "Measuring software library stability through historical version analysis" (ICSM 2012) defines stability as weighted removed methods, changed signatures, etc. **[2012 paper from training knowledge]**

**Type annotations and bugs**
- Gao, Bird, Barr (ICSE 2017 "To type or not to type"): 400 public JavaScript bugs; Flow detects 59, TypeScript 58 (60 each after resolving 18 unresolved); 15% with binomial 95% CI [11.5%, 18.5%]; conservative because the bugs survived testing and review; Flow needed 1.7 tokens per detected bug vs 2.4 for TypeScript — [UCL Discovery PDF](https://discovery-pp.ucl.ac.uk/id/eprint/10064729/1/typestudy.pdf); [Acolyer summary](https://blog.acolyer.org/2017/09/19/to-type-or-not-to-type-quantifying-detectable-bugs-in-javascript)
- Khan, Chen, Varró, McIntosh (TSE 48(8):3145–3158, 2022; online 2021) "An empirical study of type-related defects in Python projects": 210 GitHub projects; "15% of the defects could have been prevented by mypy" (lower bound); developers introducing type-related defects not less experienced — [REBELS lab PDF](https://rebels.cs.uwaterloo.ca/papers/tse2021_khan.pdf); [SWAG record](https://swag.uwaterloo.ca/publications/an-empirical-study-of-type-related-defects-in-python-projects.html)
- Di Grazia & Pradel (FSE 2022, Distinguished Paper) "The evolution of type annotations in Python" tracks annotation coverage over time — [ESEC/FSE 2022 record](https://2022.esec-fse.org/details/fse-2022-research-papers/36/The-Evolution-of-Type-Annotations-in-Python-An-Empirical-Study)

### Inferences
- AST-only API-surface proxies with at least structural-usability backing: parameter count distribution per public function (SIG), runs of same-typed/un-annotated positional parameters (Rama & Kak), public-surface size (count of non-underscore top-level names), and *public type-annotation coverage* (fraction of public function params/returns annotated).
- Annotation coverage is the only API-quality metric with a defect-rate link (~15% of shipped bugs), and `mypy --strict` error count on the snapshot is a near-cheap execution-free check (needs the environment resolvable but no tests run).
- Breaking-change metrics need two snapshots (before/after an agent's change): count removed/renamed public symbols and changed signatures; Raemaekers' stability definition applies directly.

### Gaps
- Scheller & Kühn and Rama & Kak validation effect sizes not extracted (both validate against usability-study ratings, not defects).
- SIG unit-interfacing thresholds not verified.

---

## Key question 5: Error handling and defensive code

### Takeaway
Exception-handling anti-patterns have the clearest *defect* link among the "quality of code the author left behind" metrics: in de Pádua & Shang (MSR 2018) "Generic Catch" and "Dummy Handler" (swallowed exception) had a strong statistical relationship with post-release defects, and catch-block size was positively related to defects; Kudrjavets, Nagappan & Ball (ISSRE 2006) found assertion density negatively related to fault density. Both are AST-detectable in Python.

### Cited Findings

**de Pádua & Shang (MSR 2018, "Studying the relationship between exception handling practices and post-release defects", doi 10.1145/3196398.3196435)**
- Three Java/C# projects; models of post-release defects with standard metrics + exception-flow + 17 anti-patterns — [MSR 2018 PDF](https://ece.uwaterloo.ca/~wshang/pubs/MSR2018_GUI.pdf)
- "The Dummy Handler and Generic Catch anti-patterns have a strong statistical relationship to defects"; Ignoring Interrupted Exception and Log-and-Throw significant in one project only; exception-flow characteristics significant in Java projects but not in Umbraco (C#); catch size positively related to defect chance; Exception Type Prevalence highest explanatory power in Hibernate (more common exception → lower defect chance) — [MSR 2018 PDF](https://ece.uwaterloo.ca/~wshang/pubs/MSR2018_GUI.pdf); [neverworkintheory summary](https://neverworkintheory.org/2021/09/16/exception-handling-practices-and-post-release-defects.html)
- Confound: correlational, 3 projects.

**Ebert, Castor, Serebrenik (JSS 106:82–101, 2015, "An exploratory study on exception handling bugs in Java programs")**
- Survey of 154 developers + 220 bugs from Eclipse and Tomcat; developers believe EH bugs are easier to fix; Eclipse EH bugs fixed faster but with more discussion, Tomcat no fix-time difference; "Bug reports describing problems from overly general catch blocks, a known bad smell, are rare, even though there are many opportunities for them to occur" — [Serebrenik PDF](https://aserebre.win.tue.nl/FFA.pdf); [UFPE record](https://attena.ufpe.br/handle/123456789/11984?locale=en)
- Note the tension with de Pádua & Shang: generic catches rarely produce *reported* EH bugs, yet correlate with post-release defects at the file level.

**Cabral & Marques (ECOOP 2007 "Exception handling: a field study in Java and .NET")**
- Field study of handler bodies in 32 applications; the large majority of handlers perform trivial actions (log, print, ignore, rethrow) rather than recovery. **[from training knowledge; not fetched; percentages not verified]**

**Kechagia & Spinellis (MSR 2014 "Undocumented and unchecked: exceptions that spell trouble")**
- Android crash analysis: a large share of app crashes traced to undocumented/unchecked exceptions thrown by the platform API. **[from training knowledge; not fetched]**

**Assertion density — Kudrjavets, Nagappan, Ball (ISSRE 2006 / MSR-TR-2006-54 "Assessing the relationship between software assertions and code quality")** — note the third author is **Ball, not Bird**.
- Two commercial Microsoft components; "as assertion density in a file rises, fault density falls, and the decrease is statistically significant"; assertions also found a large share of faults in the bug database — [Microsoft Research page](https://www.microsoft.com/en-us/research/publication/assessing-the-relationship-between-software-assertions-and-code-qualityan-empirical-investigation/)
- Confound: two components, one company; assertion-heavy files may be written by more careful developers.

**Exception-handling testing**
- "Assessing exception handling testing practices in open-source libraries" (2021) finds EH code is under-tested — [arXiv 2105.00500](https://arxiv.org/pdf/2105.00500)
- Tool: Exception Miner, multi-language static detector of EH anti-patterns — [SBES 2024](https://sol.sbc.org.br/index.php/sbes/article/view/30420)

**Agent-code re-test (caller-supplied)**
- The caller reports a 2026 "CodeThread" study finding error-handling/input-validation drift predicts downstream maintenance failure while complexity did not. **[could not verify this session; no search performed; treat as caller-supplied]**

### Inferences
- Cheapest AST-only Python error-handling metrics with defect backing: count/ratio of `except:` and `except Exception:`/`BaseException:` (Generic Catch); `except` bodies consisting only of `pass`, `...`, or a bare `continue` (Dummy Handler); handlers that `print`/`log` then `raise` (Log-and-Throw, weaker evidence); mean lines per handler (catch size).
- Assertion density (asserts per KLOC in *production* code; in Python also explicit `raise ValueError/TypeError` guard clauses at function entry as an "input validation density" analogue) has one solid industrial study behind it; the input-validation analogue is my extrapolation, not validated.
- Interaction with tests: a swallowed exception also lowers mutation score (mutants inside the try body survive), so mutation testing partially subsumes this signal at much higher cost.

### Gaps
- Cabral & Marques and Kechagia numbers unverified.
- No study validates input-validation density specifically; the closest is assertion density.
- CodeThread 2026 not verified.

---

## Key question 6: Test-suite quality

### Takeaway
Coverage is a weak measure of suite *effectiveness* once suite size is controlled (Inozemtseva & Holmes 2014: low-to-moderate correlation; stronger criteria add no insight), though statement coverage is the best *cheap* predictor of mutation kills (Gopinath et al. 2014) and fault revelation rises only past a high coverage threshold (Chekam et al. 2017). Mutation score is the validated effectiveness measure (Just et al. 2014: 73% of 357 real faults coupled to mutants) and improves testing behaviour in practice (Google, Petrović et al. 2021), but needs execution. Test smells are prevalent (86% of JUnit tests) and smelly tests are more change/defect-prone (Spadini 2018), yet the main detectors misclassify >70% of smells (Panichella 2020/2022), so use only the simplest smells (no assertions, assertion roulette) as proxies.

### Cited Findings

**Coverage vs effectiveness**
- Inozemtseva & Holmes (ICSE 2014, Distinguished Paper): 31,000 generated suites over five Java systems up to 724 KLOC; "moderate to very high correlation between the effectiveness of a test suite and the number of test methods it contains"; "moderate to high correlation between effectiveness and coverage when the influence of suite size is ignored"; with size controlled the correlation "typically ranges from low to moderate"; "stronger coverage criteria do not provide greater insight into the effectiveness of the suite" — [ICSE 2014 PDF](https://cs.ubc.ca/~rtholmes/papers/icse_2014_inozemtseva.pdf); [Acolyer summary](https://blog.acolyer.org/2014/10/21/coverage-is-not-strongly-correlated-with-test-suite-effectiveness/); [neverworkintheory](https://neverworkintheory.org/2021/09/24/coverage-is-not-strongly-correlated-with-test-suite-effectiveness.html)
- Effectiveness was operationalised as mutation score (PIT); exact Kendall τ per project not transcribed here **[from training knowledge: controlled τ roughly 0.1–0.4 depending on project]**.
- Gopinath, Jensen, Groce (ICSE 2014 "Code coverage for suite evaluation by developers"): for *evaluating* a suite, "statement coverage, not block, branch, or path coverage, is the best predictor of mutation kills"; "a lightweight, widely available tool, and statement coverage is probably the most useful measure for predicting suite quality" — [NAU PDF](https://www.cefns.nau.edu/~adg326/icse14.pdf)
- Chekam, Papadakis, Le Traon, Harman (ICSE 2017): "fault revelation starts to increase significantly only once relatively high levels of coverage are attained" (threshold effect for statement, branch, weak and strong mutation); strong mutation has the highest fault revelation; prior results threatened by the unreliable "Clean Program Assumption" — [ORBilu record](https://orbilu.uni.lu/handle/10993/30694); [Chekam thesis](https://orbilu.uni.lu/bitstream/10993/40442/1/ttitcheuchekam-thesis.pdf)

**Mutation testing validity and practice**
- Just, Jalali, Inozemtseva, Ernst, Holmes, Fraser (FSE 2014): 357 real faults (Defects4J), 230,000 mutants; coupling between mutants and real faults for 73% of faults; the contribution list reports 17% of real faults not coupled and 10% needing new/stronger operators (sources differ on the complement; check the paper) — [FSE 2014 PDF](https://cs.ubc.ca/~rtholmes/papers/fse_2014_just.pdf); [Ernst abstract page](https://homes.cs.washington.edu/~mernst/pubs/mutation-effectiveness-fse2014-abstract.html); [UW news on Most Influential Paper award](https://news.cs.washington.edu/2024/08/21/marvelous-mutants-allen-schools-rene-just-and-michael-ernst-receive-fse-most-influential-paper-award-for-showing-the-validity-of-mutants-in-software-testing)
- Petrović, Ivanković, Fraser, Just (ICSE 2021 "Does mutation testing improve testing practices?"): developers who see mutants in code review "write more tests and improve their suites with higher-quality tests, leaving fewer mutants alive"; mutation testing would have reported a live mutant at fault-introducing changes — [arXiv 2103.07189](https://arxiv.org/abs/2103.07189v1)
- Petrović, Ivanković, Fraser, Just (TSE 2021 "Practical mutation testing at scale"): ~2 million mutants surfaced in Google code review; developers initially rated ~85% of mutants unproductive, motivating heuristics to suppress arid nodes — [TSE 2021 PDF](https://homes.cs.washington.edu/~rjust/publ/practical_mutation_testing_tse_2021.pdf); the 2018 ICSE-SEIP "State of mutation testing at Google" is the precursor **[2018 paper from training knowledge]**
- Papadakis et al., "Mutation testing advances: an analysis and survey" (Advances in Computers 2019) is the standard survey. **[from training knowledge; not fetched]**

**Test smells**
- van Deursen, Moonen, van den Bergh, Kok (XP 2001 "Refactoring test code") introduced the 11 original test smells (Mystery Guest, Resource Optimism, Test Run War, General Fixture, Eager Test, Lazy Test, Assertion Roulette, Indirect Testing, For Testers Only, Sensitive Equality, Test Code Duplication). **[from training knowledge; not fetched]**
- Bavota, Qusef, Oliveto, De Lucia, Binkley (ICSM 2012 → EMSE 20(4):1052–1094, 2015 "Are test smells really harmful?"): 86% of JUnit tests exhibit at least one smell; controlled experiment with students and practitioners: comprehension ~30% better in absence of smells — [unibz record](https://bia.unibz.it/esploro/outputs/journalArticle/Are-Test-Smells-Really-Harmful-An/991006482885201241); [ICSM 2012 PDF](https://people.lu.usi.ch/bavotg/papers/icsm2012.pdf)
- Spadini, Palomba, Zaidman, Bruntink, Bacchelli (ICSME 2018): 221 releases of 10 systems, >1M test cases, 6 smells; smelly tests more change- and defect-prone; Indirect Testing, Eager Test and Assertion Roulette most significant for change-proneness; production code exercised by Indirect Testing/Eager Test more defect-prone — [TU Delft PDF](https://pure.tudelft.nl/ws/files/46651094/main.pdf)
- Panichella, Panichella, Fraser, Sawant, Hellendoorn (ICSME 2020 "Revisiting test smells in automatically generated tests"): 2,340 EvoSuite tests over 100 classes manually annotated; existing detectors "did a poor job", errors from both false positives and false negatives — [ZHAW PDF](https://srv-clst-301-data66.zhaw.ch/bitstream/11475/20869/2/2020_Panichella-etal_Revisiting-test-smells-in-automatically-generated-tests_ICSME.pdf); EMSE 2022 extension "Test smells 20 years later": the older tool (tsDetect) misclassified over 70% of smells, and in developer-written tests multiple smells were "ubiquitous ... but virtually never correlated with semantic or maintainability flaws" — [EMSE 2022 PDF](https://pure.tudelft.nl/ws/portalfiles/portal/137994226/s10664_022_10207_5.pdf)
- A 2020 developer-perception study found developers consider smell definitions overly strict and not reflective of suite quality — [Crossref 10.1145/3422392.3422412](https://api.crossref.org/works/10.1145%2F3422392.3422412)

**Assertions, test readability, TDD process**
- Assertion density in production code vs faults: see KQ5 (Kudrjavets, Nagappan, Ball 2006) — [Microsoft Research](https://www.microsoft.com/en-us/research/publication/assessing-the-relationship-between-software-assertions-and-code-qualityan-empirical-investigation/)
- Grano, Scalabrino, Oliveto, Gall (ICPC 2018 ERA "An empirical investigation on the readability of manual and generated test cases"): "developers tend to neglect the readability of test cases and automatically generated test cases are generally even less readable than manually written ones" — [ICPC 2018 record](https://conf.researchr.org/details/icpc-2018/icpc-2018-Technical-Research/6/An-Empirical-Investigation-on-the-Readability-of-Manual-and-Generated-Test-Cases)
- Fucci, Erdogmus, Turhan, Oivo, Juristo (TSE 2017 "A dissection of the test-driven development process"): 82 data points from 39 professionals; dimensions granularity, uniformity, sequencing, refactoring; "Quality and productivity improvements were primarily positively associated with granularity and uniformity"; sequencing (test-first vs test-last) "not a prominent feature" — [arXiv 1611.05994](https://arxiv.org/pdf/1611.05994); [Acolyer summary](https://blog.acolyer.org/2017/06/13/a-dissection-of-the-test-driven-development-process-does-it-really-matter-to-test-first-or-test-last/)
- Test-to-code ratio, test independence (order dependence), flakiness: I found no classical validation of test-to-code ratio as a quality predictor; flakiness (Luo et al. FSE 2014 taxonomy: async wait, concurrency, test-order dependency as top causes) is well studied but is an *execution* property. **[Luo 2014 from training knowledge; not fetched]**
- Google "Code coverage at Google" (FSE 2019 industry) and "Productive coverage" report how coverage is used operationally (not as a quality target) — [Google Research](https://research.google/pubs/code-coverage-at-google/); [Productive Coverage](https://research.google/pubs/productive-coverage-improving-the-actionability-of-code-coverage)

### Inferences
- Ranking of test-quality proxies by evidence/cost for a Python snapshot:
  1. **Mutation score** (mutmut / cosmic-ray) — best validity (Just 2014; Chekam 2017; Petrović 2021), needs execution and is slow; sample mutants on changed files only to bound cost.
  2. **Statement coverage** (coverage.py) — cheapest execution-based signal and the best cheap predictor of mutation kills (Gopinath 2014), but report it as "under-tested code locator", not effectiveness (Inozemtseva 2014); expect value only above a high threshold (Chekam 2017).
  3. **Branch coverage** — not worth the extra cost per Inozemtseva (stronger criteria add no insight) and Gopinath (statement is the better predictor).
  4. **AST-only test facts**: number of test functions (suite size correlates moderately-to-very-highly with effectiveness per Inozemtseva — this is the single cheapest signal with evidence), tests with zero `assert`/`pytest.raises` (degenerate "no assertion" smell), assertion-roulette count (many asserts without messages — the smell with the clearest change-proneness link in Spadini), mean asserts per test, fraction of public functions referenced by any test (API test coverage, approximate by name resolution).
- Do **not** run a full test-smell detector as a scored metric; Panichella's >70% misclassification result makes the composite number noise. Keep to the two smells with trivial, unambiguous definitions.
- Test readability can reuse the KQ1 readability model on test files (Grano 2018 did exactly this).
- Fucci's result suggests, for agent traces, that *step granularity/uniformity* in the commit or edit history is a better process signal than whether tests were written first.

### Gaps
- Exact per-project Kendall τ values from Inozemtseva & Holmes not transcribed (available in the PDF's tables).
- Just 2014: the 73% vs 17%/10% complement discrepancy needs reading the paper's Section 5.
- No validated test-to-code ratio threshold found.
- Petrović & Ivanković 2018 (ICSE-SEIP) specific mutant-killing rates not retrieved.

---

## Key question 7: Python-specific tooling and what signal each gives

### Takeaway
Everything below except coverage and mutation runs is AST/static and cheap; the tool rules map onto the metrics above as follows.

### Cited Findings
Tool documentation URLs are the canonical project docs; **not fetched this session** but stable.
- **Ruff** — fast linter implementing Pylint/flake8/pydocstyle/pyupgrade/bandit-subset rules (rule families: E/W pycodestyle, F pyflakes, N pep8-naming, D pydocstyle, B bugbear, S bandit, C90 mccabe, ANN annotations, BLE blind-except, TRY tryceratops incl. `try-except-pass`, PLR pylint-refactor incl. too-many-arguments/branches). Signal: naming convention violations (N), docstring presence/format (D), bare/blind `except` (E722/BLE001), silent `except: pass` (S110), parameter-count and complexity thresholds (PLR0913, C901), missing annotations (ANN) — [Ruff rules](https://docs.astral.sh/ruff/rules/)
- **Pylint** — message categories C (convention: naming, docstrings), R (refactor: too-many-args/locals/branches, duplicate code), W (warning: broad-except, unused), E (error), plus a 0–10 score; design checker thresholds map to SIG-style unit interfacing — [Pylint docs](https://pylint.readthedocs.io/)
- **flake8** — pyflakes + pycodestyle + mccabe; plugin ecosystem (flake8-docstrings, flake8-bugbear) — [flake8 docs](https://flake8.pycqa.org/)
- **mypy** — gradual type checker; `--strict` bundles disallow-untyped-defs, etc.; error count under strict mode approximates annotation debt; evidence: 15% of Python defects preventable (Khan et al.) — [mypy docs](https://mypy.readthedocs.io/); [Khan TSE PDF](https://rebels.cs.uwaterloo.ca/papers/tse2021_khan.pdf)
- **Bandit** — security-smell AST scanner; B110 `try_except_pass` and B112 `try_except_continue` are the swallowed-exception detectors relevant to KQ5; also asserts-in-production (B101) — [Bandit docs](https://bandit.readthedocs.io/)
- **pydocstyle** — PEP 257 docstring convention checker (presence, format, summary line) — [pydocstyle docs](http://www.pydocstyle.org/)
- **interrogate** — docstring coverage percentage over modules/classes/functions, with filters for private/magic/`__init__` — [interrogate docs](https://interrogate.readthedocs.io/)
- **vulture** — dead/unused code detection (unused functions, classes, variables, imports) via AST; confidence scores; signal: unreachable or orphaned API surface — [vulture GitHub](https://github.com/jendrikseipp/vulture)
- **radon** — cyclomatic complexity (CC), raw metrics (LOC, LLOC, SLOC, comment lines, comment ratio), Halstead metrics (volume, difficulty, effort — gives the Posnett "volume" feature directly), Maintainability Index — [radon docs](https://radon.readthedocs.io/)
- **wily** — tracks radon metrics across git history; signal: metric *drift* per commit (useful for before/after an agent's change) — [wily docs](https://wily.readthedocs.io/)
- **coverage.py** — statement and `--branch` coverage; needs test execution — [coverage.py docs](https://coverage.readthedocs.io/); **pytest-cov** wraps it for pytest — [pytest-cov docs](https://pytest-cov.readthedocs.io/)
- **mutmut** — mutation testing for Python with incremental caching; mutation score = killed/total — [mutmut docs](https://mutmut.readthedocs.io/); **cosmic-ray** — distributed mutation testing with operator configuration — [cosmic-ray docs](https://cosmic-ray.readthedocs.io/); **MutPy** — older AST-based mutation tool, less maintained — [MutPy GitHub](https://github.com/mutpy/mutpy)
- **hypothesis** — property-based testing library; presence of `@given` tests is an AST-detectable indicator of property-style testing; no classical validation of PBT presence as a quality proxy found — [hypothesis docs](https://hypothesis.readthedocs.io/)

### Inferences
- A single `ruff check --select ALL --output-format json` run yields, in one AST pass, most of the cheap proxies above: N (naming), D (docstrings), ANN (annotation coverage), BLE/E722/S110/TRY (error-handling anti-patterns), PLR0913/C901 (interface size, complexity). Combine with `radon raw/hal` for Posnett features and `interrogate` for public docstring coverage.
- Keep execution-based metrics (coverage.py, mutmut) as a separate tier, since they also depend on the environment being installable.

### Gaps
- Tool docs not re-fetched; rule codes cited from training knowledge (Ruff codes change across versions—pin the version).

---

## Key question 8: Synthesis — which proxies to pick, with evidence grade

### Takeaway
For "how easy is this code for a different developer/agent to understand and extend": use size/vocabulary (Posnett triple), identifier wordness and single-letter ratio, public docstring coverage with a coherence check, public annotation coverage, parameter-count distribution, and error-handling anti-pattern counts. For "how good are the tests": number of tests, statement coverage, zero-assertion tests and assertion roulette, and (if execution budget allows) sampled mutation score. Do not report McCabe, comment ratio, or composite test-smell scores as validated quality.

### Cited Findings
Evidence grade: A = replicated with human/defect outcome; B = single strong study; C = perception or static-proxy validation only.

| Metric | Definition | Validated against | Grade | Cost on Python snapshot | Key source |
|---|---|---|---|---|---|
| Posnett readability (Halstead volume, token entropy, LOC) | 3-feature logistic model | human readability ratings; beat Buse–Weimer | B | AST/token | [Posnett 2011](https://dblp.uni-trier.de/pid/18/8127.html); [Peitek 2021](https://www.se.cs.uni-saarland.de/publications/docs/PAP+21.pdf) |
| Buse–Weimer / Scalabrino readability | 25 / +textual features | human ratings; FindBugs | B (readability), fails for understandability | AST + wordlist | [TSE 2010](https://web.eecs.umich.edu/%7Eweimerw/p/weimer-tse2010-readability-preprint.pdf); [TSE'19](https://www.cs.wm.edu/~denys/pubs/TSE'19-Understandability.pdf) |
| McCabe CC | decision points +1 | none with comprehension (τ≈0 in fMRI, RT, correctness) | fails | AST | [Peitek 2021](https://www.se.cs.uni-saarland.de/publications/docs/PAP+21.pdf) |
| DepDegree (data-flow) | def-use dependency count | small–medium with correctness, brain activation | B | AST (def-use pass) | [Peitek 2021](https://www.se.cs.uni-saarland.de/publications/docs/PAP+21.pdf) |
| Identifier wordness / single-letter ratio | dictionary-word split ratio; share of 1-char names | 19% faster comprehension (words); full words best | A (snippet experiments) | AST + wordlist | [Hofmeister 2017](https://www.se.cs.uni-saarland.de/publications/docs/HoSeHo17.pdf); [Lawrie 2007](https://link.springer.com/article/10.1007/s11334-007-0031-2) |
| Linguistic anti-patterns | name/behaviour mismatch | developer perception 51–69% | C | partial AST | [Arnaoudova 2016](https://publications.polymtl.ca/34761) |
| Comment ratio | comment lines / code lines | mixed; criticised | C | token | [Pascarella 2019](https://www.scribd.com/document/493150169/Pascarella2019-Article-ClassifyingCodeCommentsInJavaS) |
| Docstring coverage + coherence | public defs with docstring; term overlap with name | expert review (Steidl) | C | AST | [Steidl 2013](https://teamscale.com/hubfs/26978363/Publications/2013-quality-analysis-of-source-code-comments.pdf) |
| Type-annotation coverage / mypy strict errors | annotated public params+returns | 15% of shipped bugs preventable | A (JS+Python convergent) | AST / static run | [Khan 2022](https://rebels.cs.uwaterloo.ca/papers/tse2021_khan.pdf); [Gao 2017](https://discovery-pp.ucl.ac.uk/id/eprint/10064729/1/typestudy.pdf) |
| Parameter count distribution; same-type runs | per public function | usability studies | C | AST | [Rama & Kak](https://engineering.purdue.edu/RVL/Publications/RamaKakAPIQ_SPE.pdf) |
| Breaking changes | removed/renamed public symbols, changed signatures between snapshots | descriptive (30% of releases) | B (descriptive) | AST diff | [Raemaekers](https://avandeursen.com/tag/semantic-versioning/) |
| Generic catch / dummy handler / catch size | bare `except`, `except Exception`, `except: pass` | post-release defects (strong) | B | AST | [de Pádua & Shang 2018](https://ece.uwaterloo.ca/~wshang/pubs/MSR2018_GUI.pdf) |
| Assertion density (production) | asserts per KLOC | fault density (negative, significant) | B | AST | [Kudrjavets 2006](https://www.microsoft.com/en-us/research/publication/assessing-the-relationship-between-software-assertions-and-code-qualityan-empirical-investigation/) |
| Number of tests | count of test functions | moderate–very high with mutation score | A | AST | [Inozemtseva 2014](https://cs.ubc.ca/~rtholmes/papers/icse_2014_inozemtseva.pdf) |
| Statement coverage | covered/total statements | low–moderate with effectiveness (size-controlled); best cheap predictor of kills; threshold effect | B | execution | [Inozemtseva](https://cs.ubc.ca/~rtholmes/papers/icse_2014_inozemtseva.pdf); [Gopinath](https://www.cefns.nau.edu/~adg326/icse14.pdf); [Chekam](https://orbilu.uni.lu/handle/10993/30694) |
| Mutation score | killed/total mutants | 73% of real faults coupled; improves practice | A | execution (slow) | [Just 2014](https://cs.ubc.ca/~rtholmes/papers/fse_2014_just.pdf); [Petrović 2021](https://arxiv.org/abs/2103.07189v1) |
| Zero-assertion tests; assertion roulette | tests with no assert; many unlabelled asserts | change/defect-proneness (roulette) | B | AST | [Spadini 2018](https://pure.tudelft.nl/ws/files/46651094/main.pdf) |
| Composite test-smell score | tsDetect etc. | detectors >70% wrong; no maintainability correlation | fails | AST | [Panichella 2022](https://pure.tudelft.nl/ws/portalfiles/portal/137994226/s10664_022_10207_5.pdf) |
| Test readability | readability model on test files | generated < manual | C | AST | [Grano 2018](https://conf.researchr.org/details/icpc-2018/icpc-2018-Technical-Research/6/An-Empirical-Investigation-on-the-Readability-of-Manual-and-Generated-Test-Cases) |

### Inferences
- A two-tier design is defensible from the evidence: Tier 1 (AST-only, seconds) = Posnett triple, wordness/single-letter ratio, public docstring and annotation coverage, parameter-count distribution, error-handling anti-pattern counts, number of tests, zero-assertion tests; Tier 2 (execution, minutes) = statement coverage and sampled mutation score on changed files.
- Because the one direct test of 121 metrics against understanding was negative, the benchmark should treat all Tier-1 metrics as hypotheses and validate them against its own outcome (hand-off success of a second agent), which is exactly the dependent variable the literature lacks.

### Gaps
- No classical study validates any of these metrics against the specific outcome "a different developer successfully extends the code"; the closest are snippet comprehension tasks (Scalabrino, Hofmeister, Peitek) and post-release defects (de Pádua & Shang, Kudrjavets).
- Items marked [not fetched] / [could not verify]: Dorn 2012; Deissenboeck & Pizka 2006; Caprile & Tonella; Fluri 2007; Tan iComment 2007; Cabral & Marques 2007; Kechagia & Spinellis 2014; van Deursen 2001 smell list; Papadakis survey; Petrović & Ivanković 2018; Luo 2014 flakiness; SIG unit-interfacing thresholds; Scalabrino understandability proxy names; all tool-doc URLs and Ruff rule codes; CodeThread 2026 (caller-supplied).
