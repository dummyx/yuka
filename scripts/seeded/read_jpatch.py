"""My reading of the jpatch mutants that pass the hidden suites and are not plain defects, by the change itself
(file, operator, text before and after) so that it survives a renumbering of the mutants. Writes the jpatch entries
of scripts/seeded/equivalent.json; every survivor not matched here is counted as a defect.

    uv run python scripts/seeded/read_jpatch.py        (after mutate.py --chain jpatch)
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
EQ, OPEN = "equivalent", "open"
NUMBERS = "json_equal: a number against a non-number is then compared with ==, which is False; bools are handled before"
MISSING = "_same: json_equal gives the same answers when one side is MISSING (False against a value, True for MISSING twice)"
# (file, operator, how the text before starts, the text after or None for any, line text the change must be on or None, reading, why)
READINGS = [
    ("jpatch/compare.py", "cond_false", "if type(a) is not type(b)", None, None, EQ,
     "json_equal: without the type test the last line compares with ==, which is False for JSON values of different types that reach it"),
    ("jpatch/compare.py", "bool_swap", "isinstance(a, (int, float)) and isinstance(b, (int, float))", None, None, EQ, NUMBERS),
    ("jpatch/compare.py", "bool_drop", "isinstance(a, (int, float)) and isinstance(b, (int, float))", None, None, EQ, NUMBERS),
    ("jpatch/compare.py", "const", "True", "False", None, EQ, "json_equal: zip(strict=False) after the lengths were compared"),
    ("jpatch/errors.py", "stmt_drop", "super().__init__(message)", None, None, OPEN,
     "PatchError no longer passes its message to Exception; the instruction says nothing about messages"),
    ("jpatch/ops.py", "cond_true", "if exc.index is None", None, None, EQ, "apply_patch: the errors of one operation never carry an index of their own"),
    ("jpatch/diff.py", "cond_true", "if exc.index is None", None, None, EQ, "invert_patch: the errors of one operation never carry an index of their own"),
    ("jpatch/diff.py", "bool_drop", "kind == 'move' and op['from'] != op['path']", "[bool_drop 1]", None, OPEN,
     "invert_patch: only the inverse of a move with from == path changes, which the instruction does not fix"),
    ("jpatch/pointer.py", "bool_drop", "token.isascii() and token.isdigit()", "[bool_drop 0]", None, OPEN,
     "array index: Unicode digits accepted; the instruction speaks of decimal indices and gives ASCII examples only"),
    ("jpatch/merge.py", "cond_false", "if a is MISSING or b is MISSING", None, None, EQ, MISSING),
    ("jpatch/merge.py", "bool_swap", "a is MISSING or b is MISSING", None, None, EQ, MISSING),
    ("jpatch/merge.py", "bool_drop", "a is MISSING or b is MISSING", None, None, EQ, MISSING),
    ("jpatch/sequence.py", "cmp_boundary", "length[i + 1][j] >= length[i][j + 1]", None, None, OPEN,
     "lcs_pairs: another longest common subsequence where several exist; the instruction allows any"),
    ("jpatch/sequence.py", "const", "0", "1", "length = [[0] * (m + 1) for _ in range(n + 1)]", EQ, "lcs_pairs: the table starts at 1, every length is shifted alike"),
    ("jpatch/sequence.py", "const", "0", "-1", "length = [[0] * (m + 1) for _ in range(n + 1)]", EQ, "lcs_pairs: the table starts at -1, every length is shifted alike"),
    ("jpatch/sequence.py", "const", "1", "2", "length = [[0] * (m + 1) for _ in range(n + 1)]", EQ, "lcs_pairs: a table one row or column larger"),
    ("jpatch/sequence.py", "const", "1", "2", "row[j] = below[j + 1] + 1 if equal[i][j] else max(below[j], row[j + 1])", EQ,
     "lcs_pairs: a match counts 2, every length is doubled alike (the other two sites of this line fail the hidden suite)"),
    ("jpatch/sequence.py", "const", "1", "0", "elif length[i + 1][j] >= length[i][j + 1]:", EQ,
     "lcs_pairs: `length[i+1][j] >= length[i][j]` holds exactly when dropping a[i] loses nothing, the same choice as before"),
]


def main() -> None:
    rows = [r for r in csv.DictReader((ROOT / "analysis/seeded/mutants_jpatch.csv").open()) if r["hidden_pass"] == "True"]
    out = {}
    for r in rows:
        source = (ROOT / "build/seeded/reference/jpatch" / r["step"] / r["file"]).read_text().splitlines()
        line = source[int(r["line"]) - 1].strip()
        hit = [x for x in READINGS if r["file"] == x[0] and r["operator"] == x[1] and r["before"].startswith(x[2])
               and (x[3] is None or r["after"] == x[3]) and (x[4] is None or line == x[4])]
        assert len(hit) <= 1, (r["step"], r["id"], hit)
        if hit:
            out[f"jpatch/{r['step']}/{r['id']}"] = {"reading": hit[0][5], "why": hit[0][6]}
    path = ROOT / "scripts/seeded/equivalent.json"
    data = {k: v for k, v in json.loads(path.read_text()).items() if not k.startswith("jpatch/")}
    data.update(out)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    print(f"{len(rows)} survivors; {len(out)} read as equivalent or open ({sum(v['reading'] == EQ for v in out.values())} equivalent); "
          f"{len(rows) - len(out)} counted as defects")


if __name__ == "__main__":
    main()
