# Runtime Performance and Asymptotic Scaling as a Code-Quality Measure

*Research and methodological survey, 2026-11-30. Evaluates whether Yuka should add a runtime performance layer,
audits how 2024–2026 LLM/agent efficiency benchmarks measure performance and where they fail, and reports a
70-workspace + 86-workspace empirical pilot on Yuka's own stored snapshots (excluding unread `tsubame-matrix-quote`).*

---

## 1. Executive verdict

1. **Do NOT add a raw wall-clock speedup metric (`T_ref / T_agent` in milliseconds) or turn unprompted speed into a pass/fail gate.**
   A July 2026 cross-machine audit (*Are Performance-Optimization Benchmarks Reliably Measuring Coding Agents?*,
   [arXiv:2607.01211](https://arxiv.org/abs/2607.01211)) showed that official reference patches fail cross-machine
   validity replay on **129/140 (92%) of `SWE-Perf` tasks** and **63/102 (62%) of `GSO` tasks**, while scoring-rule
   choices flip **9/28 (32%)** pairwise rankings. On Yuka's own snapshots, even back-to-back median-of-3 wall-clock
   scaling ratios (`T(5N)/T(N)`) drifted by up to **15.1%** on the same host, and grading unprompted optimization as
   a defect creates a specification–oracle gap ([Ding, 2610.30635](https://arxiv.org/abs/2610.30635)).
2. **DO add an offline *Deterministic Asymptotic Scaling* layer (`PEP 669 sys.monitoring` VM instruction count +
   `tracemalloc` peak bytes across scaled inputs `N` and `5N`, paired with a C-builtin wall-clock cross-check) as a
   descriptive / `Q2`-audited profile dimension (`0` GPU hours).**
   - **Bit-exact cross-machine repeatability (`ICC = 1.0000`):** Across all `70/70` tested passing workspaces on all
     five Yuka chains (`0` errors), Python 3.12's `sys.monitoring.events.INSTRUCTION` produced **bit-for-bit
     identical counts (`70/70` exact matches)** across runs and is hardware-invariant across macOS ARM, `prg` x86,
     and TSUBAME EPYC.
   - **High empirical signal invisible to static metrics and hidden tests:** Among strictly passing (`reward = 1`)
     `prg-matrix-quote` final workspaces, **`19/51` (`37%`) of `ratelimit` (`hardening`) runs** carry an `O(N²)`
     sliding-window list-rebuild (`I(5N)/I(N) = 23.7×`, **`77.7×` more instructions** than `deque.popleft()`'s
     `4.99×`), yet their cyclomatic complexity is indistinguishable (`cc_mean = 2.50` vs `2.52`) and none of
     `tdd`, `plan-first`, or `maintainer` fixes it. On `txnledger` (`audit`), **`8/35` (`23%`)** passing runs
     spontaneously maintain `O(1)` per-account indexes (`4.99×` scaling, **`57×` fewer instructions** than the
     `O(N²)` reference's `23.47×`), concentrated in `mini-swe-agent` (`8/27`) vs `Terminus-2` (`0/8`).

---

## 2. Literature survey (2024–2026)

### 2.1 Function-level LLM code-efficiency benchmarks

| benchmark | scope & baseline | primary metric | strength | documented weakness |
|---|---|---|---|---|
| **EffiBench** ([2402.02037](https://arxiv.org/abs/2402.02037)) & **EffiBench-X** | 1,000+ competitive-programming problems across 6 languages; fastest canonical human solution | Normalized runtime & peak-memory ratio vs canonical baseline | Exposes large gap between `pass@1` and `eff@1` | Wall-clock noise; penalizes readable `O(N log N)` code for constant-factor differences ("LeetCode micro-optimization bias"); data contamination |
| **Mercury** (NeurIPS 2024) | 1,889 Python LeetCode tasks with crowd solution distributions | `Beyond` (runtime-percentile-weighted pass score) | Distribution-aware rather than single-baseline | Sensitive to skew in the scraped human solution pool; restricted to small algorithmic snippets |
| **ENAMEL** (2024/2025) | Expert-curated reference algorithms & stress generators | `eff@k` handling right-censored timeouts | Clean right-censoring math for `O(N²)` timeouts | Hyper-optimized expert baselines penalize idiomatic maintainable code |
| **EvalPerf** ([2408.06450](https://arxiv.org/abs/2408.06450), COLM 2024) | 121 efficiency-sensitive tasks with scaled stress inputs (*Differential Performance Evaluation*) | Differential Performance Score against tiered reference solutions; Linux `perf` CPU instruction counters | **Key methodological advance:** replaces flaky wall-clock seconds with hardware instruction counts on stress-scaled inputs | Requires privileged Linux `perf_event_open` counters (unavailable in unprivileged containers or macOS); function-level only |
| **BigO(Bench)** (Chambon et al., [2503.15242](https://arxiv.org/abs/2503.15242), Meta/Inria 2025) | 3,105 Code Contests problems, 1.19M Python solutions | Dynamic multi-size profiling (`cProfile` + `tracemalloc`) + curve fitting to infer Big-O time & space class | **Separates asymptotic complexity class (`O(N)` vs `O(N²)`) from syntactic constant factors**; shows reasoning models still fail complexity constraints | Wall-clock curve fitting can misclassify fast sub-millisecond inputs or noisy hosts |

### 2.2 Repository-level coding-agent performance benchmarks

| benchmark | tasks | task framing | headline result & methodological lesson |
|---|---|---|---|
| **GSO** ([2505.23671](https://arxiv.org/abs/2505.23671), NeurIPS 2025) | 102 tasks across 10 Python/C repositories | *Explicit optimization request*: beat expert commit speedup | Frontier SWE-agents <5% initially; bottleneck localization and lazy test-overfitting dominate failures |
| **SWE-Perf** ([2507.12415](https://arxiv.org/abs/2507.12415)) | 140 perf-improving GitHub PRs | *Explicit optimization request* on target functions/repos | Large gap vs human PRs, **but 129/140 tasks fail cross-machine validity replay** ([2607.01211](https://arxiv.org/abs/2607.01211)) |
| **SWE-fficiency** ([2511.06090](https://arxiv.org/abs/2511.06090)) | 498 tasks in `numpy`, `pandas`, `scipy`, etc. | *Explicit workload optimization* | Agents average <0.23× expert speedup; **411/498 survive cross-machine replay**, but harmonic/worst-task weighting lets 10 tasks drive 58–83% of the score ([2607.01211](https://arxiv.org/abs/2607.01211)) |
| **SWE-NFI** ([2607.27409](https://arxiv.org/abs/2607.27409)) | 188 Python PRs, 92 rules | Non-functional refactoring while preserving behavior | At most 70.0% of agent patches preserve functionality when optimizing non-functional quality |
| **MicroPerf-Bench** ([2610.29695](https://arxiv.org/abs/2610.29695)) | Distributed microservices | End-to-end latency optimization | Multi-service bottlenecks; high environment setup cost |

### 2.3 Three methodological pitfalls established by 2026 audits

1. **Wall-clock cross-machine fragility ([2607.01211](https://arxiv.org/abs/2607.01211)):** Replaying official reference patches across four GCP machine families invalidated `92%` of `SWE-Perf` and `62%` of `GSO` tasks because sub-second runtime deltas drown in CPU/cache/OS variance.
2. **Aggregation & constant-factor distortion ([2607.01211](https://arxiv.org/abs/2607.01211); *Rethinking Code Performance Benchmarks*):** Unbounded speedup ratios let a single `100×` outlier dominate arithmetic means or let 10 tasks dominate harmonic/weighted scores (`58.5%–82.8%` weight in `SWE-fficiency`), while penalizing clean `O(N)` Python code that is `1.3×` slower than unpythonic micro-optimizations.
3. **Specification–oracle gaps ([Ding, 2610.30635](https://arxiv.org/abs/2610.30635); [Berndt et al., 2611.05665](https://arxiv.org/abs/2611.05665)):** Every benchmark in §2.2 *explicitly prompts* the agent to optimize speed. In general feature/maintenance benchmarks (like Yuka), penalizing an agent on unstated latency targets conflates *premature optimization* with *code quality* unless spec-implied scaling is separated from unprompted scalability.

---

## 3. Empirical test on Yuka's stored snapshots (`n = 70` + `86` passing workspaces)

To test whether a performance measure satisfies Yuka's `Q2` criteria — **(a) repeatability on the same codebase**,
**(b) discriminant independence from existing layers**, and **(c) meaningful variation across passing codebases** —
we compared wall-clock scaling (`T(5N)/T(N)`) against **Python 3.12 PEP 669 VM instruction counting**
(`sys.monitoring.events.INSTRUCTION`, `I(5N)/I(N)`) + `tracemalloc` peak memory (`M(5N)/M(N)`).

### 3.1 Repeatability & spread across all five chains (`70` strictly passing final-step workspaces)

| chain (step) | passing workspaces | reference `I(5N)/I(N)` | agent `I(5N)` min .. max (spread) | agent `I(5N)/I(N)` | PEP 669 exact test–retest match | wall-clock `T(5N)/T(N)` test–retest drift (median / max) |
|---|---|---|---|---|---|---|
| `ratelimit` (`hardening`) | 26 | `4.99×` (`O(N)`) | `132k .. 10.26M` (**`77.7×`**) | `4.99× .. 23.74×` | **`26/26` (`ICC = 1.000`)** | `3.0%` / `10.6%` |
| `txnledger` (`audit`) | 17 | `23.47×` (`O(N²)`) | `310k .. 17.97M` (**`57.9×`**) | `4.99× .. 23.59×` | **`17/17` (`ICC = 1.000`)** | `1.1%` / `10.1%` |
| `gridcalc` (`restructure`) | 4 | `7.79×` | `2.90M .. 20.55M` (**`7.1×`**) | `5.01× .. 8.65×` | **`4/4` (`ICC = 1.000`)** | `0.6%` / `8.1%` |
| `cronspec` (`zones`) | 3 | `5.44×` (`O(N)`) | `84k .. 575k` (**`6.9×`**) | `5.11× .. 5.44×` | **`3/3` (`ICC = 1.000`)** | `2.3%` / `5.3%` |
| `jpatch` (`sequences`) | 15 | `22.74×` | `1.18M .. 3.33M` (**`2.8×`**) | `17.41× .. 23.26×` | **`15/15` (`ICC = 1.000`)** | `2.1%` / `15.1%` |

*Note on C-level builtins:* PEP 669 counts Python VM bytecodes; list comprehensions (`[t for t in events ...]`) are
bytecode loops and are captured exactly (`23.74×`), whereas C-level linear scans (`list.pop(0)`, `x in list`,
`copy.deepcopy`) execute `O(1)` bytecodes for `O(N)` C work. Pairing PEP 669 `I(5N)/I(N)` with a coarse wall-clock
superlinear flag (`T(5N)/T(N) > 12×` at `T(5N) ≥ 10 ms`) catches C-level `O(N²)` traps without ranking noisy
millisecond differences.

### 3.2 Orthogonality to static metrics and strategies (`prg` rounds 1–4, `86` strictly passing chains)

- **`ratelimit` (`hardening`, `51` strictly passing runs):** `32/51` (`63%`) scale linearly (`I(5N)/I(N) = 4.99×`,
  `deque.popleft()`) while **`19/51` (`37%`) scale quadratically (`23.7×`, `78×` more instructions)** because they
  filter the event list on every call despite passing `test_window_len_tracks_stored_events`.
  - **Invisible to static complexity:** `O(N)` runs average `cc_mean = 2.52`, `sloc = 326`; `O(N²)` runs average
    `cc_mean = 2.50`, `sloc = 316`.
  - **Unmoved by current strategies:** `vanilla` `3/12` `O(N²)`, `plan-first` `5/12`, `tdd` `6/14`, `maintainer` `5/13`.
- **`txnledger` (`audit`, `35` strictly passing runs):** `8/35` (`23%`) maintain `O(1)` per-account indexes
  (`4.99×`, `~310k` instructions) vs `27/35` (`77%`) scanning the entry list (`23.6×`, `~17.5M` instructions,
  matching the reference). All `8` indexed runs come from `mini-swe-agent` (`8/27`, median `1.72M` instructions) vs
  `0/8` from `Terminus-2` (median `17.47M`), again with near-identical `cc_mean` (`5.91` vs `6.05`).

---

## 4. Recommended protocol for Yuka (how to maximize academic value without scope creep)

1. **Positioning in the paper:** Do **not** pitch Yuka as a speed-optimization benchmark (that ground is crowded by
   `GSO`, `SWE-fficiency`, and `BigO(Bench)`). Instead, include **Deterministic Asymptotic Scaling** as one
   validated offline layer in the **Quality Profile (`Q1`)** and **Construct-Validity Audit (`Q2`)**, directly
   citing and solving `arXiv:2607.01211`'s cross-machine replay failure via PEP 669 VM instruction + `tracemalloc`
   scaling.
2. **Exact read-outs (computed offline on stored workspaces, `0` GPU hours):**
   - **Empirical scaling ratio `S_ins = I(5N) / I(N)`** (deterministic VM bytecodes via PEP 669; `~5.0×` = linear,
     `~25.0×` = quadratic in a `5×` step) + **C-loop guard `S_time = T(5N) / T(N)`** (used only to flag C-builtin
     superlinearity when `S_ins < 12×` and `S_time > 12×`), summarized cleanly as **superlinear / quadratic rate
     (`max(S_ins, S_time_guarded) > 12×`)** and **log instruction ratio `log10(I_ws(5N) / I_ref(5N))`** (bounded so
     outliers cannot skew means, answering `arXiv:2607.01211`).
   - **Peak heap scaling `S_mem = M(5N) / M(N)`** via `tracemalloc` (`ICC = 1.000`).
3. **Construct-validity split (`Ding 2610.30635`):**
   - **Spec-implied asymptotic checks** (`ratelimit` bounded sliding window/LRU, `cronspec` day-skipping search,
     `gridcalc` incremental `recalc`): superlinear scaling is a genuine **latent algorithmic defect**.
   - **Unprompted scalability checks** (`txnledger` high-volume `balance`/`history`/`void`, `jpatch` large-array
     diff/sequences): reported descriptively as an **architectural design choice** (indexing vs single-source scan),
     never treated as a defect when the reference itself uses `O(N)` scans.
