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
# Pinned by digest (2026-11-15): the 24.04 tag moved in November, and an unpinned rebuild gave a base 70 MB larger
# with newer apt packages and newer unpinned dependencies of the mini-swe-agent toolchain, under the same
# yuka-base:0.2 tag. This digest is the one every SIF on TSUBAME was built from (2026-10-29). The layers below it
# are reproduced only from the build cache on prg; apt and `uv tool install` are not pinned, so without that cache
# the tarballs and SIFs are the record, not this file.
FROM ubuntu:24.04@sha256:24737cef17f4e22b1977df7d9a05e77c4e28b7da5b8911f8d8ccda136bf3573c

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
