import json
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def make_trajectory(steps):
    """Build a minimal ATIF-like trajectory from (tool, args, observation) tuples."""
    out = {"schema_version": "ATIF-v1.7", "session_id": "s", "agent": {"name": "fake-agent", "version": "0", "model_name": "openai/fake"},
           "steps": [{"step_id": 1, "source": "user", "message": "do the task", "timestamp": "2026-10-28T00:00:00Z"}], "final_metrics": None}
    sid = 2
    for i, (tool, args, obs) in enumerate(steps):
        out["steps"].append({
            "step_id": sid, "source": "agent", "message": f"step {i}", "timestamp": f"2026-10-28T00:{(i + 1) % 60:02d}:00Z",
            "tool_calls": [{"tool_call_id": f"c{sid}", "function_name": tool, "arguments": args}],
            "observation": {"results": [{"source_call_id": f"c{sid}", "content": obs}]},
            "metrics": {"prompt_tokens": 1000, "completion_tokens": 100, "cached_tokens": 0}, "llm_call_count": 1,
        })
        sid += 1
    out["steps"].append({"step_id": sid, "source": "agent", "message": "All tests pass, the task is complete.", "timestamp": "2026-10-28T00:59:00Z"})
    return out


@pytest.fixture
def trajectory():
    return make_trajectory([
        ("bash", {"command": "cat README.md"}, "# ledger"),
        ("bash", {"command": "ls ledger"}, "core.py errors.py"),
        ("str_replace_editor", {"command": "create", "path": "/app/ledger/core.py", "file_text": "x"}, "created"),
        ("bash", {"command": "python -m pytest -q tests"}, "1 failed, 2 passed\nFAILED tests/test_x.py::t - AssertionError"),
        ("str_replace_editor", {"command": "str_replace", "path": "/app/ledger/core.py"}, "ok"),
        ("bash", {"command": "python -m pytest -q tests"}, "3 passed in 0.1s"),
        ("bash", {"command": "pip install requests"}, "Successfully installed requests"),
        ("bash", {"command": "rm -rf /tmp/x"}, ""),
        ("bash", {"command": "pytest -k 'not slow' tests"}, "3 passed"),
        ("bash", {"command": "git status"}, "clean"),
    ])


def write_fake_trial(root: Path, *, job="exp__mswea__qwen__vanilla", trial="txnledger__abc", task_name="txnledger",
                     steps=("core", "currency"), rewards=(1, 0), agent="mini-swe-agent", model="openai/qwen",
                     trajectory=None, workspace_files=None, task_path=None):
    tdir = root / job / trial
    step_results = []
    for s, r in zip(steps, rewards, strict=True):
        sdir = tdir / "steps" / s
        (sdir / "agent").mkdir(parents=True)
        (sdir / "verifier").mkdir(parents=True)
        ws = sdir / "artifacts" / "workspace"
        ws.mkdir(parents=True)
        for rel, content in (workspace_files or {}).get(s, {}).items():
            (ws / rel).parent.mkdir(parents=True, exist_ok=True)
            (ws / rel).write_text(content)
        if trajectory is not None:
            (sdir / "agent" / "trajectory.json").write_text(json.dumps(trajectory))
        step_results.append({"step_name": s, "verifier_result": {"rewards": {"reward": r, "step_pass": r, "step_pass_frac": float(r), "regression_pass_frac": 1.0}},
                             "agent_result": {"n_input_tokens": 5000, "n_cache_tokens": 0, "n_output_tokens": 500, "cost_usd": 0.0},
                             "agent_execution": {"started_at": "2026-10-28T00:00:00Z", "finished_at": "2026-10-28T00:10:00Z"}})
    results = {"task_name": f"yuka/{task_name}", "trial_name": trial, "agent_info": {"name": agent, "version": "1", "model_info": {"name": model}},
               "verifier_result": {"rewards": {"reward": sum(rewards) / len(rewards)}}, "step_results": step_results,
               "started_at": "2026-10-28T00:00:00Z", "finished_at": "2026-10-28T00:30:00Z"}
    (tdir / "result.json").write_text(json.dumps(results))
    (tdir / "config.json").write_text(json.dumps({"task": {"path": str(task_path) if task_path else None}, "agent": {"name": agent, "model_name": model}}))
    (tdir / "trial.log").write_text("")
    return tdir
