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
                     trajectory=None, workspace_files=None, task_path=None, agent_exits=None):
    """``agent_exits``: per-step mini-swe-agent exit statuses, written as the agent's native trajectory."""
    tdir = root / job / trial
    step_results = []
    for i, (s, r) in enumerate(zip(steps, rewards, strict=True)):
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
        if agent_exits is not None:
            (sdir / "agent" / "mini-swe-agent.trajectory.json").write_text(json.dumps(
                {"info": {"exit_status": agent_exits[i], "submission": "", "mini_version": "2.4.6"}, "messages": []}))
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


def make_ctrf(passed: int, failed_names=(), passed_names=()):
    """Minimal CTRF report as pytest-ctrf writes it for Harbor Hub / Terminal-Bench verifiers."""
    tests = [{"name": n, "status": "passed", "duration": 1} for n in passed_names] + \
            [{"name": n, "status": "failed", "duration": 1, "message": "AssertionError"} for n in failed_names]
    return {"results": {"tool": {"name": "pytest"},
                        "summary": {"tests": passed + len(failed_names), "passed": passed, "failed": len(failed_names),
                                    "pending": 0, "skipped": 0, "other": 0, "start": 0, "stop": 1},
                        "tests": tests}}


def write_fake_hub_trial(root: Path, *, job="hub__mswea__qwen__vanilla", trial="session-window-debug__abc",
                         task_name="terminal-bench/terminal-bench-cpu-only/session-window-debug", reward=0,
                         ctrf=None, app_files=None, trajectory=None, agent="mini-swe-agent", model="openai/qwen"):
    """A single-step Harbor Hub trial: ``reward.txt`` + ``ctrf.json`` in ``verifier/``, the agent's working
    directory collected under ``artifacts/app/``, no ``step_results`` and no workspace artifact."""
    tdir = root / job / trial
    (tdir / "agent").mkdir(parents=True)
    (tdir / "verifier").mkdir(parents=True)
    (tdir / "verifier" / "reward.txt").write_text(f"{reward}\n")
    if ctrf is not None:
        (tdir / "verifier" / "ctrf.json").write_text(json.dumps(ctrf))
    for rel, content in (app_files or {}).items():
        (tdir / "artifacts" / "app" / rel).parent.mkdir(parents=True, exist_ok=True)
        (tdir / "artifacts" / "app" / rel).write_text(content)
    if trajectory is not None:
        (tdir / "agent" / "trajectory.json").write_text(json.dumps(trajectory))
    results = {"task_name": task_name, "trial_name": trial, "agent_info": {"name": agent, "version": "1", "model_info": {"name": model}},
               "verifier_result": {"rewards": {"reward": reward}},
               "agent_result": {"n_input_tokens": 5000, "n_cache_tokens": 0, "n_output_tokens": 500, "cost_usd": 0.0},
               "agent_execution": {"started_at": "2026-11-01T00:00:00Z", "finished_at": "2026-11-01T00:10:00Z"},
               "started_at": "2026-11-01T00:00:00Z", "finished_at": "2026-11-01T00:12:00Z"}
    (tdir / "result.json").write_text(json.dumps(results))
    (tdir / "config.json").write_text(json.dumps({"task": {"path": None}, "agent": {"name": agent, "model_name": model}}))
    (tdir / "trial.log").write_text("")
    return tdir
