# yuka-base: shared base image for Yuka tasks. Pins checked against PyPI/GHCR on 2026-10-29
# (uv 0.13.6, uvicorn 0.54.0, fastapi 0.162.0, pytest 9.2.0, mini-swe-agent 2.4.6); bump the tag when they change.
#
# Designed to work under both Docker and Harbor's Singularity/Apptainer
# environment on HPC (TSUBAME 4.0):
#   * glibc >= 2.34 (Ubuntu 24.04) so Apptainer fakeroot fallback works on RHEL9 hosts
#   * /opt/harbor-server venv (uvicorn + fastapi) pre-baked so Harbor's singularity
#     bootstrap.sh does not need network access or pip at container start
#   * tmux + asciinema for terminal agents, git for workspace snapshots
#   * pytest in the task interpreter because HPC runs use the shared verifier mode
FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

RUN apt-get update && apt-get install -y --no-install-recommends \
        ca-certificates curl git tmux asciinema jq ripgrep \
        python3 python3-venv python3-pip build-essential \
    && rm -rf /var/lib/apt/lists/*

# Harbor singularity exec server venv (see harbor/environments/singularity/bootstrap.sh)
RUN python3 -m venv /opt/harbor-server \
    && /opt/harbor-server/bin/pip install --no-cache-dir "uvicorn==0.54.0" "fastapi==0.162.0"

# uv for fast, pinned installs inside tasks
COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /usr/local/bin/uv

# Task interpreter with pytest available for shared-mode verification
RUN pip3 install --no-cache-dir --break-system-packages "pytest==9.2.0"

# mini-swe-agent toolchain pre-baked for HPC sandboxes (Apptainer: 64 MiB writable overlay, no
# guaranteed DNS). yuka.harbor.agents:MiniSweAgentMcpFix skips Harbor's install when it finds it.
# Bump MINI_SWE_AGENT_VERSION together with the `version` kwarg in configs/experiments/*.yaml.
ARG MINI_SWE_AGENT_VERSION=2.4.6
ENV PATH="/root/.local/bin:${PATH}"
RUN uv python install 3.12 \
    && uv tool install --python 3.12 "mini-swe-agent==${MINI_SWE_AGENT_VERSION}" \
         --with 'litellm[mcp]' --with orjson --with fastapi --with mcp \
    && /root/.local/share/uv/tools/mini-swe-agent/bin/python -c 'import mcp.types' \
    && mini-swe-agent --help >/dev/null \
    && rm -rf /root/.cache/uv

RUN git config --system user.email "agent@yuka.local" \
    && git config --system user.name "yuka-agent" \
    && git config --system init.defaultBranch main \
    && git config --system --add safe.directory '*'

WORKDIR /app
