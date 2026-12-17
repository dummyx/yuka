"""Environment variants for Harbor.

``DockerSafeNames`` works around a naming defect seen on prg on 2026-11-12. Harbor names a trial
``task_name[:32].rstrip('_-')`` plus ``__<id>`` and the Docker environment's Compose project
``<trial>__env``, replacing every character Compose does not allow with ``-``. A task name whose
32nd character is a dot (``jpatch__from-apply__mswea-qwen3.8-…``) therefore becomes
``…mswea-qwen3-__<id>__env``, and Docker rejects the image tag built from it ("invalid reference
format": a name component may not join ``-`` and ``_``). The trial fails at ``docker compose build``
within a second. Singularity is not affected.

``SingularityPrebaked`` guards Harbor 0.25.0's ``singularity/bootstrap.sh`` unconditional
``apt-get update -qq`` (lines 11-13) so pre-baked Yuka SIFs that already include
``/usr/bin/python3``, ``/opt/harbor-server/bin/python3``, ``tmux``, and ``asciinema`` skip
networked ``apt-get update`` completely (preventing 900 s ``EnvironmentStartTimeoutError`` stalls
during TSUBAME outbound-NAT congestion and saving ~35-45 MiB in the 64 MiB ``--writable-tmpfs``
overlay), while bounding fallback ``apt-get update`` to 30 s on non-prebaked images.

Use from an experiment with ``environment: {type: docker, extra: {import_path:
"yuka.harbor.envs:DockerSafeNames"}}`` (or automatic default for ``type: singularity`` in
``yuka.matrix.expand``).
"""

from __future__ import annotations

import re
from pathlib import Path

from harbor.environments.docker.docker import DockerEnvironment
from harbor.environments.singularity.singularity import SingularityEnvironment

_UNCONDITIONAL_APT_UPDATE = (
    "if command -v apt-get >/dev/null 2>&1; then\n"
    "  apt-get update -qq 2>/dev/null || true\n"
    "fi"
)
_GUARDED_APT_UPDATE = (
    "if command -v apt-get >/dev/null 2>&1 && { [ ! -x /usr/bin/python3 ] "
    "|| [ ! -x /opt/harbor-server/bin/python3 ] || ! command -v tmux >/dev/null 2>&1 "
    "|| ! command -v asciinema >/dev/null 2>&1; }; then\n"
    "  timeout 30 apt-get update -qq 2>/dev/null || true\n"
    "fi"
)


def docker_safe_session_id(session_id: str) -> str:
    """Drop what Compose would turn into ``-``, then any ``-`` left next to an underscore."""
    safe = re.sub(r"[^A-Za-z0-9_-]", "", session_id)
    return re.sub(r"-+(?=_)|(?<=_)-+", "", safe)


class DockerSafeNames(DockerEnvironment):
    def __init__(self, *args, session_id: str, **kwargs):
        super().__init__(*args, session_id=docker_safe_session_id(session_id), **kwargs)


def guard_bootstrap_apt_update(bootstrap_path: Path) -> bool:
    """Patch a staged Harbor ``bootstrap.sh`` so pre-baked SIFs skip ``apt-get update -qq``."""
    text = bootstrap_path.read_text()
    if _GUARDED_APT_UPDATE in text:
        return True
    if _UNCONDITIONAL_APT_UPDATE not in text:
        return False
    bootstrap_path.write_text(text.replace(_UNCONDITIONAL_APT_UPDATE, _GUARDED_APT_UPDATE, 1))
    bootstrap_path.chmod(0o755)
    return True


class SingularityPrebaked(SingularityEnvironment):
    """Skip Harbor's unconditional ``apt-get update -qq`` on pre-baked Yuka SIFs."""

    def _reserve_port(self):
        if self._staging_dir is not None:
            bs = self._staging_dir / "bootstrap.sh"
            if bs.is_file():
                guard_bootstrap_apt_update(bs)
        return super()._reserve_port()
