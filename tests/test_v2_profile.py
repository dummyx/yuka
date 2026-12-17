"""Unit tests for Benchmark v2 readout derived arms and statement selection guards."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _load_v2_profile():
    spec = importlib.util.spec_from_file_location("v2_profile", ROOT / "scripts/v2_profile.py")
    mod = importlib.util.module_from_spec(spec)
    sys.modules["v2_profile"] = mod
    spec.loader.exec_module(mod)
    return mod


v2 = _load_v2_profile()


def _row(
    *,
    strategy: str = "tdd",
    model: str = "qwen3.8-27b-fp8-rmed",
    scaffold: str = "terminus2",
    task: str = "txnledger-audit-v2",
    suite: str = "brownfield",
    step: str = "audit",
    trial: str = "t1",
    started: str = "2026-12-09T00:00:01Z",
    finished: float = 1.0,
    sloc: float = 100.0,
    ruff: float = 0.0,
    dup: float = 0.0,
    strict: float = 1.0,
    missed: float = 0.0,
    tokens_k: float = 10.0,
) -> dict:
    return {
        "experiment": "exp1",
        "job": f"exp1__{scaffold}__{model}__{strategy}",
        "trial": trial,
        "model": model,
        "scaffold": scaffold,
        "strategy": strategy,
        "task": task,
        "suite": suite,
        "chain": "txnledger",
        "step": step,
        "started": started,
        "finished": finished,
        "sloc": sloc,
        "ruff_violations": ruff,
        "duplication_ratio": dup,
        "strict": strict,
        "missed": missed,
        "tests": 0.8,
        "cc_mean": 3.0,
        "tokens_k": tokens_k,
        "heap_live_ratio": None,
    }


def test_best_of_2_vanilla_pairing_and_tokens():
    a = _row(strategy="vanilla", trial="t1", started="2026-12-09T00:00:01Z", ruff=5.0, strict=0.0, tokens_k=12.0)
    b = _row(strategy="vanilla", trial="t2", started="2026-12-09T00:00:02Z", ruff=1.0, strict=1.0, tokens_k=8.0)
    c = _row(strategy="vanilla", trial="t3", started="2026-12-09T00:00:03Z", ruff=0.0, strict=1.0, tokens_k=9.0)
    out = v2.best_of_2([a, b, c])
    assert len(out) == 1
    assert out[0]["strategy"] == "best-of-2"
    assert out[0]["trial"] == "t2"
    assert out[0]["strict"] == 1.0
    assert out[0]["tokens_k"] == pytest.approx(20.0)


def test_best_of_2_tdd_crosstest_flips_static_winner(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    # Static prefers t1 (ruff=0 < ruff=4), even though t2 is the true passing attempt.
    a = _row(strategy="tdd", trial="t1", started="2026-12-09T00:00:01Z", ruff=0.0, strict=0.0, tokens_k=15.0)
    b = _row(strategy="tdd", trial="t2", started="2026-12-09T00:00:02Z", ruff=4.0, strict=1.0, tokens_k=11.0)
    wa = tmp_path / a["job"] / "t1/steps/audit/artifacts/workspace"
    wb = tmp_path / b["job"] / "t2/steps/audit/artifacts/workspace"
    wa.mkdir(parents=True)
    wb.mkdir(parents=True)

    def fake_cross(test_ws: Path, code_ws: Path, timeout: int = 25):
        if test_ws == code_ws:
            return (5, 5)
        # B's tests catch A's bug (3/5), while B passes all of A's tests (5/5)
        if test_ws == wb and code_ws == wa:
            return (3, 5)
        return (5, 5)

    monkeypatch.setattr(v2, "run_pure_crosstest", fake_cross)
    derived = v2.best_of_2_tdd([a, b], tmp_path)
    by_arm = {r["strategy"]: r for r in derived}
    assert set(by_arm) == {"tdd-bo2-static", "tdd-bo2-crosstest"}
    assert by_arm["tdd-bo2-static"]["trial"] == "t1"
    assert by_arm["tdd-bo2-crosstest"]["trial"] == "t2"
    assert by_arm["tdd-bo2-crosstest"]["strict"] == 1.0
    assert by_arm["tdd-bo2-crosstest"]["tokens_k"] == pytest.approx(26.0)


def test_best_of_2_tdd_crosstest_real_pytest(tmp_path: Path):
    a = _row(strategy="tdd", trial="t1", started="2026-12-09T00:00:01Z", ruff=0.0, strict=0.0)
    b = _row(strategy="tdd", trial="t2", started="2026-12-09T00:00:02Z", ruff=3.0, strict=1.0)
    wa = tmp_path / a["job"] / "t1/steps/audit/artifacts/workspace"
    wb = tmp_path / b["job"] / "t2/steps/audit/artifacts/workspace"
    (wa / "tests").mkdir(parents=True)
    (wb / "tests").mkdir(parents=True)
    # A has a bug for x == 0; B handles both.
    (wa / "mod.py").write_text("def f(x):\n    return 1 if x == 0 else x\n")
    (wa / "tests/test_mod.py").write_text(
        "from mod import f\ndef test_pos(): assert f(2) == 2\ndef test_neg(): assert f(-3) == -3\n"
    )
    (wb / "mod.py").write_text("def f(x):\n    return x\n")
    (wb / "tests/test_mod.py").write_text(
        "from mod import f\ndef test_pos(): assert f(2) == 2\ndef test_zero(): assert f(0) == 0\n"
    )

    derived = v2.best_of_2_tdd([a, b], tmp_path)
    by_arm = {r["strategy"]: r for r in derived}
    assert by_arm["tdd-bo2-static"]["trial"] == "t1"
    assert by_arm["tdd-bo2-crosstest"]["trial"] == "t2"


def test_select_excludes_derived_arms_from_non_strategy_and_blocks_overlap():
    rows = [
        _row(strategy="vanilla", trial="v1"),
        _row(strategy="tdd", trial="t1"),
        _row(strategy="best-of-2", trial="v1"),
        _row(strategy="tdd-bo2-static", trial="t1"),
        _row(strategy="tdd-bo2-crosstest", trial="t1"),
    ]
    # Non-strategy statement must exclude all derived arms
    s_model = {"id": "M1", "layer": "strict", "factor": "model", "groups": ["qwen3.8-27b-fp8-rmed"]}
    picked = v2.select(rows, s_model)
    assert {r["strategy"] for r in picked} == {"vanilla", "tdd"}

    # Allowed independent bo2 vs bo2 comparison
    s_ok = {
        "id": "V9",
        "layer": "strict",
        "factor": "strategy",
        "groups": ["tdd-bo2-crosstest", "best-of-2"],
        "suite": "brownfield",
    }
    picked_ok = v2.select(rows, s_ok)
    assert {r["strategy"] for r in picked_ok} == {"tdd-bo2-crosstest", "best-of-2"}

    # Forbidden overlapping pairs must fail assertion
    for bad in (
        ["best-of-2", "vanilla"],
        ["tdd", "tdd-bo2-static"],
        ["tdd", "tdd-bo2-crosstest"],
        ["tdd-bo2-static", "tdd-bo2-crosstest"],
    ):
        with pytest.raises(AssertionError):
            v2.select(rows, {"id": "BAD", "layer": "strict", "factor": "strategy", "groups": bad})


def test_tsubame_v2_statements_include_v9_v10_and_pass_select():
    spec = json.loads((ROOT / "configs/experiments/tsubame-v2-statements.json").read_text())
    ids = [s["id"] for s in spec]
    assert "V9" in ids and "V10" in ids
    rows = []
    for m in ("qwen3.8-27b-fp8-rmed", "inkling-2-mini", "muse-glimmer-30b-fp8"):
        for sc in ("mswea", "terminus2"):
            for st in ("vanilla", "plan-first", "tdd", "maintainer", "best-of-2", "tdd-bo2-crosstest"):
                rows.append(_row(model=m, scaffold=sc, strategy=st))
    for s in spec:
        picked = v2.select(rows, s)
        assert {r[s["factor"]] for r in picked} == set(s["groups"]), f"{s['id']} missing groups"
