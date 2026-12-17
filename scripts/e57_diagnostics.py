"""Deterministic auxiliary diagnostics for E57 (`tsubame-v2`, n=8, 2,304 trials).

Reads the locked outputs of `scripts/v2_profile.py` (`analysis/tsubame-v2/{profile.csv,profile.md}`)
plus the synced raw trial directories under `jobs/tsubame-v2__*`, and writes
`analysis/tsubame-v2/summary.json` for zero-hand-copying exhibit generation in
`scripts/build_paper_exhibits.py`.

Does NOT modify any locked confirmatory script or statement file.
Strictly OOM-safe (`max_workers=2`, `PYTHONHASHSEED=0` inside pytest subprocesses).
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import math
import re
import statistics as st
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


v2p = _load("v2_profile", ROOT / "scripts/v2_profile.py")
q6m = _load("q6_crosstest_mechanism", ROOT / "scripts/q6_crosstest_mechanism.py")
e44_audit = _load("e44_q2_trajectory_audit", ROOT / "scripts/e44_q2_trajectory_audit.py")


def _f(val: str | None) -> float | None:
    if val is None or val == "":
        return None
    try:
        x = float(val)
        return None if math.isnan(x) else x
    except ValueError:
        return None


def parse_statements_from_md(md_text: str) -> list[dict[str, Any]]:
    lines = md_text.splitlines()
    out: list[dict[str, Any]] = []
    in_sec = False
    for ln in lines:
        if ln.strip() == "## Statements":
            in_sec = True
            continue
        if in_sec and ln.startswith("## "):
            break
        if not in_sec or not ln.startswith("| V"):
            continue
        parts = [p.strip() for p in ln.strip().strip("|").split("|")]
        if len(parts) < 10:
            continue
        m = re.match(r"^(V\d+)\.\s*(.*)$", parts[0])
        if not m:
            continue
        sid, text = m.group(1), m.group(2)
        holds_raw = parts[9].replace("*", "").strip().lower()
        out.append(dict(
            id=sid,
            text=text,
            kind=parts[1],
            layer=parts[2],
            groups=parts[3],
            strata=parts[4],
            runs=parts[5],
            stat_or_est=parts[6],
            p_or_ci=parts[7],
            margin=parts[8],
            holds=holds_raw == "yes",
        ))
    return out


def parse_factor_tables_from_md(md_text: str) -> dict[str, dict[str, dict[str, str]]]:
    """Parse `**Per factor level**` tables under greenfield, brownfield, and Both suites."""
    lines = md_text.splitlines()
    result: dict[str, dict[str, dict[str, str]]] = {}
    suite: str | None = None
    in_factor = False
    headers: list[str] = []
    for ln in lines:
        s = ln.strip()
        if s == "## greenfield":
            suite = "greenfield"
            in_factor = False
            continue
        if s == "## brownfield":
            suite = "brownfield"
            in_factor = False
            continue
        if s == "## Both suites":
            suite = "both"
            in_factor = False
            continue
        if s.startswith("## "):
            suite = None
            in_factor = False
            continue
        if suite is None:
            continue
        if s == "**Per factor level**":
            in_factor = True
            headers = []
            result.setdefault(suite, {})
            continue
        if in_factor and s.startswith("**"):
            in_factor = False
            continue
        if not in_factor:
            continue
        if not s.startswith("|"):
            continue
        parts = [p.strip() for p in s.strip("|").split("|")]
        if not headers:
            headers = parts
            continue
        if all(set(p) <= {"-"} for p in parts):
            continue
        if len(parts) == len(headers):
            cfg = parts[0]
            result[suite][cfg] = dict(zip(headers[1:], parts[1:], strict=True))
    return result


def audit_trials_and_canaries(jobs: Path, experiment: str) -> dict[str, Any]:
    job_dirs = sorted(p for p in jobs.iterdir() if p.is_dir() and p.name.split("__")[0] == experiment)
    total_trials = 0
    v2_trials = 0
    canary_total = 0
    canary_pass = 0
    canary_by_model: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    canary_by_strategy: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    canary_by_model_strat: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    canary_fail_reasons: Counter[str] = Counter()
    trial_exceptions: Counter[str] = Counter()
    step_exceptions: Counter[str] = Counter()
    missing_strict_trials: list[str] = []
    lost_workspaces: list[dict[str, str]] = []
    missing_reward_trials: list[dict[str, Any]] = []

    for jdir in job_dirs:
        parts = jdir.name.split("__")
        scaffold, model, strategy = parts[1], parts[2], parts[3]
        for tdir in sorted(p for p in jdir.iterdir() if p.is_dir() and (p / "result.json").is_file()):
            total_trials += 1
            cfg = json.loads((tdir / "config.json").read_text())
            task = Path(cfg["task"]["path"]).name
            res = json.loads((tdir / "result.json").read_text())
            texc = (res.get("exception_info") or {}).get("exception_type")
            if texc:
                trial_exceptions[texc] += 1
            for sr in res.get("step_results") or []:
                sexc = (sr.get("exception_info") or {}).get("exception_type")
                if sexc:
                    step_exceptions[sexc] += 1

            steps_dir = tdir / "steps"
            step_names = sorted(p.name for p in steps_dir.iterdir() if p.is_dir()) if steps_dir.is_dir() else []

            if task == "hello-yuka":
                canary_total += 1
                canary_by_model[model][1] += 1
                canary_by_strategy[strategy][1] += 1
                canary_by_model_strat[f"{model}|{strategy}"][1] += 1
                # hello-yuka is a single-step Harbor task (verifier directly under trial dir)
                vdirs = [steps_dir / sn / "verifier" for sn in step_names] if step_names else [tdir / "verifier"]
                passed = False
                ver_stdout = ""
                for vd in vdirs:
                    rf = vd / "reward.json"
                    if rf.is_file():
                        val = float(json.loads(rf.read_text()).get("reward", 0))
                        if val >= 1.0:
                            passed = True
                    for log_name in ("pytest.log", "test-stdout.txt"):
                        so = vd / log_name
                        if so.is_file():
                            ver_stdout += "\n" + so.read_text(errors="replace")
                if passed:
                    canary_pass += 1
                    canary_by_model[model][0] += 1
                    canary_by_strategy[strategy][0] += 1
                    canary_by_model_strat[f"{model}|{strategy}"][0] += 1
                else:
                    if "ValueError" in ver_stdout:
                        canary_fail_reasons["ValueError (e.g. n<=0 guard)"] += 1
                    elif "AssertionError" in ver_stdout:
                        canary_fail_reasons["AssertionError"] += 1
                    elif not ver_stdout:
                        canary_fail_reasons["no_stdout_or_exception"] += 1
                    else:
                        canary_fail_reasons["other"] += 1
            else:
                v2_trials += 1
                for sn in step_names:
                    mf = steps_dir / sn / "artifacts/manifest.json"
                    rf = steps_dir / sn / "verifier/reward.json"
                    if rf.is_file() and mf.is_file():
                        for entry in json.loads(mf.read_text()):
                            if entry.get("destination") == "artifacts/workspace" and entry.get("status") == "failed":
                                lost_workspaces.append(dict(job=jdir.name, trial=tdir.name, task=task, step=sn))
                    if not rf.is_file():
                        missing_reward_trials.append(dict(
                            job=jdir.name, trial=tdir.name, task=task, step=sn,
                            trial_exception=texc,
                            step_exceptions=[(sr.get("exception_info") or {}).get("exception_type") for sr in res.get("step_results") or []],
                        ))

    return dict(
        n_jobs=len(job_dirs),
        total_trials=total_trials,
        v2_trials=v2_trials,
        canary=dict(
            passed=canary_pass,
            total=canary_total,
            by_model={k: {"passed": v[0], "total": v[1]} for k, v in sorted(canary_by_model.items())},
            by_strategy={k: {"passed": v[0], "total": v[1]} for k, v in sorted(canary_by_strategy.items())},
            by_model_strategy={k: {"passed": v[0], "total": v[1]} for k, v in sorted(canary_by_model_strat.items())},
            fail_reasons=dict(sorted(canary_fail_reasons.items())),
        ),
        trial_exceptions=dict(sorted(trial_exceptions.items())),
        step_exceptions=dict(sorted(step_exceptions.items())),
        lost_workspaces=lost_workspaces,
        missing_reward_trials=missing_reward_trials,
        missing_strict_trials=missing_strict_trials,
    )


def build_e57_pairs(rows: list[dict[str, Any]], jobs: Path) -> list[dict[str, Any]]:
    """Pair consecutive runs per (model, scaffold, task, strategy) in exact v2_profile order."""
    by_cell: dict[tuple[str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        if r["strategy"] in ("tdd", "vanilla"):
            by_cell[(r["model"], r["scaffold"], r["task"], r["strategy"])].append(r)

    pairs: list[dict[str, Any]] = []
    for (m, sc, task, strat), rs in sorted(by_cell.items()):
        rs.sort(key=lambda r: (r["experiment"], r["started"], r["job"], r["trial"]))
        for pidx, (a_raw, b_raw) in enumerate(zip(rs[0::2], rs[1::2], strict=False)):
            # Exact v2_profile static winner ordering (ties to first)
            if v2p._static_key(a_raw) >= v2p._static_key(b_raw):
                a, b = a_raw, b_raw
            else:
                a, b = b_raw, a_raw
            suite = a["suite"]
            ap = int(a["strict"] >= 1.0) if a["strict"] is not None else None
            bp = int(b["strict"] >= 1.0) if b["strict"] is not None else None
            pairs.append(dict(
                cohort=f"{suite}|{strat}",
                model=m,
                scaffold=sc,
                suite=suite,
                strategy=strat,
                dataset="E57",
                group=f"{m}|{strat}",
                pair_id=f"{m}_{sc}_{strat}_{task}_p{pidx + 1}",
                a_trial=a["trial"],
                b_trial=b["trial"],
                a_ws=str(jobs / a["job"] / a["trial"] / "steps" / a["step"] / "artifacts/workspace"),
                b_ws=str(jobs / b["job"] / b["trial"] / "steps" / b["step"] / "artifacts/workspace"),
                a_finished=a["ending"] == "finished",
                b_finished=b["ending"] == "finished",
                a_has_code=(a["sloc"] or 0) > 0,
                b_has_code=(b["sloc"] or 0) > 0,
                a_pass=ap,
                b_pass=bp,
            ))
    return pairs


def compute_exact_pvalues(rows: list[dict[str, Any]], statements_path: Path, jobs: Path) -> dict[str, Any]:
    """Re-run v2_profile's permutation & equivalence functions on the exact rows to retain full p precision."""
    all_rows = list(rows)
    all_rows += v2p.best_of_2(rows) + v2p.best_of_2_tdd(rows, jobs)
    spec = json.loads(statements_path.read_text())
    tests = [s for s in spec if s["kind"] in ("difference", "omnibus")]
    equiv = [s for s in spec if s["kind"] == "equivalence"]

    raw_res = {}
    for s in tests:
        rs = v2p.select(all_rows, s)
        stat, p = v2p.profile.permutation(rs, s["layer"], s["factor"], tuple(s["strata"]), tuple(s["groups"]))
        raw_res[s["id"]] = dict(stat=stat, raw_p=p, n=len(rs))

    # Step-down Holm adjusted p-values
    order = sorted(tests, key=lambda s: raw_res[s["id"]]["raw_p"])
    running_max = 0.0
    m = len(order)
    holm_p: dict[str, float] = {}
    for i, s in enumerate(order):
        adj = min(1.0, raw_res[s["id"]]["raw_p"] * (m - i))
        running_max = max(running_max, adj)
        holm_p[s["id"]] = running_max

    out: dict[str, Any] = {}
    for s in spec:
        sid = s["id"]
        if s["kind"] == "equivalence":
            level = 1.0 - 2.0 * 0.05 / len(equiv)
            rs = v2p.select(all_rows, s)
            est, lo, hi, k = v2p.equivalence(rs, s, level)
            out[sid] = dict(
                kind="equivalence",
                estimate=est,
                ci_low=lo,
                ci_high=hi,
                ci_level=level,
                margin=s["margin"],
                n=len(rs),
                strata_used=k,
                holds=bool(-s["margin"] < lo and hi < s["margin"]),
            )
        else:
            stat = raw_res[sid]["stat"]
            sign_ok = s.get("direction") is None or (stat > 0) == (s["direction"] == "+")
            out[sid] = dict(
                kind=s["kind"],
                stat=stat,
                raw_p=raw_res[sid]["raw_p"],
                holm_p=holm_p[sid],
                n=raw_res[sid]["n"],
                holds=bool(holm_p[sid] <= 0.05 and sign_ok),
            )
    return out


def compute_multitrait(rows: list[dict[str, Any]]) -> dict[str, Any]:
    metrics = [
        ("strict", "Strict"),
        ("missed", "Missed"),
        ("tests", "Mutant"),
        ("cc_mean", "CC"),
        ("duplication_ratio", "Dup"),
        ("ruff_violations", "Ruff"),
        ("tokens_k", "Tokens"),
        ("work", "Work"),
    ]
    raw_mat, part_mat = e44_audit.multitrait_matrix(rows, metrics, ("model", "task"))
    # Distinct quality families (excluding strict-missed convergent pair and static-internal pairs)
    family = {
        "strict": "correctness",
        "missed": "correctness",
        "tests": "testing",
        "cc_mean": "static",
        "duplication_ratio": "static",
        "ruff_violations": "static",
        "tokens_k": "cost",
        "work": "perf",
    }
    part_dict: dict[str, dict[str, Any]] = {}
    cross_family_abs: list[tuple[float, str]] = []
    for (k1, k2), (rho, n_s) in sorted(part_mat.items()):
        key = f"{k1}|{k2}"
        part_dict[key] = dict(rho=None if math.isnan(rho) else round(rho, 4), n_strata=n_s)
        if not math.isnan(rho) and family[k1] != family[k2]:
            cross_family_abs.append((abs(rho), key))
    max_cross = max(cross_family_abs) if cross_family_abs else (0.0, "")
    return dict(
        strata="model x task",
        n_rows=len(rows),
        partial_sloc=part_dict,
        max_cross_family_abs_rho=round(max_cross[0], 4),
        max_cross_family_pair=max_cross[1],
    )


def compute_v5_breakdown(rows: list[dict[str, Any]]) -> dict[str, Any]:
    bf = [r for r in rows if r["suite"] == "brownfield"]
    by_ms: dict[str, float | None] = {}
    for m in sorted({r["model"] for r in bf}):
        for g in ("vanilla", "plan-first", "tdd", "maintainer"):
            sub = [r["missed"] for r in bf if r["model"] == m and r["strategy"] == g and r["missed"] is not None]
            by_ms[f"{m}|{g}"] = round(st.mean(sub), 4) if sub else None
    by_s: dict[str, float | None] = {}
    for g in ("vanilla", "plan-first", "tdd", "maintainer"):
        sub = [r["missed"] for r in bf if r["strategy"] == g and r["missed"] is not None]
        by_s[g] = round(st.mean(sub), 4) if sub else None
    return dict(brownfield_missed_by_model_strategy=by_ms, brownfield_missed_by_strategy=by_s)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--experiment", default="tsubame-v2")
    ap.add_argument("--jobs", type=Path, default=ROOT / "jobs")
    ap.add_argument("--csv", type=Path, default=ROOT / "analysis/tsubame-v2/profile.csv")
    ap.add_argument("--md", type=Path, default=ROOT / "analysis/tsubame-v2/profile.md")
    ap.add_argument("--statements", type=Path, default=ROOT / "configs/experiments/tsubame-v2-statements.json")
    ap.add_argument("--out", type=Path, default=ROOT / "analysis/tsubame-v2/summary.json")
    ap.add_argument("--max-workers", type=int, default=2)
    ap.add_argument("--reuse-crosstest", type=Path, help="Reuse already-verified crosstest & exact V9/V10 blocks from prior summary.json")
    args = ap.parse_args()

    md_text = args.md.read_text()
    rows = v2p.load_rows(args.csv, None)
    for r in rows:
        r["finished"] = float(r["ending"] == "finished")

    cached = json.loads(args.reuse_crosstest.read_text()) if args.reuse_crosstest and args.reuse_crosstest.is_file() else None

    # 1. Statements (parsed + exact p-values)
    stmts_md = parse_statements_from_md(md_text)
    if cached is not None:
        stmts_exact = {s["id"]: s["exact"] for s in cached["statements"]}
    else:
        stmts_exact = compute_exact_pvalues(rows, args.statements, args.jobs)
    for s in stmts_md:
        s["exact"] = stmts_exact[s["id"]]

    # 2. Factor tables from profile.md
    factors = parse_factor_tables_from_md(md_text)

    # 3. Trial integrity & canaries
    integrity = audit_trials_and_canaries(args.jobs, args.experiment)
    integrity["csv_rows"] = len(rows)
    integrity["probe_unreadable"] = sum(1 for r in rows if r["probe_ok"] is False)
    integrity["perf_unreadable"] = sum(1 for r in rows if r["perf_ok"] is False)
    integrity["strict_missing_in_csv"] = sum(1 for r in rows if r["strict"] is None)
    integrity["missed_missing_in_csv"] = sum(1 for r in rows if r["missed"] is None)

    # 4. Descriptive cross-test mechanism breakdown (max_workers=2)
    if cached is not None:
        ct_summary = cached["crosstest"]
        n_eval = sum(ct_summary[k]["n_pairs"] for k in ("ALL|tdd", "ALL|vanilla"))
    else:
        pairs = build_e57_pairs(rows, args.jobs)
        with ThreadPoolExecutor(max_workers=args.max_workers) as pool:
            eval_rows = list(pool.map(q6m._evaluate_pair, pairs))
        n_eval = len(eval_rows)
        # Attach metadata (model, scaffold, suite, strategy) matching pair order
        for pr, er in zip(pairs, eval_rows, strict=True):
            er["model"] = pr["model"]
            er["scaffold"] = pr["scaffold"]
            er["suite"] = pr["suite"]
            er["strategy"] = pr["strategy"]

        ct_summary = {}
        for key, pred in [
            ("brownfield|tdd", lambda r: r["suite"] == "brownfield" and r["strategy"] == "tdd"),
            ("brownfield|vanilla", lambda r: r["suite"] == "brownfield" and r["strategy"] == "vanilla"),
            ("greenfield|tdd", lambda r: r["suite"] == "greenfield" and r["strategy"] == "tdd"),
            ("greenfield|vanilla", lambda r: r["suite"] == "greenfield" and r["strategy"] == "vanilla"),
            ("ALL|tdd", lambda r: r["strategy"] == "tdd"),
            ("ALL|vanilla", lambda r: r["strategy"] == "vanilla"),
        ]:
            ct_summary[key] = q6m.summarize_cohort([r for r in eval_rows if pred(r)])
        for m in sorted({r["model"] for r in eval_rows}):
            ct_summary[f"brownfield|tdd|{m}"] = q6m.summarize_cohort(
                [r for r in eval_rows if r["suite"] == "brownfield" and r["strategy"] == "tdd" and r["model"] == m]
            )

    # 5. Multitrait SLOC-partialled Spearman across 3 families (Claim C1 replication)
    multitrait = compute_multitrait(rows)

    # 6. Descriptive V5 breakdown
    v5_detail = compute_v5_breakdown(rows)

    # 7. Exact ratelimit/hardening heap & superlinear summary
    rl = [r for r in rows if r["task"] == "ratelimit__from-keyed__reference"]
    heap_vals = [r["heap_live_ratio"] for r in rl if r["heap_live_ratio"] is not None]
    sup_vals = [r["superlinear"] for r in rl if r["superlinear"] is not None]
    hardening_summary = dict(
        n_total=len(rl),
        heap_n=len(heap_vals),
        heap_min=round(min(heap_vals), 4) if heap_vals else None,
        heap_max=round(max(heap_vals), 4) if heap_vals else None,
        heap_mean=round(st.mean(heap_vals), 4) if heap_vals else None,
        superlinear_n=len(sup_vals),
        superlinear_count=sum(1 for v in sup_vals if v >= 1.0),
        superlinear_rate=round(st.mean(sup_vals), 4) if sup_vals else None,
    )

    payload = dict(
        experiment=args.experiment,
        integrity=integrity,
        statements=stmts_md,
        factors=factors,
        crosstest=ct_summary,
        multitrait=multitrait,
        v5_detail=v5_detail,
        hardening=hardening_summary,
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n")
    print(f"Wrote {args.out} ({n_eval} pairs)")


if __name__ == "__main__":
    main()
