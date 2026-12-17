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


def test_later_steps_quote_the_earlier_requests(tmp_path):
    """A step is a new session that sees only its own instruction: built chains and hand-offs quote what came before."""
    from yuka.tasks import NOTE_MARK, own_request

    src = REPO / "tasks" / "chains" / "ratelimit"
    steps = load_task(src).steps
    raw = {s: (src / "steps" / s / "instruction.md").read_text() for s in steps}
    out = tmp_path / "mat"
    materialize(REPO / "tasks" / "chains", out, sif_dir=Path("/gs/x/sif"))
    built = {s: (out / "ratelimit" / "steps" / s / "instruction.md").read_text() for s in steps}
    assert built[steps[0]] == raw[steps[0]].rstrip() + "\n" and NOTE_MARK not in built[steps[0]]
    second, third = built[steps[1]], built[steps[2]]
    assert second.startswith(raw[steps[1]].rstrip() + NOTE_MARK) and "For reference, this was the previous request:" in second
    first_line = raw[steps[0]].strip().splitlines()[0]
    assert "> " + first_line in second and "Request 2:" not in second
    assert "these were the previous requests, in order:" in third and third.index("Request 1:") < third.index("Request 2:")
    assert "> " + raw[steps[1]].strip().splitlines()[0] in third and "> >" not in third     # each request once, not nested
    assert all(own_request(built[s]) == raw[s].rstrip() for s in steps)
    assert load_task(out / "ratelimit").path.joinpath("task.toml").read_text().count("yuka_quote_earlier = true") == 1
    materialize(out, tmp_path / "again", sif_dir=Path("/gs/x/sif"))                          # idempotent on a built dataset
    assert (tmp_path / "again" / "ratelimit" / "steps" / steps[2] / "instruction.md").read_text() == third
    plain = tmp_path / "plain"
    materialize(REPO / "tasks" / "chains", plain, sif_dir=Path("/gs/x/sif"), quote_earlier=False)
    assert (plain / "ratelimit" / "steps" / steps[2] / "instruction.md").read_text() == raw[steps[2]]

    # hand-offs: the first successor step gets the hand-off note and the quote, later ones the quote of everything before
    jobs = tmp_path / "jobs"
    ws = {"ratelimit/__init__.py": "", "README.md": "# r\n"}
    write_fake_trial(jobs, job="exp__oracle__none__vanilla", trial="ratelimit__h1", task_name="ratelimit", steps=steps, rewards=(1, 1, 1),
                     agent="oracle", model=None, workspace_files={s: ws for s in steps}, task_path=src)
    for chains in (REPO / "tasks" / "chains", out):                                           # raw sources or a built dataset
        derived = tmp_path / f"derived-{chains.name}"
        idx = compile_handoffs(jobs / "exp__oracle__none__vanilla", chains, derived, boundaries=[1])
        assert len(idx) == 1 and idx[0]["quotes_earlier"] is True
        d = derived / idx[0]["task"] / "steps"
        a, b = (d / steps[1] / "instruction.md").read_text(), (d / steps[2] / "instruction.md").read_text()
        assert a.startswith(raw[steps[1]].rstrip() + NOTE_MARK) and "Review the code before extending it.\n\nFor reference, this was the previous request:" in a
        assert a.count("> " + first_line) == 1 and b == third
        mat = tmp_path / f"mat-{chains.name}"
        materialize(derived, mat, sif_dir=Path("/gs/x/sif"))                                  # a built hand-off set is left as compiled
        assert (mat / idx[0]["task"] / "steps" / steps[1] / "instruction.md").read_text() == a
    old = compile_handoffs(jobs / "exp__oracle__none__vanilla", out, tmp_path / "old", boundaries=[1], quote_earlier=False)
    d = tmp_path / "old" / old[0]["task"] / "steps"
    assert (d / steps[1] / "instruction.md").read_text().endswith("Review the code before extending it.\n") and old[0]["quotes_earlier"] is False
    assert (d / steps[2] / "instruction.md").read_text() == raw[steps[2]].rstrip() + "\n"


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
    # a second oracle attempt with the same code: one predecessor for the matrix, not two
    write_fake_trial(jobs, job="exp__oracle__none__vanilla", trial="txnledger__h2", rewards=(1, 1), agent="oracle", model=None,
                     workspace_files={"core": ws_core, "currency": ws_core}, task_path=chain)
    derived = tmp_path / "derived"
    idx = compile_handoffs(jobs / "exp__mswea__qwen__vanilla", REPO / "tasks" / "chains", derived)
    idx += compile_handoffs(jobs / "exp__oracle__none__vanilla", REPO / "tasks" / "chains", derived)
    # boundary 1 (after core) from both; boundary 2 only from human (agent failed currency)
    assert len(idx) == 3
    human = [e for e in idx if e["predecessor"]["label"] == "human"]
    assert all(e["duplicate_trials"] == ["exp__oracle__none__vanilla/txnledger__h2"] for e in human)
    assert all(e["snapshot_hash"] for e in idx)
    assert len(compile_handoffs(jobs / "exp__oracle__none__vanilla", REPO / "tasks" / "chains", tmp_path / "all", dedupe=False)) == 4
    # a rewarded step whose workspace download failed leaves an empty directory: no hand-off from it
    lost = tmp_path / "lost"
    write_fake_trial(lost, job="exp__oracle__none__vanilla", trial="txnledger__h3", rewards=(1, 1), agent="oracle", model=None,
                     workspace_files={"core": {}, "currency": ws_core}, task_path=chain)
    (lost / "exp__oracle__none__vanilla" / "txnledger__h3" / "steps" / "core" / "artifacts" / "workspace").mkdir(parents=True, exist_ok=True)
    only = compile_handoffs(lost / "exp__oracle__none__vanilla", REPO / "tasks" / "chains", tmp_path / "all2", dedupe=False)
    assert [e["boundary"] for e in only] == [2]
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
    # Yuka's Terminus-2 wrapper records its exit and hidden length-retries per step in terminus2.exit.json
    t2_step = jobs / "exp__termi__qwen__vanilla" / f"{from_a}__b1" / "steps" / "currency" / "agent"
    t2_step.mkdir(parents=True, exist_ok=True)
    (t2_step / "terminus2.exit.json").write_text(json.dumps({"exit_status": "LengthRetriesExceeded", "length_retries": 3,
                                                             "turns_with_retries": 1, "max_length_retries": 2}))
    trials = load_jobs([jobs], task_roots=[REPO / "tasks" / "chains", derived])
    assert len(trials) == 6
    res = run([jobs], tmp_path / "analysis", task_roots=[REPO / "tasks" / "chains", derived], run_tools=False)
    assert res["trials"] == 6 and res["steps"] == 12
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
    t2_row = next(r for r in rows if r["trial_name"] == f"{from_a}__b1" and r["step"] == "currency")
    assert t2_row["agent_exit"] == "LengthRetriesExceeded" and t2_row["length_retries"] == 3
    assert "LengthRetriesExceeded 1" in report and "3 in 1 steps" in report
    assert "agent gave up" in report and "RepeatedFormatError 1" in report


def test_tsubame_plan_bundles_per_agent(tmp_path):
    from typer.testing import CliRunner

    from yuka.cli import app

    cells = [{"job_name": f"exp__{a}__m__{s}", "agent": a, "agent_label": a, "model_label": "m", "strategy": s,
              "config_path": str(tmp_path / "gen" / f"exp__{a}__m__{s}.yaml")} for s in ("vanilla", "tdd") for a in ("mswea", "terminus2")]
    manifest = tmp_path / "manifest.json"
    manifest.write_text(json.dumps({"experiment": "exp", "experiment_path": "configs/experiments/exp.yaml", "cells": cells}))
    env = tmp_path / "model.env"
    env.write_text("export YUKA_RESOURCE=node_q=1\n")
    args = ["tsubame", "plan", str(manifest), "--model-env", str(env), "--env-file", str(tmp_path / "none.env"), "--walltime", "06:00:00", "--n-concurrent", "2"]

    res = CliRunner().invoke(app, [*args, "--out", str(tmp_path / "one")])
    assert res.exit_code == 0, res.output
    assert sorted(p.name for p in (tmp_path / "one").glob("*.sh")) == ["exp__m.sh", "submit_all.sh"]

    res = CliRunner().invoke(app, [*args, "--out", str(tmp_path / "two"), "--bundle-by", "agent"])
    assert res.exit_code == 0, res.output
    assert sorted(p.name for p in (tmp_path / "two").glob("*.sh")) == ["exp__m__mswea.sh", "exp__m__terminus2.sh", "submit_all.sh"]
    t2 = (tmp_path / "two" / "exp__m__terminus2.sh").read_text()
    assert "JOB_NAMES=(exp__terminus2__m__vanilla exp__terminus2__m__tdd)" in t2 and "mswea" not in t2.split("JOB_NAMES=")[1].splitlines()[0]
    assert "node_q=1" in t2 and "06:00:00" in t2
    # the jobs regenerate their cell configs with their own endpoint: never into a shared directory
    mswea = (tmp_path / "two" / "exp__m__mswea.sh").read_text()
    assert f'CONFIG_DIR="{tmp_path / "gen"}__terminus2"' in t2 and f'CONFIG_DIR="{tmp_path / "gen"}__mswea"' in mswea
    assert f'CONFIG_DIR="{tmp_path / "gen"}"' in (tmp_path / "one" / "exp__m.sh").read_text()
    submit = (tmp_path / "two" / "submit_all.sh").read_text()
    assert submit.count("qsub -g tga-aca-bench") == 2
    # TSUBAME AI-agent policy: >= 2 s between qsub calls, and no `-v` (the load test is chosen at plan time)
    qsub_lines = [i for i, line in enumerate(submit.splitlines()) if line.startswith("qsub ")]
    assert all("sleep 3" in submit.splitlines()[a:b] for a, b in zip(qsub_lines, qsub_lines[1:]))
    assert " -v " not in submit
    assert "YUKA_LOAD_TEST=0" in t2 and "__LOAD_TEST__" not in t2
    res = CliRunner().invoke(app, [*args, "--out", str(tmp_path / "load"), "--load-test"])
    assert res.exit_code == 0, res.output
    assert "YUKA_LOAD_TEST=1" in (tmp_path / "load" / "exp__m.sh").read_text()
    assert (tmp_path / "two" / "logs").is_dir()   # `-o logs/` is relative to the script directory

    assert CliRunner().invoke(app, [*args, "--out", str(tmp_path / "bad"), "--bundle-by", "model"]).exit_code != 0


def test_materialize_leaves_unchanged_tasks_untouched(tmp_path):
    import os
    import shutil

    src = tmp_path / "src"
    shutil.copytree(REPO / "tasks" / "chains" / "ratelimit", src / "ratelimit")
    out = tmp_path / "out"
    materialize(src, out, sif_dir=Path("/gs/x/sif"))
    toml = out / "ratelimit" / "task.toml"
    inode, first = os.stat(out / "ratelimit").st_ino, toml.read_text()
    assert "/gs/x/sif/" in first

    materialize(src, out, sif_dir=Path("/gs/x/sif"))            # nothing changed: same directory, not a rewrite
    assert os.stat(out / "ratelimit").st_ino == inode and toml.read_text() == first

    (src / "ratelimit" / "README.md").write_text("changed\n")    # a changed task is replaced as a whole
    materialize(src, out, sif_dir=Path("/gs/x/sif"))
    assert (out / "ratelimit" / "README.md").read_text() == "changed\n" and os.stat(out / "ratelimit").st_ino != inode
    assert sorted(q.name for q in tmp_path.iterdir()) == ["out", "src"]            # staging is outside the dataset and removed
    assert sorted(q.name for q in out.iterdir()) == ["ratelimit"]


def test_verifier_timeout_is_a_failed_step(tmp_path):
    """Harbor leaves a step whose hidden tests ran into the verifier's time limit without a reward and drops the
    rest of the trial; the loader scores that step 0 and the trial by the steps the task has."""
    jobs = tmp_path / "jobs"
    chain = REPO / "tasks" / "chains" / "ratelimit"   # three steps
    tdir = write_fake_trial(jobs, trial="ratelimit__slow", task_name="ratelimit", steps=("bucket", "keyed"), rewards=(1, 0),
                            task_path=chain)
    result = json.loads((tdir / "result.json").read_text())
    result["verifier_result"] = None
    result["step_results"][1]["verifier_result"] = None
    result["step_results"][1]["exception_info"] = {"exception_type": "VerifierTimeoutError",
                                                  "exception_message": "Verifier execution timed out after 600.0 seconds"}
    (tdir / "result.json").write_text(json.dumps(result))
    trial = load_jobs([jobs / "exp__mswea__qwen__vanilla"])[0]
    bucket, keyed = trial.steps
    assert bucket.reward == 1 and bucket.outcome_source == "rewards"
    assert keyed.reward == 0.0 and keyed.rewards["step_pass"] == 0.0 and keyed.outcome_source == "verifier-timeout"
    assert "step_pass_frac" not in keyed.rewards            # unknown, not zero
    assert trial.reward == 1 / 3                            # bucket passed, keyed timed out, hardening never ran


def test_singularity_prebaked_guards_bootstrap(tmp_path):
    import inspect
    import shutil
    import subprocess

    from harbor.environments.singularity.singularity import SingularityEnvironment

    from yuka.harbor.envs import guard_bootstrap_apt_update

    src_bs = Path(inspect.getfile(SingularityEnvironment)).parent / "bootstrap.sh"
    dst_bs = tmp_path / "bootstrap.sh"
    shutil.copy(src_bs, dst_bs)

    assert guard_bootstrap_apt_update(dst_bs) is True
    patched = dst_bs.read_text()
    assert "[ ! -x /opt/harbor-server/bin/python3 ]" in patched
    assert "timeout 30 apt-get update -qq 2>/dev/null || true" in patched
    # Idempotent on repeated calls and syntactically valid bash
    assert guard_bootstrap_apt_update(dst_bs) is True
    assert dst_bs.read_text() == patched
    assert subprocess.run(["bash", "-n", str(dst_bs)], check=False).returncode == 0

    cells = expand(load_experiment(REPO / "configs" / "experiments" / "tsubame-v2-pilot.yaml"), REPO)
    assert cells
    assert all(c.config["environment"]["import_path"] == "yuka.harbor.envs:SingularityPrebaked" for c in cells)
