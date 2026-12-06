"""My reading of the txnledger `audit` mutants that pass the hidden suites and are not plain defects, by the change
itself (operator, text before and after, line) so that it survives a renumbering. Writes the `txnledger/audit/...`
entries of scripts/seeded/equivalent.json and leaves the earlier steps' entries alone; every survivor not matched
here is counted as a defect. Changes that also exist at an earlier step carry the reading they have there.

    uv run python scripts/seeded/read_txnledger_audit.py        (after mutate.py --chain txnledger)
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent.parent
EQ, OPEN, ARGUABLE = "equivalent", "open", "arguable"
INVALID = ("load accepts a well-typed file with an invalid value (unknown kind, next_id below 1); the instruction lists "
           "ill-typed fields, not invalid values")
MISSING_ACCOUNT = ("load differs only for a file whose transactions name an account missing from 'accounts' or with another "
                   "currency; such a file is not described")
JSON_TEXT = "save: indent and key order of the JSON text are free"
RUNNING = ("void: the running balance of the pre-check is read again only when both entries of a transfer are on one account, "
           "a transfer to oneself, which the instructions leave open")
NAMES = "transfer no longer validates src / dst first; an invalid name now fails later, with another error when the balance is short"
CODES = "rate() no longer validates the codes (lower case gives UnknownRate or 1); the rule on codes is a general sentence under item 2"
# (operator, how the text before starts, the text after or None for any, line text the change must be on or None, reading, why)
READINGS = [
    ("cond_false", "if isinstance(value, bool)", None, None, EQ, "to_amount without the bool check: Decimal('True') is unparsable and raises ValueError anyway"),
    ("stmt_drop", "_validate_account(name)", None, None, ARGUABLE, "open_account no longer validates the name; the rule on account names is stated for record"),
    ("stmt_drop", "validate_currency(base)", None, "validate_currency(base)", ARGUABLE, CODES),     # the line is checked against rate() below
    ("stmt_drop", "validate_currency(quote)", None, "validate_currency(quote)", ARGUABLE, CODES),
    ("stmt_drop", "_validate_account(src)", None, None, ARGUABLE, NAMES),
    ("stmt_drop", "_validate_account(dst)", None, None, ARGUABLE, NAMES),
    ("cond_true", "if dst not in self._currencies", None, None, EQ, "transfer always calls open_account(dst, its currency): a no-op for a known account"),
    ("cond_false", "if txn_id not in by_id", None, None, EQ, "void: the lookup on the next line raises the same KeyError"),
    ("cond_false", "if not isinstance(accounts, dict)", None, None, EQ,
     "load without the isinstance(accounts, dict) check: a non-dict has no .items(), AttributeError is caught and becomes LedgerFormatError"),
    ("cond_true", "balance - t.amount if t.kind == 'credit' else balance + t.amount", None, None, OPEN, RUNNING),
    ("cond_false", "balance - t.amount if t.kind == 'credit' else balance + t.amount", None, None, OPEN, RUNNING),
    ("cmp_negate", "t.kind == 'credit'", None, "balances[t.account] = balance - t.amount if t.kind == \"credit\" else balance + t.amount", OPEN, RUNNING),
    ("arith", "balance - t.amount", None, None, OPEN, RUNNING),
    ("arith", "balance + t.amount", None, None, OPEN, RUNNING),
    ("cond_false", "if txn.kind not in KINDS", None, None, OPEN, INVALID),
    ("cond_true", "if txn.account not in ledger._currencies", None, None, OPEN, MISSING_ACCOUNT),
    ("cond_false", "if txn.account not in ledger._currencies", None, None, OPEN, MISSING_ACCOUNT),
    ("cmp_negate", "txn.account not in ledger._currencies", None, None, OPEN, MISSING_ACCOUNT),
    ("stmt_drop", "ledger.open_account(txn.account, txn.currency)", None, None, OPEN, MISSING_ACCOUNT),
    ("bool_drop", "isinstance(next_id, bool) or not isinstance(next_id, int) or next_id < 1", "[bool_drop 2]", None, OPEN, INVALID),
    ("const", "1", "0", "if isinstance(next_id, bool) or not isinstance(next_id, int) or next_id < 1:", OPEN, INVALID),
    ("const", "2", None, "Path(path).write_text(json.dumps(data, indent=2, sort_keys=True))", EQ, JSON_TEXT),
    ("const", "True", "False", "Path(path).write_text(json.dumps(data, indent=2, sort_keys=True))", EQ, JSON_TEXT),
    ("const", "True", "False", "@dataclass(frozen=True)", OPEN, "Transaction no longer frozen; the instruction does not say it is immutable"),
    ("bool_drop", "not isinstance(n, str) or n not in ledger._currencies", "[bool_drop 0]", None, EQ,
     "load: a name that is not a str is no account of the file either (or cannot be looked up, which is caught)"),
]
RATE_LINES = {"validate_currency(base)", "validate_currency(quote)"}


def main() -> None:
    rows = [r for r in csv.DictReader((ROOT / "analysis/seeded/mutants_txnledger.csv").open()) if r["hidden_pass"] == "True" and r["step"] == "audit"]
    out = {}
    for r in rows:
        source = (ROOT / "build/seeded/reference/txnledger/audit" / r["file"]).read_text().splitlines()
        number = int(r["line"])
        line = source[number - 1].strip()
        hit = [x for x in READINGS if r["operator"] == x[0] and r["before"].startswith(x[1])
               and (x[2] is None or r["after"] == x[2]) and (x[3] is None or line == x[3])]
        if hit and line in RATE_LINES:   # only inside rate(); the same statements in set_rate() are defects
            head = next(s for s in reversed(source[:number]) if s.lstrip().startswith("def "))
            if "def rate(" not in head:
                hit = []
        assert len(hit) <= 1, (r["id"], hit)
        if hit:
            out[f"txnledger/audit/{r['id']}"] = {"reading": hit[0][4], "why": hit[0][5]}
    path = ROOT / "scripts/seeded/equivalent.json"
    data = {k: v for k, v in json.loads(path.read_text()).items() if not k.startswith("txnledger/audit/")}
    data.update(out)
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n")
    counts = {x: sum(v["reading"] == x for v in out.values()) for x in (EQ, OPEN, ARGUABLE)}
    print(f"{len(rows)} survivors at audit; {len(out)} read as not plain defects {counts}; {len(rows) - len(out)} counted as defects")


if __name__ == "__main__":
    main()
