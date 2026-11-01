"""Every chain's reference solutions pass their hidden suites, and each step adds real work."""

from pathlib import Path

import pytest

from yuka.tasks import check_chain, load_task

REPO = Path(__file__).resolve().parents[1]
CHAINS = sorted(p for p in (REPO / "tasks" / "chains").iterdir() if (p / "task.toml").exists())


@pytest.mark.parametrize("chain_dir", CHAINS, ids=[p.name for p in CHAINS])
def test_reference_solutions_pass_and_steps_are_nontrivial(chain_dir: Path, tmp_path: Path):
    info = load_task(chain_dir)
    assert info.is_chain and len(info.steps) >= 2
    for step in info.steps:
        assert (chain_dir / "steps" / step / "instruction.md").exists()
        assert (chain_dir / "tests" / "suites" / step).is_dir()
    checks = check_chain(chain_dir, tmp_path)
    for c in checks:
        assert c.reference["reward"] == 1, f"{c.chain}/{c.step}: reference fails: {c.reference}"
        assert c.reference["tests_total"] >= 8, f"{c.chain}/{c.step}: too few hidden tests"
        assert c.predecessor["step_pass"] == 0, f"{c.chain}/{c.step}: previous step already passes: {c.predecessor}"
