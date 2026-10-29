#!/bin/bash
# On prg: create the venv, install harbor + yuka, build the base and task images.
set -euo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.local/bin:$PATH"
uv sync --extra dev --extra analysis
uv run yuka images build
uv run yuka tasks list
