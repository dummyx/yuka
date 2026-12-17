"""E55 pre-registered confirmatory evaluation. Written and unit-tested before any E55 run.

Freezes both static blind selection and symmetric unprivileged mutual cross-test selection
(`selection.json`) BEFORE reading any hidden verifier reward or probe/mutant score.
Requires all 72 blocks (24 each on txnledger/audit, jpatch/apply, gridcalc/formulas) to be
complete before unblinding.

Pre-registered family (total alpha = 0.05 split 0.025 Holm across 4 directional tests +
0.025 paired Clopper-Pearson TOST against ±0.15 on Statement 2):
  S1. Within-TDD paired selector contrast: mutual cross-testing > static blind selector on strict pass.
  S2. Equal-budget symmetric cross-test TDD > vanilla on strict pass (+ paired TOST ±0.15).
  S3. Equal-budget symmetric cross-test TDD < vanilla on probe behaviours missed.
  S4. Equal-budget symmetric cross-test TDD > vanilla on defect mutants detected by left tests.
"""
from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import math
import os
import random
import shutil
import statistics as st
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from prg.crosstest_sampling import BLOCKS, ROOT, schedule

from yuka.analysis import code
from yuka.analysis.loader import StepRecord
from yuka.analysis.report import step_ending

IGNORE_COPY = shutil.ignore_patterns(".git", "tests", "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache")


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def run_pure_crosstest(test_ws: Path, code_ws: Path, timeout: int = 30) -> tuple[int, int]:
    """Pure, repository-agnostic, zero-shim pytest execution of test_ws/tests against code_ws."""
    tdir = test_ws / "tests"
    if not tdir.is_dir() or not code_ws.is_dir():
        return 0, 0
    with tempfile.TemporaryDirectory() as tmp:
        tmp_p = Path(tmp)
        shutil.copytree(code_ws, tmp_p / "work", ignore=IGNORE_COPY)
        shutil.copytree(tdir, tmp_p / "work" / "tests", ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
        try:
            subprocess.run(
                [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                 "--continue-on-collection-errors", "--junitxml", "out.xml", "tests"],
                cwd=tmp_p / "work",
                capture_output=True,
                text=True,
                timeout=timeout,
                env={**os.environ, "PYTHONHASHSEED": "0"},
            )
            root = ET.parse(tmp_p / "work" / "out.xml").getroot()
        except Exception:  # noqa: BLE001
            return 0, 0
        passed = total = 0
        for case in root.iter("testcase"):
            if any(c.tag == "skipped" for c in case):
                continue
            total += 1
            if not any(c.tag in ("failure", "error") for c in case):
                passed += 1
        return passed, total


def candidate(trial: Path, step_name: str) -> dict:
    data = json.loads((trial / "result.json").read_text())
    step = next((s for s in data.get("step_results") or [] if s["step_name"] == step_name), {})
    folder = trial / "steps" / step_name
    exit_status = StepRecord(name=step_name, index=0, agent_dir=folder / "agent").agent_exit()
    ending = (
        step_ending({"agent_exit": exit_status, "exception": (step.get("exception_info") or {}).get("exception_type")})
        if step
        else "no step"
    )
    ws = folder / "artifacts/workspace"
    metrics = code.compute(ws, run_tools=True) if ws.is_dir() else None
    return dict(
        trial=trial.name,
        started=data["started_at"],
        ending=ending,
        has_code=bool(metrics and metrics.sloc),
        lint=metrics.ruff_violations if metrics else None,
        duplication=metrics.duplication_ratio if metrics else None,
        tokens=(step.get("agent_result") or {}).get("n_output_tokens"),
    )


def static_rank(row: dict) -> tuple:
    return (
        row["ending"] != "finished",
        not row["has_code"],
        row["lint"] if row["lint"] is not None else math.inf,
        row["duplication"] if row["duplication"] is not None else math.inf,
        row["started"],
        row["trial"],
    )


def select_pair(attempts: list[dict], ws_by_trial: dict[str, Path]) -> dict:
    """Apply BOTH static blind selection and symmetric unprivileged mutual cross-test selection."""
    ordered = sorted(attempts, key=static_rank)
    a, b = ordered[0], ordered[1]
    static_sel = a["trial"]

    wa, wb = ws_by_trial[a["trial"]], ws_by_trial[b["trial"]]
    aa = run_pure_crosstest(wa, wa)
    bb = run_pure_crosstest(wb, wb)
    ba = run_pure_crosstest(wb, wa)  # B's tests on A's code
    ab = run_pure_crosstest(wa, wb)  # A's tests on B's code

    a_valid = aa[1] > 1 and aa[0] == aa[1]
    b_valid = bb[1] > 1 and bb[0] == bb[1]
    a_pass_b = (ba[0] / ba[1]) if (b_valid and ba[1] > 0) else None
    b_pass_a = (ab[0] / ab[1]) if (a_valid and ab[1] > 0) else None

    both_finished_with_code = (
        a["ending"] == "finished" and b["ending"] == "finished" and a["has_code"] and b["has_code"]
    )
    if both_finished_with_code and a_pass_b is not None and b_pass_a is not None and abs(a_pass_b - b_pass_a) > 1e-9:
        cross_sel = a["trial"] if a_pass_b > b_pass_a else b["trial"]
        cross_reason = "crosstest"
    else:
        cross_sel = static_sel
        cross_reason = "static_fallback"

    return dict(
        selected_static=static_sel,
        selected_crosstest=cross_sel,
        crosstest_reason=cross_reason,
        crosstest_detail=dict(
            a_trial=a["trial"],
            b_trial=b["trial"],
            aa=list(aa),
            bb=list(bb),
            ba=list(ba),
            ab=list(ab),
            a_pass_b=a_pass_b,
            b_pass_a=b_pass_a,
        ),
        attempts=ordered,
    )


def upper_binomial(k: int, n: int, tail: float) -> float:
    """One-sided Clopper-Pearson upper limit."""
    if k == n:
        return 1.0
    lo, hi = 0.0, 1.0
    for _ in range(60):
        mid = (lo + hi) / 2
        cdf = sum(math.comb(n, i) * mid**i * (1 - mid) ** (n - i) for i in range(k + 1))
        if cdf > tail:
            lo = mid
        else:
            hi = mid
    return hi


def paired_binary_tests(wins: int, losses: int, n: int) -> tuple[float, float, float]:
    """Exact two-sided paired sign-flip p-value and Clopper-Pearson paired TOST bounds (0.0125/side)."""
    discordant = wins + losses
    if discordant == 0:
        p = 1.0
    else:
        tail = sum(math.comb(discordant, i) for i in range(min(wins, losses) + 1)) / 2**discordant
        p = min(1.0, 2 * tail)

    def lower(k: int) -> float:
        return 1.0 - upper_binomial(n - k, n, 0.0125)

    return (
        p,
        lower(wins) - upper_binomial(losses, n, 0.0125),
        upper_binomial(wins, n, 0.0125) - lower(losses),
    )


def paired_continuous_perm(diffs: list[float], n_perm: int = 20000, seed: int = 20261208) -> tuple[float, float]:
    """Two-sided paired sign-flip permutation test on within-block differences."""
    assert diffs
    obs = st.mean(diffs)
    rng = random.Random(seed)
    hits = 0
    for _ in range(n_perm):
        s = sum(d if rng.getrandbits(1) else -d for d in diffs) / len(diffs)
        if abs(s) >= abs(obs) - 1e-12:
            hits += 1
    return obs, (hits + 1) / (n_perm + 1)


def holm_adjust(raw_p: list[float]) -> list[float]:
    m = len(raw_p)
    order = sorted(range(m), key=lambda i: raw_p[i])
    adj = [0.0] * m
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, raw_p[i] * (m - rank)))
        adj[i] = running
    return adj


def readout(jobs: Path, out: Path) -> None:
    roster = list(schedule())
    records = {}
    for _block, _key, _dataset, _task_name, _chain, _step, _arm, name in roster:
        job = jobs / name
        trials = sorted(p.parent for p in job.glob("*/result.json"))
        if len(trials) != 2 or not (job / "result.json").is_file():
            raise ValueError(f"{name} incomplete. E55 requires all {BLOCKS} blocks before selection.")
        records[name] = trials

    out.mkdir(parents=True, exist_ok=True)

    def _select_one(entry):
        block, key, _dataset, _task_name, chain, step, arm, name = entry
        trials = records[name]
        atts = [candidate(p, step) for p in trials]
        ws_map = {p.name: p / "steps" / step / "artifacts/workspace" for p in trials}
        sel = select_pair(atts, ws_map)
        return dict(block=block, task=key, chain=chain, step=step, arm=arm, job=name, **sel)

    with ThreadPoolExecutor(max_workers=6) as pool:
        choices = list(pool.map(_select_one, roster))

    manifest = out / "selection.json"
    frozen = json.dumps(choices, indent=2, allow_nan=False) + "\n"
    if manifest.exists():
        if manifest.read_text() != frozen:
            raise ValueError(f"selection differs from {manifest}")
    else:
        with manifest.open("x") as stream:
            stream.write(frozen)

    # Unblind only after selection.json is frozen
    matrix_profile = _load("matrix_profile", ROOT / "scripts/matrix_profile.py")
    probe_steps = matrix_profile.probe_steps
    gridcalc_quality = matrix_profile.gridcalc_quality

    n_beh = {(c, s): matrix_profile.n_behaviours(c, s) for _k, _d, _tn, c, s in {
        (c["task"], "", "", c["chain"], c["step"]) for c in choices
    }}
    mutants = {(c, s): matrix_profile.defect_mutants(c, s) for c, s in n_beh}

    def _score_selected(item):
        job = jobs / item["job"]
        chain, step = item["chain"], item["step"]

        def _reward(trial_name: str) -> int | None:
            rf = job / trial_name / "steps" / step / "verifier/reward.json"
            if not rf.is_file():
                return None
            return int(float(json.loads(rf.read_text()).get("reward", 0)) >= 1)

        r_static = _reward(item["selected_static"])
        r_cross = _reward(item["selected_crosstest"])
        r_atts = [_reward(a["trial"]) for a in item["attempts"]]

        ws = job / item["selected_crosstest"] / "steps" / step / "artifacts/workspace"
        if ws.is_dir():
            checks, err = probe_steps.probe(chain, step, ws)
            if err:
                missed = 1.0
            else:
                failed = {k for k, ok in checks.items() if not ok} - probe_steps.TYPE_ONLY
                if chain == "gridcalc":
                    failed = {k for k in failed if gridcalc_quality.kind(k) == "behaviour"}
                missed = len({"/".join(k.split("/")[:2]) for k in failed}) / n_beh[(chain, step)]
            tests_kill = matrix_profile.tests_share(ws, chain, mutants[(chain, step)], step)
        else:
            missed = None
            tests_kill = None

        toks = [a["tokens"] for a in item["attempts"]]
        return dict(
            block=item["block"],
            task=item["task"],
            arm=item["arm"],
            pass_static=r_static,
            pass_cross=r_cross,
            oracle_pass=(None if None in r_atts else int(any(r_atts))),
            att_passes=(None if None in r_atts else sum(r_atts)),
            missed=missed,
            tests_kill=tests_kill,
            crosstest_reason=item["crosstest_reason"],
            tokens=(sum(toks) if None not in toks else None),
            endings=[a["ending"] for a in item["attempts"]],
        )

    with ThreadPoolExecutor(max_workers=6) as pool:
        scored = list(pool.map(_score_selected, choices))

    by_block: dict[int, dict[str, dict]] = {}
    for row in scored:
        by_block.setdefault(row["block"], {})[row["arm"]] = row

    with (out / "pairs.csv").open("w", newline="") as stream:
        fields = [
            "block", "task",
            "tdd_static", "tdd_cross", "vanilla_static", "vanilla_cross",
            "tdd_oracle2", "vanilla_oracle2",
            "tdd_missed", "vanilla_missed", "tdd_tests", "vanilla_tests",
            "tdd_reason", "vanilla_reason", "tdd_tokens", "vanilla_tokens",
        ]
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        for blk in sorted(by_block):
            t, v = by_block[blk]["tdd"], by_block[blk]["vanilla"]
            writer.writerow(dict(
                block=blk, task=t["task"],
                tdd_static=t["pass_static"], tdd_cross=t["pass_cross"],
                vanilla_static=v["pass_static"], vanilla_cross=v["pass_cross"],
                tdd_oracle2=t["oracle_pass"], vanilla_oracle2=v["oracle_pass"],
                tdd_missed=t["missed"], vanilla_missed=v["missed"],
                tdd_tests=t["tests_kill"], vanilla_tests=v["tests_kill"],
                tdd_reason=t["crosstest_reason"], vanilla_reason=v["crosstest_reason"],
                tdd_tokens=t["tokens"], vanilla_tokens=v["tokens"],
            ))

    # Compute the 4 pre-registered statements
    s1_w = s1_l = s1_miss = 0
    s2_w = s2_l = s2_miss = 0
    s2_lo_sum = s2_hi_sum = 0
    s3_diffs: list[float] = []
    s4_diffs: list[float] = []
    s3_miss = s4_miss = 0

    for blk in sorted(by_block):
        t, v = by_block[blk]["tdd"], by_block[blk]["vanilla"]
        if t["pass_cross"] is None or t["pass_static"] is None:
            s1_miss += 1
        else:
            s1_w += int(t["pass_cross"] > t["pass_static"])
            s1_l += int(t["pass_cross"] < t["pass_static"])

        tc, vc = t["pass_cross"], v["pass_cross"]
        s2_lo_sum += (0 if tc is None else tc) - (1 if vc is None else vc)
        s2_hi_sum += (1 if tc is None else tc) - (0 if vc is None else vc)
        if tc is None or vc is None:
            s2_miss += 1
        else:
            s2_w += int(tc > vc)
            s2_l += int(tc < vc)

        if t["missed"] is None or v["missed"] is None:
            s3_miss += 1
        else:
            s3_diffs.append(t["missed"] - v["missed"])

        if t["tests_kill"] is None or v["tests_kill"] is None:
            s4_miss += 1
        else:
            s4_diffs.append(t["tests_kill"] - v["tests_kill"])

    n1 = BLOCKS - s1_miss
    n2 = BLOCKS - s2_miss
    p1, _lo1, _hi1 = paired_binary_tests(s1_w, s1_l, n1)
    p2, lo2, hi2 = paired_binary_tests(s2_w, s2_l, n2)
    d3, p3 = paired_continuous_perm(s3_diffs)
    d4, p4 = paired_continuous_perm(s4_diffs)
    holm_p = holm_adjust([p1, p2, p3, p4])
    any_missing = bool(s1_miss or s2_miss or s3_miss or s4_miss)

    s1_holds = (not any_missing) and (s1_w > s1_l) and (holm_p[0] <= 0.025)
    s2_holds = (not any_missing) and (s2_w > s2_l) and (holm_p[1] <= 0.025)
    s2_equiv = (not any_missing) and (lo2 > -0.15) and (hi2 < 0.15)
    s3_holds = (not any_missing) and (d3 < 0) and (holm_p[2] <= 0.025)
    s4_holds = (not any_missing) and (d4 > 0) and (holm_p[3] <= 0.025)

    lines = [
        "# E55 paired mutual cross-testing & equal-budget comparison",
        "",
        f"Blocks complete: S1={n1}/{BLOCKS}, S2={n2}/{BLOCKS}, S3={len(s3_diffs)}/{BLOCKS}, S4={len(s4_diffs)}/{BLOCKS}.",
        f"S2 worst/best missingness bounds over all {BLOCKS} blocks: [{s2_lo_sum/BLOCKS:+.4f}, {s2_hi_sum/BLOCKS:+.4f}].",
        "",
        "## Pre-registered statements (Holm family at alpha=0.025; S2 paired TOST at alpha=0.025 vs ±0.15)",
        "",
        "| Statement | Estimate | Discordant / n | Raw p | Holm p | Holds (0.025) |",
        "|---|---:|---|---:|---:|---|",
        f"| S1. TDD cross-test > TDD static (strict pass) | {(s1_w - s1_l)/n1:+.4f} | +{s1_w} / −{s1_l} (n={n1}) | {p1:.6g} | {holm_p[0]:.6g} | {s1_holds} |",
        f"| S2. Cross-test TDD > Vanilla (strict pass) | {(s2_w - s2_l)/n2:+.4f} | +{s2_w} / −{s2_l} (n={n2}) | {p2:.6g} | {holm_p[1]:.6g} | {s2_holds} |",
        f"| S3. Cross-test TDD < Vanilla (behaviours missed) | {d3:+.4f} | n={len(s3_diffs)} | {p3:.6g} | {holm_p[2]:.6g} | {s3_holds} |",
        f"| S4. Cross-test TDD > Vanilla (mutant kill) | {d4:+.4f} | n={len(s4_diffs)} | {p4:.6g} | {holm_p[3]:.6g} | {s4_holds} |",
        "",
        f"S2 paired TOST bounds: [{lo2:+.4f}, {hi2:+.4f}] against ±0.15. Equivalence supported: {s2_equiv}.",
        "",
        "## Descriptive summary by arm and task",
        "",
        "| Task | Arm | Static pass | Cross-test pass | Oracle@2 | Attempt pass | Missed | Mutant kill | Tokens (M) | Cross-test fired |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    tasks_seen = sorted({r["task"] for r in scored})
    for tname in [*tasks_seen, "ALL"]:
        for arm in ("tdd", "vanilla"):
            sub = [r for r in scored if r["arm"] == arm and (tname == "ALL" or r["task"] == tname)]
            sp = sum(r["pass_static"] or 0 for r in sub)
            cp = sum(r["pass_cross"] or 0 for r in sub)
            op = sum(r["oracle_pass"] or 0 for r in sub)
            ap = sum(r["att_passes"] or 0 for r in sub)
            ms = st.mean(r["missed"] for r in sub if r["missed"] is not None)
            tk = st.mean(r["tests_kill"] for r in sub if r["tests_kill"] is not None)
            tok = sum(r["tokens"] for r in sub if r["tokens"] is not None) / 1e6
            fired = sum(1 for r in sub if r["crosstest_reason"] == "crosstest")
            lines.append(
                f"| {tname} | {arm} | {sp}/{len(sub)} | {cp}/{len(sub)} | {op}/{len(sub)} | "
                f"{ap}/{2*len(sub)} | {ms:.4f} | {tk:.4f} | {tok:.2f} | {fired}/{len(sub)} |"
            )

    endings = {arm: Counter(e for r in scored if r["arm"] == arm for e in r["endings"]) for arm in ("tdd", "vanilla")}
    lines.extend(["", f"Attempt endings: tdd={dict(endings['tdd'])}, vanilla={dict(endings['vanilla'])}."])
    (out / "report.md").write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--jobs", type=Path, default=ROOT / "jobs")
    parser.add_argument("--out", type=Path, default=ROOT / "analysis/prg-crosstest-sampling")
    args = parser.parse_args()
    readout(args.jobs, args.out)
