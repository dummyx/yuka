"""Run E54 on PRG using E50's frozen task and two existing Harbor configurations."""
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
TASK = "txnledger__from-persistence__reference"
MODEL = "qwen3.8-27b-nvfp4-rmed"
PREFIX = "prg-audit-sampling"
BLOCKS = 80


def schedule():
    rng = random.Random(20261205)
    for block in range(1, BLOCKS + 1):
        arms = ("vanilla", "tdd") if rng.randrange(2) == 0 else ("tdd", "vanilla")
        for arm in arms:
            yield block, arm, f"{PREFIX}-b{block:03d}__terminus2__{MODEL}__{arm}"


def configurations() -> dict:
    root = Path("tasks/v2-brownfield")
    digest = "sha256:" + Packager.compute_content_hash(root / TASK)[0]
    templates = {}
    for arm in ("vanilla", "tdd"):
        original = Path("jobs") / f"prg-v2-brown-r1__terminus2__{MODEL}__{arm}"
        config = json.loads((original / "config.json").read_text())
        locked = json.loads((original / "lock.json").read_text())["trials"]
        digests = [t["task"]["digest"] for t in locked if t["task"]["name"] == TASK]
        if digests != [digest, digest]:
            raise ValueError(f"{original}: task differs from the two E50 attempts")
        config["datasets"] = [{"path": str(root), "task_names": [TASK]}]
        JobConfig.model_validate(config)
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
    if prompt_hash != "8e47e89321c43f35f2512f96a7646b3d7798b0298483d44b75abacd2e0820977":
        raise ValueError("TDD prompt differs from the E54 registration copy")
    oracle = list(Path("jobs/prg-v2-oracle__oracle__none__vanilla").glob("txnledger*/steps/audit"))
    if len(oracle) != 1 or json.loads((oracle[0] / "verifier/reward.json").read_text())["reward"] != 1:
        raise ValueError("E50 task oracle missing or failed")
    if not (oracle[0] / "artifacts/workspace/.git/HEAD").is_file():
        raise ValueError("oracle workspace has no repository")
    print(f"Verified E50 task {digest} and oracle. {BLOCKS} blocks, two attempts per arm.", flush=True)
    return templates


def run() -> None:
    templates = configurations()
    target = Path("build") / PREFIX
    target.mkdir(parents=True, exist_ok=True)
    with (target / "runner.lock").open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for block, arm, name in schedule():
            job = Path("jobs") / name
            config = dict(templates[arm], job_name=name)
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
            print(f"starting block {block} arm {arm}", flush=True)
            with (Path("logs") / f"{name}.log").open("a") as log:
                subprocess.run([str(ROOT / ".venv/bin/harbor"), "run", "-c", str(path), "-y"],
                               stdout=log, stderr=subprocess.STDOUT, check=True)
            if not (job / "result.json").is_file() or len(list(job.glob("*/result.json"))) != 2:
                raise RuntimeError(f"incomplete attempt records for {job}")
        print(f"finished all {BLOCKS} blocks", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    os.chdir(ROOT)
    if args.check:
        configurations()
    else:
        run()
