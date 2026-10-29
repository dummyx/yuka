"""Container image build helpers (Docker on a build host, SIF for Apptainer/TSUBAME)."""

from __future__ import annotations

import shlex
import subprocess
from pathlib import Path

from .tasks import BASE_IMAGE, iter_tasks

DEFAULT_CONVERTER = "quay.io/singularity/singularity:v4.3.3"


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    print("+", " ".join(shlex.quote(c) for c in cmd), flush=True)
    return subprocess.run(cmd, check=True, **kw)


def build_base(repo_root: Path, tag: str = BASE_IMAGE) -> None:
    run(["docker", "build", "-t", tag, str(repo_root / "images" / "base")])


def build_tasks(dataset_dirs: list[Path], tag: str = "latest") -> list[str]:
    images: list[str] = []
    seen: set[str] = set()
    for ds in dataset_dirs:
        for task in iter_tasks(ds):
            env_dir = task.path / "environment"
            if not (env_dir / "Dockerfile").exists() or task.image_tag in seen:
                continue
            seen.add(task.image_tag)
            image = f"{task.image_tag}:{tag}"
            run(["docker", "build", "-t", image, str(env_dir)])
            images.append(image)
    return images


def save_tars(images: list[str], out_dir: Path) -> list[Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    tars: list[Path] = []
    for image in images:
        name = image.split(":")[0].replace("/", "_")
        tar = out_dir / f"{name}.tar"
        run(["docker", "save", "-o", str(tar), image])
        tars.append(tar)
    return tars


def tars_to_sif(tars: list[Path], out_dir: Path, converter: str = DEFAULT_CONVERTER) -> list[Path]:
    """Convert docker-archive tarballs to SIF with Apptainer/Singularity running in Docker.

    Needs ``--privileged`` for mksquashfs/loop devices. Used on hosts (like ``prg``) that
    have Docker but no Apptainer; the resulting ``.sif`` files are rsynced to the cluster.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    sifs: list[Path] = []
    for tar in tars:
        sif = out_dir / (tar.stem + ".sif")
        run([
            "docker", "run", "--rm", "--privileged",
            "-v", f"{tar.parent.resolve()}:/in:ro", "-v", f"{out_dir.resolve()}:/out",
            converter, "build", "--force", f"/out/{sif.name}", f"docker-archive:///in/{tar.name}",
        ])
        sifs.append(sif)
    return sifs
