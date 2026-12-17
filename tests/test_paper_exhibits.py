"""Checks for paper tables that also run without the ignored analysis directory."""
import csv
import json

import pytest
from scripts import build_paper_exhibits as exhibits


def test_q2_constant_deletions_can_yield_perfectly_repeatable_ratios():
    assert exhibits._q2_icc([[1, 1], [1, 1], [1, 1]]) == "--"
    assert exhibits._q2_icc([[1, 1], [0.5, 0.5], [0.25, 0.25]]) == "$+1.00$"
    assert exhibits._q2_icc([[0, 1], [1, 0], [0, 1]]) == "$-1.00$"


def test_q2_archive_when_available():
    analysis = exhibits.ROOT / "analysis"
    if not (analysis / "q2-validity-audit/summary.json").exists():
        pytest.skip("Historical Q2 inputs are local artifacts")
    table = exhibits.build_tab_q2_repeatability(analysis)
    assert table.count(" & -- & $+1.00$") == 2
    assert "E25 & txnledger & 9B, mini & 20 & 44 & $-0.16$ & $+0.28$ & $+0.28$" in table
    assert "E26 & txnledger & 27B, mini & 31 & 62 & $-0.15$ & $+0.85$ & $+0.82$" in table
    assert "E16 & gridcalc & 27B, mini & 6 & 12 & $-0.25$" in table
    assert "E16 & gridcalc & 27B, Terminus-2 & 7 & 14 & $+0.37$" in table


def test_e51_binary_outcomes_and_report_consistency():
    rows = [
        dict(chain="jpatch", code="base", tests="s", regression="0.0", tests_new="0"),
        dict(chain="jpatch", code="base", tests="n", regression="1.0", tests_new="0"),
        dict(chain="ledger", code="lat", tests="s", survives="1.0", tests_new="0.5"),
        dict(chain="ledger", code="lat", tests="n", survives="0.0", tests_new="0"),
        dict(chain="ledger", code="dup", tests="n", rewrite="0.5"),
        dict(chain="ledger", code="pad", tests="n", rewrite="0.25"),
    ]
    report = """
| 1. regression | s: 0.0000 (1) | n: 1.0000 (1) | -1.0000 | 0.50 | 0.80 |
| 2. survival | s: 1.0000 (1) | n: 0.0000 (1) | +1.0000 | 0.25 | 0.60 |
| 3. detection | s: 0.2500 (2) | n: 0.0000 (2) | +0.2500 | 0.25 | 0.60 |
| 4. rewrite | dup: 0.5000 (1) | pad: 0.2500 (1) | +0.2500 | 0.50 | 0.80 |
"""
    lines = exhibits._e51_rows(rows, report)
    assert r"1/1 (100.0\%) & 0/1 (0.0\%) & $+1.0000$ & 0.6000" in lines[1]
    rows[2]["survives"] = "0.0"
    with pytest.raises(ValueError, match="survives"):
        exhibits._e51_rows(rows, report)


@pytest.mark.parametrize("value", ["", "nan", "-1", "0.2", "unobserved"])
def test_unknown_indicator_is_never_a_negative_outcome(value):
    with pytest.raises(ValueError):
        exhibits._indicator(value)


def test_available_scores_include_zero_and_exclude_other_prompts():
    rows = [
        {"strategy": arm, "tests": score}
        for arm, score in [
            ("tdd", "1"), ("tdd", "0"), ("tdd", ""), ("vanilla", "0.25"), ("maintainer", "1"),
        ]
    ]
    assert exhibits._arm_difference(rows, "tests") == (0.25, 3)
    with pytest.raises(ValueError, match="Missing arm"):
        exhibits._arm_difference(rows[:3], "tests")


def test_e57_matches_registered_estimates_with_incomplete_cells():
    rows = [
        dict(strategy=arm, chain="example", step=step, suite=suite, model=m, scaffold=sc,
             tests="0.5" if arm == "tdd" else "0",
             missed="1" if m == 0 and arm == "vanilla" else "0")
        for suite, step in [("greenfield", "a"), ("brownfield", "b"), ("brownfield", "c")]
        for m in range(3)
        for sc in range(2)
        for arm in ("tdd", "vanilla")
        for _ in range(8)
    ]
    rows[-1]["missed"] = ""
    summary = {
        "integrity": {"v2_trials": len(rows)},
        "statements": [
            {"id": "V1", "exact": {"stat": 0.5, "n": len(rows)}},
            {"id": "V8", "exact": {"estimate": -1 / 3, "n": 191}},
        ],
    }
    table = exhibits.build_e57_tasks(rows, summary)
    assert r"Brownfield mean} & 192 & $+50.00$ & 191 & $-33.33$" in table
    rows[-1]["missed"] = "0"
    with pytest.raises(ValueError, match="V8"):
        exhibits.build_e57_tasks(rows, summary)


def test_current_paper_inputs_when_available():
    analysis = exhibits.ROOT / "analysis"
    if not all((analysis / path).exists() for path in (
        "prg-q3/report.csv", "prg-q3/report.md", "prg-organic-amortization/blocks.csv",
        "prg-organic-amortization/summary.json", "tsubame-v2/profile.csv", "tsubame-v2/summary.json",
    )):
        pytest.skip("Full analysis inputs are local artifacts")
    handoffs = exhibits.build_tab_e51_handoff()
    assert r"35/48 (72.9\%) & 30/48 (62.5\%) & $+0.1042$" in handoffs
    assert r"1/48 (2.1\%) & 10/48 (20.8\%) & $-0.1875$" in handoffs
    with (analysis / "tsubame-v2/profile.csv").open() as f:
        rows = list(csv.DictReader(f))
    summary = json.loads((analysis / "tsubame-v2/summary.json").read_text())
    tasks = exhibits.build_e57_tasks(rows, summary)
    bounds = exhibits.build_e57_bounds(analysis / "tsubame-v2/profile.csv", summary)
    assert "$+11.97$ to $+12.35$" in bounds
    assert "$-2.43$ to $-2.08$" in bounds
    assert "$-1.10$ to $-0.75$" in bounds
    assert r"Greenfield mean} & 479 & $+22.48$" in tasks
    assert r"Brownfield mean} & 575 & $+3.54$ & 575 & $-1.09$" in tasks
