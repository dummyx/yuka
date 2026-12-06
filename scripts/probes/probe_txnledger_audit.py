"""Spec-derived probes for txnledger `audit`: checks of stated behaviour the hidden suite does not make.

Every check follows from a sentence of tasks/chains/txnledger/steps/audit/instruction.md. Two kinds: targeted checks
and random sequences of record, transfer, void, close, save and load that are compared with a model of the ledger
written here from the instructions. Check names are `audit/<behaviour>/<case>`; the random ones `audit/model/<seed>`.

Left alone, because the instruction leaves them open (besides what probe_txnledger_later.py lists):

- which error wins when two apply, except the one pair the instruction orders (`AccountClosed` before
  `InsufficientFunds`): `VoidError` against `AccountClosed` or `InsufficientFunds`, `AccountClosed` against
  `CurrencyMismatch`, `UnknownRate` or a `ValueError` for a bad argument. Any error that applies is accepted.
- `open_account` on a closed account (only that it does not reopen it), an id that is not an `int`
- files in which a link names a later entry, a reversal names a reversal, a closed account holds money or `"closed"`
  repeats a name

Two checks of probe_txnledger_later.py compare the saved document with the exact key set of the `persistence` step
(`persistence/save/layout`, `persistence/save/empty`). The `audit` step adds keys to that document, so
probe_steps.py drops those two at `audit`; `audit/save/*` here checks the layout with the additions.

    python -I scripts/probes/probe_txnledger_audit.py <workspace>   ->  JSON {"checks": {...}, "error": ...}
"""
from __future__ import annotations

import json
import random
import sys
import tempfile
from datetime import datetime
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

CHECKS: dict[str, bool] = {}
CENT = Decimal("0.01")
OLD_ROW = {"id", "account", "amount", "kind", "memo", "timestamp", "currency"}


def check(name: str, fn) -> None:
    try:
        CHECKS[name] = bool(fn())
    except BaseException:  # noqa: BLE001 - any escape from the code under test is a failed check
        CHECKS[name] = False


def raises(exc, fn) -> bool:
    try:
        fn()
    except exc:
        return True
    except BaseException:  # noqa: BLE001
        return False
    return False


def row(t) -> tuple:
    return (t.id, t.account, t.amount, t.kind, t.memo, t.timestamp, t.currency, t.reverses, t.transfer)


# --- a model of the ledger after `audit` ------------------------------------------------------------------------

class Model:
    def __init__(self):
        self.cur: dict[str, str] = {}
        self.txns: list[dict] = []
        self.rates: dict[tuple[str, str], Decimal] = {}
        self.closed: set[str] = set()

    def balance(self, account) -> Decimal:
        return sum((t["amount"] if t["kind"] == "credit" else -t["amount"] for t in self.txns if t["account"] == account), Decimal(0))

    def rate(self, base, quote):
        if base == quote:
            return Decimal(1)
        if (base, quote) in self.rates:
            return self.rates[(base, quote)]
        if (quote, base) in self.rates:
            return Decimal(1) / self.rates[(quote, base)]
        return None

    def add(self, account, amount, kind, memo, reverses=None, transfer=None) -> dict:
        t = {"id": len(self.txns) + 1, "account": account, "amount": amount, "kind": kind, "memo": memo,
             "currency": self.cur[account], "reverses": reverses, "transfer": transfer}
        self.txns.append(t)
        return t

    def voided(self) -> set[int]:
        return {t["reverses"] for t in self.txns if t["reverses"] is not None}

    def active(self, account) -> list[int]:
        gone = self.voided()
        return [t["id"] for t in self.txns if t["account"] == account and t["reverses"] is None and t["id"] not in gone]

    def report(self) -> dict:
        return {a: {"currency": self.cur[a], "balance": self.balance(a), "transactions": sum(t["account"] == a for t in self.txns)}
                for a in sorted(self.cur)}


def same(lg, m: Model) -> bool:
    """The ledger shows the model's state through every reading method."""
    if lg.accounts() != sorted(m.cur) or lg.report() != m.report():
        return False
    for a in m.cur:
        want = [t for t in m.txns if t["account"] == a]
        got = lg.history(a)
        if [(t.id, t.amount, t.kind, t.memo, t.currency, t.reverses, t.transfer) for t in got] != \
                [(t["id"], t["amount"], t["kind"], t["memo"], t["currency"], t["reverses"], t["transfer"]) for t in want]:
            return False
        active = m.active(a)
        if [t.id for t in lg.history(a, active_only=True)] != active or [t.id for t in lg.history(a, 2, True)] != active[-2:]:
            return False
        if lg.is_closed(a) is not (a in m.closed) or lg.balance(a) != m.balance(a) or lg.account_currency(a) != m.cur[a]:
            return False
    gone = m.voided()
    return all(lg.is_voided(t["id"]) is (t["id"] in gone) for t in m.txns)


def saved_matches(doc: dict, m: Model) -> bool:
    """The saved document carries the model's links, closed accounts and counter."""
    if type(doc.get("version")) is not int or doc["version"] != 1 or doc.get("next_id") != len(m.txns) + 1:
        return False
    if doc.get("closed") != sorted(m.closed) or doc.get("accounts") != m.cur:
        return False
    rows = doc.get("transactions")
    if not isinstance(rows, list) or len(rows) != len(m.txns):
        return False
    for r, t in zip(rows, m.txns, strict=True):
        if set(r) != OLD_ROW | {"reverses", "transfer"} or (r["id"], r["account"], r["kind"], r["currency"]) != (t["id"], t["account"], t["kind"], t["currency"]):
            return False
        if r["reverses"] != t["reverses"] or r["transfer"] != t["transfer"] or Decimal(r["amount"]) != t["amount"]:
            return False
        if any(type(r[k]) not in (int, type(None)) for k in ("reverses", "transfer")):
            return False
    return True


def drive(ns, rng: random.Random, steps: int, tmp: Path) -> bool:
    """Random operations on a ledger and on the model; False as soon as they disagree."""
    Ledger = ns["Ledger"]
    Mismatch, Funds, NoRate, Closed, Void = ns["CurrencyMismatch"], ns["InsufficientFunds"], ns["UnknownRate"], ns["AccountClosed"], ns["VoidError"]
    lg, m = Ledger(), Model()
    pool, codes = ["a", "b", "c", "d", "e"], ["USD", "EUR", "GBP"]

    def outcome(fn):
        try:
            return ("ok", fn())
        except (Mismatch, Funds, NoRate, Closed, Void, KeyError, ValueError) as exc:
            for kind in (Mismatch, Funds, NoRate, Closed, Void, KeyError, ValueError):
                if type(exc) is kind or (kind in (KeyError, ValueError) and isinstance(exc, kind)):
                    return (kind, None)
            return (type(exc), None)

    def accepted(wants: set) -> set:
        """The errors that may be raised when all of `wants` apply."""
        if Closed in wants and Funds in wants:
            wants = wants - {Funds}      # "Where both AccountClosed and InsufficientFunds apply, raise AccountClosed"
        return wants

    for n in range(steps):
        op = rng.choice(["open", "record", "record", "record", "record", "set_rate", "transfer", "transfer", "transfer",
                         "void", "void", "void", "drain_close", "close", "look", "save_load"])
        if op == "open":
            name, code = rng.choice(pool), rng.choice(codes)
            if name in m.closed:
                continue                 # `open_account` on a closed account is left open
            want = Mismatch if m.cur.get(name, code) != code else "ok"
            got, value = outcome(lambda name=name, code=code, lg=lg: lg.open_account(name, code))
            if got != want or (want == "ok" and value != code):
                return False
            if want == "ok":
                m.cur[name] = code
        elif op == "record":
            name, amount = rng.choice(pool), Decimal(rng.choice(["1", "2", "5", "10", "2.50", "0.75"]))
            code, kind = rng.choice([None, None, None, "USD", "EUR"]), rng.choice(["credit", "credit", "debit"])
            if name not in m.cur:
                kind = "credit"          # a rejected debit on an unknown account is left open
            wants = set()
            if name in m.cur and code is not None and code != m.cur[name]:
                wants.add(Mismatch)
            if name in m.closed:
                wants.add(Closed)
            if kind == "debit" and amount > m.balance(name):
                wants.add(Funds)
            got, txn = outcome(lambda name=name, amount=amount, kind=kind, code=code, lg=lg: lg.record(name, amount, kind, "m", currency=code))
            if (wants and got not in accepted(wants)) or (not wants and got != "ok"):
                return False
            if not wants:
                m.cur.setdefault(name, code or "USD")
                t = m.add(name, amount, kind, "m")
                if (txn.id, txn.currency, txn.amount, txn.reverses, txn.transfer) != (t["id"], t["currency"], amount, None, None):
                    return False
        elif op == "set_rate":
            base, quote = rng.sample(codes, 2)
            value = Decimal(rng.choice(["0.5", "2", "0.125", "1.5", "0.8"]))
            lg.set_rate(base, quote, value)
            m.rates[(base, quote)] = value
        elif op == "transfer":
            known = sorted(m.cur)
            if not known:
                continue
            src = rng.choice(known)
            dst = rng.choice([x for x in pool if x != src])
            amount = Decimal(rng.choice(["1", "2", "5", "2.50"]))
            dst_cur = m.cur.get(dst, m.cur[src])
            rate = m.rate(m.cur[src], dst_cur)
            wants = set()
            if src in m.closed or dst in m.closed:
                wants.add(Closed)
            if amount > m.balance(src):
                wants.add(Funds)
            if rate is None:
                wants.add(NoRate)
            if wants and dst not in m.cur:
                continue                 # whether a failed transfer opens its destination is left open
            got, pair = outcome(lambda src=src, dst=dst, amount=amount, lg=lg: lg.transfer(src, dst, amount, memo="t"))
            if (wants and got not in accepted(wants)) or (not wants and got != "ok"):
                return False
            if not wants:
                converted = (amount * rate).quantize(CENT, rounding=ROUND_HALF_EVEN)
                m.cur.setdefault(dst, dst_cur)
                d = m.add(src, amount, "debit", "t")
                c = m.add(dst, converted, "credit", "t")
                d["transfer"], c["transfer"] = c["id"], d["id"]
                debit, credit = pair
                if (debit.id, credit.id, debit.transfer, credit.transfer, credit.amount) != (d["id"], c["id"], c["id"], d["id"], converted):
                    return False
        elif op == "void":
            if not m.txns:
                continue
            txn_id = rng.choice([t["id"] for t in m.txns] * 6 + [0, len(m.txns) + 1, len(m.txns) + 7])
            memo = rng.choice([None, None, "undo", ""])
            by_id = {t["id"]: t for t in m.txns}
            if txn_id not in by_id:
                if outcome(lambda txn_id=txn_id, lg=lg: lg.void(txn_id))[0] is not KeyError:
                    return False
                continue
            target = by_id[txn_id]
            originals = [target] if target["transfer"] is None else sorted((target, by_id[target["transfer"]]), key=lambda t: t["id"])
            wants = set()
            if target["reverses"] is not None or txn_id in m.voided():
                wants.add(Void)
            if any(t["account"] in m.closed for t in originals):
                wants.add(Closed)
            balances = {t["account"]: m.balance(t["account"]) for t in originals}
            for t in originals:
                if t["kind"] == "credit" and balances[t["account"]] < t["amount"]:
                    wants.add(Funds)
                balances[t["account"]] += -t["amount"] if t["kind"] == "credit" else t["amount"]
            got, out = outcome(lambda txn_id=txn_id, memo=memo, lg=lg: lg.void(txn_id) if memo is None else lg.void(txn_id, memo=memo))
            if (wants and got not in accepted(wants)) or (not wants and got != "ok"):
                return False
            if not wants:
                if not isinstance(out, list) or len(out) != len(originals):
                    return False
                for t, r in zip(originals, out, strict=True):
                    e = m.add(t["account"], t["amount"], "debit" if t["kind"] == "credit" else "credit",
                              memo if memo is not None else f"void #{t['id']}", reverses=t["id"])
                    if (r.id, r.account, r.amount, r.kind, r.memo, r.currency, r.reverses, r.transfer) != \
                            (e["id"], e["account"], e["amount"], e["kind"], e["memo"], e["currency"], e["reverses"], None):
                        return False
        elif op == "drain_close":
            open_ones = [a for a in sorted(m.cur) if a not in m.closed]
            if not open_ones or len(m.closed) >= 2 or rng.random() < 0.5:
                continue                 # at most two of the five accounts are closed, so the rest of the sequence still records
            name = rng.choice(open_ones)
            if m.balance(name) > 0:
                lg.record(name, m.balance(name), "debit", "drain")
                m.add(name, m.balance(name), "debit", "drain")
            if lg.close_account(name) is not None:
                return False
            m.closed.add(name)
        elif op == "close":
            name = rng.choice(pool)
            want = KeyError if name not in m.cur else Closed if name in m.closed else ValueError if m.balance(name) != 0 else "ok"
            got, _ = outcome(lambda name=name, lg=lg: lg.close_account(name))
            if got != want:
                return False
            if want == "ok":
                m.closed.add(name)
        elif op == "save_load":
            path = tmp / f"m{rng.randrange(10 ** 9)}-{n}.json"
            lg.save(path)
            if not saved_matches(json.loads(path.read_text()), m):
                return False
            lg = Ledger.load(path)
        if op in ("look", "save_load") or n == steps - 1 or n % 9 == 0:
            if not same(lg, m):
                return False
        elif sum(v["transactions"] for v in lg.report().values()) != len(m.txns):
            return False                 # a rejected call recorded something
    return True


# --- targeted checks --------------------------------------------------------------------------------------------

def audit(ns, tmp: Path) -> None:
    Ledger, Transaction, LedgerError = ns["Ledger"], ns["Transaction"], ns["LedgerError"]
    Funds, Closed, Void, FormatError = ns["InsufficientFunds"], ns["AccountClosed"], ns["VoidError"], ns["LedgerFormatError"]
    counter = iter(range(10 ** 6))

    def fresh_path() -> Path:
        return tmp / f"a{next(counter)}.json"

    def fx():
        """usd holds 100 (entry 1); eur exists; 1 USD buys 0.5 EUR."""
        lg = Ledger()
        lg.record("usd", 100, "credit")
        lg.open_account("eur", "EUR")
        lg.set_rate("USD", "EUR", "0.5")
        return lg

    def everything(lg) -> list:
        return sorted(row(t) for a in lg.accounts() for t in lg.history(a))

    # -- "Transaction gains two fields, both None by default"
    check("audit/fields/defaults", lambda: (lambda t: t.reverses is None and t.transfer is None)(Transaction(1, "a", Decimal(1), "credit")))
    check("audit/fields/keywords", lambda: (lambda t: (t.reverses, t.transfer) == (3, None))(
        Transaction(id=4, account="a", amount=Decimal(1), kind="debit", reverses=3)))

    # -- "A reversal gets the next id like any other entry": it is an entry with its own timestamp
    def reversal_is_an_entry():
        lg = Ledger()
        first = lg.record("a", 5, "credit", currency="EUR")
        (r,) = lg.void(1)
        return isinstance(r, Transaction) and isinstance(r.timestamp, datetime) and r.timestamp.tzinfo is not None \
            and r.timestamp >= first.timestamp and r.currency == "EUR" and lg.history("a")[-1] == r
    check("audit/reversal/is_an_entry", reversal_is_an_entry)

    # -- "Its memo is `memo` if one is given"
    def empty_memo():
        lg = Ledger()
        lg.record("a", 5, "credit")
        (r,) = lg.void(1, memo="")
        return r.memo == ""
    check("audit/reversal/empty_memo_is_given", empty_memo)

    def positional_memo():
        lg = fx()
        lg.transfer("usd", "eur", 10)
        out = lg.void(3, "both")
        return [r.memo for r in out] == ["both", "both"]
    check("audit/reversal/positional_memo", positional_memo)

    # -- "a new entry on the same account with the same amount and currency": the recorded amounts, whatever the rate is now
    def transfer_void_keeps_amounts():
        lg = fx()
        lg.transfer("usd", "eur", 40)
        lg.set_rate("USD", "EUR", "0.9")
        a, b = lg.void(2)
        return (a.account, a.kind, a.amount, a.currency) == ("usd", "credit", Decimal(40), "USD") \
            and (b.account, b.kind, b.amount, b.currency) == ("eur", "debit", Decimal("20.00"), "EUR") \
            and lg.balance("usd") == 100 and lg.balance("eur") == 0
    check("audit/reversal/transfer_amounts_not_reconverted", transfer_void_keeps_amounts)

    def same_currency_transfer():
        lg = Ledger()
        lg.record("a", 10, "credit")
        lg.transfer("a", "b", 4)
        out = lg.void(3)
        return [(r.id, r.account, r.kind, r.amount, r.reverses, r.transfer) for r in out] == \
            [(4, "a", "credit", Decimal(4), 2, None), (5, "b", "debit", Decimal(4), 3, None)]
    check("audit/reversal/same_currency_transfer", same_currency_transfer)

    # -- "Recorded transactions are never changed or removed"
    def originals_unchanged():
        lg = fx()
        lg.transfer("usd", "eur", 40, memo="fx")
        lg.record("usd", 7, "debit", memo="fee")
        before = everything(lg)
        lg.void(4)
        lg.void(3, memo="x")
        after = everything(lg)
        return after[:len(before)] == before and len(after) == len(before) + 3
    check("audit/never_changed/after_void", originals_unchanged)

    def unchanged_after_close():
        lg = Ledger()
        lg.record("a", 5, "credit", memo="in")
        lg.record("a", 5, "debit", memo="out")
        before = everything(lg)
        lg.close_account("a")
        return everything(lg) == before
    check("audit/never_changed/after_close", unchanged_after_close)

    # -- "KeyError if no transaction has that id"
    def unknown_ids():
        lg = Ledger()
        lg.record("a", 5, "credit")
        lg.void(1)
        ok = all(raises(KeyError, lambda i=i: lg.void(i)) for i in (0, -1, 3, 99))
        return ok and all(raises(KeyError, lambda i=i: lg.is_voided(i)) for i in (0, -1, 3)) and len(lg.history("a")) == 2
    check("audit/void_errors/unknown_ids", unknown_ids)

    def reversal_of_transfer_cannot_be_voided():
        lg = fx()
        lg.transfer("usd", "eur", 40)
        out = lg.void(2)
        ok = all(raises(Void, lambda r=r: lg.void(r.id)) for r in out) and all(lg.is_voided(r.id) is False for r in out)
        return ok and raises(Void, lambda: lg.void(3)) and len(lg.history("usd")) + len(lg.history("eur")) == 5
    check("audit/void_errors/reversals_of_a_transfer", reversal_of_transfer_cannot_be_voided)

    check("audit/void_errors/class", lambda: issubclass(Void, LedgerError) and issubclass(Closed, LedgerError)
          and not issubclass(Void, KeyError) and not issubclass(Closed, Funds) and not issubclass(Funds, Closed))

    def void_then_record_continues():
        lg = fx()
        lg.transfer("usd", "eur", 40)
        for call in (lambda: lg.void(99), lambda: lg.void(2) and lg.void(2), lambda: lg.void(4)):
            try:
                call()
            except (KeyError, LedgerError):
                pass
        return lg.record("usd", 1, "credit").id == 6
    check("audit/void_errors/ids_continue", void_then_record_continues)

    # -- "with active_only=True the result leaves out voided transactions and reversals, and limit applies to what remains"
    def active_only_limits():
        lg = Ledger()
        for amount in (1, 2, 3, 4, 5, 6):
            lg.record("a", amount, "credit")
        lg.void(6)      # 7
        lg.void(3)      # 8
        ids = lambda txns: [t.id for t in txns]  # noqa: E731
        return ids(lg.history("a", active_only=True)) == [1, 2, 4, 5] and ids(lg.history("a", limit=3, active_only=True)) == [2, 4, 5] \
            and ids(lg.history("a", limit=1, active_only=True)) == [5] and ids(lg.history("a", limit=9, active_only=True)) == [1, 2, 4, 5] \
            and ids(lg.history("a", limit=3)) == [6, 7, 8] and ids(lg.history("a", active_only=False)) == [1, 2, 3, 4, 5, 6, 7, 8] \
            and ids(lg.history("a", None, True)) == [1, 2, 4, 5]
    check("audit/active_only/limits", active_only_limits)
    check("audit/active_only/unknown_account", lambda: Ledger().history("nobody", active_only=True) == [])

    def active_only_bad_limit():
        lg = Ledger()
        lg.record("a", 1, "credit")
        return all(raises(ValueError, lambda bad=bad: lg.history("a", limit=bad, active_only=True)) for bad in (True, 1.5, "2", -3))
    check("audit/active_only/limit_still_checked", active_only_bad_limit)

    # -- "balance and report() are unchanged: a reversal counts like any other entry" (so it decides whether an account can be closed)
    def close_after_void():
        lg = Ledger()
        lg.record("a", 5, "credit")
        lg.void(1)
        lg.close_account("a")
        other = Ledger()
        other.record("b", 5, "credit")
        other.record("b", 5, "debit")
        other.void(2)
        return lg.is_closed("a") and raises(ValueError, lambda: other.close_account("b")) and other.is_closed("b") is False
    check("audit/close/balance_counts_reversals", close_after_void)

    # -- "Where both AccountClosed and InsufficientFunds apply, raise AccountClosed", and nothing is recorded
    def transfer_to_closed_without_funds():
        lg = Ledger()
        lg.record("a", 5, "credit")
        lg.open_account("old")
        lg.close_account("old")
        return raises(Closed, lambda: lg.transfer("a", "old", 10)) and len(lg.history("a")) == 1 and lg.record("a", 1, "credit").id == 2
    check("audit/closed_first/transfer_to_closed", transfer_to_closed_without_funds)

    def void_transfer_closed_source_poor_destination():
        lg = fx()
        lg.transfer("usd", "eur", 100)          # 2, 3: usd 0, eur 50
        lg.record("eur", 45, "debit")           # 4: eur 5
        lg.close_account("usd")
        before = everything(lg)
        return raises(Closed, lambda: lg.void(3)) and raises(Closed, lambda: lg.void(2)) and everything(lg) == before \
            and lg.is_voided(2) is False and lg.is_voided(3) is False
    check("audit/closed_first/void_of_a_transfer", void_transfer_closed_source_poor_destination)

    def void_debit_on_closed():
        lg = Ledger()
        lg.record("a", 5, "credit")
        lg.record("a", 5, "debit")
        lg.close_account("a")
        return raises(Closed, lambda: lg.void(2, memo="x")) and len(lg.history("a")) == 2
    check("audit/closed_first/void_credit_side", void_debit_on_closed)

    # -- "closes an account for good"
    def for_good():
        lg = Ledger()
        lg.open_account("a", "EUR")
        lg.close_account("a")
        for code in ("EUR", "USD"):
            try:
                lg.open_account("a", code)
            except Exception:  # noqa: BLE001 - what `open_account` answers here is left open
                pass
        return lg.is_closed("a") is True and raises(Closed, lambda: lg.record("a", 1, "credit")) and lg.account_currency("a") == "EUR" \
            and raises(Closed, lambda: lg.close_account("a"))
    check("audit/close/for_good", for_good)

    # -- "A closed account stays in accounts() and report(), and its balance and history can still be read"
    def closed_readable():
        lg = fx()
        lg.transfer("usd", "eur", 100)          # 2, 3
        lg.record("eur", 50, "debit")           # 4
        lg.void(4)                              # 5
        lg.record("eur", 50, "debit")           # 6
        lg.close_account("eur")
        ids = lambda txns: [t.id for t in txns]  # noqa: E731
        return lg.accounts() == ["eur", "usd"] and lg.report()["eur"] == {"currency": "EUR", "balance": Decimal(0), "transactions": 4} \
            and ids(lg.history("eur")) == [3, 4, 5, 6] and ids(lg.history("eur", active_only=True)) == [3, 6] \
            and ids(lg.history("eur", limit=1)) == [6] and lg.account_currency("eur") == "EUR" and lg.is_voided(4) is True \
            and lg.balance("eur") == 0 and lg.is_closed("usd") is False
    check("audit/close/still_readable", closed_readable)

    def others_unaffected():
        lg = fx()
        lg.record("gbp", 10, "credit", currency="GBP")
        lg.open_account("old")
        lg.close_account("old")
        lg.transfer("usd", "eur", 10)
        out = lg.void(2)
        return len(out) == 1 and lg.record("usd", 1, "debit").id == 6 and lg.balance("usd") == 89 and lg.is_closed("old")
    check("audit/close/others_unaffected", others_unaffected)

    # -- "every transaction object has reverses and transfer, each an id or null; the top level has closed, the sorted list"
    def saved(lg) -> dict:
        path = fresh_path()
        lg.save(path)
        return json.loads(path.read_text())

    def audited():
        lg = fx()
        lg.transfer("usd", "eur", 40, memo="fx")        # 2, 3
        lg.record("usd", 7, "debit", memo="fee")        # 4
        lg.void(4)                                      # 5
        for name in ("zed", "old", "mid"):
            lg.open_account(name)
            lg.close_account(name)
        return lg

    def layout():
        data = saved(audited())
        rows = data["transactions"]
        return set(data) == {"version", "next_id", "accounts", "rates", "transactions", "closed"} and data["closed"] == ["mid", "old", "zed"] \
            and type(data["version"]) is int and data["version"] == 1 and data["next_id"] == 6 \
            and data["accounts"] == {"usd": "USD", "eur": "EUR", "zed": "USD", "old": "USD", "mid": "USD"} \
            and all(set(r) == OLD_ROW | {"reverses", "transfer"} for r in rows) \
            and [(r["id"], r["reverses"], r["transfer"]) for r in rows] == [(1, None, None), (2, None, 3), (3, None, 2), (4, None, None), (5, 4, None)] \
            and all(isinstance(r["amount"], str) for r in rows) and data["rates"] == [["USD", "EUR", "0.5"]]
    check("audit/save/layout", layout)
    check("audit/save/empty", lambda: saved(Ledger()) == {"version": 1, "next_id": 1, "accounts": {}, "rates": [], "transactions": [], "closed": []})

    def save_twice_identical():
        lg = audited()
        path = fresh_path()
        lg.save(path)
        return saved(Ledger.load(path)) == saved(lg)
    check("audit/save/again_identical", save_twice_identical)

    # -- "after loading, voiding and closing behave exactly as they would have before saving"
    def trace_of(lg) -> tuple:
        trace = []
        for call in (lambda: lg.void(5), lambda: lg.void(4), lambda: lg.void(3, memo=""), lambda: lg.void(2), lambda: lg.record("old", 1, "credit"),
                     lambda: lg.transfer("usd", "mid", 500), lambda: lg.close_account("zed"), lambda: lg.close_account("usd"),
                     lambda: lg.record("usd", 100, "debit").id, lambda: lg.close_account("usd"), lambda: lg.void(1), lambda: lg.is_voided(7),
                     lambda: lg.is_closed("usd"), lambda: lg.record("eur", 1, "credit").id):
            try:
                out = call()
                trace.append([(r.id, r.account, r.kind, r.amount, r.memo, r.reverses, r.transfer) for r in out] if isinstance(out, list) else out)
            except Exception as exc:  # noqa: BLE001 - the two traces are compared, errors included
                trace.append(type(exc).__name__)
        return trace, [x[:5] + x[6:] for x in everything(lg)], lg.report()

    def behaves_the_same_after_load():
        path = fresh_path()
        audited().save(path)
        direct, loaded = trace_of(audited()), trace_of(Ledger.load(path))
        return direct == loaded and direct[0][0] == "VoidError" and direct[0][2][0][4] == "" and direct[0][-1] == 9
    check("audit/load/behaves_the_same", behaves_the_same_after_load)

    # -- "Files written before this change have none of the three keys and must still load: a missing key means null, or no closed accounts"
    def write(doc) -> Path:
        path = fresh_path()
        path.write_text(json.dumps(doc))
        return path

    def base() -> dict:
        return saved(audited())

    def without(doc: dict, *, closed: bool = False, rows: tuple = ()) -> dict:
        if closed:
            doc.pop("closed", None)
        for r in doc["transactions"]:
            if r["id"] in rows:
                r.pop("reverses", None)
                r.pop("transfer", None)
        return doc

    def partial_keys():
        lg = Ledger.load(write(without(base(), closed=True, rows=(1, 4))))
        return lg.is_closed("old") is False and lg.is_voided(4) is True and [t.transfer for t in lg.history("usd")] == [None, 3, None, None] \
            and lg.history("usd")[0].reverses is None
    check("audit/load_old/some_keys_missing", partial_keys)

    def links_without_closed():
        lg = Ledger.load(write(without(base(), closed=True)))
        return all(lg.is_closed(a) is False for a in lg.accounts()) and len(lg.void(3)) == 2 and lg.record("old", 1, "credit").id == 8
    check("audit/load_old/no_closed_key", links_without_closed)

    def old_file_then_new_features():
        doc = base()
        without(doc, closed=True, rows=(1, 2, 3, 4, 5))
        lg = Ledger.load(write(doc))
        out = lg.void(3)                        # an old transfer is two unrelated entries; entry 5 is an ordinary credit now
        ok = [(r.id, r.account, r.reverses) for r in out] == [(6, "eur", 3)] and lg.is_voided(2) is False and lg.is_voided(4) is False
        lg.close_account("eur")
        data = saved(lg)
        return ok and data["closed"] == ["eur"] and [(r["reverses"], r["transfer"]) for r in data["transactions"]] == [(None, None)] * 5 + [(3, None)]
    check("audit/load_old/then_new_features", old_file_then_new_features)

    # -- "load raises LedgerFormatError if reverses or transfer is neither null nor the id (an int, not a boolean) of another
    #    transaction in the file, if transfer links are not mutual, if two entries reverse the same transaction, or if closed is
    #    not a list of names of accounts in the file"
    def set_row(row_id, key, value):
        def mutate(doc):
            next(r for r in doc["transactions"] if r["id"] == row_id)[key] = value
        return mutate

    def chain(doc):
        doc["transactions"][0]["transfer"] = 2      # 1 -> 2, 2 -> 3, 3 -> 1: every link names an entry, none is mutual
        doc["transactions"][2]["transfer"] = 1

    def closed(value):
        def mutate(doc):
            doc["closed"] = value
        return mutate

    for name, mutate in [("reverses_float", set_row(5, "reverses", 4.0)), ("reverses_list", set_row(5, "reverses", [4])),
                         ("reverses_zero", set_row(5, "reverses", 0)), ("reverses_object", set_row(5, "reverses", {"id": 4})),
                         ("transfer_float", set_row(2, "transfer", 3.0)), ("transfer_str", set_row(2, "transfer", "3")),
                         ("transfer_bool", set_row(1, "transfer", True)), ("transfer_self", set_row(1, "transfer", 1)),
                         ("transfer_zero", set_row(1, "transfer", 0)), ("transfer_negative", set_row(1, "transfer", -2)),
                         ("transfer_chain", chain), ("closed_null", closed(None)), ("closed_object", closed({"old": True})),
                         ("closed_nested", closed([["old"]])), ("closed_bool", closed([True])), ("closed_number", closed(3)),
                         ("closed_one_unknown", closed(["old", "ghost"]))]:
        def malformed(mutate=mutate):
            doc = base()
            mutate(doc)
            return raises(FormatError, lambda: Ledger.load(write(doc)))
        check(f"audit/malformed/{name}", malformed)
    check("audit/malformed/control_loads", lambda: Ledger.load(write(base())).is_closed("old") is True)

    for seed in range(8):
        check(f"audit/model/{seed}", lambda seed=seed: drive(ns, random.Random(4100 + seed), 90, tmp))


def main(workspace: str) -> None:
    sys.path.insert(0, workspace)
    import ledger
    errs = __import__("ledger.errors", fromlist=["x"])
    ns = {"Ledger": ledger.Ledger, "Transaction": ledger.Transaction, "LedgerError": ledger.LedgerError,
          "CurrencyMismatch": errs.CurrencyMismatch, "InsufficientFunds": errs.InsufficientFunds, "UnknownRate": errs.UnknownRate,
          "LedgerFormatError": errs.LedgerFormatError, "VoidError": errs.VoidError, "AccountClosed": errs.AccountClosed}
    with tempfile.TemporaryDirectory() as tmp:
        audit(ns, Path(tmp))


if __name__ == "__main__":
    out: dict = {"checks": CHECKS, "error": None}
    try:
        main(sys.argv[1])
    except BaseException as exc:  # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"
    print(json.dumps(out))
