"""My reading of the cronspec mutants that pass the hidden suites and are not plain defects, by the change itself
(file, operator, text before and after) so that it survives a renumbering of the mutants. Writes the cronspec entries
of scripts/seeded/equivalent.json; every survivor not matched here is counted as a defect.

    uv run python scripts/seeded/read_cronspec.py        (after mutate.py --chain cronspec)
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
EQ, OPEN = "equivalent", "open"
SPAN = ("_search: the search still covers the eight years the instruction names (2096-02-29 to 2104-02-29 lies within the "
        "start year and the eight after it, and the same backwards); a longer span only delays UnreachableSchedule")
SECONDS = "_search reads only the date, hour and minute of its start and builds the result from them"
EMPTY = "between: with start >= end the loop that follows adds nothing either"
# (file, operator, how the text before starts, the text after or None for any, line text the change must be on or None, reading, why)
READINGS = [
    ("cronspec/fields.py", "cond_false", "if not text", None, None, EQ, "parse_field: an empty field is one empty list item, refused two lines later"),
    ("cronspec/fields.py", "cond_false", "if not item", None, None, EQ, "parse_field: an empty item reaches parse_value, which refuses it"),
    ("cronspec/expr.py", "cond_true", "_SEPARATOR.split(stripped) if stripped else []", None, None, EQ,
     "parse: an empty text splits into one field, which is not five either"),
    ("cronspec/expr.py", "const", "True", "False", None, EQ, None),   # the why is set per line below
    ("cronspec/expr.py", "const", "8", None, None, EQ, SPAN),
    ("cronspec/expr.py", "cmp_boundary", "day.year <= last_year", None, None, EQ, SPAN),
    ("cronspec/expr.py", "cmp_boundary", "day.year >= last_year", None, None, EQ, SPAN),
    ("cronspec/expr.py", "const", "1", None, "last_year = start.year + MAX_SEARCH_YEARS + 1 if forward else start.year - MAX_SEARCH_YEARS - 1", EQ, SPAN),
    ("cronspec/expr.py", "const", "0", "1", "return self._search(after.replace(second=0, microsecond=0) + ONE_MINUTE, forward=True)", EQ, SECONDS),
    ("cronspec/expr.py", "cond_false", "if start >= end", None, None, EQ, EMPTY),
    ("cronspec/expr.py", "cmp_boundary", "start >= end", None, None, EQ, EMPTY),
    ("cronspec/expr.py", "cond_false", "if key(start) >= key(end)", None, None, EQ, EMPTY),
    ("cronspec/expr.py", "cmp_boundary", "key(start) >= key(end)", None, None, EQ, EMPTY),
    ("cronspec/expr.py", "cond_false", "if before == after", None, None, EQ,
     "_instants: with equal offsets the code below returns the same instant, once or twice, and the caller takes the earliest"),
    ("cronspec/expr.py", "cmp_boundary", "before < after", None, None, EQ, "_instants: reached only when the two offsets differ"),
    ("cronspec/expr.py", "const", "2", "3", "FOLD_LOOKBACK = timedelta(hours=2)", EQ, "a longer look-back finds the same firings"),
    ("cronspec/expr.py", "cond_false", "if moment.tzinfo is None", None, "if moment.tzinfo is None:", EQ,
     "_anchor: a naive moment without tz then gets tzinfo=None again and is returned with zone None"),
    ("cronspec/expr.py", "cmp_boundary", "instant < best", None, None, EQ, "_next_in_zone: replacing the best instant by an equal one"),
]
TRUE_FALSE = {
    "sets = [parse_field(part, lo, hi, names, name) for part, (name, lo, hi, names) in zip(parts, FIELD_SPECS, strict=True)]":
        (EQ, "parse: zip(strict=False) after the number of fields was checked"),
    "hour_restricted: bool = field(default=True, compare=False)":   # only default=True -> False; compare=False -> True is a defect
        (OPEN, "the default of the hour flag matters only for a CronExpr built without parse, which the instruction does not describe"),
}


def main() -> None:
    rows = [r for r in csv.DictReader((ROOT / "analysis/seeded/mutants_cronspec.csv").open()) if r["hidden_pass"] == "True"]
    out = {}
    for r in rows:
        source = (ROOT / "build/seeded/reference/cronspec" / r["step"] / r["file"]).read_text().splitlines()
        line = source[int(r["line"]) - 1].strip()
        hit = [x for x in READINGS if r["file"] == x[0] and r["operator"] == x[1] and r["before"].startswith(x[2])
               and (x[3] is None or r["after"] == x[3]) and (x[4] is None or line == x[4])]
        assert len(hit) <= 1, (r["step"], r["id"], hit)
        if not hit:
            continue
        reading, why = hit[0][5], hit[0][6]
        if why is None:
            if line not in TRUE_FALSE:
                continue
            reading, why = TRUE_FALSE[line]
        out[f"cronspec/{r['step']}/{r['id']}"] = {"reading": reading, "why": why}
    path = ROOT / "scripts/seeded/equivalent.json"
    data = {k: v for k, v in json.loads(path.read_text()).items() if not k.startswith("cronspec/")}
    data.update(out)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    print(f"{len(rows)} survivors; {len(out)} read as equivalent or open ({sum(v['reading'] == EQ for v in out.values())} equivalent); "
          f"{len(rows) - len(out)} counted as defects")


if __name__ == "__main__":
    main()
