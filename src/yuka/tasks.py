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


def _same_tree(a: Path, b: Path) -> bool:
    """True if both directories hold the same relative paths with the same bytes and permission bits."""
    def listing(root: Path) -> dict[str, Path]:
        return {str(q.relative_to(root)): q for q in sorted(root.rglob("*"))}

    la, lb = listing(a), listing(b)
    if la.keys() != lb.keys():
        return False
    for rel, qa in la.items():
        qb = lb[rel]
        if qa.is_dir() != qb.is_dir() or (qa.stat().st_mode & 0o777) != (qb.stat().st_mode & 0o777):
            return False
        if qa.is_file() and qa.read_bytes() != qb.read_bytes():
            return False
    return True


# -- earlier requests, quoted in later steps -----------------------------------------------
#
# Every step of a chain runs in a new session that sees only its own instruction, and so does the successor of a
# hand-off. Without the earlier requests it cannot know what the code it finds is supposed to do (audit experiment,
# docs/tsubame.md, 2026-11-19: with the earlier request quoted a successor repaired failed first steps in 16 of 44
# runs against 6 of 44). From 2026-11-19 a later step's instruction therefore ends with the earlier requests,
# quoted for reference. The chain sources keep each request once; the quotes are added when a dataset is built
# (`materialize`) and when hand-off tasks are compiled.

NOTE_MARK = "\n\n---\n*Note:* this request continues work on an existing codebase."
CHAIN_NOTE = NOTE_MARK + "\n"


def own_request(text: str) -> str:
    """A step's instruction without the note and the quoted earlier requests that a build may have added."""
    cut = text.find(NOTE_MARK)
    return (text if cut < 0 else text[:cut]).rstrip()


def quote_requests(requests: list[str]) -> str:
    """The earlier requests as a block to put at the end of an instruction, after a note; "" if there are none."""
    if not requests:
        return ""

    def quoted(text: str) -> str:
        return "\n".join(("> " + line).rstrip() for line in text.strip().splitlines())
    if len(requests) == 1:
        return "\nFor reference, this was the previous request:\n\n" + quoted(requests[0]) + "\n"
    blocks = [f"Request {i}:\n\n{quoted(r)}" for i, r in enumerate(requests, 1)]
    return "\nFor reference, these were the previous requests, in order:\n\n" + "\n\n".join(blocks) + "\n"


def quote_earlier_steps(task_dir: Path, steps: list[str] | tuple[str, ...]) -> None:
    """Rewrite the instructions of a chain's later steps so that each ends with the earlier requests. Idempotent."""
    own = [own_request((Path(task_dir) / "steps" / s / "instruction.md").read_text()) for s in steps]
    for i, step in enumerate(steps):
        text = own[i] + ("\n" if i == 0 else CHAIN_NOTE + quote_requests(own[:i]))
        (Path(task_dir) / "steps" / step / "instruction.md").write_text(text)


def materialize(dataset_dir: Path, out_dir: Path, *, image_for: dict[str, str] | None = None,
                sif_dir: Path | None = None, tag: str = "latest", quote_earlier: bool = True) -> list[Path]:
    """Copy a dataset, pinning ``[environment].docker_image`` per task.

    For Harbor's singularity backend ``docker_image`` must point to a registry image or an
    absolute ``.sif`` path, because no image is built at run time. ``sif_dir`` makes every
    task use ``<sif_dir>/<image_tag>.sif``; ``image_for`` overrides individual chains.

    With ``quote_earlier`` (default) every later step of a chain ends with the earlier requests, quoted
    (``metadata.yuka_quote_earlier`` records it). Hand-off tasks are left as compiled: they do not hold the
    earlier steps, and `yuka handoff compile` has already written their quotes.
    """
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []
    # Each task is built in a staging directory next to the dataset (never inside it, where a job listing the
    # dataset would see it as a task) and swapped in only if it differs: a task that is already up to date is not
    # touched, so re-materialising (the CPU rehearsal does) cannot pull a task from under a running job.
    staging = out_dir.parent / f".{out_dir.name}.staging"
    if staging.exists():
        shutil.rmtree(staging)
    for task in iter_tasks(dataset_dir):
        final = out_dir / task.name
        dst = staging / task.name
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
        if task.is_chain and task.kind != "derived":
            if quote_earlier:
                quote_earlier_steps(dst, task.steps)
            cfg.setdefault("metadata", {})["yuka_quote_earlier"] = bool(quote_earlier)
        write_toml(dst / "task.toml", cfg)
        if final.exists() and _same_tree(dst, final):
            shutil.rmtree(dst)
        else:
            if final.exists():
                old = staging / f"{task.name}.old"
                final.rename(old)
                dst.rename(final)
                shutil.rmtree(old)
            else:
                dst.rename(final)
        written.append(final)
    shutil.rmtree(staging, ignore_errors=True)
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
