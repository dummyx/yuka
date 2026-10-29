#!/bin/bash
# Build all images on a Docker host and (optionally) export tarballs + SIFs for TSUBAME.
#   build_all.sh                 -> docker images only
#   build_all.sh --tars DIR      -> also docker save
#   build_all.sh --sif DIR       -> also convert to .sif via Apptainer-in-Docker (privileged)
set -euo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.local/bin:$PATH"
uv run yuka images build "$@"
