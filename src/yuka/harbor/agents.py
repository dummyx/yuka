"""Harbor agent variants used by Yuka (selected with ``import_path`` in experiment files)."""

from __future__ import annotations

import shlex

from harbor.agents.installed.mini_swe_agent import _MINI_SWE_AGENT_PYTHON_VERSION, MiniSweAgent
from harbor.environments.base import BaseEnvironment

# Printed by the probe when the task image already ships the toolchain (images/base/Dockerfile).
_PREBAKED_MARK = "YUKA_MSWEA_PREBAKED"


class MiniSweAgentMcpFix(MiniSweAgent):
    """mini-swe-agent whose toolchain also contains the ``mcp`` package, pre-baked when possible.

    Observed 2026-10-28 with Harbor 0.25 / mini-swe-agent 2.4.6 and latest: LiteLLM's
    chat-completions path imports ``litellm.responses.mcp`` which needs ``mcp``, and the
    ``litellm[mcp]`` extra Harbor requests does not pull it in, so every run died with
    ``ModuleNotFoundError: No module named 'mcp'``. This subclass re-runs the tool install
    with ``--with mcp`` on top of Harbor's own install.

    When the image already contains the toolchain (``yuka-base`` bakes mini-swe-agent with
    ``mcp`` into ``/root/.local``), the whole install is skipped: Harbor's Apptainer sandboxes
    on TSUBAME have a 64 MiB writable overlay and no guaranteed DNS, so a 300 MB ``uv tool
    install`` at trial start cannot work there. If ``version`` is pinned, the pre-baked
    version must match or the normal install runs. Everything else (options, ATIF
    conversion, model connection) is inherited; ``name()`` stays ``mini-swe-agent``.
    """

    async def _prebaked_version(self, environment: BaseEnvironment) -> str | None:
        result = await self.exec_as_agent(
            environment,
            command=(
                'export PATH="$HOME/.local/bin:$PATH"; '
                'py="$HOME/.local/share/uv/tools/mini-swe-agent/bin/python"; '
                'if command -v mini-swe-agent >/dev/null 2>&1 && "$py" -c \'import mcp.types\' >/dev/null 2>&1; '
                # `mini-swe-agent --version` is not an option in 2.x; ask the installed distribution instead.
                f'then echo "{_PREBAKED_MARK} $("$py" -c \'from importlib.metadata import version; print(version("mini-swe-agent"))\' 2>/dev/null)"; fi; true'
            ),
        )
        out = getattr(result, "stdout", "") or ""
        for line in out.splitlines():
            if line.startswith(_PREBAKED_MARK):
                return line[len(_PREBAKED_MARK):].strip()  # e.g. "2.4.6"; "" when unknown
        return None

    async def install(self, environment: BaseEnvironment) -> None:
        baked = await self._prebaked_version(environment)
        if baked is not None and (not self._version or baked == self._version):
            self.logger.info(f"mini-swe-agent {baked or '(unknown version)'} pre-baked in image; skipping install")
            return
        await super().install(environment)
        version_spec = f"=={self._version}" if self._version else ""
        python_version = shlex.quote(_MINI_SWE_AGENT_PYTHON_VERSION)
        await self.exec_as_agent(
            environment,
            command=(
                'export PATH="$HOME/.local/bin:$PATH" && '
                f"uv tool install --python {python_version} mini-swe-agent{version_spec} "
                "--with 'litellm[mcp]' --with orjson --with fastapi --with mcp && "
                "mini-swe-agent --help >/dev/null && "
                "$HOME/.local/share/uv/tools/mini-swe-agent/bin/python -c 'import mcp.types'"
            ),
        )
