"""Task-set helpers: chain discovery, image naming and backend materialisation."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path

from .util import read_toml, write_toml

IMAGE_PREFIX = "yuka-task-"
BASE_IMAGE = "yuka-base:0.1"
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
