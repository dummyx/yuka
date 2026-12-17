"""Run E56 on PRG: pre-registered organic two-generation maintenance amortization RCT (18 blocks, 72 3-step runs).

Population (zero new selection degrees of freedom): all 18 E55 `jpatch/apply` blocks where BOTH the
cross-test-selected `tdd` repository and the cross-test-selected `vanilla` repository passed `apply`
hidden tests (matched 100% hidden-pass and matched initial probe misses: 0.111 vs 0.107, differing
organically in writer workflow and inherited defect-mutant detection: 0.462 vs 0.135).

Each of the 36 snapshots is compiled via `yuka.handoff._write_derived_task` into a 3-step quoted
maintenance lifecycle (`diff -> merge -> sequences`). An identical blind `Terminus-2 vanilla`
maintainer runs 2 independent continuations per repository (72 lifecycles = 216 steps, interleaved
block-by-block with randomized arm order via Random(20261212), 0.00 TSUBAME points).
"""
from __future__ import annotations

import argparse
import csv
import fcntl
import json
import random
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from yuka.handoff import _strip_none, _write_derived_task, snapshot_hash
from yuka.util import read_toml, short_hash, write_json, write_toml

MODEL = "qwen3.8-27b-nvfp4-rmed"
PREFIX = "prg-organic-amortization"
DATASET_REL = "tasks/derived/prg-e56-jpatch"
SUCC_STEPS = ["diff", "merge", "sequences"]
QUOTE_STEPS = ["apply", "diff", "merge", "sequences"]
RNG_SEED = 20261212


def select_joint_apply_blocks(
    pairs_path: Path = ROOT / "analysis/prg-crosstest-sampling/pairs.csv",
    selection_path: Path = ROOT / "analysis/prg-crosstest-sampling/selection.json",
) -> list[dict[str, Any]]:
    """Return deterministic list of 36 (block, origin_arm, job, trial) entries for jointly passing E55 apply blocks."""
    with pairs_path.open() as f:
        pairs = list(csv.DictReader(f))
    joint_blocks = sorted(
        int(r["block"])
        for r in pairs
        if r["task"] == "apply" and r["tdd_cross"] == "1" and r["vanilla_cross"] == "1"
    )
    sel_entries = json.loads(selection_path.read_text())
    by_ba = {(int(e["block"]), e["arm"]): e for e in sel_entries if e["task"] == "apply"}
    out: list[dict[str, Any]] = []
    for blk in joint_blocks:
        for arm in ("tdd", "vanilla"):
            e = by_ba[(blk, arm)]
            out.append(dict(
                block=blk,
                origin_arm=arm,
                source_job=e["job"],
                source_trial=e["selected_crosstest"],
            ))
    return out


def build_derived_dataset(
    jobs_dir: Path = ROOT / "jobs",
    pairs_path: Path = ROOT / "analysis/prg-crosstest-sampling/pairs.csv",
    selection_path: Path = ROOT / "analysis/prg-crosstest-sampling/selection.json",
    out_dir: Path = ROOT / DATASET_REL,
) -> list[dict[str, Any]]:
    """Compile the 36 organic E55 jpatch/apply snapshots into 3-step quoted Harbor maintenance tasks."""
    chain_dir = ROOT / "tasks/chains/jpatch"
    entries = select_joint_apply_blocks(pairs_path, selection_path)
    out_dir.mkdir(parents=True, exist_ok=True)
    index: list[dict[str, Any]] = []

    for item in entries:
        blk = item["block"]
        arm = item["origin_arm"]
        trial = item["source_trial"]
        snapshot = jobs_dir / item["source_job"] / trial / "steps/apply/artifacts/workspace"
        if not snapshot.is_dir() or not any(snapshot.iterdir()):
            raise FileNotFoundError(f"Missing E55 snapshot workspace: {snapshot}")
        shash = snapshot_hash(snapshot)
        task_name = f"jpatch__e56-b{blk:03d}__{arm}__{short_hash(trial)}"
        dst = out_dir / task_name
        if dst.exists():
            shutil.rmtree(dst)
        _write_derived_task(chain_dir, dst, SUCC_STEPS, snapshot, add_note=True, quote_steps=QUOTE_STEPS)

        # Verify expected artifacts & quoted instruction
        assert (dst / "steps/diff/workdir/.yuka_handoff/workspace").is_dir()
        assert (dst / "steps/diff/workdir/setup.sh").is_file()
        diff_instr = (dst / "steps/diff/instruction.md").read_text()
        assert "For reference, this was the previous request" in diff_instr

        handoff = dict(
            chain="jpatch",
            boundary=1,
            predecessor_steps=["apply"],
            successor_steps=SUCC_STEPS,
            quotes_earlier=True,
            snapshot_hash=shash,
            e56=dict(
                block=blk,
                origin_arm=arm,
                source_job=item["source_job"],
                source_trial=trial,
            ),
        )
        cfg = read_toml(dst / "task.toml")
        cfg.setdefault("metadata", {})["yuka_handoff"] = _strip_none(json.loads(json.dumps(handoff)))
        cfg["metadata"]["yuka_kind"] = "derived"
        cfg["task"]["name"] = f"yuka/{task_name}"
        cfg["task"]["description"] = (
            f"E56 organic amortization: continue jpatch (diff->merge->sequences) from E55 block {blk} "
            f"{arm} passing apply snapshot ({trial})."
        )
        write_toml(dst / "task.toml", cfg)
        write_json(dst / "handoff.json", handoff)
        index.append(dict(task=task_name, **handoff))

    metric_src = chain_dir / "metric.py"
    if metric_src.exists():
        shutil.copy2(metric_src, out_dir / "metric.py")
    write_json(out_dir / "index.json", index)
    return index


def schedule(index_path: Path = ROOT / DATASET_REL / "index.json"):
    """Yield (block, origin_arm, task_name, job_name) across the 18 paired blocks."""
    index = json.loads(index_path.read_text())
    by_block: dict[int, dict[str, str]] = {}
    for entry in index:
        blk = int(entry["e56"]["block"])
        arm = entry["e56"]["origin_arm"]
        by_block.setdefault(blk, {})[arm] = entry["task"]

    rng = random.Random(RNG_SEED)
    for blk in sorted(by_block):
        arms = ("vanilla", "tdd") if rng.randrange(2) == 0 else ("tdd", "vanilla")
        for arm in arms:
            task_name = by_block[blk][arm]
            job_name = f"{PREFIX}-b{blk:03d}-{arm}__terminus2__{MODEL}__vanilla"
            yield blk, arm, task_name, job_name


def _oracle_gate(dataset_dir: Path) -> dict[str, str]:
    from harbor.models.job.config import JobConfig
    from harbor.publisher.packager import Packager

    index = json.loads((dataset_dir / "index.json").read_text())
    digests = {
        e["task"]: "sha256:" + Packager.compute_content_hash(dataset_dir / e["task"])[0]
        for e in index
    }
    # Gate on first block's tdd + vanilla derived tasks (2 tasks x 3 steps = 6 oracle steps)
    first_blk = min(int(e["e56"]["block"]) for e in index)
    gate_tasks = [e["task"] for e in index if int(e["e56"]["block"]) == first_blk]
    assert len(gate_tasks) == 2

    oracle_job = Path("jobs") / f"{PREFIX}-oracle"
    if not (oracle_job / "result.json").is_file():
        cfg_path = Path("build") / PREFIX / "oracle.json"
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        base_oracle = json.loads(Path("jobs/prg-v2-oracle__oracle__none__vanilla/config.json").read_text())
        base_oracle["job_name"] = f"{PREFIX}-oracle"
        base_oracle["n_attempts"] = 1
        base_oracle["n_concurrent_trials"] = 2
        base_oracle["datasets"] = [{"path": DATASET_REL, "task_names": gate_tasks}]
        JobConfig.model_validate(base_oracle)
        cfg_path.write_text(json.dumps(base_oracle, indent=2) + "\n")
        log_path = Path("logs") / f"{PREFIX}-oracle.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("w") as log:
            subprocess.run(
                [str(ROOT / ".venv/bin/harbor"), "run", "-c", str(cfg_path), "-y"],
                stdout=log,
                stderr=subprocess.STDOUT,
                check=True,
            )

    lock_trials = json.loads((oracle_job / "lock.json").read_text())["trials"]
    lock_by_name = {t["task"]["name"]: t["task"]["digest"] for t in lock_trials}
    for task_name in gate_tasks:
        if lock_by_name.get(task_name) != digests[task_name]:
            raise ValueError(f"Oracle lock mismatch for {task_name}")
        tdirs = [
            p.parent
            for p in oracle_job.glob("*/result.json")
            if Path(json.loads((p.parent / "config.json").read_text())["task"]["path"]).name == task_name
        ]
        if len(tdirs) != 1:
            raise ValueError(f"Expected 1 oracle trial for {task_name}, got {len(tdirs)}")
        for step in SUCC_STEPS:
            sdir = tdirs[0] / "steps" / step
            reward = float(json.loads((sdir / "verifier/reward.json").read_text())["reward"])
            if reward < 1.0:
                raise ValueError(f"Oracle failed on {task_name}/{step}: reward={reward}")
            if not (sdir / "artifacts/workspace/.git/HEAD").is_file():
                raise ValueError(f"Oracle workspace missing .git on {task_name}/{step}")
    return digests


def run() -> None:
    from harbor.models.job.config import JobConfig

    dataset_dir = ROOT / DATASET_REL
    target = Path("build") / PREFIX
    target.mkdir(parents=True, exist_ok=True)
    with (target / "runner.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        template = json.loads(
            (Path("jobs") / f"prg-v2-brown-r1__terminus2__{MODEL}__vanilla/config.json").read_text()
        )
        if template["n_attempts"] != 2 or template["n_concurrent_trials"] != 2:
            raise ValueError("Expected 2 concurrent Terminus-2 vanilla attempts per job")
        if template.get("extra_instruction_paths"):
            raise ValueError("Maintainer arm must be strictly blind vanilla (no extra_instruction_paths)")

        digests = _oracle_gate(dataset_dir)
        (target / "digests.json").write_text(json.dumps(digests, indent=2) + "\n")
        roster = list(schedule(dataset_dir / "index.json"))
        n_blocks = len({blk for blk, *_ in roster})
        print(f"Verified E56 oracle gate and {len(digests)} derived tasks ({n_blocks} blocks).", flush=True)

        for blk, arm, task_name, job_name in roster:
            job = Path("jobs") / job_name
            config = dict(
                template,
                job_name=job_name,
                datasets=[{"path": DATASET_REL, "task_names": [task_name]}],
            )
            JobConfig.model_validate(config)
            cfg_path = target / f"{job_name}.json"
            payload = json.dumps(config, indent=2) + "\n"
            if cfg_path.exists() and cfg_path.read_text() != payload:
                raise ValueError(f"{cfg_path} differs from registered E56 configuration")
            cfg_path.write_text(payload)
            if (job / "result.json").is_file():
                continue
            print(f"starting block {blk} origin={arm} task={task_name}", flush=True)
            log_path = Path("logs") / f"{job_name}.log"
            log_path.parent.mkdir(parents=True, exist_ok=True)
            cmd = (
                [str(ROOT / ".venv/bin/harbor"), "job", "resume", "-p", str(job)]
                if job.is_dir()
                else [str(ROOT / ".venv/bin/harbor"), "run", "-c", str(cfg_path), "-y"]
            )
            with log_path.open("a") as log:
                subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, check=True)
        print(f"finished all {n_blocks} blocks", flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--build-only", action="store_true", help="Build derived dataset locally without running Harbor")
    args = ap.parse_args()
    if args.build_only:
        idx = build_derived_dataset()
        print(f"Built {len(idx)} E56 derived tasks in {ROOT / DATASET_REL}")
        return
    run()


if __name__ == "__main__":
    main()
