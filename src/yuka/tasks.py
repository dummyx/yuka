"""Task-set helpers: chain discovery, image naming and backend materialisation."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from .util import read_toml, write_toml

IMAGE_PREFIX = "yuka-task-"
BASE_IMAGE = "yuka-base:0.2"
SKIP_COPY = {".pytest_cache", "__pycache__", ".ruff_cache", ".venv"}


@dataclass(frozen=True)
class TaskInfo:
    path: Path
    name: str
    kind: str
    steps: tuple[str, ...]
    docker_image: str | None
    chain: str  # the chain (image) this task derives from; == name for primary tasks

    @property
    def is_chain(self) -> bool:
        return self.kind == "chain"

    @property
    def image_tag(self) -> str:
        return f"{IMAGE_PREFIX}{self.chain}"


def load_task(task_dir: Path) -> TaskInfo:
    task_dir = Path(task_dir)
    cfg = read_toml(task_dir / "task.toml")
    meta = cfg.get("metadata", {})
    steps = tuple(s["name"] for s in cfg.get("steps", []))
    handoff = meta.get("yuka_handoff") or {}
    chain = handoff.get("chain") or task_dir.name
    return TaskInfo(
        path=task_dir, name=task_dir.name, kind=meta.get("yuka_kind", "task"), steps=steps,
        docker_image=cfg.get("environment", {}).get("docker_image"), chain=chain,
    )


def iter_tasks(dataset_dir: Path) -> list[TaskInfo]:
    out: list[TaskInfo] = []
    for child in sorted(Path(dataset_dir).iterdir()):
        if child.is_dir() and (child / "task.toml").exists():
            out.append(load_task(child))
    return out


def copy_task(src: Path, dst: Path) -> None:
    shutil.copytree(src, dst, ignore=shutil.ignore_patterns(*SKIP_COPY), dirs_exist_ok=True)


def materialize(dataset_dir: Path, out_dir: Path, *, image_for: dict[str, str] | None = None,
                sif_dir: Path | None = None, tag: str = "latest") -> list[Path]:
    """Copy a dataset, pinning ``[environment].docker_image`` per task.

    For Harbor's singularity backend ``docker_image`` must point to a registry image or an
    absolute ``.sif`` path, because no image is built at run time. ``sif_dir`` makes every
    task use ``<sif_dir>/<image_tag>.sif``; ``image_for`` overrides individual chains.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    for task in iter_tasks(dataset_dir):
        dst = out_dir / task.name
        if dst.exists():
            shutil.rmtree(dst)
        copy_task(task.path, dst)
        cfg = read_toml(dst / "task.toml")
        env = cfg.setdefault("environment", {})
        image = None
        if image_for and task.chain in image_for:
            image = image_for[task.chain]
        elif task.docker_image and not (dst / "environment").exists():
            image = task.docker_image  # public image task: keep as is
        elif sif_dir is not None:
            image = str(Path(sif_dir) / f"{task.image_tag}.sif")
        else:
            image = f"{task.image_tag}:{tag}"
        env["docker_image"] = image
        write_toml(dst / "task.toml", cfg)
        written.append(dst)
    for extra in ("metric.py",):
        src = Path(dataset_dir) / extra
        if src.exists():
            shutil.copy2(src, out_dir / extra)
    return written


# -- reference-solution checks ------------------------------------------------------------


@dataclass
class StepCheck:
    """Outcome of running one step's hidden suite against reference workspaces."""

    chain: str
    step: str
    reference: dict  # reward.json of the cumulative reference workspace (must be a full pass)
    predecessor: dict  # reward.json of the previous step's reference (must not pass this step)

    @property
    def ok(self) -> bool:
        return self.reference.get("reward") == 1 and self.predecessor.get("step_pass") == 0


def reference_workspace(chain_dir: Path, step: str, out: Path) -> Path:
    """Materialise ``environment/repo`` plus the step's cumulative ``solution/files``."""
    if out.exists():
        shutil.rmtree(out)
    shutil.copytree(chain_dir / "environment" / "repo", out)
    files = chain_dir / "steps" / step / "solution" / "files"
    if files.is_dir():
        shutil.copytree(files, out, dirs_exist_ok=True)
    return out


def run_hidden_suite(chain_dir: Path, step: str, workspace: Path, out: Path, python: str | None = None) -> dict:
    """Run ``tests/run_tests.py --suite <step>`` against ``workspace`` and return reward.json."""
    import json
    import subprocess
    import sys

    out.mkdir(parents=True, exist_ok=True)
    cmd = [python or sys.executable, str(chain_dir / "tests" / "run_tests.py"), "--suite", step,
           "--workdir", str(workspace), "--out", str(out)]
    subprocess.run(cmd, check=True, capture_output=True, text=True, timeout=1800)
    return json.loads((out / "reward.json").read_text())


def check_chain(chain_dir: Path, work: Path, python: str | None = None) -> list[StepCheck]:
    """Verify a chain's reference solutions outside Docker.

    For every step, the cumulative reference workspace must fully pass the step's verifier
    (current suite plus regression), and the previous step's reference (the initial repo for
    the first step) must *not* pass the current suite, so that each step adds real work.
    """
    info = load_task(chain_dir)
    checks = []
    previous = reference_workspace(chain_dir, "__repo__", work / "repo")
    for step in info.steps:
        current = reference_workspace(chain_dir, step, work / step)
        ref = run_hidden_suite(chain_dir, step, current, work / f"out-{step}-reference", python)
        pred = run_hidden_suite(chain_dir, step, previous, work / f"out-{step}-predecessor", python)
        checks.append(StepCheck(chain=chain_dir.name, step=step, reference=ref, predecessor=pred))
        previous = current
    return checks
