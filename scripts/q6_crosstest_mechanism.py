"""Mechanistic Cross-Test Disagreement Audit (<failure> Assertions vs <error> Private-API Coupling).

Strictly descriptive mechanistic diagnosis across:
  1. E54 brownfield pairs (`prg-audit-sampling`, 80 blocks x 2 arms = 160 pairs on `txnledger/audit`),
  2. E44 greenfield chain pairs (`tsubame-matrix-quote`, 320 chains -> 160 consecutive pairs at `PROBED[chain]`).

Does NOT alter any pre-registered confirmatory selector (`crosstest_sampling_readout.py` or `v2_profile.py`).
Strictly OOM-safe (`max_workers=2`, `timeout=20`, `PYTHONHASHSEED=0`).

Outputs:
  - analysis/q6-test-validity/crosstest_pairs.csv
  - analysis/q6-test-validity/crosstest_mechanism.json
  - analysis/q6-test-validity/crosstest_mechanism.md
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

from yuka.analysis.loader import StepRecord
from yuka.analysis.report import step_ending

PROBED = {
    "ratelimit": "hardening",
    "txnledger": "persistence",
    "jpatch": "sequences",
    "gridcalc": "restructure",
    "cronspec": "zones",
}

IGNORE_CODE = shutil.ignore_patterns(".git", "tests", "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache")
IGNORE_TESTS = shutil.ignore_patterns("__pycache__", ".pytest_cache")

RE_IMPORT_ERR = re.compile(r"\b(ModuleNotFoundError|ImportError)\b")
RE_ATTR_ERR = re.compile(r"\bAttributeError\b")
RE_TYPE_ERR = re.compile(r"\bTypeError\b")


def classify_error_text(text: str) -> str:
    if RE_IMPORT_ERR.search(text):
        return "import_error"
    if RE_ATTR_ERR.search(text):
        return "attr_error"
    if RE_TYPE_ERR.search(text):
        return "sig_type_error"
    return "other_error"


def run_detailed_crosstest(test_ws: Path, code_ws: Path, timeout: int = 20) -> dict[str, Any]:
    """Run test_ws/tests against code_ws via zero-shim pytest and decompose <failure> vs <error>."""
    empty = dict(
        total=0,
        passed=0,
        failed_assert=0,
        errored=0,
        import_error=0,
        attr_error=0,
        sig_type_error=0,
        other_error=0,
        timed_out=False,
    )
    tdir = test_ws / "tests"
    if not tdir.is_dir() or not code_ws.is_dir():
        return empty
    if not any(p.is_file() for p in tdir.rglob("*.py")):
        return empty

    with tempfile.TemporaryDirectory() as tmp:
        work = Path(tmp) / "work"
        shutil.copytree(code_ws, work, ignore=IGNORE_CODE)
        shutil.copytree(tdir, work / "tests", ignore=IGNORE_TESTS)
        try:
            proc = subprocess.run(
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
            return {**empty, "timed_out": True}
        except Exception:  # noqa: BLE001
            return empty

        xml_path = work / "out.xml"
        if not xml_path.is_file():
            return empty
        try:
            root = ET.parse(xml_path).getroot()
        except Exception:  # noqa: BLE001
            return empty

        total = passed = failed_assert = errored = 0
        err_causes: Counter[str] = Counter()
        for case in root.iter("testcase"):
            if any(c.tag == "skipped" for c in case):
                continue
            total += 1
            err_nodes = [c for c in case if c.tag == "error"]
            fail_nodes = [c for c in case if c.tag == "failure"]
            if err_nodes:
                errored += 1
                msg = " ".join(
                    f"{n.attrib.get('type', '')} {n.attrib.get('message', '')} {(n.text or '')[:400]}"
                    for n in err_nodes
                )
                err_causes[classify_error_text(msg)] += 1
            elif fail_nodes:
                # Note: pytest marks runtime ImportError/AttributeError inside test body as <failure>;
                # keep JUnit <failure> strictly as failed_assert, and record whether body was an API error separately.
                failed_assert += 1
            else:
                passed += 1

        if total == 0 and (proc.returncode != 0):
            # Complete collection crash without JUnit testcase nodes
            cause = classify_error_text((proc.stdout or "") + "\n" + (proc.stderr or ""))
            err_causes[cause] += 1

        return dict(
            total=total,
            passed=passed,
            failed_assert=failed_assert,
            errored=errored,
            import_error=err_causes["import_error"],
            attr_error=err_causes["attr_error"],
            sig_type_error=err_causes["sig_type_error"],
            other_error=err_causes["other_error"],
            timed_out=False,
        )


def _zero_shim_rate(res: dict[str, Any], valid_suite: bool) -> float | None:
    if not valid_suite or res["timed_out"] or res["total"] <= 0:
        return None
    return res["passed"] / res["total"]


def _assert_only_rate(res: dict[str, Any], valid_suite: bool) -> float | None:
    if not valid_suite or res["timed_out"]:
        return None
    denom = res["passed"] + res["failed_assert"]
    if denom <= 0:
        return None
    return res["passed"] / denom


def _evaluate_pair(pair: dict[str, Any]) -> dict[str, Any]:
    """Evaluate a pre-ordered pair (a = static-selected, b = static-runner-up)."""
    wa, wb = Path(pair["a_ws"]), Path(pair["b_ws"])
    aa = run_detailed_crosstest(wa, wa)
    bb = run_detailed_crosstest(wb, wb)
    a_valid = aa["total"] > 1 and aa["passed"] == aa["total"] and not aa["timed_out"]
    b_valid = bb["total"] > 1 and bb["passed"] == bb["total"] and not bb["timed_out"]

    ba = run_detailed_crosstest(wb, wa) if b_valid else dict(
        total=0, passed=0, failed_assert=0, errored=0,
        import_error=0, attr_error=0, sig_type_error=0, other_error=0, timed_out=False,
    )
    ab = run_detailed_crosstest(wa, wb) if a_valid else dict(
        total=0, passed=0, failed_assert=0, errored=0,
        import_error=0, attr_error=0, sig_type_error=0, other_error=0, timed_out=False,
    )

    both_ok = bool(pair["a_finished"] and pair["b_finished"] and pair["a_has_code"] and pair["b_has_code"])
    a_zs, b_zs = _zero_shim_rate(ba, b_valid), _zero_shim_rate(ab, a_valid)
    a_ao, b_ao = _assert_only_rate(ba, b_valid), _assert_only_rate(ab, a_valid)

    # Static selector always picks 'a' (pre-sorted by static_rank)
    static_pick = "a"

    if both_ok and a_zs is not None and b_zs is not None and abs(a_zs - b_zs) > 1e-9:
        zs_pick = "a" if a_zs > b_zs else "b"
        zs_fired = True
    else:
        zs_pick = static_pick
        zs_fired = False

    if both_ok and a_ao is not None and b_ao is not None and abs(a_ao - b_ao) > 1e-9:
        ao_pick = "a" if a_ao > b_ao else "b"
        ao_fired = True
    else:
        ao_pick = static_pick
        ao_fired = False

    ap, bp = pair["a_pass"], pair["b_pass"]
    is_split = (ap is not None and bp is not None and ap != bp)
    pass_side = ("a" if ap == 1 else "b") if is_split else ""

    # Directional catch / false-alarm decomposition on split pairs
    # pass_tests_on_fail = passing sibling's tests run on failing sibling's code
    # fail_tests_on_pass = failing sibling's tests run on passing sibling's code
    catch_assert = catch_err = false_assert = false_err = False
    if is_split and a_valid and b_valid:
        if pass_side == "a":
            p_on_f, f_on_p = ab, ba
        else:
            p_on_f, f_on_p = ba, ab
        catch_assert = p_on_f["failed_assert"] > 0
        catch_err = p_on_f["errored"] > 0 or (p_on_f["total"] == 0 and not p_on_f["timed_out"])
        false_assert = f_on_p["failed_assert"] > 0
        false_err = f_on_p["errored"] > 0 or (f_on_p["total"] == 0 and not f_on_p["timed_out"])

    return dict(
        cohort=pair["cohort"],
        dataset=pair["dataset"],
        group=pair["group"],
        pair_id=pair["pair_id"],
        a_trial=pair["a_trial"],
        b_trial=pair["b_trial"],
        a_pass=ap,
        b_pass=bp,
        oracle2=int(ap == 1 or bp == 1) if (ap is not None and bp is not None) else None,
        is_split=is_split,
        both_finished=both_ok,
        a_valid_suite=a_valid,
        b_valid_suite=b_valid,
        both_valid_suites=a_valid and b_valid,
        aa_total=aa["total"],
        bb_total=bb["total"],
        ba_total=ba["total"],
        ba_passed=ba["passed"],
        ba_failed_assert=ba["failed_assert"],
        ba_errored=ba["errored"],
        ba_import_err=ba["import_error"],
        ba_attr_err=ba["attr_error"],
        ba_type_err=ba["sig_type_error"],
        ba_other_err=ba["other_error"],
        ab_total=ab["total"],
        ab_passed=ab["passed"],
        ab_failed_assert=ab["failed_assert"],
        ab_errored=ab["errored"],
        ab_import_err=ab["import_error"],
        ab_attr_err=ab["attr_error"],
        ab_type_err=ab["sig_type_error"],
        ab_other_err=ab["other_error"],
        a_zs=a_zs,
        b_zs=b_zs,
        a_ao=a_ao,
        b_ao=b_ao,
        static_pass=ap if static_pick == "a" else bp,
        zs_fired=zs_fired,
        zs_pass=ap if zs_pick == "a" else bp,
        ao_fired=ao_fired,
        ao_pass=ap if ao_pick == "a" else bp,
        catch_assert=catch_assert,
        catch_err=catch_err,
        false_assert=false_assert,
        false_err=false_err,
    )


def build_e54_pairs(jobs: Path) -> list[dict[str, Any]]:
    entries = json.loads((ROOT / "analysis/prg-audit-sampling/selection.json").read_text())
    pairs: list[dict[str, Any]] = []
    for entry in entries:
        atts = entry["attempts"]
        a, b = atts[0], atts[1]
        assert entry["selected"] == a["trial"]
        job = entry["job"]
        def _pass(t: str) -> int | None:
            rf = jobs / job / t / "steps/audit/verifier/reward.json"
            return int(float(json.loads(rf.read_text()).get("reward", 0)) >= 1) if rf.is_file() else None
        pairs.append(dict(
            cohort=f"E54 {entry['arm']}",
            dataset="E54",
            group=entry["arm"],
            pair_id=f"b{int(entry['block']):03d}_{entry['arm']}",
            a_trial=a["trial"],
            b_trial=b["trial"],
            a_ws=str(jobs / job / a["trial"] / "steps/audit/artifacts/workspace"),
            b_ws=str(jobs / job / b["trial"] / "steps/audit/artifacts/workspace"),
            a_finished=a["ending"] == "finished",
            b_finished=b["ending"] == "finished",
            a_has_code=bool(a["has_code"]),
            b_has_code=bool(b["has_code"]),
            a_pass=_pass(a["trial"]),
            b_pass=_pass(b["trial"]),
        ))
    return pairs


def _e44_static_key(r: dict[str, Any]) -> tuple:
    return (
        not r["finished"],
        not r["has_code"],
        r["lint"] if r["lint"] is not None else math.inf,
        r["dup"] if r["dup"] is not None else math.inf,
        r["started"],
        r["trial"],
    )


def build_e44_pairs(jobs: Path) -> list[dict[str, Any]]:
    with (ROOT / "analysis/tsubame-matrix-quote/profile.csv").open() as f:
        prows = list(csv.DictReader(f))

    by_cell: dict[tuple[str, str, str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in prows:
        chain = r["chain"]
        step = PROBED[chain]
        tdir = jobs / r["job"] / r["trial"]
        res_file = tdir / "result.json"
        started = ""
        ending = "finished"
        if res_file.is_file():
            data = json.loads(res_file.read_text())
            started = data.get("started_at") or ""
            sres = next((s for s in data.get("step_results") or [] if s["step_name"] == step), {})
            folder = tdir / "steps" / step
            exit_status = StepRecord(name=step, index=0, agent_dir=folder / "agent").agent_exit()
            ending = step_ending({
                "agent_exit": exit_status,
                "exception": (sres.get("exception_info") or {}).get("exception_type"),
            }) if sres else "no step"
        rf = tdir / "steps" / step / "verifier/reward.json"
        step_pass = int(float(json.loads(rf.read_text()).get("reward", 0)) >= 1) if rf.is_file() else None
        sloc = float(r["sloc"]) if r["sloc"] else 0.0
        lint = float(r["ruff_violations"]) if r["ruff_violations"] else None
        dup = float(r["duplication_ratio"]) if r["duplication_ratio"] else None
        by_cell[(r["model"], r["scaffold"], r["strategy"], chain)].append(dict(
            model=r["model"],
            scaffold=r["scaffold"],
            strategy=r["strategy"],
            chain=chain,
            trial=r["trial"],
            started=started,
            finished=ending == "finished",
            has_code=sloc > 0 and r["workspace_lost"] != "True",
            lint=lint,
            dup=dup,
            step_pass=step_pass,
            ws=str(tdir / "steps" / step / "artifacts/workspace"),
        ))

    pairs: list[dict[str, Any]] = []
    for (m, sc, st_, ch), items in sorted(by_cell.items()):
        items.sort(key=lambda x: (x["started"], x["trial"]))
        m_short = "27B" if "27b" in m else "35B-A3B"
        cohort = f"E44 {m_short} {st_}" if st_ == "tdd" else f"E44 {m_short} non-tdd"
        for pidx in range(0, len(items) - 1, 2):
            ordered = sorted([items[pidx], items[pidx + 1]], key=_e44_static_key)
            a, b = ordered[0], ordered[1]
            pairs.append(dict(
                cohort=cohort,
                dataset="E44",
                group=f"{m_short}|{st_}",
                pair_id=f"{m_short}_{sc}_{st_}_{ch}_p{pidx // 2 + 1}",
                a_trial=a["trial"],
                b_trial=b["trial"],
                a_ws=a["ws"],
                b_ws=b["ws"],
                a_finished=a["finished"],
                b_finished=b["finished"],
                a_has_code=a["has_code"],
                b_has_code=b["has_code"],
                a_pass=a["step_pass"],
                b_pass=b["step_pass"],
            ))
    return pairs


def summarize_cohort(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    valid_out = [r for r in rows if r["a_pass"] is not None and r["b_pass"] is not None]
    splits = [r for r in valid_out if r["is_split"]]
    splits_both_valid = [r for r in splits if r["both_valid_suites"]]
    zs_splits = [r for r in splits if r["zs_fired"]]
    ao_splits = [r for r in splits if r["ao_fired"]]
    err_counts = dict(
        import_error=sum(int(r["ba_import_err"]) + int(r["ab_import_err"]) for r in rows),
        attr_error=sum(int(r["ba_attr_err"]) + int(r["ab_attr_err"]) for r in rows),
        sig_type_error=sum(int(r["ba_type_err"]) + int(r["ab_type_err"]) for r in rows),
        other_error=sum(int(r["ba_other_err"]) + int(r["ab_other_err"]) for r in rows),
        total_errored_cases=sum(int(r["ba_errored"]) + int(r["ab_errored"]) for r in rows),
        total_failed_assert_cases=sum(int(r["ba_failed_assert"]) + int(r["ab_failed_assert"]) for r in rows),
    )
    return dict(
        n_pairs=n,
        oracle2=sum(1 for r in valid_out if r["oracle2"] == 1),
        n_splits=len(splits),
        n_both_valid_suites=sum(1 for r in rows if r["both_valid_suites"]),
        n_splits_both_valid=len(splits_both_valid),
        static_pass=sum(1 for r in valid_out if r["static_pass"] == 1),
        static_split_acc=sum(1 for r in splits if r["static_pass"] == 1),
        zs_fired_all=sum(1 for r in rows if r["zs_fired"]),
        zs_fired_splits=len(zs_splits),
        zs_split_wins=sum(1 for r in zs_splits if r["zs_pass"] == 1),
        zs_pass=sum(1 for r in valid_out if r["zs_pass"] == 1),
        ao_fired_all=sum(1 for r in rows if r["ao_fired"]),
        ao_fired_splits=len(ao_splits),
        ao_split_wins=sum(1 for r in ao_splits if r["ao_pass"] == 1),
        ao_pass=sum(1 for r in valid_out if r["ao_pass"] == 1),
        catch_assert=sum(1 for r in splits_both_valid if r["catch_assert"]),
        catch_err=sum(1 for r in splits_both_valid if r["catch_err"]),
        false_assert=sum(1 for r in splits_both_valid if r["false_assert"]),
        false_err=sum(1 for r in splits_both_valid if r["false_err"]),
        err_counts=err_counts,
    )


def _pct(num: int, den: int) -> str:
    return f"{num}/{den} ({100.0 * num / den:.1f}%)" if den else "0/0 (–)"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jobs", type=Path, default=ROOT / "jobs")
    ap.add_argument("--out", type=Path, default=ROOT / "analysis/q6-test-validity")
    ap.add_argument("--max-workers", type=int, default=2)
    args = ap.parse_args()

    todo = build_e54_pairs(args.jobs) + build_e44_pairs(args.jobs)
    with ThreadPoolExecutor(max_workers=args.max_workers) as pool:
        results = list(pool.map(_evaluate_pair, todo))

    args.out.mkdir(parents=True, exist_ok=True)
    with (args.out / "crosstest_pairs.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(results[0].keys()))
        w.writeheader()
        w.writerows(results)

    cohorts = ["E54 tdd", "E54 vanilla", "E44 27B tdd", "E44 27B non-tdd", "E44 35B-A3B tdd", "E44 35B-A3B non-tdd"]
    summary = {c: summarize_cohort([r for r in results if r["cohort"] == c]) for c in cohorts}
    (args.out / "crosstest_mechanism.json").write_text(json.dumps(summary, indent=2) + "\n")

    lines = [
        "# Mechanistic Cross-Test Disagreement Audit (`<failure>` Assertions vs `<error>` Private-API Coupling)",
        "",
        "Strictly descriptive diagnosis across E54 brownfield pairs (`80` blocks × `2` arms, `txnledger/audit`)",
        "and E44 greenfield chain pairs (`320` chains → `160` consecutive pairs at `PROBED[chain]`).",
        "Does not alter any pre-registered selector (`scripts/crosstest_sampling_readout.py`, `scripts/v2_profile.py`).",
        "",
        "## 1. Selection Performance: Static Blind vs Zero-Shim Cross-Test vs Assertion-Only (`<failure>`-only)",
        "",
        "| Cohort | Pairs | Oracle@2 | Splits | Both valid suites | Static pass (split acc) | Zero-shim pass (fired split acc) | Assert-only pass (fired split acc) |",
        "|---|---:|---|---:|---|---|---|---|",
    ]
    for c in cohorts:
        s = summary[c]
        n = s["n_pairs"]
        lines.append(
            f"| {c} | {n} | {_pct(s['oracle2'], n)} | {s['n_splits']} | {_pct(s['n_both_valid_suites'], n)} | "
            f"{_pct(s['static_pass'], n)} ({_pct(s['static_split_acc'], s['n_splits'])}) | "
            f"{_pct(s['zs_pass'], n)} ({_pct(s['zs_split_wins'], s['zs_fired_splits'])}) | "
            f"{_pct(s['ao_pass'], n)} ({_pct(s['ao_split_wins'], s['ao_fired_splits'])}) |"
        )

    lines.extend([
        "",
        "## 2. Split-Pair Mechanism: Behavioral Catches (`<failure>`) vs Private-API Coupling (`<error>`)",
        "",
        "On split pairs where both siblings have valid self-passing suites (`own_total > 1`),",
        "`Pass→Fail` runs the passing sibling's tests on the failing sibling's code (catches);",
        "`Fail→Pass` runs the failing sibling's tests on the passing sibling's code (false alarms).",
        "",
        "| Cohort | Valid splits | Pass→Fail `<failure>` catch | Pass→Fail `<error>` mismatch | Fail→Pass `<failure>` false alarm | Fail→Pass `<error>` private-API false alarm |",
        "|---|---:|---|---|---|---|",
    ])
    for c in cohorts:
        s = summary[c]
        k = s["n_splits_both_valid"]
        lines.append(
            f"| {c} | {k} | {_pct(s['catch_assert'], k)} | {_pct(s['catch_err'], k)} | "
            f"{_pct(s['false_assert'], k)} | {_pct(s['false_err'], k)} |"
        )

    lines.extend([
        "",
        "## 3. Cross-Test JUnit `<error>` Cause Taxonomy (all sibling cross-runs)",
        "",
        "| Cohort | `<failure>` cases | `<error>` cases | `ImportError`/`ModuleNotFound` | `AttributeError` | `TypeError` | Other `<error>` |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ])
    for c in cohorts:
        ec = summary[c]["err_counts"]
        lines.append(
            f"| {c} | {ec['total_failed_assert_cases']} | {ec['total_errored_cases']} | "
            f"{ec['import_error']} | {ec['attr_error']} | {ec['sig_type_error']} | {ec['other_error']} |"
        )

    (args.out / "crosstest_mechanism.md").write_text("\n".join(lines) + "\n")
    for c in ("E54 tdd", "E54 vanilla", "E44 27B tdd"):
        s = summary[c]
        print(f"{c}: static={s['static_pass']}/{s['n_pairs']} zs={s['zs_pass']}/{s['n_pairs']} (splits {s['zs_split_wins']}/{s['zs_fired_splits']}) ao={s['ao_pass']}/{s['n_pairs']} (splits {s['ao_split_wins']}/{s['ao_fired_splits']})")
    print(f"Wrote {args.out / 'crosstest_mechanism.md'}")


if __name__ == "__main__":
    main()
