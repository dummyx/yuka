"""Regression checks for E54's blinded selection and paired inference."""
import importlib
import json
import math
from pathlib import Path

import pytest


@pytest.fixture
def evaluation(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[1] / "scripts"))
    return importlib.import_module("audit_sampling_readout")


def test_paired_inference_includes_zero_discordances(evaluation):
    p, low, high = evaluation.paired_tests(0, 0, 80)
    upper = 1 - 0.0125 ** (1 / 80)
    assert p == 1 and math.isclose(high, upper) and math.isclose(low, -upper)
    assert evaluation.paired_tests(10, 1, 48)[0] == 24 / 2048


def test_selection_freezes_before_verifier_and_keeps_missing_outcome(tmp_path, evaluation, monkeypatch):
    jobs, out = tmp_path / "jobs", tmp_path / "analysis"
    monkeypatch.setattr(evaluation, "BLOCKS", 1)
    monkeypatch.setattr(evaluation, "schedule", lambda: [(1, "tdd", "tdd"), (1, "vanilla", "vanilla")])
    for arm in ("tdd", "vanilla"):
        for name in ("earlier", "later"):
            trial = jobs / arm / name
            trial.mkdir(parents=True)
            (trial / "result.json").write_text("{}")
            if arm == "tdd" and name == "earlier":
                continue
            verifier = trial / "steps/audit/verifier"
            verifier.mkdir(parents=True)
            (verifier / "reward.json").write_text('{"reward": 1}')
    (jobs / "tdd/result.json").write_text("{}")

    def candidate(trial):
        return dict(trial=trial.name, started=1 if trial.name == "earlier" else 2,
                    ending="finished", has_code=True, lint=0, duplication=0.0, tokens=100)

    monkeypatch.setattr(evaluation, "candidate", candidate)
    with pytest.raises(ValueError, match="incomplete"):
        evaluation.readout(jobs, out)
    assert not out.exists()
    (jobs / "vanilla/result.json").write_text("{}")
    evaluation.readout(jobs, out)
    choices = json.loads((out / "selection.json").read_text())
    assert [c["selected"] for c in choices] == ["earlier", "earlier"]
    assert "Complete blocks 0/1" in (out / "report.md").read_text()
    assert "[-1.0000, 0.0000]" in (out / "report.md").read_text()
