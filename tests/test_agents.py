"""Yuka's mini-swe-agent wrapper: exec budget and pre-baked toolchain detection."""

from __future__ import annotations

import asyncio
from types import SimpleNamespace

import pytest

from yuka.harbor.agents import _PREBAKED_MARK, _SLOW_MARK, MiniSweAgentMcpFix, SlowExecAgent


class FakeEnv:
    """Records exec calls; answers the pre-baked probe."""

    def __init__(self):
        self.calls = []

    async def exec(self, command, user=None, env=None, cwd=None, timeout_sec=None):
        self.calls.append({"command": command, "timeout_sec": timeout_sec})
        out = f"{_PREBAKED_MARK} 2.4.6\n" if _PREBAKED_MARK in command else ""
        return SimpleNamespace(return_code=0, stdout=out, stderr="")


def _agent(**kw):
    kw.setdefault("version", "2.4.6")
    return MiniSweAgentMcpFix(logs_dir="/tmp/yuka-test-logs", model_name="openai/x", **kw)


def test_exec_gets_a_budget_above_the_singularity_default():
    # Harbor's singularity backend times one exec out after 600 s unless timeout_sec is set;
    # mini-swe-agent is a single exec, so every call must carry a budget above the task's agent timeout.
    env = FakeEnv()
    asyncio.run(_agent()._prebaked_version(env))
    assert env.calls and all(c["timeout_sec"] == 7200 for c in env.calls)

    env = FakeEnv()
    asyncio.run(_agent(exec_timeout_sec=3600).exec_as_agent(env, command="true"))
    assert env.calls[-1]["timeout_sec"] == 3600
    asyncio.run(_agent().exec_as_agent(env, command="true", timeout_sec=5))
    assert env.calls[-1]["timeout_sec"] == 5, "an explicit per-call timeout wins"


def test_prebaked_toolchain_skips_install():
    env = FakeEnv()
    asyncio.run(_agent().install(env))
    assert len(env.calls) == 1 and "uv tool install" not in env.calls[0]["command"]


@pytest.mark.parametrize("version", ["2.4.5", None])
def test_probe_reports_the_baked_version(version):
    env = FakeEnv()
    assert asyncio.run(_agent(version=version)._prebaked_version(env)) == "2.4.6"


def test_slow_exec_agent_passes_budget_and_fails_on_truncation():
    class Env(FakeEnv):
        ok = True

        async def exec(self, command, user=None, env=None, cwd=None, timeout_sec=None):
            self.calls.append({"command": command, "timeout_sec": timeout_sec})
            return SimpleNamespace(return_code=0 if self.ok else 124, stdout=f"{_SLOW_MARK}\n" if self.ok else "", stderr=None)

    env = Env()
    agent = SlowExecAgent(logs_dir="/tmp/yuka-test-logs", sleep_sec=5)
    asyncio.run(agent.run("x", env, None))
    assert env.calls[0]["timeout_sec"] == 7200 and env.calls[0]["command"].startswith("sleep 5 ")
    env.ok = False
    with pytest.raises(RuntimeError, match="cuts long execs short"):
        asyncio.run(agent.run("x", env, None))
    assert SlowExecAgent.name() == "slow-exec"
