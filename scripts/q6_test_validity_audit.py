"""Q6 Offline Reference-Incompatible Test Audit across E44 (TSUBAME 320 chains) and E54 (prg 320 attempts).

Evaluates every agent-written test suite under pure zero-shim pytest against:
  1. The agent's own implementation (`own_*`), and
  2. The canonical reference implementation at the same step (`ref_*`, build/seeded/reference/<chain>/<step>).

Separates reference incompatibilities into:
  - Assertion / test-body failures (`<failure>`): bug-enforcing or spec-misreading tests on the public API.
  - Setup / collection / import errors (`<error>` or `own_total > 0` with `ref_total == 0`): private-API coupling
    or brittle internal imports.
  - Timeouts against the reference.

Strictly OOM-safe (`max_workers=2`, `timeout=20`, `PYTHONHASHSEED=0`).
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import statistics as st
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REF_ROOT = ROOT / "build/seeded/reference"
PROBED = {
    "ratelimit": "hardening",
    "txnledger": "persistence",
    "jpatch": "sequences",
    "gridcalc": "restructure",
    "cronspec": "zones",
}
IGNORE_CODE = shutil.ignore_patterns(".git", "tests", "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache")
IGNORE_TESTS = shutil.ignore_patterns("__pycache__", ".pytest_cache")


def run_suite(test_ws: Path, code_ws: Path, timeout: int = 20) -> dict:
    """Run test_ws/tests against code_ws using pure zero-shim pytest and parse JUnit XML."""
    tdir = test_ws / "tests"
    if not tdir.is_dir() or not code_ws.is_dir():
        return dict(total=0, passed=0, failed_assert=0, errored=0, timed_out=False, parse_err="")
    py_files = [p for p in tdir.rglob("*.py") if p.is_file()]
    if not py_files:
        return dict(total=0, passed=0, failed_assert=0, errored=0, timed_out=False, parse_err="")

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "work"
        shutil.copytree(code_ws, work, ignore=IGNORE_CODE)
        shutil.copytree(tdir, work / "tests", ignore=IGNORE_TESTS)
        try:
            subprocess.run(
                [
                    sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider",
                    "--continue-on-collection-errors", "--junitxml", "out.xml", "tests",
                ],
                cwd=work,
                capture_output=True,
                text=True,
                timeout=timeout,
                env={**os.environ, "PYTHONHASHSEED": "0"},
            )
        except subprocess.TimeoutExpired:
            return dict(total=0, passed=0, failed_assert=0, errored=0, timed_out=True, parse_err="timeout")
        except Exception as exc:  # noqa: BLE001
            return dict(total=0, passed=0, failed_assert=0, errored=0, timed_out=False, parse_err=str(exc))

        xml_path = work / "out.xml"
        if not xml_path.is_file():
            return dict(total=0, passed=0, failed_assert=0, errored=0, timed_out=False, parse_err="no_xml")
        try:
            root = ET.parse(xml_path).getroot()
        except Exception as exc:  # noqa: BLE001
            return dict(total=0, passed=0, failed_assert=0, errored=0, timed_out=False, parse_err=f"xml:{exc}")

        total = passed = failed_assert = errored = 0
        for case in root.iter("testcase"):
            if any(c.tag == "skipped" for c in case):
                continue
            total += 1
            tags = {c.tag for c in case}
            if "error" in tags:
                errored += 1
            elif "failure" in tags:
                failed_assert += 1
            else:
                passed += 1
        return dict(
            total=total,
            passed=passed,
            failed_assert=failed_assert,
            errored=errored,
            timed_out=False,
            parse_err="",
        )


def classify(own: dict, ref: dict, ws_exists: bool, n_test_files: int) -> dict:
    has_tests = own["total"] > 0 or ref["total"] > 0 or own["timed_out"] or ref["timed_out"]
    self_passing = own["total"] > 0 and own["passed"] == own["total"] and not own["timed_out"]
    ref_timeout = bool(ref["timed_out"])
    ref_has_assert = ref["failed_assert"] > 0
    ref_has_api_err = ref["errored"] > 0 or (own["total"] > 0 and ref["total"] == 0 and not ref_timeout)
    ref_incompat = has_tests and (ref_has_assert or ref_has_api_err or ref_timeout)

    if not ws_exists:
        cat = "missing_ws"
    elif not has_tests:
        cat = "no_tests"
    elif not ref_incompat:
        cat = "ref_compatible"
    elif ref_timeout:
        cat = "timeout"
    elif ref_has_assert and ref_has_api_err:
        cat = "both_assert_and_api"
    elif ref_has_assert:
        cat = "assert_fail_only"
    else:
        cat = "api_coupling_only"

    ref_incompat_rate = None
    ref_assert_rate = None
    ref_err_rate = None
    if has_tests and not ref_timeout:
        if ref["total"] > 0:
            ref_incompat_rate = (ref["failed_assert"] + ref["errored"]) / ref["total"]
            ref_assert_rate = ref["failed_assert"] / ref["total"]
            ref_err_rate = ref["errored"] / ref["total"]
        elif own["total"] > 0:
            ref_incompat_rate = 1.0
            ref_assert_rate = 0.0
            ref_err_rate = 1.0

    return dict(
        ws_exists=ws_exists,
        n_test_files=n_test_files,
        has_tests=has_tests,
        own_total=own["total"],
        own_passed=own["passed"],
        own_failed_assert=own["failed_assert"],
        own_errored=own["errored"],
        own_timed_out=own["timed_out"],
        self_passing=self_passing,
        ref_total=ref["total"],
        ref_passed=ref["passed"],
        ref_failed_assert=ref["failed_assert"],
        ref_errored=ref["errored"],
        ref_timed_out=ref_timeout,
        ref_incompatible_any=ref_incompat,
        ref_has_assert_fail=ref_has_assert,
        ref_has_api_err=ref_has_api_err,
        ref_incompat_rate=ref_incompat_rate,
        ref_assert_rate=ref_assert_rate,
        ref_err_rate=ref_err_rate,
        ref_category=cat,
    )


def count_test_files(ws: Path) -> int:
    tdir = ws / "tests"
    if not tdir.is_dir():
        return 0
    return len({p for p in tdir.rglob("*.py") if p.is_file() and (p.name.startswith("test_") or p.name.endswith("_test.py"))})


def audit_e44(jobs: Path, max_workers: int = 2) -> list[dict]:
    profile_path = ROOT / "analysis/tsubame-matrix-quote/profile.csv"
    with profile_path.open() as f:
        prows = list(csv.DictReader(f))

    def _one(r: dict) -> dict:
        chain = r["chain"]
        step = PROBED[chain]
        ref_ws = REF_ROOT / chain / step
        assert ref_ws.is_dir(), f"Missing reference workspace: {ref_ws}"
        ws = jobs / r["job"] / r["trial"] / "steps" / step / "artifacts/workspace"
        rf = jobs / r["job"] / r["trial"] / "steps" / step / "verifier/reward.json"
        step_pass = None
        if rf.is_file():
            step_pass = int(float(json.loads(rf.read_text()).get("reward", 0)) >= 1)
        ws_exists = ws.is_dir()
        n_tf = count_test_files(ws) if ws_exists else 0
        own = run_suite(ws, ws) if ws_exists else dict(total=0, passed=0, failed_assert=0, errored=0, timed_out=False, parse_err="")
        ref = run_suite(ws, ref_ws) if (ws_exists and (own["total"] > 0 or own["timed_out"] or n_tf > 0)) else dict(total=0, passed=0, failed_assert=0, errored=0, timed_out=False, parse_err="")
        return dict(
            job=r["job"],
            trial=r["trial"],
            model=r["model"],
            scaffold=r["scaffold"],
            strategy=r["strategy"],
            chain=chain,
            step=step,
            all_pass=r["all_pass"] == "True",
            step_pass=step_pass,
            workspace_lost=r["workspace_lost"] == "True",
            missed=float(r["missed"]) if r["missed"] else None,
            mutant_kill=float(r["tests"]) if r["tests"] else None,
            **classify(own, ref, ws_exists, n_tf),
        )

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        return list(pool.map(_one, prows))


def audit_e54(jobs: Path, max_workers: int = 2) -> list[dict]:
    sel_path = ROOT / "analysis/prg-audit-sampling/selection.json"
    entries = json.loads(sel_path.read_text())
    ref_ws = REF_ROOT / "txnledger/audit"
    assert ref_ws.is_dir(), f"Missing reference workspace: {ref_ws}"

    items = []
    for entry in entries:
        for idx, att in enumerate(entry["attempts"]):
            items.append((entry["block"], entry["arm"], entry["job"], entry["selected"] == att["trial"], idx, att))

    def _one(item) -> dict:
        block, arm, job, is_selected, idx, att = item
        trial = att["trial"]
        ws = jobs / job / trial / "steps/audit/artifacts/workspace"
        rf = jobs / job / trial / "steps/audit/verifier/reward.json"
        step_pass = int(float(json.loads(rf.read_text()).get("reward", 0)) >= 1) if rf.is_file() else None
        ws_exists = ws.is_dir()
        n_tf = count_test_files(ws) if ws_exists else 0
        own = run_suite(ws, ws) if ws_exists else dict(total=0, passed=0, failed_assert=0, errored=0, timed_out=False, parse_err="")
        ref = run_suite(ws, ref_ws) if (ws_exists and (own["total"] > 0 or own["timed_out"] or n_tf > 0)) else dict(total=0, passed=0, failed_assert=0, errored=0, timed_out=False, parse_err="")
        return dict(
            block=block,
            arm=arm,
            job=job,
            trial=trial,
            attempt_idx=idx,
            is_selected=is_selected,
            ending=att["ending"],
            step_pass=step_pass,
            **classify(own, ref, ws_exists, n_tf),
        )

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        return list(pool.map(_one, items))


def _pct(num: int, den: int) -> str:
    return f"{num}/{den} ({100.0 * num / den:.1f}%)" if den else "0/0 (–)"


def _fmt_mean(vals: list[float]) -> str:
    return f"{st.mean(vals):.3f}" if vals else "–"


def summarize_rows(rows: list[dict], label: str) -> str:
    valid = [r for r in rows if r["ws_exists"]]
    with_t = [r for r in valid if r["has_tests"]]
    self_p = [r for r in with_t if r["self_passing"]]
    incompat = [r for r in with_t if r["ref_incompatible_any"]]
    assert_f = [r for r in with_t if r["ref_has_assert_fail"]]
    api_e = [r for r in with_t if r["ref_has_api_err"]]
    tmo = [r for r in with_t if r["ref_timed_out"]]
    rates = [r["ref_incompat_rate"] for r in with_t if r["ref_incompat_rate"] is not None]
    arates = [r["ref_assert_rate"] for r in with_t if r["ref_assert_rate"] is not None]
    erates = [r["ref_err_rate"] for r in with_t if r["ref_err_rate"] is not None]
    med_own = f"{st.median([r['own_total'] for r in with_t]):.0f}" if with_t else "–"
    return (
        f"| {label} | {len(valid)} | {_pct(len(with_t), len(valid))} | {med_own} | "
        f"{_pct(len(self_p), len(with_t))} | {_pct(len(incompat), len(with_t))} | "
        f"{_pct(len(assert_f), len(with_t))} | {_pct(len(api_e), len(with_t))} | "
        f"{_pct(len(tmo), len(with_t))} | {_fmt_mean(rates)} | {_fmt_mean(arates)} | {_fmt_mean(erates)} |"
    )


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)


def build_report(e44: list[dict], e54: list[dict]) -> str:
    hdr = (
        "| Cohort | Workspaces | Has tests | Med own tests | Self-passing | Ref-incompat (any) | "
        "Assert fail (bug/spec) | API/setup err | Timeout | Mean incompat rate | Mean assert rate | Mean err rate |"
    )
    sep = "|---|---:|---|---:|---|---|---|---|---|---:|---:|---:|"

    lines = [
        "# Q6 Offline Reference-Incompatible Test Audit (E44 & E54)",
        "",
        "Pure zero-shim `pytest` execution (`PYTHONHASHSEED=0`, `timeout=20s`) of every agent-written test suite",
        "against its own workspace and against the canonical reference implementation (`build/seeded/reference/<chain>/<step>`).",
        "Separates **assertion failures** (`<failure>`, bug-enforcing or spec-misreading tests on the public API) from",
        "**API/setup errors** (`<error>` or `own_total > 0` with `ref_total == 0`, private-API coupling / internal imports).",
        "",
        "## 1. E44 (`tsubame-matrix-quote`, 320 chains at `PROBED[chain]`)",
        "",
        "### Overall, by Model, and by Scaffold",
        "",
        hdr,
        sep,
        summarize_rows(e44, "ALL E44"),
    ]
    models = sorted({r["model"] for r in e44})
    scaffolds = sorted({r["scaffold"] for r in e44})
    strategies = ["vanilla", "plan-first", "tdd", "maintainer"]
    chains = sorted({r["chain"] for r in e44})

    for m in models:
        lines.append(summarize_rows([r for r in e44 if r["model"] == m], f"Model: `{m}`"))
    for sc in scaffolds:
        lines.append(summarize_rows([r for r in e44 if r["scaffold"] == sc], f"Scaffold: `{sc}`"))

    lines.extend(["", "### By Strategy (pooled and within Model)", "", hdr, sep])
    for strat in strategies:
        lines.append(summarize_rows([r for r in e44 if r["strategy"] == strat], f"Strategy: `{strat}`"))
    for m in models:
        for strat in strategies:
            lines.append(summarize_rows([r for r in e44 if r["model"] == m and r["strategy"] == strat], f"`{m}` × `{strat}`"))

    lines.extend(["", "### By Chain and by Hidden-Suite Outcome (`step_pass`)", "", hdr, sep])
    for ch in chains:
        lines.append(summarize_rows([r for r in e44 if r["chain"] == ch], f"Chain: `{ch}` ({PROBED[ch]})"))
    lines.append(summarize_rows([r for r in e44 if r["step_pass"] == 1], "E44 `step_pass == 1`"))
    lines.append(summarize_rows([r for r in e44 if r["step_pass"] == 0], "E44 `step_pass == 0`"))
    lines.append(summarize_rows([r for r in e44 if r["strategy"] == "tdd" and r["step_pass"] == 1], "E44 TDD `step_pass == 1`"))
    lines.append(summarize_rows([r for r in e44 if r["strategy"] == "tdd" and r["step_pass"] == 0], "E44 TDD `step_pass == 0`"))
    lines.append(summarize_rows([r for r in e44 if r["model"] == "qwen3.8-27b-fp8-rmed" and r["strategy"] == "tdd" and r["step_pass"] == 1], "27B TDD `step_pass == 1`"))
    lines.append(summarize_rows([r for r in e44 if r["model"] == "qwen3.8-27b-fp8-rmed" and r["strategy"] == "tdd" and r["step_pass"] == 0], "27B TDD `step_pass == 0`"))

    lines.extend([
        "",
        "## 2. E54 (`prg-audit-sampling`, 320 Terminus-2 attempts on `txnledger/audit`)",
        "",
        "Note: the inherited `txnledger/audit` brownfield workspace includes 1 baseline test (`tests/test_models.py`, 1 test).",
        "Rows below also break out suites where the agent wrote `>1` test (`own_total > 1`).",
        "",
        hdr,
        sep,
        summarize_rows(e54, "ALL E54"),
        summarize_rows([r for r in e54 if r["arm"] == "tdd"], "E54 `tdd` (all 160)"),
        summarize_rows([r for r in e54 if r["arm"] == "vanilla"], "E54 `vanilla` (all 160)"),
        summarize_rows([r for r in e54 if r["arm"] == "tdd" and r["step_pass"] == 1], "E54 `tdd` passing (`step_pass == 1`)"),
        summarize_rows([r for r in e54 if r["arm"] == "tdd" and r["step_pass"] == 0], "E54 `tdd` failing (`step_pass == 0`)"),
        summarize_rows([r for r in e54 if r["arm"] == "vanilla" and r["step_pass"] == 1], "E54 `vanilla` passing (`step_pass == 1`)"),
        summarize_rows([r for r in e54 if r["arm"] == "vanilla" and r["step_pass"] == 0], "E54 `vanilla` failing (`step_pass == 0`)"),
        summarize_rows([r for r in e54 if r["arm"] == "tdd" and r["own_total"] > 1], "E54 `tdd` (`own_total > 1`)"),
        summarize_rows([r for r in e54 if r["arm"] == "vanilla" and r["own_total"] > 1], "E54 `vanilla` (`own_total > 1`)"),
        summarize_rows([r for r in e54 if r["arm"] == "tdd" and r["own_total"] > 1 and r["step_pass"] == 1], "E54 `tdd` (`own_total > 1`, passing)"),
        summarize_rows([r for r in e54 if r["arm"] == "tdd" and r["own_total"] > 1 and r["step_pass"] == 0], "E54 `tdd` (`own_total > 1`, failing)"),
        "",
        "### Failure-mode distribution (exact category counts)",
        "",
        "| Cohort | no_tests | ref_compatible | assert_fail_only | api_coupling_only | both_assert_and_api | timeout | missing_ws |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ])

    cats = ["no_tests", "ref_compatible", "assert_fail_only", "api_coupling_only", "both_assert_and_api", "timeout", "missing_ws"]
    for label, subset in [
        ("E44 ALL", e44),
        ("E44 27B", [r for r in e44 if r["model"] == "qwen3.8-27b-fp8-rmed"]),
        ("E44 35B-A3B", [r for r in e44 if r["model"] == "qwen3.6-35b-a3b-tp1"]),
        ("E44 TDD", [r for r in e44 if r["strategy"] == "tdd"]),
        ("E44 Vanilla", [r for r in e44 if r["strategy"] == "vanilla"]),
        ("E54 TDD passing", [r for r in e54 if r["arm"] == "tdd" and r["step_pass"] == 1]),
        ("E54 TDD failing", [r for r in e54 if r["arm"] == "tdd" and r["step_pass"] == 0]),
        ("E54 Vanilla all", [r for r in e54 if r["arm"] == "vanilla"]),
    ]:
        counts = [sum(r["ref_category"] == c for r in subset) for c in cats]
        lines.append(f"| {label} | " + " | ".join(str(x) for x in counts) + " |")

    return "\n".join(lines) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--jobs", type=Path, default=ROOT / "jobs")
    ap.add_argument("--out", type=Path, default=ROOT / "analysis/q6-test-validity")
    ap.add_argument("--max-workers", type=int, default=2)
    args = ap.parse_args()

    print(f"Auditing E44 (max_workers={args.max_workers})...", flush=True)
    e44 = audit_e44(args.jobs, max_workers=args.max_workers)
    write_csv(args.out / "e44_tests.csv", e44)
    print(f"E44 done: {len(e44)} rows -> {args.out / 'e44_tests.csv'}", flush=True)

    print(f"Auditing E54 (max_workers={args.max_workers})...", flush=True)
    e54 = audit_e54(args.jobs, max_workers=args.max_workers)
    write_csv(args.out / "e54_tests.csv", e54)
    print(f"E54 done: {len(e54)} rows -> {args.out / 'e54_tests.csv'}", flush=True)

    report = build_report(e44, e54)
    (args.out / "report.md").write_text(report)
    print(f"Report written -> {args.out / 'report.md'}", flush=True)


if __name__ == "__main__":
    main()
