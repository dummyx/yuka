#!/bin/bash
# One-time setup on a TSUBAME 4.0 login node (light work only: installs into $HOME, no builds).
#   ssh tsubame 'bash -s' < scripts/tsubame/setup_home.sh
set -euo pipefail
# Login nodes cap a user at ~150 threads/processes: keep uv's thread pools small.
export RAYON_NUM_THREADS=4 UV_CONCURRENT_DOWNLOADS=4 UV_CONCURRENT_INSTALLS=4 UV_CONCURRENT_BUILDS=1
GROUP=${YUKA_GROUP:-tga-aca-bench}
GS=/gs/bs/$GROUP/yuka
if ! mkdir -p "$GS"/{sif,jobs,models,hf-cache,tars,logs} 2>/dev/null; then
  GS=$HOME/yuka-gs
  echo "WARN: no writable group disk; using $GS (home quota is 125 GB - fine for smoke tests, not for models)"
  mkdir -p "$GS"/{sif,jobs,models,hf-cache,tars,logs}
fi
if [ ! -f "$HOME/yuka/configs/tsubame.env" ] && [ -f "$HOME/yuka/configs/tsubame.env.example" ]; then
  sed "s#/gs/bs/\$YUKA_GROUP/yuka#$GS#" "$HOME/yuka/configs/tsubame.env.example" > "$HOME/yuka/configs/tsubame.env"
  echo "wrote $HOME/yuka/configs/tsubame.env (YUKA_GS=$GS)"
fi
if ! command -v uv >/dev/null 2>&1; then
  curl -LsSf https://astral.sh/uv/install.sh | sh
fi
export PATH="$HOME/.local/bin:$PATH"
uv python install 3.12
uv tool install --python 3.12 "harbor==0.25.0"
if [ -d "$HOME/yuka" ]; then
  (cd "$HOME/yuka" && uv sync --extra analysis --python 3.12)
fi
echo "harbor: $(harbor --version 2>/dev/null || echo missing)"
echo "apptainer: $(apptainer --version)"
echo "Add to ~/.bashrc:  export PATH=\$HOME/.local/bin:\$PATH"
