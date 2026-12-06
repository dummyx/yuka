"""Hand-off tasks for the audit experiment: the same inherited code, the successor told more.

In every hand-off so far the successor got the next step's instruction and one sentence ("Review the code before
extending it"); it never saw the request the inherited code was written for. This builds three more versions of a
fixed selection of hand-off tasks, differing only in the note at the end of the first later step's instruction:

    s    the earlier request is quoted ("for reference")
    a    the successor is told to audit the code, test it and fix defects before starting; no earlier request
    sa   both: check the code against the quoted earlier request, test it, fix what does not meet it, then start

Selection (fixed here, before any run):
    failed   9B first steps that failed their hidden suite (tasks/derived/prg-size4): every ratelimit one (11) and
             the 11 txnledger ones with the smallest snapshot id
    latent   9B first steps that passed their hidden suite with a probe fault (prg-size2, prg-size3): all 11
    seeded   the reference with seeded latent defects (prg-seeded: lat1, lat2 per chain, txnledger reach)
    clean    controls without a defect: the reference (prg-seeded clean, 2) and, per chain, the 5 fault-free
             27B-written first steps of prg-size2 with the smallest snapshot id

    uv run python scripts/audit_tasks.py --known analysis/quality-measures/measures.csv --out tasks/derived
"""
from __future__ import annotations

import argparse
import csv
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FIRST = {"ratelimit": "bucket", "txnledger": "core"}
NOTE_HEAD = ("\n\n---\n*Note:* this request continues work on an existing codebase. The previous "
             "request(s) have already been worked on by another developer; their changes are in the "
             "repository as you find it. ")
OLD_NOTE = NOTE_HEAD + "Review the code before extending it.\n"
NOT_FAULTS = {"start/float", "limit0/history_limit_zero_is_empty", "accounts/no_phantom"}   # as in probe_steps.py


def quote(chain: str) -> str:
    text = (ROOT / "tasks/chains" / chain / "steps" / FIRST[chain] / "instruction.md").read_text().strip()
    return "\n".join(("> " + line).rstrip() for line in text.splitlines()) + "\n"


def note(arm: str, chain: str) -> str:
    if arm == "s":
        return OLD_NOTE + "\nFor reference, this was the previous request:\n\n" + quote(chain)
    if arm == "a":
        return (NOTE_HEAD + "Before you start on this request, audit that code: read it critically, exercise it "
                "with tests of your own, and fix every defect you find. Then carry out the request.\n")
    if arm == "sa":
        return (NOTE_HEAD + "Before you start on this request, check that code against the previous request, which "
                "is quoted below: exercise it with tests of your own and fix everything that does not meet it. "
                "Then carry out the request.\n\nThe previous request:\n\n" + quote(chain))
    raise ValueError(arm)


def tasks_of(set_name: str) -> list[Path]:
    return sorted(p for p in (ROOT / "tasks/derived" / set_name).iterdir() if p.is_dir() and "__from-" in p.name)


def select(known: Path) -> list[tuple[str, Path]]:
    rows = {(r["set"], r["task"]): r for r in csv.DictReader(known.open())}

    def by_id(paths):
        return sorted(paths, key=lambda p: p.name.split("__")[-1])

    def faulty(set_name: str, p: Path) -> bool:
        r = rows[(set_name, p.name)]
        return bool(set(r["probe_failed_checks"].split()) - NOT_FAULTS) or bool(r["probe_error"])
    out: list[tuple[str, Path]] = []
    failed = tasks_of("prg-size4")
    out += [("failed", p) for p in failed if p.name.startswith("ratelimit__")]
    out += [("failed", p) for p in by_id([p for p in failed if p.name.startswith("txnledger__")])[:11]]
    for s in ("prg-size2", "prg-size3"):
        out += [("latent", p) for p in tasks_of(s) if "9b" in p.name and faulty(s, p)]
    seeded = tasks_of("prg-seeded")
    out += [("seeded", p) for p in seeded if p.name.split("__")[2] in ("seeded-lat1", "seeded-lat2", "seeded-reach")]
    out += [("clean", p) for p in seeded if p.name.split("__")[2] == "seeded-clean"]
    for chain in FIRST:
        good = [p for p in tasks_of("prg-size2") if p.name.startswith(chain + "__") and "27b" in p.name and not faulty("prg-size2", p)]
        out += [("clean", p) for p in by_id(good)[:5]]
    return out


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--known", type=Path, required=True, help="measures.csv of quality_measures.py over prg-size2/3/4")
    ap.add_argument("--out", type=Path, required=True, help="directory that receives prg-audit-s, prg-audit-a, prg-audit-sa")
    args = ap.parse_args()
    chosen = select(args.known)
    assert len({p.name for _, p in chosen}) == len(chosen), "a task was selected twice"
    index_of = {}
    for s in ("prg-size2", "prg-size3", "prg-size4", "prg-seeded"):
        for e in json.loads((ROOT / "tasks/derived" / s / "index.json").read_text()):
            index_of[e["task"]] = e
    for arm in ("s", "a", "sa"):
        dst_set = args.out / f"prg-audit-{arm}"
        shutil.rmtree(dst_set, ignore_errors=True)
        dst_set.mkdir(parents=True)
        index = []
        for group, src in chosen:
            chain = src.name.split("__")[0]
            dst = dst_set / src.name
            shutil.copytree(src, dst, symlinks=True, ignore=shutil.ignore_patterns("__pycache__", ".pytest_cache"))
            instr = next(dst.glob("steps/*/workdir")).parent / "instruction.md"
            text = instr.read_text()
            assert text.endswith(OLD_NOTE), f"{src}: the hand-off note is not where it is expected"
            instr.write_text(text[: -len(OLD_NOTE)] + note(arm, chain))
            index.append({**index_of[src.name], "path": str(dst.resolve().relative_to(ROOT)), "audit_arm": arm, "audit_group": group,
                          "audit_source": str(src.relative_to(ROOT))})
        (dst_set / "index.json").write_text(json.dumps(index, indent=2) + "\n")
        shutil.copy2(ROOT / "tasks/derived/prg-size2/metric.py", dst_set / "metric.py")
    counts: dict[tuple[str, str], int] = {}
    for group, p in chosen:
        counts[group, p.name.split("__")[0]] = counts.get((group, p.name.split("__")[0]), 0) + 1
    print(f"{len(chosen)} hand-offs per arm: " + ", ".join(f"{g} {c} {n}" for (g, c), n in sorted(counts.items())))


if __name__ == "__main__":
    main()
