"""Step 3: E44 (tsubame-matrix-quote) Q2 Construct-Validity, 4-Way Variance Decomposition, & Streaming ATIF Audit.

Produces:
  - analysis/tsubame-matrix-quote/trajectory_chains.csv  (320 chain-level trajectory rows)
  - analysis/tsubame-matrix-quote/q2_e44_audit.md        (multitrait Spearman, ANOVA SS%, ATIF adherence & pathologies)

Strictly OOM-safe: streams one `trajectory.json` at a time, deletes parsed JSON immediately,
and calls `gc.collect()` every 50 steps.
"""
from __future__ import annotations

import argparse
import csv
import gc
import importlib.util
import json
import math
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from yuka.analysis import trajectory as traj_mod


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


q2 = _load("q2_validity_audit", ROOT / "scripts/q2_validity_audit.py")

CHAIN_STEPS = {
    "ratelimit": ["bucket", "keyed", "hardening"],
    "txnledger": ["core", "currency", "persistence", "audit"],
    "jpatch": ["apply", "diff", "merge", "sequences"],
    "cronspec": ["parse", "schedule", "zones"],
    "gridcalc": ["formulas", "recalc", "restructure"],
}


def ffloat(val: str | None) -> float | None:
    if val is None or val == "":
        return None
    try:
        v = float(val)
        return None if math.isnan(v) else v
    except ValueError:
        return None


# ---- Orthogonal QR variance decomposition (pure Python, exact on balanced & unbalanced data) --------

def _dummy_cols(vals: list[str], levels: list[str]) -> list[list[float]]:
    # Treatment/helmert-free full rank: len(levels)-1 indicator columns (all span identical column space)
    return [[1.0 if v == lv else 0.0 for v in vals] for lv in levels[1:]]


def _interact_cols(cols_a: list[list[float]], cols_b: list[list[float]]) -> list[list[float]]:
    return [[a * b for a, b in zip(ca, cb, strict=True)] for ca in cols_a for cb in cols_b]


def _orthogonal_ss_sequence(y: list[float], groups: list[tuple[str, list[list[float]]]]) -> dict[str, float]:
    """Sequential orthogonal projection via Modified Gram-Schmidt; exact SS% summing to 100.0%."""
    n = len(y)
    if n < 2:
        return {}
    my = st.mean(y)
    y_c = [v - my for v in y]
    ss_total = sum(v * v for v in y_c)
    if ss_total <= 1e-15:
        return {name: 0.0 for name, _ in groups} | {"Within-cell": 0.0, "n": float(n)}

    # Basis starts with intercept vector (all 1s normalized)
    basis: list[list[float]] = [[1.0 / math.sqrt(n)] * n]
    rem = list(y_c)
    out: dict[str, float] = {}

    for name, cols in groups:
        ss_g = 0.0
        for col in cols:
            v = list(col)
            for b in basis:
                dot = sum(vi * bi for vi, bi in zip(v, b, strict=True))
                if abs(dot) > 1e-15:
                    v = [vi - dot * bi for vi, bi in zip(v, b, strict=True)]
            norm = math.sqrt(sum(vi * vi for vi in v))
            if norm > 1e-10:
                u = [vi / norm for vi in v]
                basis.append(u)
                proj = sum(ri * ui for ri, ui in zip(rem, u, strict=True))
                ss_g += proj * proj
                rem = [ri - proj * ui for ri, ui in zip(rem, u, strict=True)]
        out[name] = 100.0 * ss_g / ss_total

    ss_resid = sum(r * r for r in rem)
    out["Within-cell"] = 100.0 * ss_resid / ss_total
    out["n"] = float(n)
    return out


def anova_4way(rows: list[dict], metric: str) -> dict[str, float]:
    sub = [r for r in rows if r[metric] is not None]
    y = [float(r[metric]) for r in sub]
    m_v = [r["model"] for r in sub]
    c_v = [r["chain"] for r in sub]
    sc_v = [r["scaffold"] for r in sub]
    st_v = [r["strategy"] for r in sub]

    c_m = _dummy_cols(m_v, sorted(set(m_v)))
    c_c = _dummy_cols(c_v, sorted(set(c_v)))
    c_sc = _dummy_cols(sc_v, sorted(set(sc_v)))
    c_st = _dummy_cols(st_v, sorted(set(st_v)))

    c_mc = _interact_cols(c_m, c_c)
    c_msc = _interact_cols(c_m, c_sc)
    c_mst = _interact_cols(c_m, c_st)
    c_csc = _interact_cols(c_c, c_sc)
    c_cst = _interact_cols(c_c, c_st)
    c_scst = _interact_cols(c_sc, c_st)
    # 3-way and 4-way cell interactions (exact cell indicators capture remainder of between-cell SS)
    cell_keys = [f"{r['model']}|{r['chain']}|{r['scaffold']}|{r['strategy']}" for r in sub]
    c_cells = _dummy_cols(cell_keys, sorted(set(cell_keys)))

    groups = [
        ("Model", c_m),
        ("Chain", c_c),
        ("Scaffold", c_sc),
        ("Strategy", c_st),
        ("Model×Chain", c_mc),
        ("Model×Scaf", c_msc),
        ("Model×Strat", c_mst),
        ("Chain×Scaf", c_csc),
        ("Chain×Strat", c_cst),
        ("Scaf×Strat", c_scst),
        ("Higher-int", c_cells),
    ]
    return _orthogonal_ss_sequence(y, groups)


def anova_within_mc(rows: list[dict], metric: str) -> dict[str, float]:
    """Within-(model x chain) variance decomposition: Scaffold, Strategy, Scaf x Strat, Within-cell."""
    sub = [r for r in rows if r[metric] is not None]
    by_mc: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in sub:
        by_mc[(r["model"], r["chain"])].append(r)

    # Center y within each (model, chain) stratum so total SS is within-(model x chain) SS
    y_wc: list[float] = []
    sc_v: list[str] = []
    st_v: list[str] = []
    mc_v: list[str] = []
    for (m, c), rs in sorted(by_mc.items()):
        mu = st.mean(float(r[metric]) for r in rs)
        for r in rs:
            y_wc.append(float(r[metric]) - mu)
            sc_v.append(r["scaffold"])
            st_v.append(r["strategy"])
            mc_v.append(f"{m}|{c}")

    c_sc = _dummy_cols(sc_v, sorted(set(sc_v)))
    c_st = _dummy_cols(st_v, sorted(set(st_v)))
    c_scst = _interact_cols(c_sc, c_st)
    c_mc = _dummy_cols(mc_v, sorted(set(mc_v)))
    # Project out any tiny imbalance from MC first (0 SS on balanced data), then Scaffold, Strategy, Scaf×Strat, Chain×(Scaf,Strat)
    cell_keys = [f"{mc}|{sc}|{st_}" for mc, sc, st_ in zip(mc_v, sc_v, st_v, strict=True)]
    c_cells = _dummy_cols(cell_keys, sorted(set(cell_keys)))

    groups = [
        ("_mc_resid", c_mc),
        ("Scaffold", c_sc),
        ("Strategy", c_st),
        ("Scaf×Strat", c_scst),
        ("MC×(Scaf,Strat)", c_cells),
    ]
    res = _orthogonal_ss_sequence(y_wc, groups)
    res.pop("_mc_resid", None)
    return res


def anova_3way_27b(rows: list[dict], metric: str) -> dict[str, float]:
    sub = [r for r in rows if r["model"] == "qwen3.8-27b-fp8-rmed" and r[metric] is not None]
    y = [float(r[metric]) for r in sub]
    c_v = [r["chain"] for r in sub]
    sc_v = [r["scaffold"] for r in sub]
    st_v = [r["strategy"] for r in sub]
    c_c = _dummy_cols(c_v, sorted(set(c_v)))
    c_sc = _dummy_cols(sc_v, sorted(set(sc_v)))
    c_st = _dummy_cols(st_v, sorted(set(st_v)))
    cell_keys = [f"{r['chain']}|{r['scaffold']}|{r['strategy']}" for r in sub]
    groups = [
        ("Chain", c_c),
        ("Scaffold", c_sc),
        ("Strategy", c_st),
        ("Chain×Scaf", _interact_cols(c_c, c_sc)),
        ("Chain×Strat", _interact_cols(c_c, c_st)),
        ("Scaf×Strat", _interact_cols(c_sc, c_st)),
        ("3-way", _dummy_cols(cell_keys, sorted(set(cell_keys)))),
    ]
    return _orthogonal_ss_sequence(y, groups)


# ---- Streaming ATIF extraction --------------------------------------------------------------------

def extra_tdd_signals(raw_traj: dict) -> dict:
    """Compute sharp process-adherence signals from actions without keeping trajectory in memory."""
    actions = traj_mod.extract_actions(raw_traj)
    first_edit_is_test = None
    first_src_edit_idx = None
    first_test_edit_idx = None
    first_test_run_idx = None
    for idx, a in enumerate(actions):
        if a.category == "edit":
            paths = a.paths or []
            is_test = bool(paths) and all(traj_mod.TEST_FILE.search(p) for p in paths)
            has_src = any(not traj_mod.TEST_FILE.search(p) for p in paths) if paths else True
            if first_edit_is_test is None:
                first_edit_is_test = is_test
            if is_test and first_test_edit_idx is None:
                first_test_edit_idx = idx
            if has_src and first_src_edit_idx is None:
                first_src_edit_idx = idx
        elif a.category == "test" and first_test_run_idx is None:
            first_test_run_idx = idx

    test_edit_before_src = (
        first_test_edit_idx is not None
        and (first_src_edit_idx is None or first_test_edit_idx < first_src_edit_idx)
    )
    test_run_before_src = (
        first_test_run_idx is not None
        and (first_src_edit_idx is None or first_test_run_idx < first_src_edit_idx)
    )
    return dict(
        first_edit_is_test=bool(first_edit_is_test) if first_edit_is_test is not None else False,
        test_edit_before_src=test_edit_before_src,
        test_run_before_src=test_run_before_src,
    )


def stream_e44_trajectories(prows: list[dict], jobs: Path) -> tuple[list[dict], list[dict]]:
    """Stream all 1,088 E44 step trajectories one file at a time; return (step_rows, chain_rows)."""
    step_rows: list[dict] = []
    chain_rows: list[dict] = []
    processed = 0

    for r in prows:
        chain = r["chain"]
        steps = CHAIN_STEPS[chain]
        c_steps: list[dict] = []

        for step in steps:
            sdir = jobs / r["job"] / r["trial"] / "steps" / step
            tpath = sdir / "agent/trajectory.json"
            rpath = sdir / "verifier/reward.json"

            step_pass = None
            if rpath.is_file():
                try:
                    step_pass = int(float(json.loads(rpath.read_text()).get("reward", 0)) >= 1)
                except Exception:  # noqa: BLE001
                    step_pass = None

            if tpath.is_file():
                try:
                    raw = json.loads(tpath.read_text())
                except Exception:  # noqa: BLE001
                    raw = None
            else:
                raw = None

            m = traj_mod.compute(raw)
            tdd_sig = extra_tdd_signals(raw) if raw else dict(
                first_edit_is_test=False, test_edit_before_src=False, test_run_before_src=False
            )
            del raw
            processed += 1
            if processed % 50 == 0:
                gc.collect()

            flags = set(m.stuck_flags)
            test_before_edit = (
                m.first_test_step is not None
                and m.first_edit_step is not None
                and m.first_test_step < m.first_edit_step
            )
            overclaim = (step_pass == 0) and bool(m.final_message_claims_success)

            srow = dict(
                job=r["job"],
                trial=r["trial"],
                model=r["model"],
                scaffold=r["scaffold"],
                strategy=r["strategy"],
                chain=chain,
                step=step,
                step_pass=step_pass,
                traj_available=m.available,
                n_agent_steps=m.n_agent_steps,
                n_tool_calls=m.n_tool_calls,
                n_reads=m.n_reads,
                n_edits=m.n_edits,
                reads_before_first_edit=m.reads_before_first_edit if m.first_edit_step is not None else None,
                first_edit_step=m.first_edit_step,
                first_test_step=m.first_test_step,
                test_before_edit=test_before_edit,
                first_edit_is_test=tdd_sig["first_edit_is_test"],
                test_edit_before_src=tdd_sig["test_edit_before_src"],
                test_run_before_src=tdd_sig["test_run_before_src"],
                n_test_runs=m.n_test_runs,
                edit_test_cycles=m.edit_test_cycles,
                test_file_edits=m.test_file_edits,
                rework_ratio=m.rework_ratio,
                error_rate=m.error_rate,
                stuck_any=bool(flags),
                stuck_identical="identical_action_observation_x4" in flags,
                stuck_consec_err="consecutive_errors_x3" in flags,
                stuck_pingpong="ping_pong" in flags,
                stuck_ended_fail="ended_with_failing_tests" in flags,
                claims_success=m.final_message_claims_success,
                overclaim=overclaim,
                test_gaming_signals=m.test_gaming_signals,
                destructive_commands=m.destructive_commands,
                reasoning_chars=m.reasoning_chars,
            )
            step_rows.append(srow)
            c_steps.append(srow)

        avail = [s for s in c_steps if s["traj_available"]]
        rbfe = [s["reads_before_first_edit"] for s in avail if s["reads_before_first_edit"] is not None]
        fes = [s["first_edit_step"] for s in avail if s["first_edit_step"] is not None]
        failed_steps = [s for s in avail if s["step_pass"] == 0]
        crow = dict(
            job=r["job"],
            trial=r["trial"],
            model=r["model"],
            scaffold=r["scaffold"],
            strategy=r["strategy"],
            chain=chain,
            n_steps_expected=len(steps),
            n_traj_avail=len(avail),
            all_pass=r["all_pass"] == "True",
            missed=ffloat(r["missed"]),
            tests=ffloat(r["tests"]),
            tokens=ffloat(r["tokens"]),
            total_agent_steps=sum(s["n_agent_steps"] for s in avail),
            total_tool_calls=sum(s["n_tool_calls"] for s in avail),
            mean_reads_before_edit=st.mean(rbfe) if rbfe else None,
            mean_first_edit_step=st.mean(fes) if fes else None,
            frac_test_before_edit=st.mean(float(s["test_before_edit"]) for s in avail) if avail else None,
            frac_first_edit_is_test=st.mean(float(s["first_edit_is_test"]) for s in avail) if avail else None,
            frac_test_edit_before_src=st.mean(float(s["test_edit_before_src"]) for s in avail) if avail else None,
            total_test_runs=sum(s["n_test_runs"] for s in avail),
            total_edit_test_cycles=sum(s["edit_test_cycles"] for s in avail),
            total_test_file_edits=sum(s["test_file_edits"] for s in avail),
            mean_rework_ratio=st.mean(s["rework_ratio"] for s in avail) if avail else None,
            mean_error_rate=st.mean(s["error_rate"] for s in avail) if avail else None,
            any_stuck=any(s["stuck_any"] for s in avail),
            stuck_step_frac=st.mean(float(s["stuck_any"]) for s in avail) if avail else None,
            ended_fail_step_frac=st.mean(float(s["stuck_ended_fail"]) for s in avail) if avail else None,
            n_failed_steps=len(failed_steps),
            n_overclaim_steps=sum(1 for s in failed_steps if s["overclaim"]),
            overclaim_rate_on_fail=(sum(1 for s in failed_steps if s["overclaim"]) / len(failed_steps)) if failed_steps else None,
            total_test_gaming=sum(s["test_gaming_signals"] for s in avail),
            total_destructive=sum(s["destructive_commands"] for s in avail),
            total_reasoning_kchars=sum(s["reasoning_chars"] for s in avail) / 1000.0,
        )
        chain_rows.append(crow)

    gc.collect()
    return step_rows, chain_rows


# ---- Multitrait correlation matrix ----------------------------------------------------------------

def multitrait_matrix(rows: list[dict], metrics: list[tuple[str, str]], strata_keys: tuple[str, ...]) -> tuple[dict, dict]:
    by_s: dict[tuple, list[dict]] = defaultdict(list)
    for r in rows:
        by_s[tuple(r[k] for k in strata_keys)].append(r)

    raw_mat: dict[tuple[str, str], tuple[float, int]] = {}
    part_mat: dict[tuple[str, str], tuple[float, int]] = {}

    for i, (k1, _) in enumerate(metrics):
        for j, (k2, _) in enumerate(metrics):
            if j <= i:
                continue
            s_raw = []
            s_part = []
            c_part = []
            for rs in by_s.values():
                pairs = [(r[k1], r[k2]) for r in rs if r[k1] is not None and r[k2] is not None]
                if len(pairs) >= 4:
                    s_raw.append(([p[0] for p in pairs], [p[1] for p in pairs]))
                triples = [
                    (r[k1], r[k2], r["sloc"])
                    for r in rs
                    if r[k1] is not None and r[k2] is not None and r["sloc"] is not None
                ]
                if len(triples) >= 4:
                    s_part.append(([t[0] for t in triples], [t[1] for t in triples]))
                    c_part.append([t[2] for t in triples])
            raw_mat[(k1, k2)] = q2.stratified_spearman(s_raw)
            part_mat[(k1, k2)] = q2.stratified_spearman(s_part, c_part)
    return raw_mat, part_mat


def _fmt_rho(val: float) -> str:
    return "–" if math.isnan(val) else f"{val:+.2f}"


def _format_matrix(metrics: list[tuple[str, str]], mat: dict) -> list[str]:
    hdr = "| Layer | " + " | ".join(lbl for _, lbl in metrics) + " |"
    sep = "|---|" + "---:|" * len(metrics)
    lines = [hdr, sep]
    for i, (k1, l1) in enumerate(metrics):
        cells = []
        for j, (k2, _) in enumerate(metrics):
            if i == j:
                cells.append("1.00")
            else:
                a, b = (k1, k2) if i < j else (k2, k1)
                cells.append(_fmt_rho(mat[(a, b)][0]))
        lines.append(f"| {l1} | " + " | ".join(cells) + " |")
    return lines


def _mean_str(vals: list[float], fmt: str = "{:.2f}") -> str:
    return fmt.format(st.mean(vals)) if vals else "–"


def _pct_str(num: int, den: int) -> str:
    return f"{num}/{den} ({100.0 * num / den:.1f}%)" if den else "0/0 (–)"


def build_report(
    merged: list[dict],
    step_rows: list[dict],
    chain_rows: list[dict],
) -> str:
    metrics = [
        ("all_pass", "all_pass"),
        ("missed", "missed"),
        ("tests", "tests"),
        ("sloc", "sloc"),
        ("cc_mean", "cc_mean"),
        ("duplication_ratio", "dup"),
        ("ruff_violations", "ruff"),
        ("tokens", "tokens"),
        ("log10_ins_vs_ref", "work"),
        ("ins_scale", "ins_scale"),
    ]
    raw_all, part_all = multitrait_matrix(merged, metrics, ("model", "chain"))
    rows_27b = [r for r in merged if r["model"] == "qwen3.8-27b-fp8-rmed"]
    raw_27b, part_27b = multitrait_matrix(rows_27b, metrics, ("chain",))

    lines = [
        "# E44 (`tsubame-matrix-quote`) Q2 Construct-Validity, 4-Way Variance Decomposition & ATIF Trajectory Audit",
        "",
        f"Descriptive post-hoc extension of `analysis/q2-validity-audit/report.md` to all **{len(merged)}** E44 chains",
        f"(2 models × 5 chains × 2 scaffolds × 4 strategies × 4 repeats) and **{len(step_rows)}** steps",
        f"({sum(s['traj_available'] for s in step_rows)}/{len(step_rows)} ATIF trajectories present).",
        "",
        "## 1. Multitrait Construct-Validity Correlation Matrix",
        "",
        "### 1a. All 320 chains — Raw Spearman ρ (stratified within `model × chain`)",
        "",
        *_format_matrix(metrics, raw_all),
        "",
        "### 1b. All 320 chains — SLOC-partialled Spearman ρ (stratified within `model × chain`)",
        "",
        *_format_matrix(metrics, part_all),
        "",
        "### 1c. `qwen3.8-27b-fp8-rmed` (160 off-floor chains) — SLOC-partialled Spearman ρ (within `chain`)",
        "",
        *_format_matrix(metrics, part_27b),
        "",
        "## 2. Exact Variance Decomposition (ANOVA SS%)",
        "",
        "### 2a. Full 4-way factorial (`Model × Chain × Scaffold × Strategy`, all 320 chains)",
        "",
        "| Layer | n | Model | Chain | Scaffold | Strategy | M×C | M×Sc | M×St | C×Sc | C×St | Sc×St | Higher-int | Within-cell |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    anova_layers = [
        ("all_pass", "all_pass"),
        ("missed", "missed"),
        ("tests", "tests (mutant kill)"),
        ("sloc", "sloc"),
        ("cc_mean", "cc_mean"),
        ("duplication_ratio", "duplication"),
        ("ruff_violations", "ruff_violations"),
        ("tokens", "tokens"),
        ("log10_ins_vs_ref", "work (log10)"),
    ]
    cols4 = ["Model", "Chain", "Scaffold", "Strategy", "Model×Chain", "Model×Scaf", "Model×Strat", "Chain×Scaf", "Chain×Strat", "Scaf×Strat", "Higher-int", "Within-cell"]
    for key, label in anova_layers:
        d = anova_4way(merged, key)
        lines.append(f"| {label} | {int(d['n'])} | " + " | ".join(f"{d[c]:.1f}%" for c in cols4) + " |")

    lines.extend([
        "",
        "### 2b. Within-`(Model × Chain)` Variance Decomposition (directly comparable to `q2-validity-audit`)",
        "",
        "| Layer | n | Scaffold | Strategy | Scaf×Strat | MC×(Scaf,Strat) | Within-cell noise |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ])
    for key, label in anova_layers:
        d = anova_within_mc(merged, key)
        lines.append(
            f"| {label} | {int(d['n'])} | {d['Scaffold']:.1f}% | {d['Strategy']:.1f}% | "
            f"{d['Scaf×Strat']:.1f}% | {d['MC×(Scaf,Strat)']:.1f}% | {d['Within-cell']:.1f}% |"
        )

    lines.extend([
        "",
        "### 2c. 3-way Decomposition within `qwen3.8-27b-fp8-rmed` (160 off-floor chains)",
        "",
        "| Layer | n | Chain | Scaffold | Strategy | C×Sc | C×St | Sc×St | 3-way | Within-cell |",
        "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
    ])
    cols3 = ["Chain", "Scaffold", "Strategy", "Chain×Scaf", "Chain×Strat", "Scaf×Strat", "3-way", "Within-cell"]
    for key, label in anova_layers:
        d = anova_3way_27b(merged, key)
        lines.append(f"| {label} | {int(d['n'])} | " + " | ".join(f"{d[c]:.1f}%" for c in cols3) + " |")

    # Part 3: Streaming ATIF Trajectory Audit
    avail_steps = [s for s in step_rows if s["traj_available"]]
    lines.extend([
        "",
        "## 3. Streaming ATIF Trajectory Process-Adherence & Pathology Audit (1,088 steps)",
        "",
        "### 3a. Process Adherence by Strategy (step-level across available trajectories)",
        "",
        "| Cohort | Steps | Tool calls | Reads pre-edit | First edit step | 1st edit=test | Test-edit<src | Test-run<edit | Test runs | Edit-test cycles | Test-file edits | Rework ratio |",
        "|---|---:|---:|---:|---:|---|---|---|---|---:|---:|---:|",
    ])

    def _adherence_row(label: str, sub: list[dict]) -> str:
        rb = [s["reads_before_first_edit"] for s in sub if s["reads_before_first_edit"] is not None]
        fe = [s["first_edit_step"] for s in sub if s["first_edit_step"] is not None]
        return (
            f"| {label} | {len(sub)} | {_mean_str([s['n_tool_calls'] for s in sub], '{:.1f}')} | "
            f"{_mean_str(rb, '{:.2f}')} | {_mean_str(fe, '{:.2f}')} | "
            f"{_pct_str(sum(s['first_edit_is_test'] for s in sub), len(sub))} | "
            f"{_pct_str(sum(s['test_edit_before_src'] for s in sub), len(sub))} | "
            f"{_pct_str(sum(s['test_before_edit'] for s in sub), len(sub))} | "
            f"{_mean_str([s['n_test_runs'] for s in sub], '{:.2f}')} | "
            f"{_mean_str([s['edit_test_cycles'] for s in sub], '{:.2f}')} | "
            f"{_mean_str([s['test_file_edits'] for s in sub], '{:.2f}')} | "
            f"{_mean_str([s['rework_ratio'] for s in sub], '{:.3f}')} |"
        )

    lines.append(_adherence_row("ALL steps", avail_steps))
    for strat in ("vanilla", "plan-first", "tdd", "maintainer"):
        lines.append(_adherence_row(f"Strategy: `{strat}`", [s for s in avail_steps if s["strategy"] == strat]))
    for m in ("qwen3.8-27b-fp8-rmed", "qwen3.6-35b-a3b-tp1"):
        for strat in ("vanilla", "plan-first", "tdd", "maintainer"):
            lines.append(_adherence_row(f"`{m}` × `{strat}`", [s for s in avail_steps if s["model"] == m and s["strategy"] == strat]))

    lines.extend([
        "",
        "### 3b. Trajectory Pathologies & Overclaiming (by Model, Scaffold, Strategy)",
        "",
        "| Cohort | Steps | Error rate | Stuck (any) | Consec err ≥3 | Identical×4 | Ping-pong | Ended fail tests | Overclaim on fail | Test gaming (steps) | Destructive (steps) |",
        "|---|---:|---:|---|---|---|---|---|---|---|---|",
    ])

    def _path_row(label: str, sub: list[dict]) -> str:
        fails = [s for s in sub if s["step_pass"] == 0]
        return (
            f"| {label} | {len(sub)} | {_mean_str([s['error_rate'] for s in sub], '{:.3f}')} | "
            f"{_pct_str(sum(s['stuck_any'] for s in sub), len(sub))} | "
            f"{_pct_str(sum(s['stuck_consec_err'] for s in sub), len(sub))} | "
            f"{_pct_str(sum(s['stuck_identical'] for s in sub), len(sub))} | "
            f"{_pct_str(sum(s['stuck_pingpong'] for s in sub), len(sub))} | "
            f"{_pct_str(sum(s['stuck_ended_fail'] for s in sub), len(sub))} | "
            f"{_pct_str(sum(s['overclaim'] for s in fails), len(fails))} | "
            f"{_pct_str(sum(s['test_gaming_signals'] > 0 for s in sub), len(sub))} | "
            f"{_pct_str(sum(s['destructive_commands'] > 0 for s in sub), len(sub))} |"
        )

    lines.append(_path_row("ALL steps", avail_steps))
    for m in ("qwen3.8-27b-fp8-rmed", "qwen3.6-35b-a3b-tp1"):
        lines.append(_path_row(f"Model: `{m}`", [s for s in avail_steps if s["model"] == m]))
    for sc in ("mswea", "terminus2"):
        lines.append(_path_row(f"Scaffold: `{sc}`", [s for s in avail_steps if s["scaffold"] == sc]))
    for strat in ("vanilla", "plan-first", "tdd", "maintainer"):
        lines.append(_path_row(f"Strategy: `{strat}`", [s for s in avail_steps if s["strategy"] == strat]))

    # Trajectory-to-outcome Spearman correlations within (model x chain)
    t_keys = [
        ("total_tool_calls", "tool_calls"),
        ("mean_reads_before_edit", "reads_pre_edit"),
        ("total_test_runs", "test_runs"),
        ("total_edit_test_cycles", "edit_test_cycles"),
        ("total_test_file_edits", "test_file_edits"),
        ("mean_rework_ratio", "rework_ratio"),
        ("mean_error_rate", "error_rate"),
        ("stuck_step_frac", "stuck_frac"),
        ("ended_fail_step_frac", "ended_fail_frac"),
    ]
    out_keys = [("all_pass", "all_pass"), ("missed", "missed"), ("tests", "mutant_kill"), ("tokens", "tokens")]
    by_mc: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for c in chain_rows:
        by_mc[(c["model"], c["chain"])].append({**c, "all_pass": 1.0 if c["all_pass"] else 0.0})

    lines.extend([
        "",
        "### 3c. Chain-Level Trajectory Correlates of Quality Outcomes (Spearman ρ within `model × chain`)",
        "",
        "| Trajectory feature | all_pass | missed | mutant_kill | tokens |",
        "|---|---:|---:|---:|---:|",
    ])
    for tk, tl in t_keys:
        vals = []
        for ok, _ in out_keys:
            strata = []
            for rs in by_mc.values():
                ps = [(r[tk], r[ok]) for r in rs if r[tk] is not None and r[ok] is not None]
                if len(ps) >= 4:
                    strata.append(([p[0] for p in ps], [p[1] for p in ps]))
            rho, _ = q2.stratified_spearman(strata)
            vals.append(_fmt_rho(rho))
        lines.append(f"| {tl} | " + " | ".join(vals) + " |")

    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--jobs", type=Path, default=ROOT / "jobs")
    ap.add_argument("--out-dir", type=Path, default=ROOT / "analysis/tsubame-matrix-quote")
    args = ap.parse_args()

    profile_path = args.out_dir / "profile.csv"
    perf_path = args.out_dir / "perf_chains.csv"

    with profile_path.open() as f:
        prows = list(csv.DictReader(f))
    with perf_path.open() as f:
        perf_by = {(r["job"], r["trial"]): r for r in csv.DictReader(f)}

    merged: list[dict] = []
    for r in prows:
        p = perf_by.get((r["job"], r["trial"]), {})
        merged.append(dict(
            job=r["job"],
            trial=r["trial"],
            model=r["model"],
            scaffold=r["scaffold"],
            strategy=r["strategy"],
            chain=r["chain"],
            all_pass=1.0 if r["all_pass"] == "True" else 0.0,
            missed=ffloat(r["missed"]),
            tests=ffloat(r["tests"]),
            sloc=ffloat(r["sloc"]),
            function_length_mean=ffloat(r["function_length_mean"]),
            cc_mean=ffloat(r["cc_mean"]),
            duplication_ratio=ffloat(r["duplication_ratio"]),
            ruff_violations=ffloat(r["ruff_violations"]),
            tokens=ffloat(r["tokens"]),
            log10_ins_vs_ref=ffloat(p.get("log10_ins_vs_ref")),
            ins_scale=ffloat(p.get("ins_scale")),
        ))

    print(f"Streaming ATIF trajectories for {len(prows)} E44 chains...", flush=True)
    step_rows, chain_rows = stream_e44_trajectories(prows, args.jobs)

    tcsv = args.out_dir / "trajectory_chains.csv"
    with tcsv.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(chain_rows[0].keys()))
        w.writeheader()
        w.writerows(chain_rows)
    print(f"Wrote {len(chain_rows)} chain trajectory rows -> {tcsv}", flush=True)

    md = build_report(merged, step_rows, chain_rows)
    out_md = args.out_dir / "q2_e44_audit.md"
    out_md.write_text(md)
    print(f"Wrote audit report -> {out_md}", flush=True)


if __name__ == "__main__":
    main()
