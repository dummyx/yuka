"""Unit tests for E56 pre-registered organic amortization runner & readout."""
from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))


def _load(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


oa_run = _load("organic_amortization", ROOT / "scripts/prg/organic_amortization.py")
oa_read = _load("organic_amortization_readout", ROOT / "scripts/organic_amortization_readout.py")


def test_select_joint_apply_blocks_matches_e55():
    items = oa_run.select_joint_apply_blocks()
    assert len(items) == 36
    blocks = sorted({x["block"] for x in items})
    assert len(blocks) == 18
    assert all(sum(1 for x in items if x["block"] == b) == 2 for b in blocks)


def test_schedule_deterministic_and_balanced(tmp_path: Path):
    fake_idx = []
    for b in range(1, 19):
        for arm in ("tdd", "vanilla"):
            fake_idx.append(dict(task=f"jpatch__e56-b{b:03d}__{arm}__abc", e56=dict(block=b, origin_arm=arm)))
    p = tmp_path / "index.json"
    p.write_text(json.dumps(fake_idx))
    s1 = list(oa_run.schedule(p))
    s2 = list(oa_run.schedule(p))
    assert s1 == s2
    assert len(s1) == 36
    first_arms = [s1[i][1] for i in range(0, 36, 2)]
    assert "tdd" in first_arms and "vanilla" in first_arms


def test_evaluate_family_holm_and_direction():
    # Strong directional effect on A1 (lower reg) and A3 (higher mutant kill), null on A2
    rows = [
        dict(
            block=i,
            tdd_any_regression=0.0,
            van_any_regression=0.5,
            tdd_missed_end=0.10,
            van_missed_end=0.10,
            tdd_mutant_kill_end=0.50,
            van_mutant_kill_end=0.10,
            tdd_all_pass=0.9,
            van_all_pass=0.5,
            tdd_rewrite_diff=0.2,
            van_rewrite_diff=0.2,
        )
        for i in range(18)
    ]
    res = oa_read.evaluate_family(rows)
    assert res["any_missing"] is False
    assert res["A1"]["holds"] is True
    assert res["A2"]["holds"] is False
    assert res["A3"]["holds"] is True

    # Wrong direction must NOT hold even with tiny p
    rev = [
        dict(
            block=i,
            tdd_any_regression=0.8,
            van_any_regression=0.0,
            tdd_missed_end=0.5,
            van_missed_end=0.0,
            tdd_mutant_kill_end=0.0,
            van_mutant_kill_end=0.8,
            tdd_all_pass=0.2,
            van_all_pass=0.8,
            tdd_rewrite_diff=0.2,
            van_rewrite_diff=0.2,
        )
        for i in range(18)
    ]
    res_rev = oa_read.evaluate_family(rev)
    assert res_rev["A1"]["holds"] is False
    assert res_rev["A2"]["holds"] is False
    assert res_rev["A3"]["holds"] is False
