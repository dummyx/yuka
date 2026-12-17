from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))


def _load(name: str, rel: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / rel)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def test_crosstest_schedule_balanced_and_deterministic() -> None:
    runner = _load("crosstest_sampling", "scripts/prg/crosstest_sampling.py")
    s1 = list(runner.schedule())
    s2 = list(runner.schedule())
    assert s1 == s2
    assert len(s1) == 144  # 72 blocks * 2 arms
    tasks = [r[1] for r in s1]
    assert tasks.count("audit") == 48
    assert tasks.count("apply") == 48
    assert tasks.count("formulas") == 48
    # Each block has both arms once
    for i in range(0, len(s1), 2):
        assert s1[i][0] == s1[i + 1][0]
        assert {s1[i][6], s1[i + 1][6]} == {"tdd", "vanilla"}


def test_pure_crosstest_selector_picks_passing_sibling(tmp_path: Path) -> None:
    ro = _load("crosstest_sampling_readout", "scripts/crosstest_sampling_readout.py")
    # Sibling A: buggy (returns x+2), has lower lint (1), writes weak self-passing test
    ws_a = tmp_path / "ws_a"
    (ws_a / "pkg").mkdir(parents=True)
    (ws_a / "tests").mkdir(parents=True)
    (ws_a / "pkg/__init__.py").write_text("def add1(x):\n    return x + 2 if x == 0 else x + 1\n")
    (ws_a / "tests/test_pkg.py").write_text(
        "from pkg import add1\n"
        "def test_pos(): assert add1(1) == 2\n"
        "def test_pos2(): assert add1(5) == 6\n"
    )
    # Sibling B: correct (returns x+1), has higher lint (5), writes strong test catching x==0
    ws_b = tmp_path / "ws_b"
    (ws_b / "pkg").mkdir(parents=True)
    (ws_b / "tests").mkdir(parents=True)
    (ws_b / "pkg/__init__.py").write_text("def add1(x):\n    return x + 1\n")
    (ws_b / "tests/test_pkg.py").write_text(
        "from pkg import add1\n"
        "def test_pos(): assert add1(1) == 2\n"
        "def test_zero(): assert add1(0) == 1\n"
    )

    atts = [
        dict(trial="a", started="2026-12-08T00:00:00Z", ending="finished", has_code=True, lint=1, duplication=0.0, tokens=100),
        dict(trial="b", started="2026-12-08T00:00:01Z", ending="finished", has_code=True, lint=5, duplication=0.0, tokens=100),
    ]
    res = ro.select_pair(atts, {"a": ws_a, "b": ws_b})
    assert res["selected_static"] == "a"
    assert res["selected_crosstest"] == "b"
    assert res["crosstest_reason"] == "crosstest"
    assert res["crosstest_detail"]["a_pass_b"] == 0.5
    assert res["crosstest_detail"]["b_pass_a"] == 1.0


def test_paired_stats_and_holm() -> None:
    ro = _load("crosstest_sampling_readout", "scripts/crosstest_sampling_readout.py")
    p, lo, hi = ro.paired_binary_tests(21, 4, 80)
    assert p < 0.001
    assert lo > 0
    assert hi > lo
    adj = ro.holm_adjust([0.001, 0.02, 0.5, 0.01])
    assert abs(adj[0] - 0.004) < 1e-12
    assert abs(adj[3] - 0.03) < 1e-12
    assert abs(adj[1] - 0.04) < 1e-12
    assert abs(adj[2] - 0.5) < 1e-12
