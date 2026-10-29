#!/bin/bash
# End-to-end pipeline smoke test on prg (Docker):
#   1. oracle over dev + chain tasks   2. hand-off compile (human predecessors)
#   3. oracle over the derived tasks   4. analysis report
set -euo pipefail
cd "$(dirname "$0")/../.."
export PATH="$HOME/.local/bin:$PATH"
N=${N_CONCURRENT:-2}
uv run yuka matrix configs/experiments/prg-oracle.yaml --out configs/harbor/generated/prg-oracle
uv run harbor run -c configs/harbor/generated/prg-oracle/prg-oracle__oracle__none__vanilla.yaml -n "$N" -y
uv run yuka handoff compile --job jobs/prg-oracle__oracle__none__vanilla --out tasks/derived/smoke \
  --manifest configs/harbor/generated/prg-oracle/manifest.json
uv run harbor run -p tasks/derived/smoke -a oracle -n "$N" -y --job-name smoke-derived-oracle
uv run yuka analyze jobs/prg-oracle__oracle__none__vanilla jobs/smoke-derived-oracle --out analysis/smoke \
  --manifest configs/harbor/generated/prg-oracle/manifest.json
sed -n 1,60p analysis/smoke/report.md
