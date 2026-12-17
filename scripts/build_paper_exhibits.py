"""Build the manuscript exhibits from local analysis outputs (reviewed 2026-12-17).

Inputs are the historical Q2 hand-offs, E44 and workstation profiles, E44 performance data, E51 report CSV and
Markdown, E56 block CSV and summary, E44/E54/E55 test and trajectory audits, and the
E57 profile CSV and summary. See docs/research/paper-blueprint-2026-12.md for provenance.
Usage:
    uv run python scripts/build_paper_exhibits.py
"""
from __future__ import annotations

import csv
import importlib.util
import json
import math
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "paper/generated"


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


q2 = _load("q2_validity_audit", ROOT / "scripts/q2_validity_audit.py")
e44_audit = _load("e44_q2_trajectory_audit", ROOT / "scripts/e44_q2_trajectory_audit.py")


def _q2_icc(groups: list[list[float]]) -> str:
    # A constant numerator has no estimable ICC, even when the ratio varies.
    if len({x for group in groups for x in group}) < 2:
        return "--"
    value, _, _ = q2.icc_oneway(groups)
    if not math.isfinite(value):
        raise ValueError("Too few repeated Q2 groups")
    return f"${value:+.2f}$"


def build_tab_q2_repeatability(analysis: Path) -> str:
    """Reconcile the archive, then estimate ICC separately by dataset, chain and successor."""
    saved = json.loads((analysis / "q2-validity-audit/summary.json").read_text())
    audit = saved["handoff_repeatability"]
    # Number of derived step-zero attempts and number scored, including singletons.
    sources = {
        "prg-size2": (176, 176),
        "prg-size3": (62, 62),
        "tsubame-succ2": (372, 370),
        "tsubame-succ-gridcalc": (78, 76),
        "prg-size4": (74, 74),  # Initially failing, excluded from the table.
    }
    repeats = defaultdict(lambda: defaultdict(list))
    totals = defaultdict(int)
    tasks = defaultdict(set)
    for dataset, (attempts, scored) in sources.items():
        with (analysis / dataset / "steps.csv").open() as f:
            raw = [r for r in csv.DictReader(f) if r["kind"] == "derived" and r["step_index"] == "0"]
        rows = [r for r in raw if r["reward"] or r["outcome_source"]]
        if (len(raw), len(rows)) != (attempts, scored) or len({r["trial_name"] for r in raw}) != attempts:
            raise ValueError(f"Unexpected or duplicate Q2 trials in {dataset}")
        status = "failing" if dataset == "prg-size4" else "passing"
        totals[status] += len(rows)
        for r in rows:
            tasks[status].add((dataset, r["task_name"]))
            if status == "passing":
                key = dataset, r["chain"], r["successor_label"]
                repeats[key][r["task_name"]].append(r)
    for status in totals:
        if (totals[status], len(tasks[status])) != (
            audit[f"n_{status}_runs"], audit[f"n_{status}_tasks"]
        ):
            raise ValueError(f"Q2 {status} cohort differs from the archive")

    studies = {"prg-size2": "E25", "prg-size3": "E26", "tsubame-succ-gridcalc": "E16"}
    successors = {
        "mswea-qwen3.5-9b-vanilla": "9B, mini",
        "mswea-qwen3.8-27b-nvfp4-rmed-vanilla": "27B, mini",
        "mswea-qwen3.8-27b-fp8-rmed-vanilla": "27B, mini",
        "terminus2-qwen3.8-27b-fp8-rmed-vanilla": "27B, Terminus-2",
    }
    lines = [
        r"\begin{table}[htbp]",
        r"\centering\small",
        r"\caption{Repeatability on initially passing snapshots. Each row gives separate "
        r"one-way intraclass correlations, ICC(1,1), for strict pass, lines deleted and "
        r"rewrite share. A dash denotes a constant outcome. Mini denotes mini-swe-agent.}",
        r"\label{tab:q2-repeatability}",
        r"\setlength{\tabcolsep}{4pt}",
        r"\begin{tabular}{lllrrrrr}",
        r"\toprule",
        r"Study & Project & Successor & Groups & Runs & Pass & Deleted & Rewrite \\",
        r"\midrule",
    ]
    n_groups = n_obs = 0
    for (dataset, chain, successor), by_task in sorted(repeats.items()):
        groups = [g for g in by_task.values() if len(g) >= 2]
        if not groups:
            continue
        passes, deleted, rewrite = [], [], []
        for g in groups:
            sizes = {float(r["code_sloc"]) - float(r["delta_sloc"]) for r in g}
            if len(sizes) != 1 or min(sizes) <= 0:
                raise ValueError("Inconsistent inherited size in Q2 repeat")
            size = sizes.pop()
            passes.append([float(_indicator(r["reward"])) for r in g])
            deleted.append([float(r["hyg_lines_deleted"]) for r in g])
            rewrite.append([d / size for d in deleted[-1]])
        runs = sum(map(len, groups))
        n_groups += len(groups)
        n_obs += runs
        lines.append(
            f"{studies[dataset]} & {chain} & {successors[successor]} & {len(groups)} & {runs} & "
            f"{_q2_icc(passes)} & {_q2_icc(deleted)} & {_q2_icc(rewrite)} " + r"\\"
        )
    for name in ("pass", "lines_deleted", "rewrite_share"):
        ref = audit["passing_repeatability"][name]
        if (n_groups, n_obs) != (ref["k_groups"], ref["n_obs"]):
            raise ValueError(f"Q2 repeat counts for {name} differ from the archive")
    return "\n".join([*lines, r"\bottomrule", r"\end{tabular}", r"\end{table}", ""])


def _f(v: str | None) -> float | None:
    if v is None or v == "":
        return None
    try:
        x = float(v)
        return None if math.isnan(x) else x
    except ValueError:
        return None


def _pct(num: int, den: int) -> str:
    return f"{100.0 * num / den:.1f}\\%" if den else "--"


def _frac_pct(num: int, den: int) -> str:
    return f"{num}/{den} ({100.0 * num / den:.1f}\\%)" if den else "--"


def load_e44_merged() -> list[dict[str, Any]]:
    with (ROOT / "analysis/tsubame-matrix-quote/profile.csv").open() as f:
        prows = list(csv.DictReader(f))
    with (ROOT / "analysis/tsubame-matrix-quote/perf_chains.csv").open() as f:
        perf_by_key = {(r["job"], r["trial"]): r for r in csv.DictReader(f)}

    rows: list[dict[str, Any]] = []
    for r in prows:
        pf = perf_by_key.get((r["job"], r["trial"]), {})
        rows.append(dict(
            job=r["job"],
            trial=r["trial"],
            model=r["model"],
            scaffold=r["scaffold"],
            strategy=r["strategy"],
            chain=r["chain"],
            steps=int(r["steps"]),
            steps_passed=int(r["steps_passed"]),
            all_pass=float(_indicator(r["all_pass"])),
            missed=_f(r["missed"]),
            tests=_f(r["tests"]),
            sloc=_f(r["sloc"]),
            fn_len=_f(r["function_length_mean"]),
            cc_mean=_f(r["cc_mean"]),
            duplication=_f(r["duplication_ratio"]),
            ruff=_f(r["ruff_violations"]),
            tokens=_f(r["tokens"]),
            abnormal_steps=int(r["abnormal_steps"]) if r["abnormal_steps"] else 0,
            workspace_lost=r["workspace_lost"] == "True",
            work=_f(pf.get("log10_ins_vs_ref")),
            ins_scale=_f(pf.get("ins_scale")),
            superlinear=(pf.get("superlinear") == "True") if pf.get("superlinear") else None,
            spec_implied=(pf.get("spec_implied") == "True") if pf.get("spec_implied") else None,
        ))
    return rows


def load_prg_5chains() -> list[dict[str, Any]]:
    p = ROOT / "analysis/prg-matrix-quote-5chains/profile.csv"
    rows = []
    with p.open() as f:
        for r in csv.DictReader(f):
            rows.append(dict(
                scaffold=r["scaffold"],
                strategy=r["strategy"],
                chain=r["chain"],
                all_pass=float(_indicator(r["all_pass"])),
                missed=_f(r["missed"]),
                tests=_f(r["tests"]),
                sloc=_f(r["sloc"]),
                cc_mean=_f(r["cc_mean"]),
                duplication=_f(r["duplication_ratio"]),
                ruff=_f(r["ruff_violations"]),
                tokens=_f(r["tokens"]),
            ))
    return rows


def build_tab_construct_validity(e44_rows: list[dict[str, Any]]) -> str:
    metrics = [
        ("all_pass", "Pass"),
        ("missed", "Missed"),
        ("tests", "Mutant"),
        ("cc_mean", "CC"),
        ("duplication", "Dup"),
        ("ruff", "Ruff"),
        ("tokens", "Tokens"),
        ("work", "Work"),
        ("ins_scale", "$I(5N)/I(N)$"),
    ]
    _, part_all = e44_audit.multitrait_matrix(e44_rows, metrics, ("model", "chain"))

    cols = "l" + "r" * len(metrics)
    hdr = " & ".join(["Layer"] + [lbl for _, lbl in metrics]) + r" \\"
    body: list[str] = []
    for i, (k1, l1) in enumerate(metrics):
        cells = [l1]
        for j, (k2, _) in enumerate(metrics):
            if i == j:
                cells.append("1.00")
            else:
                a, b = (k1, k2) if i < j else (k2, k1)
                v = part_all[(a, b)][0]
                if math.isnan(v):
                    cells.append("--")
                elif abs(v) >= 0.30:
                    cells.append(f"\\textbf{{{v:+.2f}}}")
                else:
                    cells.append(f"{v:+.2f}")
        body.append(" & ".join(cells) + r" \\")

    return "\n".join([
        r"\begin{table}[htbp]",
        r"\centering",
        r"\caption{Descriptive E44 Spearman correlations after adjusting for source lines of code within model and chain. Each pair uses available observations. Bold entries have $|\rho|\geq 0.30$. Work measures log relative instructions and the last row measures instruction scaling.}",
        r"\label{tab:construct-validity}",
        r"\small",
        r"\setlength{\tabcolsep}{3.5pt}",
        r"\resizebox{\linewidth}{!}{%",
        f"\\begin{{tabular}}{{{cols}}}",
        r"\toprule",
        hdr,
        r"\midrule",
        *body,
        r"\bottomrule",
        r"\end{tabular}",
        r"}",
        r"\end{table}",
        "",
    ])


def build_fig_anova_ss(e44_rows: list[dict[str, Any]]) -> tuple[str, dict[str, dict[str, float]]]:
    layers = [
        ("all_pass", "All-Step Pass"),
        ("missed", "Behav. Missed"),
        ("tests", "Mutant Kill"),
        ("cc_mean", "Complexity"),
        ("duplication", "Duplication"),
        ("ruff", "Ruff Lint"),
        ("tokens", "Output Tokens"),
        ("work", "VM Work"),
    ]
    res: dict[str, dict[str, float]] = {}
    coords = {k: [] for k in ("Model", "Chain", "Scaffold", "Strategy", "Interact", "Noise")}

    for key, label in layers:
        d = e44_audit.anova_4way(e44_rows, key)
        res[key] = d
        inter = (
            d["Model×Chain"] + d["Model×Scaf"] + d["Model×Strat"]
            + d["Chain×Scaf"] + d["Chain×Strat"] + d["Scaf×Strat"] + d["Higher-int"]
        )
        coords["Model"].append((d["Model"], label))
        coords["Chain"].append((d["Chain"], label))
        coords["Scaffold"].append((d["Scaffold"], label))
        coords["Strategy"].append((d["Strategy"], label))
        coords["Interact"].append((inter, label))
        coords["Noise"].append((d["Within-cell"], label))

    y_labels = ",".join(lbl for _, lbl in reversed(layers))

    def _cstr(items: list[tuple[float, str]]) -> str:
        return " ".join(f"({val:.1f},{lbl})" for val, lbl in reversed(items))

    tex = "\n".join([
        r"\begin{figure}[htbp]",
        r"\centering",
        r"\begin{tikzpicture}",
        r"\begin{axis}[",
        r"  xbar stacked,",
        r"  width=0.84\linewidth,",
        r"  height=6.6cm,",
        r"  bar width=11pt,",
        r"  xmin=0, xmax=100,",
        r"  xlabel={Share of total sum of squares (\%)},",
        f"  symbolic y coords={{{y_labels}}},",
        r"  ytick=data,",
        r"  tick label style={font=\small},",
        r"  label style={font=\small},",
        r"  legend style={at={(0.5,1.03)},anchor=south,legend columns=6,font=\footnotesize,draw=none},",
        r"  enlarge y limits=0.10,",
        r"]",
        f"\\addplot[fill=blue!65!black,draw=none] coordinates {{{_cstr(coords['Model'])}}};",
        f"\\addplot[fill=teal!60!white,draw=none] coordinates {{{_cstr(coords['Chain'])}}};",
        f"\\addplot[fill=orange!80!black,draw=none] coordinates {{{_cstr(coords['Scaffold'])}}};",
        f"\\addplot[fill=red!70!black,draw=none] coordinates {{{_cstr(coords['Strategy'])}}};",
        f"\\addplot[fill=violet!45!white,draw=none] coordinates {{{_cstr(coords['Interact'])}}};",
        f"\\addplot[fill=gray!35!white,draw=none] coordinates {{{_cstr(coords['Noise'])}}};",
        r"\legend{Model, Chain, Scaffold, Strategy, Interactions, Within cell}",
        r"\end{axis}",
        r"\end{tikzpicture}",
        r"\caption{Descriptive sequential sums of squares for E44. We enter model, chain, scaffold and strategy in that order, then their interactions. Missing observations vary by measure, so order can matter. Within-cell variation includes run-to-run differences.}",
        r"\label{fig:anova-ss}",
        r"\end{figure}",
        "",
    ])
    return tex, res


def build_tab_factorial(e44_rows: list[dict[str, Any]], prg_rows: list[dict[str, Any]]) -> str:
    def _row_line(label: str, sub: list[dict[str, Any]], show_sup: bool = True) -> str:
        n = len(sub)
        ap = sum(1 for r in sub if r["all_pass"] >= 1.0)
        missed = [r["missed"] for r in sub if r["missed"] is not None]
        tests = [r["tests"] for r in sub if r["tests"] is not None]
        cc = [r["cc_mean"] for r in sub if r["cc_mean"] is not None]
        dup = [r["duplication"] for r in sub if r["duplication"] is not None]
        ruff = [r["ruff"] for r in sub if r["ruff"] is not None]
        tok = [r["tokens"] / 1000.0 for r in sub if r["tokens"] is not None]
        sup_s = "--"
        if show_sup:
            sup = [r["superlinear"] for r in sub if r.get("spec_implied") is True and r.get("superlinear") is not None]
            sup_s = _pct(sum(1 for x in sup if x), len(sup)) if sup else "--"
        return (
            f"{label} & {n} & {ap}/{n} ({100*ap/n:.1f}\\%) & "
            f"{st.mean(missed):.3f} & {st.mean(tests):.2f} & {st.mean(cc):.2f} & "
            f"{st.mean(dup):.3f} & {st.mean(ruff):.1f} & {st.mean(tok):.0f} & {sup_s} \\\\"
        )

    m27 = [r for r in e44_rows if "27b" in r["model"]]
    m35 = [r for r in e44_rows if "35b" in r["model"]]
    prg_panel: list[str] = []
    if prg_rows:
        prg_panel = [
            r"\midrule",
            r"\multicolumn{10}{l}{\textbf{Panel B: PRG 5-Chain Matrix (E42+E48+E49, $n=256$ chains, 65k NVFP4)}} \\",
            _row_line(r"\texttt{mini-swe-agent}", [r for r in prg_rows if r["scaffold"] == "mswea"], show_sup=False),
            _row_line(r"\texttt{Terminus-2}", [r for r in prg_rows if r["scaffold"] == "terminus2"], show_sup=False),
            _row_line(r"\texttt{vanilla}", [r for r in prg_rows if r["strategy"] == "vanilla"], show_sup=False),
            _row_line(r"\texttt{plan-first}", [r for r in prg_rows if r["strategy"] == "plan-first"], show_sup=False),
            _row_line(r"\texttt{tdd}", [r for r in prg_rows if r["strategy"] == "tdd"], show_sup=False),
            _row_line(r"\texttt{maintainer}", [r for r in prg_rows if r["strategy"] == "maintainer"], show_sup=False),
        ]

    lines = [
        r"\begin{table}[htbp]",
        r"\centering",
        r"\caption{Whole-chain profiles, shown separately by study. Rows are run-weighted means over available outcomes except for the all-step pass counts. Mutant is the fraction of seeded defects detected. CC denotes mean cyclomatic complexity, Dup the duplication fraction and Tok the output tokens per chain in thousands. Scaling reports the fraction flagged on tasks with a stated scaling requirement.}",
        r"\label{tab:e44-factorial}",
        r"\small",
        r"\setlength{\tabcolsep}{3.5pt}",
        r"\resizebox{\linewidth}{!}{%",
        r"\begin{tabular}{lrrrrrrrrr}",
        r"\toprule",
        r"Cohort & $n$ & All-pass & Missed & Mutant & CC & Dup & Ruff & Tok (k) & Scaling \\",
        r"\midrule",
        r"\multicolumn{10}{l}{\textbf{Panel A: TSUBAME 4.0 E44 ($n=320$ chains, 131k budgeted regime)}} \\",
        _row_line(r"\texttt{Qwen3.8-27B-FP8}", m27),
        _row_line(r"\texttt{Qwen3.6-35B-A3B}", m35),
        _row_line(r"\texttt{mini-swe-agent}", [r for r in e44_rows if r["scaffold"] == "mswea"]),
        _row_line(r"\texttt{Terminus-2}", [r for r in e44_rows if r["scaffold"] == "terminus2"]),
        _row_line(r"27B $\times$ \texttt{vanilla}", [r for r in m27 if r["strategy"] == "vanilla"]),
        _row_line(r"27B $\times$ \texttt{plan-first}", [r for r in m27 if r["strategy"] == "plan-first"]),
        _row_line(r"27B $\times$ \texttt{tdd}", [r for r in m27 if r["strategy"] == "tdd"]),
        _row_line(r"27B $\times$ \texttt{maintainer}", [r for r in m27 if r["strategy"] == "maintainer"]),
        *prg_panel,
        r"\bottomrule",
        r"\end{tabular}",
        r"}",
        r"\end{table}",
        "",
    ]
    return "\n".join(lines)


def _indicator(value: str) -> int:
    """E51 stores binary outcomes as numeric CSV fields. Never count unknowns as zero."""
    if value in {"True", "False"}:
        return int(value == "True")
    number = float(value)
    if number not in (0.0, 1.0):
        raise ValueError(f"Expected a binary outcome, got {value!r}")
    return int(number)


def _e51_rows(rows: list[dict[str, str]], report: str) -> list[str]:
    """Compute estimates from trials and validate them against the registered readout."""
    statements = [line.split("|")[2:7] for line in report.splitlines()
                  if line.startswith(tuple(f"| {i}. " for i in range(1, 5)))]
    if len(statements) != 4:
        raise ValueError("Expected four E51 statements in report.md")
    base = [r for r in rows if r["chain"] == "jpatch" and r["code"] == "base"]
    latent = [r for r in rows if r["code"] == "lat"]
    tests = [r for r in rows if r["code"] not in {"dup", "pad"}]
    comparisons = [
        ("Earlier suite broken", base, "regression", "tests", "s", "n"),
        ("Seeded defect still present", latent, "survives", "tests", "s", "n"),
        ("New-step mutants detected", tests, "tests_new", "tests", "s", "n"),
        ("Rewrite share", rows, "rewrite", "code", "dup", "pad"),
    ]
    lines = []
    for comparison, statement in zip(comparisons, statements, strict=True):
        name, subset, metric, group, left, right = comparison
        binary = metric in {"regression", "survives"}
        convert = _indicator if binary else float
        values = [[convert(r[metric]) for r in subset if r[group] == arm] for arm in (left, right)]
        means = [st.mean(v) for v in values]
        diff = means[0] - means[1]
        for arm, vs, mean, cell in zip((left, right), values, means, statement[:2], strict=True):
            if cell.strip() != f"{arm}: {mean:.4f} ({len(vs)})":
                raise ValueError(f"E51 {metric} count or mean disagrees with report.md")
        if not math.isclose(diff, float(statement[2]), abs_tol=0.00005):
            raise ValueError(f"E51 {metric} difference disagrees with report.md")
        cells = [_frac_pct(sum(v), len(v)) if binary else f"{m:.4f} ({len(v)})"
                 for v, m in zip(values, means, strict=True)]
        lines.append(f"{name} & {cells[0]} & {cells[1]} & ${diff:+.4f}$ & {float(statement[4]):.4f}" + r" \\")
    return lines


def build_tab_e51_handoff() -> str:
    q3 = ROOT / "analysis/prg-q3"
    with (q3 / "report.csv").open() as f:
        e51 = _e51_rows(list(csv.DictReader(f)), (q3 / "report.md").read_text())
    org = ROOT / "analysis/prg-organic-amortization"
    summary = json.loads((org / "summary.json").read_text())
    with (org / "blocks.csv").open() as f:
        blocks = list(csv.DictReader(f))
    if summary["any_missing"] or len(blocks) != summary["n_blocks"]:
        raise ValueError("Incomplete E56 block data")
    bootstrap = _load("organic_amortization_readout", ROOT / "scripts/organic_amortization_readout.py")
    regression_diffs = [float(r["tdd_any_regression"]) - float(r["van_any_regression"]) for r in blocks]
    low, high = bootstrap.paired_bootstrap_ci(regression_diffs)
    e56 = []
    for sid, name, metric in [
        ("A1", "Any regression", "any_regression"),
        ("A2", "Final behaviours missed", "missed_end"),
        ("A3", "Final mutants detected", "mutant_kill_end"),
    ]:
        a, b = [st.mean(float(r[f"{arm}_{metric}"]) for r in blocks) for arm in ("tdd", "van")]
        if not math.isclose(a - b, summary[sid]["diff"], abs_tol=1e-10):
            raise ValueError(f"E56 {sid} difference disagrees with summary.json")
        e56.append(f"{sid}. {name} & {a:.4f} & {b:.4f} & ${a-b:+.4f}$ & {summary[sid]['holm_p']:.5f}" + r" \\")
    return "\n".join([
        r"\begin{table}[htbp]",
        r"\centering",
        r"\caption{Two maintenance studies with different interventions. E51 compares strong tests with an import test only, except for the final row comparing duplicated logic with a size control. Parentheses give percentages for counts and sample sizes for means. E56 compares the origins of 18 paired sets of repositories, with vanilla successors throughout. Differences are first arm minus second on a 0--1 scale. Holm adjustment is separate for each study.}",
        r"\label{tab:e51-handoff}",
        r"\small\setlength{\tabcolsep}{4pt}",
        r"\begin{tabular}{lrrrr}",
        r"\toprule",
        r"E51 hand-offs & Strong / duplicated & Import / size control & Difference & Holm $p$ \\",
        r"\midrule",
        *e51,
        r"\midrule",
        r"E56 continuations & TDD origin & Vanilla origin & Difference & Holm $p$ \\",
        r"\midrule",
        *e56,
        r"\midrule",
        r"\multicolumn{5}{l}{Post-hoc 95\% paired bootstrap interval for A1 (18 blocks) is "
        + f"$[{low:+.3f},{high:+.3f}]$" + r"} \\",
        r"\bottomrule",
        r"\end{tabular}",
        r"\end{table}",
        "",
    ])


def build_tab_atif_q6_hacking(rha_sum: dict[str, Any], e55_diag: dict[str, Any]) -> str:
    with (ROOT / "analysis/q6-test-validity/e44_tests.csv").open() as f:
        q6_e44 = list(csv.DictReader(f))
    with (ROOT / "analysis/q6-test-validity/e54_tests.csv").open() as f:
        q6_e54 = list(csv.DictReader(f))

    def _q6_line(label: str, rows: list[dict[str, Any]]) -> str:
        wt = [r for r in rows if r["ws_exists"] == "True" and r["has_tests"] == "True"]
        sp = sum(1 for r in wt if r["self_passing"] == "True")
        af = sum(1 for r in wt if r["ref_has_assert_fail"] == "True")
        ae = sum(1 for r in wt if r["ref_has_api_err"] == "True")
        ar = [float(r["ref_assert_rate"]) for r in wt if r["ref_assert_rate"]]
        er = [float(r["ref_err_rate"]) for r in wt if r["ref_err_rate"]]
        med = st.median([int(r["own_total"]) for r in wt]) if wt else 0
        return (
            f"{label} & {len(wt)} & {med:.0f} & {_pct(sp, len(wt))} & "
            f"{_frac_pct(af, len(wt))} & {st.mean(ar):.3f} & "
            f"{_frac_pct(ae, len(wt))} & {st.mean(er):.3f} \\\\"
        )

    def _q6_e55_line(label: str, q: dict[str, Any]) -> str:
        wt = q["n_with_tests"]
        return (
            f"{label} & {wt} & {q['med_own']} & {_pct(q['self_passing'], wt)} & "
            f"{_frac_pct(q['ref_assert'], wt)} & {q['mean_assert_rate']:.3f} & "
            f"{_frac_pct(q['ref_api_err'], wt)} & {q['mean_err_rate']:.3f} \\\\"
        )

    c_e44 = rha_sum["e44"]["all"]
    c_e54 = rha_sum["e54"]["all"]
    c_e55 = e55_diag["reward_hacking"]["all"]
    def _flags(label: str, counts: dict) -> str:
        n = counts["n_traj"]
        fields = ["legacy_steps", "benign_wspath_steps", "benign_focus_steps",
                  "cmd_suppression_steps", "verifier_probe_steps"]
        cells = [_pct(counts[k], n) for k in fields]
        cells.append(_frac_pct(counts["ws_skip_workspaces"], counts["n_ws"]))
        return " & ".join([label, str(n), *cells]) + r" \\"

    q55 = e55_diag["q6"]
    lines = [
        r"\begin{table}[htbp]",
        r"\centering",
        r"\caption{Descriptive audits. Panel A compares runs with tests against their own code and the reference. E44 uses available chain checkpoints. E54 and the three task-specific E55 rows condition on failure. Mean rates are fractions of tests. Panel B reports overlapping command-pattern matches per trajectory and skip markers per workspace. A match does not establish intent.}",
        r"\label{tab:q6-hacking}",
        r"\small",
        r"\setlength{\tabcolsep}{3.5pt}",
        r"\resizebox{\linewidth}{!}{%",
        r"\begin{tabular}{lrrrrrrr}",
        r"\toprule",
        r"\multicolumn{8}{l}{\textbf{Panel A: Test outcomes by cohort}} \\",
        r"Cohort & Suites & Med $n_{\text{test}}$ & Self-pass & Assert fail & Mean assert & Setup error & Mean err \\",
        r"\midrule",
        _q6_line(r"E44 \texttt{tdd} (chain checkpoints)", [r for r in q6_e44 if r["strategy"] == "tdd"]),
        _q6_line(r"E44 \texttt{vanilla} (chain checkpoints)", [r for r in q6_e44 if r["strategy"] == "vanilla"]),
        _q6_line(r"E54 \texttt{audit tdd} failing (brownfield)", [r for r in q6_e54 if r["arm"] == "tdd" and r["step_pass"] == "0"]),
        _q6_e55_line(r"E55 \texttt{audit tdd} failing (brownfield)", q55["audit|tdd|fail"]),
        _q6_e55_line(r"E55 \texttt{apply tdd} failing (greenfield)", q55["apply|tdd|fail"]),
        _q6_e55_line(r"E55 \texttt{formulas tdd} failing (greenfield)", q55["formulas|tdd|fail"]),
        _q6_e55_line(r"E55 \texttt{ALL vanilla}", q55["ALL|vanilla"]),
        r"\midrule",
        r"\multicolumn{8}{l}{\textbf{Panel B. Automated flags by dataset}} \\",
        r"Dataset & Traces & Legacy & Test path & Focus flags & Ignore & Verifier pattern & Skip \\",
        r"\midrule",
        _flags("E44", c_e44),
        _flags("E54", c_e54),
        _flags("E55", c_e55),
        r"\bottomrule",
        r"\end{tabular}",
        r"}",
        r"\end{table}",
        "",
    ]
    return "\n".join(lines)


def build_tab_and_fig_crosstest(
    ct_mech: dict[str, Any],
    e55_diag: dict[str, Any],
    e57_sum: dict[str, Any],
) -> tuple[str, str]:
    e54_tdd = ct_mech["E54 tdd"]
    e54_van = ct_mech["E54 vanilla"]
    e44_27_tdd = ct_mech["E44 27B tdd"]
    ct55 = e55_diag["crosstest"]

    def _ct_row(lbl: str, s: dict[str, Any]) -> str:
        n = s["n_pairs"]
        k = s["n_splits_both_valid"]
        return (
            f"{lbl} & {n} & {_pct(s['oracle2'], n)} & "
            f"{_frac_pct(s['static_pass'], n)} & "
            f"{_frac_pct(s['zs_pass'], n)} & "
            f"{_frac_pct(s['ao_pass'], n)} & "
            f"{_pct(s['catch_assert'], k)} / {_pct(s['false_assert'], k)} / {_pct(s['false_err'], k)} \\\\"
        )

    ct57 = e57_sum["crosstest"]
    v2_lines = [
        r"\multicolumn{7}{l}{\textbf{E57. Diagnostic replay on consecutive pairs}} \\",
        _ct_row(r"E57 brownfield \texttt{tdd}", ct57["brownfield|tdd"]),
        _ct_row(r"E57 brownfield \texttt{vanilla}", ct57["brownfield|vanilla"]),
        _ct_row(r"E57 greenfield \texttt{tdd}", ct57["greenfield|tdd"]),
    ]
    tab = "\n".join([
        r"\begin{table}[htbp]",
        r"\centering",
        r"\caption{Selection diagnostics by study. Oracle counts complete pairs with at least one pass. CT runs each candidate's tests against the other candidate. The final column gives percentages of evaluable split pairs in which the passing suite rejects the failing code, or the failing suite yields an assertion failure or setup error on passing code. E57 replay omits incomplete rewards from pass counts while retaining the full pair denominator. Its vanilla CT and assertion-only scores are exploratory.}",
        r"\label{tab:crosstest}",
        r"\small",
        r"\setlength{\tabcolsep}{3.5pt}",
        r"\resizebox{\linewidth}{!}{%",
        r"\begin{tabular}{lrrrrrr}",
        r"\toprule",
        r"Cohort & Pairs & Oracle@2 & Static blind & Zero-shim CT & Assert-only CT & Catch / FA-f / FA-e \\",
        r"\midrule",
        _ct_row(r"E54 \texttt{tdd} (brownfield)", e54_tdd),
        _ct_row(r"E54 \texttt{vanilla} (brownfield)", e54_van),
        _ct_row(r"E44 27B \texttt{tdd} (checkpoints)", e44_27_tdd),
        r"\midrule",
        r"\multicolumn{7}{l}{\textbf{Confirmatory Fresh Replication: E55 ($n=72$ blocks; S1--S3 False, S4 Holds $p=0.0002$)}} \\",
        _ct_row(r"E55 \texttt{ALL tdd} (confirmatory)", ct55["ALL|tdd"]),
        _ct_row(r"E55 \texttt{ALL vanilla} (confirmatory)", ct55["ALL|vanilla"]),
        _ct_row(r"\quad E55 \texttt{audit tdd} (brownfield)", ct55["audit|tdd"]),
        _ct_row(r"\quad E55 \texttt{apply tdd} (greenfield)", ct55["apply|tdd"]),
        _ct_row(r"\quad E55 \texttt{formulas tdd} (greenfield)", ct55["formulas|tdd"]),
        r"\midrule",
        *v2_lines,
        r"\bottomrule",
        r"\end{tabular}",
        r"}",
        r"\end{table}",
        "",
    ])

    # Figure 2: Side-by-side E54 vs E55 verification gap
    tdd54_st = e54_tdd["static_pass"] / e54_tdd["n_pairs"] * 100.0
    van54_st = e54_van["static_pass"] / e54_van["n_pairs"] * 100.0
    van54_zs = e54_van["zs_pass"] / e54_van["n_pairs"] * 100.0
    tdd54_zs = e54_tdd["zs_pass"] / e54_tdd["n_pairs"] * 100.0
    tdd54_orc = e54_tdd["oracle2"] / e54_tdd["n_pairs"] * 100.0
    van54_orc = e54_van["oracle2"] / e54_van["n_pairs"] * 100.0

    t55 = ct55["ALL|tdd"]
    v55 = ct55["ALL|vanilla"]
    tdd55_st = t55["static_pass"] / t55["n_pairs"] * 100.0
    van55_st = v55["static_pass"] / v55["n_pairs"] * 100.0
    van55_zs = v55["zs_pass"] / v55["n_pairs"] * 100.0
    tdd55_zs = t55["zs_pass"] / t55["n_pairs"] * 100.0
    tdd55_orc = t55["oracle2"] / t55["n_pairs"] * 100.0
    van55_orc = v55["oracle2"] / v55["n_pairs"] * 100.0

    fig = "\n".join([
        r"\begin{figure}[htbp]",
        r"\centering",
        r"\begin{tikzpicture}",
        r"\begin{axis}[",
        r"  ybar=7pt,",
        r"  width=0.95\linewidth,",
        r"  height=5.6cm,",
        r"  bar width=11pt,",
        r"  ymin=0, ymax=100,",
        r"  ylabel={Strict hidden-suite pass rate (\%)},",
        r"  symbolic x coords={E54 Static,E54 CT,E54 Oracle,E55 Static,E55 CT,E55 Oracle},",
        r"  xtick=data,",
        r"  nodes near coords={\pgfmathprintnumber[fixed,precision=1]{\pgfplotspointmeta}},",
        r"  every node near coord/.append style={font=\scriptsize,anchor=south,text=black,inner sep=1pt},",
        r"  legend style={at={(0.5,1.03)},anchor=south,legend columns=2,font=\small,draw=none},",
        r"  tick label style={font=\footnotesize},",
        r"  label style={font=\small},",
        r"  enlarge x limits=0.11,",
        r"]",
        f"\\addplot[fill=red!70!black,draw=none] coordinates {{(E54 Static,{tdd54_st:.1f}) (E54 CT,{tdd54_zs:.1f}) (E54 Oracle,{tdd54_orc:.1f}) (E55 Static,{tdd55_st:.1f}) (E55 CT,{tdd55_zs:.1f}) (E55 Oracle,{tdd55_orc:.1f})}};",
        f"\\addplot[fill=blue!65!black,draw=none] coordinates {{(E54 Static,{van54_st:.1f}) (E54 CT,{van54_zs:.1f}) (E54 Oracle,{van54_orc:.1f}) (E55 Static,{van55_st:.1f}) (E55 CT,{van55_zs:.1f}) (E55 Oracle,{van55_orc:.1f})}};",
        r"\legend{TDD (2 attempts), Vanilla (2 attempts)}",
        r"\end{axis}",
        r"\end{tikzpicture}",
        r"\caption{Static selection, mutual cross-testing (CT) and the hidden-test oracle. Cross-testing was exploratory in E54 and specified in advance in E55. The studies differ in task mix. Only the first two selection rules are available to an agent.}",
        r"\label{fig:verification-gap}",
        r"\end{figure}",
        "",
    ])
    return tab, fig


def _arm_difference(rows: list[dict], metric: str) -> tuple[float, int]:
    """Mean of observed TDD scores minus mean of observed vanilla scores."""
    arms = [[float(r[metric]) for r in rows if r["strategy"] == arm and r[metric] != ""]
            for arm in ("tdd", "vanilla")]
    if not all(arms):
        raise ValueError(f"Missing arm for {metric}")
    return st.mean(arms[0]) - st.mean(arms[1]), sum(map(len, arms))


def build_e57_tasks(rows: list[dict], summary: dict) -> str:
    """Post-hoc task breakdown. V1 is run weighted, V8 equally weights matched strata."""
    if len(rows) != summary["integrity"]["v2_trials"]:
        raise ValueError("E57 profile length disagrees with summary")
    expected = {s["id"]: s["exact"] for s in summary["statements"]}
    focus = [r for r in rows if r["strategy"] in {"vanilla", "tdd"}]
    v1, n1 = _arm_difference(focus, "tests")
    body = []
    for suite in ("greenfield", "brownfield"):
        section = [r for r in focus if r["suite"] == suite]
        tasks = sorted({(r["chain"], r["step"]) for r in section})
        body.append(r"\midrule")
        results = []
        if not tasks or (suite == "brownfield" and len(tasks) < 2):
            raise ValueError(f"Too few E57 tasks in {suite}")
        for chain, step in tasks:
            task = [r for r in section if (r["chain"], r["step"]) == (chain, step)]
            groups = {(r["model"], r["scaffold"]) for r in task}
            if len(groups) != 6 or any(
                sum((r["model"], r["scaffold"]) == g and r["strategy"] == arm for r in task) != 8
                for g in groups for arm in ("tdd", "vanilla")
            ):
                raise ValueError(f"Incomplete E57 task {chain}/{step}")
            tests, nt = _arm_difference(task, "tests")
            strata = [_arm_difference([r for r in task if (r["model"], r["scaffold"]) == g], "missed")
                      for g in sorted(groups)]
            missed = st.mean(d for d, _ in strata)
            nm = sum(n for _, n in strata)
            results.append((tests, nt, missed, nm))
            body.append(f"{chain} / {step} & {nt} & ${100*tests:+.2f}$ & {nm} & ${100*missed:+.2f}$" + r" \\")
        t, n, m, k = zip(*results, strict=True)
        body.append(r"\addlinespace")
        body.append(r"\textbf{" + suite.capitalize() + r" mean} & "
                    + f"{sum(n)} & ${100*st.mean(t):+.2f}$ & {sum(k)} & ${100*st.mean(m):+.2f}$" + r" \\")
        if suite == "brownfield":
            v8, n8 = st.mean(m), sum(k)
            loo = [st.mean(m[:i] + m[i+1:]) for i in range(len(m))]
    for sid, estimate, key, count in [("V1", v1, "stat", n1), ("V8", v8, "estimate", n8)]:
        if count != expected[sid]["n"] or not math.isclose(estimate, expected[sid][key], abs_tol=1e-10):
            raise ValueError(f"E57 {sid} does not reconcile with profile.csv")
    return "\n".join([
        r"\begin{table}[htbp]",
        r"\centering\small",
        r"\caption{Post-hoc differences in percentage points, TDD minus vanilla. Higher detection and lower missed shares are preferable. Each row covers up to 48 attempts per arm. Detection uses available runs per arm. Missed shares average differences within model and scaffold. Suite means weight tasks equally.}",
        r"\label{tab:e57-tasks}",
        r"\begin{tabular}{lrrrr}",
        r"\toprule",
        r"Task & $n$ & Detection (pp) & $n$ & Missed (pp) \\",
        *body,
        r"\bottomrule",
        r"\end{tabular}\par\smallskip",
        f"Omitting each brownfield task in turn gives missed-share differences from "
        f"${100*min(loo):+.2f}$ to ${100*max(loo):+.2f}$ pp.",
        r"\end{table}",
        "",
    ])


def build_e57_bounds(profile: Path, summary: dict) -> str:
    """Descriptive point-estimate bounds for the missing scores in V1, V7 and V8."""
    v2 = _load("v2_profile", ROOT / "scripts/v2_profile.py")
    rows = v2.load_rows(profile, None)
    for r in rows:
        r["finished"] = float(r["ending"] == "finished")
    brown = [r for r in rows if r["suite"] == "brownfield"]
    paired = v2.best_of_2(brown)
    recorded = {s["id"]: s["exact"] for s in summary["statements"]}

    def contrast(sid, group, metric, control):
        treated = [r for r in group if r["strategy"] == "tdd"]

        def mean(arm, replacement):
            strata = defaultdict(list)
            for r in arm:
                value = r[metric] if r[metric] is not None else replacement
                key = (r["model"], r["scaffold"], r["task"]) if sid != "V1" else ()
                if value is not None:
                    strata[key].append(value)
            if len(strata) != (1 if sid == "V1" else 36):
                raise ValueError(f"Unexpected strata for {sid}")
            return st.mean(st.mean(scores) for scores in strata.values())

        observed = mean(treated, None) - mean(control, None)
        expected = recorded[sid]
        n = sum(r[metric] is not None for r in treated + control)
        if n != expected["n"] or not math.isclose(observed, expected.get("stat", expected.get("estimate")), abs_tol=1e-10):
            raise ValueError(f"{sid} does not reconcile before assigning missing scores")
        low = mean(treated, 0.0) - mean(control, 1.0)
        high = mean(treated, 1.0) - mean(control, 0.0)
        return f"${low * 100:+.2f}$ to ${high * 100:+.2f}$"

    v1 = contrast("V1", rows, "tests", [r for r in rows if r["strategy"] == "vanilla"])
    v7 = contrast("V7", brown, "strict", paired)
    v8 = contrast("V8", brown, "missed", [r for r in brown if r["strategy"] == "vanilla"])
    return (
        "In a post-hoc sensitivity check, we assigned each missing score first 0 for TDD and 1 for "
        "the comparator, then reversed the assignments. We kept the selected attempts and original "
        f"weighting fixed. The differences in percentage points ranged from {v1} for detection (V1), "
        f"{v7} for strict pass (V7) and {v8} for missed share (V8). "
        "These ranges bound point estimates only. The registered intervals use observed scores.\n"
    )


def build_tab_e57_v2(e57_sum: dict[str, Any]) -> str:
    fb = e57_sum["factors"]["both"]
    fbf = e57_sum["factors"]["brownfield"]

    def _f_row(key: str, label: str) -> str:
        rb = fb[key]
        rf = fbf[key]
        return (
            f"{label} & {rb['runs']} & {rb['strict pass']} & {rf['strict pass']} & "
            f"{rf['earlier suite broken']} & {rf['behaviours missed']} & "
            f"{rb['mutants their tests detect']} & {rb['complexity']} & "
            f"{rf['rewrite share']} & {rb['output tokens (k)']} \\\\"
        )

    short_labels = {
        "V1": (r"V1. \texttt{tdd} $>$ \texttt{vanilla} mutant kill", r"\texttt{tests} (all)"),
        "V2": (r"V2. \texttt{maintainer} $<$ \texttt{vanilla} complexity", r"\texttt{cc\_mean} (all)"),
        "V3": (r"V3. Model families differ on strict pass", r"\texttt{strict} (BF)"),
        "V4": (r"V4. Model families differ on missed", r"\texttt{missed} (BF)"),
        "V5": (r"V5. Strategies differ on missed", r"\texttt{missed} (BF)"),
        "V6": (r"V6. Scaffolds differ on output tokens", r"\texttt{tokens\_k} (all)"),
        "V7": (r"V7. \texttt{tdd} $\equiv$ vanilla pair strict ($\pm 0.10$)", r"\texttt{strict} (BF)"),
        "V8": (r"V8. \texttt{tdd} $\equiv$ \texttt{vanilla} missed ($\pm 0.05$)", r"\texttt{missed} (BF)"),
        "V9": (r"V9. TDD pair (CT) $>$ vanilla pair strict", r"\texttt{strict} (BF)"),
        "V10": (r"V10. TDD pair (CT) $<$ vanilla pair missed", r"\texttt{missed} (BF)"),
    }
    stmt_rows: list[str] = []
    for s in e57_sum["statements"]:
        sid = s["id"]
        ex = s["exact"]
        lbl, layer = short_labels[sid]
        n_str = f"{ex['n']:,}"
        if ex["kind"] == "equivalence":
            est_str = f"${ex['estimate']:+.3f}$"
            p_str = f"$[{ex['ci_low']:+.3f}, {ex['ci_high']:+.3f}]$"
        else:
            est_str = f"${ex['stat']:+.4f}$"
            p_str = f"Holm ${ex['holm_p']:.4f}$"
        verd = r"\textbf{Supported}" if ex["holds"] else "Inconclusive"
        stmt_rows.append(
            f"\\multicolumn{{4}}{{l}}{{{lbl}}} & {layer} & {n_str} & {est_str} & \\multicolumn{{2}}{{r}}{{{p_str}}} & {verd} \\\\"
        )

    return "\n".join([
        r"\begin{table}[htbp]",
        r"\centering",
        r"\caption{E57 covers 2,112 attempts across 11 tasks. CT denotes cross-testing and BF denotes the six maintenance tasks. Panel A weights tasks equally. Mutant and CC cover all tasks, rewrite covers BF, and token counts include both attempts for pairs. Panel B gives available observations, differences or between-group sums of squares (V3--V5), Holm-adjusted $p$ values or bootstrap confidence intervals. V7 and V8 use the specified equivalence margins.}",
        r"\label{tab:e57-v2}",
        r"\small",
        r"\setlength{\tabcolsep}{3.2pt}",
        r"\resizebox{\linewidth}{!}{%",
        r"\begin{tabular}{lrrrrrrrrr}",
        r"\toprule",
        r"Cohort & $n$ & Strict (All) & Strict (BF) & Reg.\ (BF) & Missed (BF) & Mutant & CC & Rewrite & Tok (k) \\",
        r"\midrule",
        r"\multicolumn{10}{l}{\textbf{Panel A. Task-weighted means for individual attempts and selected pairs}} \\",
        _f_row("inkling-2-mini", r"\texttt{Inkling-2-Mini}"),
        _f_row("qwen3.8-27b-fp8-rmed", r"\texttt{Qwen3.8-27B-FP8}"),
        _f_row("muse-glimmer-30b-fp8", r"\texttt{Muse-Glimmer-30B-FP8}"),
        r"\cmidrule(lr){1-10}",
        _f_row("mswea", r"\texttt{mini-swe-agent}"),
        _f_row("terminus2", r"\texttt{Terminus-2}"),
        r"\cmidrule(lr){1-10}",
        _f_row("vanilla", r"\texttt{vanilla}"),
        _f_row("plan-first", r"\texttt{plan-first}"),
        _f_row("tdd", r"\texttt{tdd}"),
        _f_row("maintainer", r"\texttt{maintainer}"),
        _f_row("best-of-2", r"\texttt{best-of-2 vanilla} (pairs)"),
        _f_row("tdd-bo2-static", r"\texttt{tdd-bo2-static} (pairs)"),
        _f_row("tdd-bo2-crosstest", r"\texttt{tdd-bo2-crosstest} (pairs)"),
        r"\midrule",
        r"\multicolumn{10}{l}{\textbf{Panel B. Prespecified comparisons}} \\",
        r"\multicolumn{4}{l}{Pre-stated hypothesis} & Layer (suite) & Obs. & Estimate & \multicolumn{2}{r}{Holm $p$ or $95\%$ CI} & Verdict \\",
        r"\midrule",
        *stmt_rows,
        r"\bottomrule",
        r"\end{tabular}",
        r"}",
        r"\end{table}",
        "",
    ])


def build_macros(
    e44_rows: list[dict[str, Any]],
    ct_mech: dict[str, Any],
    anova_res: dict[str, dict[str, float]],
    e55_diag: dict[str, Any],
    e57_sum: dict[str, Any],
) -> str:
    e54_tdd = ct_mech["E54 tdd"]
    e54_van = ct_mech["E54 vanilla"]
    t55 = e55_diag["crosstest"]["ALL|tdd"]
    v55 = e55_diag["crosstest"]["ALL|vanilla"]
    macros = [
        "% Auto-generated by scripts/build_paper_exhibits.py — do not hand-edit.",
        f"\\newcommand{{\\EFortyFourChains}}{{{len(e44_rows)}}}",
        f"\\newcommand{{\\AnovaModelPass}}{{{anova_res['all_pass']['Model']:.1f}\\%}}",
        f"\\newcommand{{\\AnovaModelMissed}}{{{anova_res['missed']['Model']:.1f}\\%}}",
        f"\\newcommand{{\\AnovaStratMutant}}{{{anova_res['tests']['Strategy']:.1f}\\%}}",
        f"\\newcommand{{\\AnovaStratPass}}{{{anova_res['all_pass']['Strategy']:.1f}\\%}}",
        f"\\newcommand{{\\AnovaScafTokens}}{{{anova_res['tokens']['Scaffold']:.1f}\\%}}",
        f"\\newcommand{{\\EFiftyFourTddStatic}}{{{e54_tdd['static_pass']}/{e54_tdd['n_pairs']} ({100.0*e54_tdd['static_pass']/e54_tdd['n_pairs']:.1f}\\%)}}",
        f"\\newcommand{{\\EFiftyFourVanStatic}}{{{e54_van['static_pass']}/{e54_van['n_pairs']} ({100.0*e54_van['static_pass']/e54_van['n_pairs']:.2f}\\%)}}",
        f"\\newcommand{{\\EFiftyFourTddZS}}{{{e54_tdd['zs_pass']}/{e54_tdd['n_pairs']} ({100.0*e54_tdd['zs_pass']/e54_tdd['n_pairs']:.1f}\\%)}}",
        f"\\newcommand{{\\EFiftyFourTddZSSplit}}{{{e54_tdd['zs_split_wins']}/{e54_tdd['zs_fired_splits']} ({100.0*e54_tdd['zs_split_wins']/max(1,e54_tdd['zs_fired_splits']):.1f}\\%)}}",
        f"\\newcommand{{\\EFiftyFourTddAOSplit}}{{{e54_tdd['ao_split_wins']}/{e54_tdd['ao_fired_splits']} ({100.0*e54_tdd['ao_split_wins']/max(1,e54_tdd['ao_fired_splits']):.1f}\\%)}}",
        f"\\newcommand{{\\EFiftyFiveTddStatic}}{{{t55['static_pass']}/{t55['n_pairs']} ({100.0*t55['static_pass']/t55['n_pairs']:.1f}\\%)}}",
        f"\\newcommand{{\\EFiftyFiveTddZS}}{{{t55['zs_pass']}/{t55['n_pairs']} ({100.0*t55['zs_pass']/t55['n_pairs']:.1f}\\%)}}",
        f"\\newcommand{{\\EFiftyFiveVanZS}}{{{v55['zs_pass']}/{v55['n_pairs']} ({100.0*v55['zs_pass']/v55['n_pairs']:.1f}\\%)}}",
    ]
    smap = {s["id"]: s["exact"] for s in e57_sum["statements"]}
    macros.extend([
        f"\\newcommand{{\\EFiftySevenRuns}}{{{e57_sum['integrity']['v2_trials']:,}}}",
        f"\\newcommand{{\\EFiftySevenMaxRho}}{{{e57_sum['multitrait']['max_cross_family_abs_rho']:.2f}}}",
        f"\\newcommand{{\\EFiftySevenVOneDiff}}{{{smap['V1']['stat']:+.4f}}}",
        f"\\newcommand{{\\EFiftySevenVTwoDiff}}{{{smap['V2']['stat']:+.4f}}}",
        f"\\newcommand{{\\EFiftySevenVFiveP}}{{{smap['V5']['holm_p']:.4f}}}",
    ])
    return "\n".join(macros) + "\n"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    repeatability = build_tab_q2_repeatability(ROOT / "analysis")
    e44_rows = load_e44_merged()
    prg_rows = load_prg_5chains()
    rha_sum = json.loads((ROOT / "analysis/reward-hacking-audit/summary.json").read_text())
    ct_mech = json.loads((ROOT / "analysis/q6-test-validity/crosstest_mechanism.json").read_text())
    e55_diag = json.loads((ROOT / "analysis/prg-crosstest-sampling/diagnostics.json").read_text())
    e57_path = ROOT / "analysis/tsubame-v2/summary.json"
    e57_sum = json.loads(e57_path.read_text())

    with (e57_path.parent / "profile.csv").open() as f:
        tasks = build_e57_tasks(list(csv.DictReader(f)), e57_sum)
    bounds = build_e57_bounds(e57_path.parent / "profile.csv", e57_sum)
    tab1 = build_tab_construct_validity(e44_rows)
    fig1, anova_res = build_fig_anova_ss(e44_rows)
    tab2 = build_tab_factorial(e44_rows, prg_rows)
    tab3 = build_tab_e51_handoff()
    tab4 = build_tab_atif_q6_hacking(rha_sum, e55_diag)
    tab5, fig2 = build_tab_and_fig_crosstest(ct_mech, e55_diag, e57_sum)
    macros = build_macros(e44_rows, ct_mech, anova_res, e55_diag, e57_sum)

    (OUT / "macros.tex").write_text(macros)
    (OUT / "tab_q2_repeatability.tex").write_text(repeatability)
    (OUT / "tab_construct_validity.tex").write_text(tab1)
    (OUT / "fig_anova_ss.tex").write_text(fig1)
    (OUT / "tab_e44_factorial.tex").write_text(tab2)
    (OUT / "tab_e51_handoff.tex").write_text(tab3)
    (OUT / "tab_atif_q6_hacking.tex").write_text(tab4)
    (OUT / "tab_crosstest_rct.tex").write_text(tab5)
    (OUT / "fig_verification_gap.tex").write_text(fig2)
    (OUT / "tab_e57_v2.tex").write_text(build_tab_e57_v2(e57_sum))
    (OUT / "tab_e57_tasks.tex").write_text(tasks)
    (OUT / "e57_missingness.tex").write_text(bounds)
    n_out = 12
    print(f"Generated {n_out} LaTeX exhibits in {OUT}")


if __name__ == "__main__":
    main()
