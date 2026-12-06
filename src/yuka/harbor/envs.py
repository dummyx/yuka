"""Environment variants for Harbor.

``DockerSafeNames`` works around a naming defect seen on prg on 2026-11-12. Harbor names a trial
``task_name[:32].rstrip('_-')`` plus ``__<id>`` and the Docker environment's Compose project
``<trial>__env``, replacing every character Compose does not allow with ``-``. A task name whose
32nd character is a dot (``jpatch__from-apply__mswea-qwen3.8-…``) therefore becomes
``…mswea-qwen3-__<id>__env``, and Docker rejects the image tag built from it ("invalid reference
format": a name component may not join ``-`` and ``_``). The trial fails at ``docker compose build``
within a second. Singularity is not affected.

Use it from an experiment with ``environment: {type: docker, extra: {import_path:
"yuka.harbor.envs:DockerSafeNames"}}``.
"""

from __future__ import annotations

import re

from harbor.environments.docker.docker import DockerEnvironment


def docker_safe_session_id(session_id: str) -> str:
    """Drop what Compose would turn into ``-``, then any ``-`` left next to an underscore."""
    safe = re.sub(r"[^A-Za-z0-9_-]", "", session_id)
    return re.sub(r"-+(?=_)|(?<=_)-+", "", safe)


class DockerSafeNames(DockerEnvironment):
    def __init__(self, *args, session_id: str, **kwargs):
        super().__init__(*args, session_id=docker_safe_session_id(session_id), **kwargs)
