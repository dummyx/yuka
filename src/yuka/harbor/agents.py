"""Harbor agent variants used by Yuka (selected with ``import_path`` in experiment files)."""

from __future__ import annotations

import shlex

from harbor.agents.installed.mini_swe_agent import _MINI_SWE_AGENT_PYTHON_VERSION, MiniSweAgent
from harbor.environments.base import BaseEnvironment


class MiniSweAgentMcpFix(MiniSweAgent):
    """mini-swe-agent whose toolchain also contains the ``mcp`` package.

    Observed 2026-10-28 with Harbor 0.25 / mini-swe-agent 2.4.6 and latest: LiteLLM's
    chat-completions path imports ``litellm.responses.mcp`` which needs ``mcp``, and the
    ``litellm[mcp]`` extra Harbor requests does not pull it in, so every run died with
    ``ModuleNotFoundError: No module named 'mcp'``. This subclass re-runs the tool install
    with ``--with mcp`` on top of Harbor's own install. Everything else (options, ATIF
    conversion, model connection) is inherited; ``name()`` stays ``mini-swe-agent`` so labels
    and trajectories are unchanged.
    """

    async def install(self, environment: BaseEnvironment) -> None:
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
