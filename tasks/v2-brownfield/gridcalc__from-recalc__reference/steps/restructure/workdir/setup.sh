#!/bin/bash
# Yuka hand-off: replace the workspace with the predecessor's snapshot. A snapshot taken from a run carries the
# run's .git. One built outside a container (the frozen reference of tasks/v2-brownfield) carries none: the
# image's repository is kept then, so the workspace stays a git repository and the predecessor's work shows as
# changes against the baseline commit, as it does after an oracle run.
set -e
WD="$(cd "$(dirname "$0")" && pwd)"
SNAP="$WD/.yuka_handoff/workspace"
if [ -d "$SNAP" ]; then
  KEEP=()
  [ -e "$SNAP/.git" ] || KEEP=(! -name .git)
  find "$WD" -mindepth 1 -maxdepth 1 ! -name .yuka_handoff ! -name setup.sh "${KEEP[@]}" -exec rm -rf {} +
  cp -a "$SNAP/." "$WD/"
  rm -rf "$WD/.yuka_handoff"
fi
rm -f "$WD/setup.sh"
