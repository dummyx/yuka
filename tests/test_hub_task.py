"""``yuka analyze`` on Harbor Hub tasks: pass fractions from CTRF, workspace from ``artifacts/app``."""

import json

from tests.conftest import make_ctrf, make_trajectory, write_fake_hub_trial
from yuka.analysis.loader import ctrf_rewards, load_jobs, parse_ctrf_failures
from yuka.analysis.run import run

APP = {"wal.py": "import json\n\n\ndef recover(path):\n    with open(path) as f:\n        return [json.loads(line) for line in f]\n",
       "tests/test_wal.py": "from wal import recover\n\n\ndef test_recover(tmp_path):\n    assert recover.__name__ == 'recover'\n"}


def test_hub_trial_derives_outcome_and_workspace(tmp_path):
    jobs = tmp_path / "jobs"
    ctrf = make_ctrf(3, failed_names=["tests/test_outputs.py::test_window_a", "tests/test_outputs.py::test_window_b[  x ]",
                                      "tests/test_outputs.py::test_window_c", "tests/test_outputs.py::test_window_d"],
                     passed_names=["tests/test_outputs.py::test_ok1", "tests/test_outputs.py::test_ok2", "tests/test_outputs.py::test_ok3"])
    traj = make_trajectory([("bash", {"command": "cat README.md"}, "x"), ("bash", {"command": "python wal.py"}, "ok")])
    write_fake_hub_trial(jobs, ctrf=ctrf, app_files=APP, trajectory=traj)
    # a fully passing trial, and one whose verifier wrote no CTRF at all
    write_fake_hub_trial(jobs, trial="wal-recovery__def", task_name="terminal-bench/terminal-bench-cpu-only/wal-recovery", reward=1,
                         ctrf=make_ctrf(2, passed_names=["t::a", "t::b"]), app_files=APP)
    write_fake_hub_trial(jobs, trial="no-ctrf__ghi", task_name="terminal-bench/terminal-bench-cpu-only/no-ctrf", reward=0)

    trials = {t.trial_name: t for t in load_jobs([jobs])}
    assert len(trials) == 3
    step = trials["session-window-debug__abc"].steps[0]
    assert step.outcome_source == "ctrf" and step.workspace_source == "artifact:app"
    assert step.tests_total == 7 and step.tests_passed == 3
    assert step.rewards["step_pass_frac"] == 3 / 7 and step.rewards["step_pass"] == 0 and step.reward == 0
    assert "regression_pass_frac" not in step.rewards
    assert step.workspace == jobs / "hub__mswea__qwen__vanilla" / "session-window-debug__abc" / "artifacts" / "app"
    assert step.failed_tests() == ["test_outputs::test_window_a", "test_outputs::test_window_b[ x ]",
                                   "test_outputs::test_window_c", "test_outputs::test_window_d"]
    assert trials["session-window-debug__abc"].kind == "task" and trials["session-window-debug__abc"].chain == "session-window-debug"
    ok = trials["wal-recovery__def"].steps[0]
    assert ok.rewards["step_pass"] == 1 and ok.rewards["step_pass_frac"] == 1.0 and ok.failed_tests() == []
    bare = trials["no-ctrf__ghi"].steps[0]
    assert bare.outcome_source is None and bare.workspace is None and bare.workspace_source is None
    assert "step_pass_frac" not in bare.rewards and bare.tests_total is None

    res = run([jobs], tmp_path / "analysis", run_tools=False)
    assert res["trials"] == 3 and res["steps"] == 3
    rows = {r["trial_name"]: r for r in (json.loads(line) for line in (tmp_path / "analysis" / "steps.jsonl").read_text().splitlines())}
    row = rows["session-window-debug__abc"]
    assert row["step_pass_frac"] == 3 / 7 and row["step_pass"] == 0 and row["regression_pass_frac"] is None
    assert row["tests_total"] == 7 and row["tests_passed"] == 3 and row["n_failed_tests"] == 4
    assert row["outcome_source"] == "ctrf" and row["workspace_source"] == "artifact:app"
    assert row["code_n_functions"] == 1 and row["code_sloc"] > 0 and row["code_test_sloc"] > 0
    assert row["code_cc_mean"] is not None and row["code_cognitive_mean"] is not None
    # no chain reference exists for a Hub task: reference-distance metrics stay empty, nothing is fabricated
    assert row["ref_similarity"] is None and row["ref_api_recall"] is None and row["baseline"] is None
    assert row["traj_n_tool_calls"] == 2
    report = (tmp_path / "analysis" / "report.md").read_text()
    assert "test_outputs::test_window_a" in report
    near_miss = report.split("## Near misses")[1].split("##")[0]
    assert "| 0.714 |" in near_miss  # mean step_pass_frac = (3/7 + 1) / 2; the trial without CTRF is skipped, not counted as 0


def test_ctrf_edge_cases(tmp_path):
    empty = tmp_path / "ctrf.json"
    empty.write_text(json.dumps(make_ctrf(0)))
    assert ctrf_rewards(empty) == {"tests_total": 0, "tests_passed": 0, "step_pass_frac": 0.0, "step_pass": 0}
    assert parse_ctrf_failures(empty) == []
    bad = tmp_path / "bad.json"
    bad.write_text("{not json")
    assert ctrf_rewards(bad) == {} and parse_ctrf_failures(bad) == []
    assert ctrf_rewards(tmp_path / "missing.json") == {}
    flat = tmp_path / "flat.json"  # some writers omit the ``results`` wrapper
    flat.write_text(json.dumps(make_ctrf(1, failed_names=["x::y"], passed_names=["x::z"])["results"]))
    assert ctrf_rewards(flat)["step_pass_frac"] == 0.5 and parse_ctrf_failures(flat) == ["x::y"]
