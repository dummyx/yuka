import json
from pathlib import Path

from tests.conftest import make_trajectory, write_fake_trial
from yuka.analysis.loader import load_jobs
from yuka.analysis.run import run
from yuka.handoff import compile_handoffs
from yuka.matrix import expand, load_experiment, parse_job_name
from yuka.tasks import load_task, materialize

REPO = Path(__file__).resolve().parents[1]


def test_matrix_expansion():
    spec = load_experiment(REPO / "configs" / "experiments" / "prg-sglang.yaml")
    cells = expand(spec, REPO)
    assert len(cells) == 2 * 1 * 2
    names = {c.job_name for c in cells}
    assert "prg-sglang__mswea__qwen3.8-27b__plan-first" in names
    plan = next(c for c in cells if c.strategy == "plan-first" and c.agent == "mini-swe-agent")
    assert plan.config["extra_instruction_paths"][0].endswith("plan-first.md")
    assert plan.config["agents"][0]["base_url"] == "http://127.0.0.1:30002/v1"
    assert plan.config["agents"][0]["kwargs"]["litellm_model_registry"]["openai/RadixArk/Qwen3.8-27B-NVFP4"]["max_tokens"] == 65536  # prg serves a 65536 context
    t2 = next(c for c in cells if c.agent == "terminus-2")
    assert t2.config["agents"][0]["kwargs"]["model_info"]["max_tokens"] == 65536  # prg serves a 65536 context
    assert parse_job_name(plan.job_name)["strategy"] == "plan-first"
    assert plan.config["environment"]["extra_docker_compose"] == ["configs/harbor/overlays/host-network.yaml"]
    oracle = expand(load_experiment(REPO / "configs" / "experiments" / "prg-oracle.yaml"), REPO)
    assert len(oracle) == 1 and oracle[0].config["agents"][0] == {"name": "oracle"}


def test_materialize_pins_sif(tmp_path):
    out = tmp_path / "mat"
    materialize(REPO / "tasks" / "chains", out, sif_dir=Path("/gs/x/sif"))
    t = load_task(out / "txnledger")
    assert t.docker_image == "/gs/x/sif/yuka-task-txnledger.sif"
    assert (out / "txnledger" / "steps" / "core" / "instruction.md").exists()
    assert (out / "metric.py").exists()


def test_handoff_and_analysis(tmp_path):
    jobs = tmp_path / "jobs"
    traj = make_trajectory([("bash", {"command": "cat README.md"}, "x"),
                            ("bash", {"command": "cat > ledger/core.py <<'EOF'\nclass Ledger: pass\nEOF"}, ""),
                            ("bash", {"command": "pytest -q"}, "5 passed")])
    chain = REPO / "tasks" / "chains" / "txnledger"
    ws_core = {"ledger/core.py": "class Ledger:\n    def record(self):\n        return 1\n", "ledger/__init__.py": "from .core import Ledger\n", "README.md": "# ledger\n"}
    # predecessor A: agent job, step core passes, currency fails
    write_fake_trial(jobs, job="exp__mswea__qwen__vanilla", trial="txnledger__a1", rewards=(1, 0), trajectory=traj,
                     workspace_files={"core": ws_core, "currency": ws_core}, task_path=chain,
                     agent_exits=("Submitted", "RepeatedFormatError"))
    # human predecessor: oracle job
    write_fake_trial(jobs, job="exp__oracle__none__vanilla", trial="txnledger__h1", rewards=(1, 1), agent="oracle", model=None,
                     workspace_files={"core": ws_core, "currency": ws_core}, task_path=chain)
    derived = tmp_path / "derived"
    idx = compile_handoffs(jobs / "exp__mswea__qwen__vanilla", REPO / "tasks" / "chains", derived)
    idx += compile_handoffs(jobs / "exp__oracle__none__vanilla", REPO / "tasks" / "chains", derived)
    # boundary 1 (after core) from both; boundary 2 only from human (agent failed currency)
    assert len(idx) == 3
    names = sorted(e["task"] for e in idx)
    assert any("__from-core__mswea-qwen-vanilla__" in n for n in names)
    assert sum("__human__" in n for n in names) == 2
    d = derived / names[0]
    assert (d / "steps" / "currency" / "workdir" / "setup.sh").exists() or (d / "steps" / "persistence" / "workdir" / "setup.sh").exists()
    cfg = json.loads(json.dumps(load_task(d).__dict__, default=str))
    assert cfg["kind"] == "derived" and cfg["chain"] == "txnledger"
    first_step = load_task(d).steps[0]
    instr = (d / "steps" / first_step / "instruction.md").read_text()
    assert "another developer" in instr
    assert (d / "steps" / first_step / "workdir" / ".yuka_handoff" / "workspace" / "ledger" / "core.py").exists()

    # successor runs on the derived tasks: agent B on A's code fails, on human code passes; A on own code passes
    from_a = next(n for n in names if "mswea-qwen" in n)
    from_h = next(n for n in names if "human" in n and "from-core" in n)
    for job, trial, task, r in [("exp__termi__qwen__vanilla", f"{from_a}__b1", from_a, 0), ("exp__termi__qwen__vanilla", f"{from_h}__b2", from_h, 1),
                                ("exp__mswea__qwen__vanilla", f"{from_a}__a2", from_a, 1)]:
        write_fake_trial(jobs, job=job, trial=trial, task_name=task, steps=("currency", "persistence"), rewards=(r, r),
                         agent="terminus-2" if "termi" in job else "mini-swe-agent", trajectory=traj,
                         workspace_files={"currency": ws_core, "persistence": ws_core}, task_path=derived / task)
    trials = load_jobs([jobs], task_roots=[REPO / "tasks" / "chains", derived])
    assert len(trials) == 5
    res = run([jobs], tmp_path / "analysis", task_roots=[REPO / "tasks" / "chains", derived], run_tools=False)
    assert res["trials"] == 5 and res["steps"] == 10
    m = res["maintainability"]
    assert set(m["predecessors"]) == {"human", "mswea-qwen-vanilla"}
    assert m["matrix"]["mswea-qwen-vanilla"]["termi-qwen-vanilla"]["mean"] == 0.0
    assert m["matrix"]["human"]["termi-qwen-vanilla"]["mean"] == 1.0
    assert m["maint_gap"]["mswea-qwen-vanilla"]["mean"] == 1.0
    assert m["self_bias"]["mswea-qwen-vanilla"]["bias"] == 1.0
    report = (tmp_path / "analysis" / "report.md").read_text()
    assert "Maint(P → S)" in report and "mswea-qwen-vanilla" in report
    rows = [json.loads(l) for l in (tmp_path / "analysis" / "steps.jsonl").read_text().splitlines()]
    core_row = next(r for r in rows if r["trial_name"] == "txnledger__a1" and r["step"] == "core")
    assert core_row["traj_n_tool_calls"] == 3 and core_row["code_n_functions"] == 1
    assert core_row["hyg_files_modified"] >= 1 and core_row["baseline"].endswith("environment/repo")
    # the agent's own exit status: mini-swe-agent's native trajectory says it gave up on currency (three capped
    # replies in a row on 2026-11-04 looked like a short, quiet step in the ATIF trajectory); the oracle has none
    assert core_row["agent_exit"] == "Submitted"
    assert next(r for r in rows if r["trial_name"] == "txnledger__a1" and r["step"] == "currency")["agent_exit"] == "RepeatedFormatError"
    assert next(r for r in rows if r["trial_name"] == "txnledger__h1")["agent_exit"] is None
    assert "agent gave up" in report and "RepeatedFormatError 1" in report
