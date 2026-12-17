"""Run E55 on PRG: pre-registered 3-task randomized crossover study (72 blocks, 288 attempts)
testing unprivileged mutual cross-testing vs static blind selection in two-attempt TDD and
equal-budget two-attempt vanilla across brownfield (txnledger/audit) and greenfield
(jpatch/apply, gridcalc/formulas) tasks.

All three tasks are calibrated off floor and off ceiling on PRG Terminus-2 with >90% normal
endings (E36, E48, E50, E52, E54). Tasks are interleaved round-robin across blocks 1..72 so
temporal drift cannot confound any task; arm order within each block is randomized with
Random(20261208). Every task is verified against an oracle run in a git workspace before
any model attempt begins.
"""
from __future__ import annotations

import argparse
import fcntl
import hashlib
import json
import os
import random
import subprocess
from pathlib import Path

from harbor.models.job.config import JobConfig
from harbor.publisher.packager import Packager

ROOT = Path(__file__).resolve().parents[2]
MODEL = "qwen3.8-27b-nvfp4-rmed"
PREFIX = "prg-crosstest-sampling"
BLOCKS_PER_TASK = 24

# (short_key, dataset_relpath, task_name, chain, step_name)
TASKS: tuple[tuple[str, str, str, str, str], ...] = (
    ("audit", "tasks/v2-brownfield", "txnledger__from-persistence__reference", "txnledger", "audit"),
    ("apply", "tasks/v2-greenfield", "jpatch", "jpatch", "apply"),
    ("formulas", "tasks/v2-greenfield", "gridcalc", "gridcalc", "formulas"),
)
BLOCKS = BLOCKS_PER_TASK * len(TASKS)  # 72 blocks = 288 attempts
TDD_PROMPT_SHA256 = "8e47e89321c43f35f2512f96a7646b3d7798b0298483d44b75abacd2e0820977"


def schedule():
    """Yield (block_id, task_key, dataset_path, task_name, chain, step_name, arm, job_name)."""
    rng = random.Random(20261208)
    block = 0
    for _round in range(BLOCKS_PER_TASK):
        for key, dataset, task_name, chain, step in TASKS:
            block += 1
            arms = ("vanilla", "tdd") if rng.randrange(2) == 0 else ("tdd", "vanilla")
            for arm in arms:
                yield (
                    block,
                    key,
                    dataset,
                    task_name,
                    chain,
                    step,
                    arm,
                    f"{PREFIX}-b{block:03d}-{key}__terminus2__{MODEL}__{arm}",
                )


def _oracle_gate() -> dict[str, str]:
    """Run (or verify existing) oracle on all 3 tasks in Docker; return {task_key: content_digest}."""
    digests: dict[str, str] = {}
    for key, dataset, task_name, _chain, _step in TASKS:
        tdir = Path(dataset) / task_name
        if not tdir.is_dir():
            raise FileNotFoundError(f"Missing task directory: {tdir}")
        digests[key] = "sha256:" + Packager.compute_content_hash(tdir)[0]

    oracle_job = Path("jobs") / f"{PREFIX}-oracle"
    if not (oracle_job / "result.json").is_file():
        cfg_path = Path("build") / PREFIX / "oracle.json"
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        # Borrow exact docker environment settings from E50 oracle config
        base_oracle = json.loads(Path("jobs/prg-v2-oracle__oracle__none__vanilla/config.json").read_text())
        base_oracle["job_name"] = f"{PREFIX}-oracle"
        base_oracle["n_attempts"] = 1
        base_oracle["n_concurrent_trials"] = 3
        by_ds: dict[str, list[str]] = {}
        for _key, dataset, task_name, _c, _s in TASKS:
            by_ds.setdefault(dataset, []).append(task_name)
        base_oracle["datasets"] = [{"path": ds, "task_names": names} for ds, names in by_ds.items()]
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
    for key, _dataset, task_name, _chain, step in TASKS:
        if lock_by_name.get(task_name) != digests[key]:
            raise ValueError(f"Oracle lock mismatch for {task_name}: {lock_by_name.get(task_name)} != {digests[key]}")
        matches = [
            p.parent / "steps" / step
            for p in oracle_job.glob("*/result.json")
            if Path(json.loads((p.parent / "config.json").read_text())["task"]["path"]).name == task_name
        ]
        if len(matches) != 1:
            raise ValueError(f"Expected 1 oracle trial for {task_name}, found {len(matches)}")
        reward = json.loads((matches[0] / "verifier/reward.json").read_text())["reward"]
        if float(reward) < 1.0:
            raise ValueError(f"Oracle failed on {task_name}: reward={reward}")
        if not (matches[0] / "artifacts/workspace/.git/HEAD").is_file():
            raise ValueError(f"Oracle workspace missing .git repository for {task_name}")
    return digests


def configurations(*, run_oracle: bool = True) -> tuple[dict, dict[str, str]]:
    """Build and validate vanilla & tdd base Harbor templates from E50's locked Terminus-2 configs."""
    templates = {}
    for arm in ("vanilla", "tdd"):
        original = Path("jobs") / f"prg-v2-brown-r1__terminus2__{MODEL}__{arm}"
        config = json.loads((original / "config.json").read_text())
        templates[arm] = config
    a, b = templates["vanilla"], templates["tdd"]
    skip = {"job_name", "extra_instruction_paths"}
    if {k: v for k, v in a.items() if k not in skip} != {k: v for k, v in b.items() if k not in skip}:
        raise ValueError("E50 configurations differ beyond the strategy prompt")
    if a["n_attempts"] != 2 or a["n_concurrent_trials"] != 2:
        raise ValueError("expected two concurrent attempts per arm")
    if a.get("extra_instruction_paths") or [Path(p).name for p in b["extra_instruction_paths"]] != ["tdd.md"]:
        raise ValueError("unexpected prompt configuration")
    prompt_hash = hashlib.sha256(Path(b["extra_instruction_paths"][0]).read_bytes()).hexdigest()
    if prompt_hash != TDD_PROMPT_SHA256:
        raise ValueError(f"TDD prompt hash {prompt_hash} differs from registered {TDD_PROMPT_SHA256}")

    digests = _oracle_gate() if run_oracle else {
        key: "sha256:" + Packager.compute_content_hash(Path(dataset) / task_name)[0]
        for key, dataset, task_name, _c, _s in TASKS
    }
    print(f"Verified E55 tasks {digests} and oracle. {BLOCKS} blocks ({BLOCKS_PER_TASK}/task), 2 attempts/arm.", flush=True)
    return templates, digests


def run() -> None:
    target = Path("build") / PREFIX
    target.mkdir(parents=True, exist_ok=True)
    with (target / "runner.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        templates, digests = configurations(run_oracle=True)
        (target / "digests.json").write_text(json.dumps(digests, indent=2) + "\n")
        for block, key, dataset, task_name, _chain, _step, arm, name in schedule():
            job = Path("jobs") / name
            config = dict(
                templates[arm],
                job_name=name,
                datasets=[{"path": dataset, "task_names": [task_name]}],
            )
            JobConfig.model_validate(config)
            path = target / f"{name}.json"
            payload = json.dumps(config, indent=2) + "\n"
            if path.exists() and path.read_text() != payload:
                raise ValueError(f"configuration changed for {name}")
            if not path.exists():
                path.write_text(payload)
            if job.exists():
                if (job / "result.json").is_file() and len(list(job.glob("*/result.json"))) == 2:
                    continue
                raise RuntimeError(f"interrupted job {job}; inspect unfinished attempts before resuming")
            print(f"starting block {block:02d}/{BLOCKS} task={key} arm={arm}", flush=True)
            with (Path("logs") / f"{name}.log").open("a") as log:
                subprocess.run(
                    [str(ROOT / ".venv/bin/harbor"), "run", "-c", str(path), "-y"],
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    check=True,
                )
            if not (job / "result.json").is_file() or len(list(job.glob("*/result.json"))) != 2:
                raise RuntimeError(f"incomplete attempt records for {job}")
        print(f"finished all {BLOCKS} blocks", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify templates, prompt hash, and oracle gate")
    args = parser.parse_args()
    os.chdir(ROOT)
    if args.check:
        configurations(run_oracle=True)
    else:
        run()
