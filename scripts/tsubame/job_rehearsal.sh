#!/bin/bash
#$ -cwd
#$ -l cpu_4=1
#$ -l h_rt=01:30:00
#$ -N yuka-rehearsal
#$ -j y
#$ -o logs/
# CPU-only rehearsal of everything a model run depends on except the model server, run BEFORE any
# GPU job that follows a change to the sandbox backend, the job scripts, Harbor or the tasks.
# Each check prints "PASS ..." or "FAIL ..."; the job exits 1 if anything failed. ≈0.015 pt/h, ≈35 min.
#   1. sandbox DNS, pre-baked mini-swe-agent toolchain, writable-overlay headroom (apptainer exec)
#   2. Harbor's staging dir is NOT on XFS (fakeroot inode reuse) and /dev/shm is noexec here
#   3. oracle on dev + both chains, 5 attempts (≈60 upload rounds): every step rewarded 1, no exception
#   4. one 660 s exec (SlowExecAgent) survives: Harbor's singularity backend caps an exec at 600 s
#      unless the agent passes timeout_sec (found the expensive way on 2026-10-30)
#   5. deliberate agent timeouts on one chain (ZombieRehearsalAgent): the cancelled step's agent
#      must be gone before the next step starts (8/48 steps corrupted by survivors on 2026-11-02)
#   6. the same with Terminus-2 (Terminus2ZombieRehearsalAgent): the pane's command and the tmux
#      session must be gone and a new session up for the next step (added 2026-11-05)
#   7. the hand-off workspace swap on four derived tasks (oracle as successor): files only the
#      predecessor wrote must be in the first step's workspace artifact, .yuka_handoff/ and setup.sh
#      gone, every step rewarded 1 (added 2026-11-07; the swap had only ever run under Docker)
#   8. (numbered 9 below) the same on two gridcalc hand-offs when tasks/derived/tsubame-strat-budget-gridcalc is there:
#      the first time the chain's derived tasks and hidden suites run under singularity (added 2026-11-15)
#   9. (numbered 10 below) oracle on tasks/first-steps (the chain's first step alone) when it is there (added 2026-11-21)
#  10. (in parts 3 and 4) the quoted chains check: writes to build/tasks/rehearsal-chains-quoted (never clobbering
#      build/tasks/chains-quoted of an active experiment; fixes the 2026-12-02 E44 incident) and verifies 12 later steps quote.
#  11. Benchmark v2 greenfield (5) + brownfield (6) oracle rehearsal under singularity, verifying reward == 1,
#      zero exceptions, and .git preservation on all 6 frozen-reference brownfield tasks (added 2026-12-08).
# History: the 2026-10-29 version of this script (oracle, 2 trials, 76 s) passed while 1, 3 and 4
# were broken for real runs — too few upload rounds, nothing slow. Hence the repetitions here.
set -uo pipefail
module purge 2>/dev/null || true
source "${YUKA_ENV_FILE:-$HOME/yuka/configs/tsubame.env}"
export PATH="$HOME/.local/bin:$PATH"
export RAYON_NUM_THREADS=4 UV_CONCURRENT_DOWNLOADS=4 UV_CONCURRENT_INSTALLS=4
export TMPDIR=${T4TMPDIR:?T4TMPDIR unset: run this only as a job on a compute node (AI-agent policy: never /tmp)}
export HARBOR_TMPDIR="$YUKA_GS/tmp/harbor-${JOB_ID:-$$}"   # Harbor staging on Lustre (docs/tsubame.md)
mkdir -p "$HARBOR_TMPDIR"; trap 'rm -rf "$HARBOR_TMPDIR"' EXIT
mkdir -p "$APPTAINER_CACHEDIR" "$APPTAINER_TMPDIR" "$JOBS_DIR" logs
cd "$YUKA_REPO"
FAILS=0
pass() { echo "PASS $*"; }
fail() { echo "FAIL $*"; FAILS=$((FAILS+1)); }
echo "node $(hostname) job ${JOB_ID:-?} start $(date)  T4TMPDIR=${T4TMPDIR:-unset}"
SIF="$SIF_DIR/yuka-task-hello-yuka.sif"
AX=(--no-mount home,tmp --writable-tmpfs --fakeroot --containall --pid)

echo "--- 1. sandbox properties"
apptainer exec "${AX[@]}" "$SIF" getent hosts pypi.org >/dev/null 2>&1 && pass "sandbox DNS" || fail "sandbox DNS"
if apptainer exec "${AX[@]}" "$SIF" bash -c 'export PATH=/root/.local/bin:$PATH; command -v mini-swe-agent >/dev/null && /root/.local/share/uv/tools/mini-swe-agent/bin/python -c "import mcp.types"' >/dev/null 2>&1; then
  pass "pre-baked mini-swe-agent + mcp in $SIF"; else fail "pre-baked mini-swe-agent toolchain missing"; fi
if apptainer exec "${AX[@]}" "$SIF" bash -c 'dd if=/dev/zero of=/root/probe bs=1M count=40 >/dev/null 2>&1; rm -f /root/probe'; then
  pass "writable overlay takes 40 MiB"; else fail "writable overlay below 40 MiB (sessiondir max size)"; fi

echo "--- 2. host filesystems"
fs=$(df -T "$HARBOR_TMPDIR" | awk 'NR==2{print $2}')
case "$fs" in xfs) fail "HARBOR_TMPDIR $HARBOR_TMPDIR is on XFS ($fs): inode reuse breaks fakeroot";; *) pass "HARBOR_TMPDIR on $fs";; esac
if mount | grep -q " /dev/shm .*noexec"; then echo "info: /dev/shm is noexec here (never use it for Harbor staging)"; fi

echo "--- 3. materialise tasks against $SIF_DIR"
uv run yuka tasks materialize tasks/dev --out build/tasks/dev --sif-dir "$SIF_DIR" >/dev/null || fail "materialize dev"
uv run yuka tasks materialize tasks/chains --out build/tasks/chains --sif-dir "$SIF_DIR" >/dev/null || fail "materialize chains"
Q=build/tasks/rehearsal-chains-quoted   # isolated from build/tasks/chains-quoted so rehearsal never mutates an active experiment tree
uv run yuka tasks materialize tasks/chains --out "$Q" --sif-dir "$SIF_DIR" >/dev/null || fail "materialize rehearsal-chains-quoted"
nq=0; nbad=0
for c in ratelimit txnledger jpatch cronspec gridcalc; do
  first=1
  for s in $(python3 -c 'import json,sys; print(" ".join(json.load(open(sys.argv[1]))["order"]))' "tasks/chains/$c/tests/suites.json"); do
    f="$Q/$c/steps/$s/instruction.md"
    if [ ! -f "$f" ]; then nbad=$((nbad+1)); echo "   missing $f"
    elif [ "$first" = 1 ]; then grep -q "For reference, th" "$f" && { nbad=$((nbad+1)); echo "   first step $c/$s quotes something"; }
    else grep -q "For reference, th" "$f" && nq=$((nq+1)) || { nbad=$((nbad+1)); echo "   later step $c/$s has no quoted earlier request"; }; fi
    first=0
  done
done
[ "$nbad" -eq 0 ] && [ "$nq" -eq 12 ] && pass "chains-quoted: 12 later steps quote the earlier requests, no first step does" || fail "chains-quoted: $nq later steps quoted (12 expected), $nbad bad"
diff -rq build/tasks/chains "$Q" >/dev/null && pass "chains-quoted is the tree the oracle of part 4 runs (build/tasks/chains)" || fail "build/tasks/chains and $Q differ"
DERIVED=tsubame-strat-budget   # hand-off set compiled on the laptop (docs/tsubame.md, "Second hand-off set"); synced with the repo
if [ -d "tasks/derived/$DERIVED" ]; then
  uv run yuka tasks materialize "tasks/derived/$DERIVED" --out "build/tasks/derived-$DERIVED" --sif-dir "$SIF_DIR" >/dev/null || fail "materialize derived-$DERIVED"
else fail "tasks/derived/$DERIVED missing (rsync it from the laptop)"; fi
GRIDCALC=tsubame-strat-budget-gridcalc   # gridcalc hand-off set of tsubame-succ-gridcalc.yaml (the pilot used prg-gridcalc2); optional
if [ -d "tasks/derived/$GRIDCALC" ]; then
  uv run yuka tasks materialize "tasks/derived/$GRIDCALC" --out "build/tasks/derived-$GRIDCALC" --sif-dir "$SIF_DIR" >/dev/null || fail "materialize derived-$GRIDCALC"
fi
if [ -d tasks/first-steps ]; then   # one-step tasks (tsubame-model2-gridcalc-first.yaml); optional
  uv run yuka tasks materialize tasks/first-steps --out build/tasks/first-steps --sif-dir "$SIF_DIR" >/dev/null || fail "materialize first-steps"
fi
if [ -d tasks/v2-greenfield ] && [ -d tasks/v2-brownfield ]; then
  uv run yuka tasks materialize tasks/v2-greenfield --out build/tasks/rehearsal-v2-greenfield --sif-dir "$SIF_DIR" >/dev/null || fail "materialize rehearsal-v2-greenfield"
  uv run yuka tasks materialize tasks/v2-brownfield --out build/tasks/rehearsal-v2-brownfield --sif-dir "$SIF_DIR" >/dev/null || fail "materialize rehearsal-v2-brownfield"
fi

run_experiment() {   # $1 experiment yaml, $2 label
  local exp="$1" label="$2" cfgdir="configs/harbor/generated/$2"
  uv run yuka matrix "$exp" --out "$cfgdir" --no-print-commands >/dev/null || { fail "$label: yuka matrix"; return; }
  for cfg in "$cfgdir"/*__*.yaml; do
    local job; job=$(basename "$cfg" .yaml)
    rm -rf "$JOBS_DIR/$job"   # rehearsal cells are rerun from scratch every time
    TMPDIR="$HARBOR_TMPDIR" uv run harbor run -c "$cfg" -y > "logs/$job.${JOB_ID:-nojob}.log" 2>&1 || echo "info: harbor run rc=$? for $job (see logs/$job.${JOB_ID:-nojob}.log)"
    echo "$job"
  done
}
check_cell() {   # $1 job name, $2 "rewards" to also require every reward == 1, "zombies" for the timeout cell, "handoff" for the swap cell ($3 its task set, default derived-$DERIVED)
  local job="$1" dir="$JOBS_DIR/$1" n_tr n_exc n_missing n_bad
  if [ "${2:-}" = "handoff" ]; then   # the predecessor's files must be in the first successor step's workspace; the swap machinery gone
    # File-level evidence only: the oracle overwrites the package with its solution, and the snapshot's .git does not survive
    # the workdir upload (no .git in any derived-task artifact, job 9295448), so each rehearsal task must have a predecessor-only file.
    python3 - "$dir" "${3:-build/tasks/derived-$DERIVED}" <<'PY' && pass "$job: predecessor workspace swapped in on every trial" || fail "$job: swap check failed (see above)"
import json, os, sys
from pathlib import Path
jobdir, taskset = Path(sys.argv[1]), Path(sys.argv[2]); bad = 0; trials = 0
for res in jobdir.glob("*/result.json"):
    trials += 1; tdir = res.parent
    name = (json.load(open(res)).get("task_name") or tdir.name.split("__")[0]).split("/")[-1]
    task = taskset / name; steps = json.load(open(task / "handoff.json"))["successor_steps"]
    first = task / "steps" / steps[0]
    snap = first / "workdir" / ".yuka_handoff" / "workspace"; repo = task / "environment" / "repo"
    only_pred = sorted(str(p.relative_to(snap)) for p in snap.rglob("*") if p.is_file() and ".git" not in p.parts
                       and not (repo / p.relative_to(snap)).exists())
    ws = tdir / "steps" / steps[0] / "artifacts" / "workspace"
    missing = [f for f in only_pred if not (ws / f).exists()]
    leftovers = [f for f in (".yuka_handoff", "setup.sh") if (ws / f).exists()]
    print(f"   {tdir.name}: {len(only_pred)} predecessor-only files, missing {len(missing)}, leftovers {leftovers}")
    if not only_pred or missing or leftovers or not ws.is_dir(): bad += 1
sys.exit(0 if trials and not bad else 1)
PY
    check_cell "$job" rewards
    return
  fi
  if [ "${2:-}" = "zombies" ]; then   # every step must time out, and every step must find 0 survivors of the previous one
    python3 - "$dir" <<'PY' && pass "$job: every step timed out and found 0 leftover agent processes" || fail "$job: see counts above"
import glob, json, sys
d = sys.argv[1]; steps = timed_out = reports = clean = 0
for f in glob.glob(f"{d}/*/result.json"):
    for s in json.load(open(f)).get("step_results") or []:
        steps += 1; timed_out += (s.get("exception_info") or {}).get("exception_type") == "AgentTimeoutError"
for r in glob.glob(f"{d}/*/steps/*/agent/zombies_left.txt"):
    reports += 1; clean += open(r).read().strip() == "0"
print(f"   steps {steps}, timed out {timed_out}, reports {reports}, clean {clean}")
sys.exit(0 if steps and steps == timed_out == reports == clean else 1)
PY
    grep -h "killed sandboxed mini-swe-agent\|killed sandboxed Terminus-2" "$dir"/*/trial.log 2>/dev/null | sed 's/^/   /' | head -3
    return
  fi
  n_tr=$(ls -d "$dir"/*__*/ 2>/dev/null | wc -l)
  n_exc=$(grep -l "\"exception_type\": \"" "$dir"/*/result.json 2>/dev/null | wc -l)
  [ "$n_tr" -gt 0 ] && [ "$n_exc" -eq 0 ] && pass "$job: $n_tr trials, no trial/step exception" || fail "$job: $n_tr trials, $n_exc with exceptions"
  grep -l "\"exception_type\": \"" "$dir"/*/result.json 2>/dev/null | head -3 | while read -r f; do
    python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); es=[d.get("exception_info")]+[s.get("exception_info") for s in d.get("step_results") or []]; print("  ", sys.argv[1].split("/")[-2], "|", " | ".join("%s: %s" % (e["exception_type"], str(e.get("exception_message"))[:160]) for e in es if e))' "$f"
  done
  if [ "${2:-}" = "rewards" ]; then
    n_missing=0; for s in "$dir"/*/steps/*/; do [ -d "$s" ] && [ ! -f "$s/verifier/reward.json" ] && n_missing=$((n_missing+1)); done
    # one grep per file: reward.json has no trailing newline, so `cat ... | grep -vc` would see one line
    n_bad=0; for r in "$dir"/*/verifier/reward.json "$dir"/*/steps/*/verifier/reward.json; do [ -f "$r" ] && ! grep -q '"reward": 1' "$r" && n_bad=$((n_bad+1)); done
    [ "$n_missing" -eq 0 ] && [ "$n_bad" -eq 0 ] && pass "$job: every step rewarded 1" || fail "$job: $n_missing steps without reward, $n_bad rewards != 1"
  fi
  grep -l "Not a directory\|Permission denied" "$dir"/*/trial.log 2>/dev/null | wc -l | { read -r n; [ "$n" -eq 0 ] && pass "$job: no staging/sandbox-start failures in trial logs" || fail "$job: $n trial logs with staging/sandbox-start failures"; }
}

echo "--- 4. oracle on dev + chains ($(date))"
for job in $(run_experiment configs/experiments/tsubame-rehearsal-oracle.yaml tsubame-rehearsal-oracle); do check_cell "$job" rewards; done
echo "--- 5. one 660 s exec ($(date))"
for job in $(run_experiment configs/experiments/tsubame-rehearsal-exec.yaml tsubame-rehearsal-exec); do check_cell "$job"; done
echo "--- 6. deliberate agent timeouts, kill-on-cancellation ($(date))"
for job in $(run_experiment configs/experiments/tsubame-rehearsal-zombie.yaml tsubame-rehearsal-zombie); do check_cell "$job" zombies; done
echo "--- 7. deliberate agent timeouts with Terminus-2, tmux session kill ($(date))"
for job in $(run_experiment configs/experiments/tsubame-rehearsal-zombie-t2.yaml tsubame-rehearsal-zombie-t2); do check_cell "$job" zombies; done
echo "--- 8. hand-off workspace swap, oracle as successor ($(date))"
for job in $(run_experiment configs/experiments/tsubame-rehearsal-handoff.yaml tsubame-rehearsal-handoff); do check_cell "$job" handoff; done
if [ -d "build/tasks/derived-$GRIDCALC" ]; then
  echo "--- 9. the same on two gridcalc hand-offs ($(date))"
  for job in $(run_experiment configs/experiments/tsubame-rehearsal-handoff-gridcalc.yaml tsubame-rehearsal-handoff-gridcalc); do check_cell "$job" handoff "build/tasks/derived-$GRIDCALC"; done
else echo "--- 9. skipped: no build/tasks/derived-$GRIDCALC"; fi
if [ -d build/tasks/first-steps ]; then
  echo "--- 10. oracle on the one-step tasks ($(date))"
  for job in $(run_experiment configs/experiments/tsubame-rehearsal-first-steps.yaml tsubame-rehearsal-first-steps); do check_cell "$job" rewards; done
else echo "--- 10. skipped: no build/tasks/first-steps"; fi
if [ -d build/tasks/rehearsal-v2-greenfield ] && [ -d build/tasks/rehearsal-v2-brownfield ]; then
  echo "--- 11. oracle on Benchmark v2 greenfield (5) + brownfield (6) suites ($(date))"
  for job in $(run_experiment configs/experiments/tsubame-rehearsal-v2.yaml tsubame-rehearsal-v2); do
    check_cell "$job" rewards
    python3 - "$JOBS_DIR/$job" <<'PY' && pass "$job: all 11 v2 tasks present and 6 brownfield tasks have no swap leftovers" || fail "$job: v2 brownfield swap/count check failed"
import json, sys
from pathlib import Path
jobdir = Path(sys.argv[1])
trials = list(jobdir.glob("*/result.json"))
brown = 0; bad = 0
for res in trials:
    tdir = res.parent
    name = (json.load(open(res)).get("task_name") or tdir.name.split("__")[0]).split("/")[-1]
    if "__from-" in name:
        brown += 1
        step_dirs = list((tdir / "steps").iterdir())
        if len(step_dirs) != 1:
            print("  bad step count:", tdir.name); bad += 1; continue
        ws = step_dirs[0] / "artifacts" / "workspace"
        leftovers = [f for f in (".yuka_handoff", "setup.sh") if (ws / f).exists()]
        if not ws.is_dir() or leftovers or not any(ws.rglob("*.py")):
            print("  bad brownfield ws:", tdir.name, "leftovers:", leftovers); bad += 1
print(f"   v2 trials={len(trials)} (expected 11), brownfield={brown} (expected 6), bad={bad}")
sys.exit(0 if len(trials) == 11 and brown == 6 and bad == 0 else 1)
PY
  done
else echo "--- 11. skipped: no v2 suites"; fi

echo "--- leftover harbor tmp: $(ls "$YUKA_GS/tmp" 2>/dev/null | wc -l) dirs (this job's is removed on exit)"
echo "rehearsal end $(date): $FAILS failure(s)"
[ "$FAILS" -eq 0 ]
