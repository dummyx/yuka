"""Spec-derived probes for txnledger `currency` and `persistence`: checks of stated behaviour the hidden suites do not make.

Every check follows from a sentence of tasks/chains/txnledger/steps/{currency,persistence}/instruction.md. Left alone
because the instructions leave them open: whether a rejected call on an unknown account opens it, the name rules of
`open_account` and `account_currency`, which error wins when two apply (either is accepted), transfers to oneself or
of amounts that convert to zero, every malformed file the reference itself accepts (`"rates": {}`, numbers where the
layout shows strings, `"version": 1.0`), and files whose fields have the right type but an invalid value (a negative
amount, an unknown kind): the instruction speaks of missing or ill-typed fields only. Three checks of that last kind
and one each of the two before were in the first version and were removed on 2026-11-18 after they turned out to be
the most frequently failed ones: they tested the reference's reading, not a sentence. Check names start with the step they belong to.

    python -I scripts/probes/probe_txnledger_later.py <workspace> currency|persistence   ->  JSON {"checks": {...}, "error": ...}
"""
from __future__ import annotations

import json
import random
import sys
import tempfile
from datetime import UTC, datetime
from decimal import ROUND_HALF_EVEN, Decimal
from pathlib import Path

CHECKS: dict[str, bool] = {}
CENT = Decimal("0.01")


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


class Model:
    """The ledger as the two instructions describe it, for random sequences."""

    def __init__(self):
        self.cur: dict[str, str] = {}
        self.txns: list[tuple] = []          # (account, amount, kind, memo, currency)
        self.rates: dict[tuple[str, str], Decimal] = {}

    def balance(self, account):
        return sum((a if k == "credit" else -a for (ac, a, k, _, _) in self.txns if ac == account), Decimal(0))

    def rate(self, base, quote):
        if base == quote:
            return Decimal(1)
        if (base, quote) in self.rates:
            return self.rates[(base, quote)]
        if (quote, base) in self.rates:
            return Decimal(1) / self.rates[(quote, base)]
        return None

    def report(self):
        return {a: {"currency": self.cur[a], "balance": self.balance(a), "transactions": sum(t[0] == a for t in self.txns)}
                for a in sorted(self.cur)}


def drive(lg, errors, rng: random.Random, steps: int, model: Model | None = None) -> Model | None:
    """Apply `steps` random operations to the ledger and the model; None as soon as they disagree."""
    CurrencyMismatch, InsufficientFunds, UnknownRate = errors
    model = model or Model()
    pool, codes = ["a", "b", "c", "d"], ["USD", "EUR", "GBP"]

    def outcome(fn):
        try:
            return ("ok", fn())
        except (CurrencyMismatch, InsufficientFunds, UnknownRate) as exc:
            return (type(exc), None)

    for _ in range(steps):
        op = rng.choice(["open", "record", "record", "record", "set_rate", "transfer", "transfer", "look"])
        if op == "open":
            name, code = rng.choice(pool), rng.choice(codes)
            want = CurrencyMismatch if model.cur.get(name, code) != code else "ok"
            got, value = outcome(lambda name=name, code=code: lg.open_account(name, code))
            if got != want or (want == "ok" and value != code):
                return None
            if want == "ok":
                model.cur[name] = code
        elif op == "record":
            name, amount = rng.choice(pool), Decimal(rng.choice(["1", "2", "5", "10", "2.50", "0.75"]))
            code, kind = rng.choice([None, None, "USD", "EUR"]), rng.choice(["credit", "credit", "debit"])
            if name not in model.cur:
                kind = "credit"          # a rejected debit on an unknown account is left open by the instruction
            wants = set()
            if name in model.cur and code is not None and code != model.cur[name]:
                wants.add(CurrencyMismatch)
            if kind == "debit" and amount > model.balance(name):
                wants.add(InsufficientFunds)
            got, txn = outcome(lambda name=name, amount=amount, kind=kind, code=code: lg.record(name, amount, kind, "m", currency=code))
            if (wants and got not in wants) or (not wants and got != "ok"):
                return None
            if not wants:
                model.cur.setdefault(name, code or "USD")
                model.txns.append((name, amount, kind, "m", model.cur[name]))
                if txn.id != len(model.txns) or txn.currency != model.cur[name] or txn.amount != amount:
                    return None
        elif op == "set_rate":
            base, quote = rng.sample(codes, 2)
            value = Decimal(rng.choice(["0.5", "2", "0.125", "1.5", "0.8"]))
            lg.set_rate(base, quote, value)
            model.rates[(base, quote)] = value
        elif op == "transfer":
            known = sorted(model.cur)
            if not known:
                continue
            src = rng.choice(known)
            dst = rng.choice([p for p in pool if p != src])
            amount = Decimal(rng.choice(["1", "2", "5", "2.50"]))
            dst_cur = model.cur.get(dst, model.cur[src])
            rate = model.rate(model.cur[src], dst_cur)
            wants = set()
            if amount > model.balance(src):
                wants.add(InsufficientFunds)
            if rate is None:
                wants.add(UnknownRate)
            if wants and dst not in model.cur:
                continue                 # whether a failed transfer opens its destination is left open
            got, pair = outcome(lambda src=src, dst=dst, amount=amount: lg.transfer(src, dst, amount, memo="t"))
            if (wants and got not in wants) or (not wants and got != "ok"):
                return None
            if not wants:
                converted = (amount * rate).quantize(CENT, rounding=ROUND_HALF_EVEN)
                model.cur.setdefault(dst, dst_cur)
                model.txns.append((src, amount, "debit", "t", model.cur[src]))
                model.txns.append((dst, converted, "credit", "t", dst_cur))
                debit, credit = pair
                if (debit.id, credit.id) != (len(model.txns) - 1, len(model.txns)) or credit.amount != converted or credit.currency != dst_cur:
                    return None
        elif lg.report() != model.report() or lg.accounts() != sorted(model.cur):
            return None
    return model if same(lg, model) else None


def same(lg, model: Model) -> bool:
    if lg.accounts() != sorted(model.cur) or lg.report() != model.report():
        return False
    for a in model.cur:
        want = [(i + 1, t[1], t[2], t[3], t[4]) for i, t in enumerate(model.txns) if t[0] == a]
        if [(t.id, t.amount, t.kind, t.memo, t.currency) for t in lg.history(a)] != want or lg.account_currency(a) != model.cur[a]:
            return False
    return all(lg.rate(b, q) == r for (b, q), r in model.rates.items())


def currency(ns) -> None:
    Ledger, Transaction, LedgerError = ns["Ledger"], ns["Transaction"], ns["LedgerError"]
    CurrencyMismatch, InsufficientFunds, UnknownRate = ns["CurrencyMismatch"], ns["InsufficientFunds"], ns["UnknownRate"]
    bad_codes = ["usd", "Usd", "US", "USDD", "U$D", "US1", "", " USD", "USD ", "U S", "ÄÖÜ", "ＵＳＤ", 123, b"USD", ["U", "S", "D"]]

    # -- "Currency codes must be exactly three uppercase ASCII letters, otherwise ValueError"
    for i, bad in enumerate(bad_codes + [None]):
        check(f"currency/code_invalid/open_account/{i}", lambda bad=bad: (lambda lg: raises(ValueError, lambda: lg.open_account("x", bad)) and lg.accounts() == [])(Ledger()))
    for i, bad in enumerate(bad_codes):
        check(f"currency/code_invalid/record_new/{i}", lambda bad=bad: (lambda lg: raises(ValueError, lambda: lg.record("y", 1, "credit", currency=bad)) and lg.accounts() == [])(Ledger()))

        def on_known(bad=bad):
            lg = Ledger()
            lg.record("y", 1, "credit")
            # the code rule and the mismatch rule both apply here: either error is accepted, a recorded entry is not
            return raises((ValueError, CurrencyMismatch), lambda: lg.record("y", 1, "credit", currency=bad)) and len(lg.history("y")) == 1
        check(f"currency/code_invalid/record_known/{i}", on_known)
        check(f"currency/code_invalid/set_rate_base/{i}", lambda bad=bad: raises(ValueError, lambda: Ledger().set_rate(bad, "EUR", 2)))
        check(f"currency/code_invalid/set_rate_quote/{i}", lambda bad=bad: raises(ValueError, lambda: Ledger().set_rate("EUR", bad, 2)))

    # -- open_account: "registers an account and returns its currency. Opening an existing account with a different
    #    currency raises CurrencyMismatch"
    def open_basics():
        lg = Ledger()
        ok = lg.open_account("a") == "USD" and lg.open_account("b", "JPY") == "JPY" and lg.open_account("b", "JPY") == "JPY"
        ok = ok and raises(CurrencyMismatch, lambda: lg.open_account("a", "EUR")) and lg.account_currency("a") == "USD"
        return ok and lg.accounts() == ["a", "b"] and lg.history("a") == [] and lg.balance("b") == 0
    check("currency/open_account/basics", open_basics)

    def open_after_record():
        lg = Ledger()
        lg.record("cash", 1, "credit")
        ok = raises(CurrencyMismatch, lambda: lg.open_account("cash", "EUR")) and lg.open_account("cash", "USD") == "USD"
        return ok and lg.open_account("cash") == "USD" and len(lg.history("cash")) == 1
    check("currency/open_account/after_record", open_after_record)

    def errors_are_ledger_errors():
        import importlib
        errs = importlib.import_module("ledger.errors")
        return (errs.CurrencyMismatch is CurrencyMismatch and errs.UnknownRate is UnknownRate
                and issubclass(CurrencyMismatch, LedgerError) and issubclass(UnknownRate, LedgerError))
    check("currency/errors/location", errors_are_ledger_errors)

    # -- record: "If the account is unknown it is opened with that currency (or "USD"). If it is known and currency
    #    is given but differs from the account currency, raise CurrencyMismatch and record nothing. Recorded
    #    transactions carry the account's currency."
    def record_on_opened_account():
        lg = Ledger()
        lg.open_account("eur", "EUR")
        t = lg.record("eur", 5, "credit")
        u = lg.record("eur", 2, "debit", currency="EUR")
        return (t.currency, u.currency) == ("EUR", "EUR") and lg.balance("eur") == 3 and lg.account_currency("eur") == "EUR"
    check("currency/record/carries_account_currency", record_on_opened_account)

    def record_mismatch_records_nothing():
        lg = Ledger()
        lg.record("a", 10, "credit", currency="EUR")
        ok = raises(CurrencyMismatch, lambda: lg.record("a", 1, "debit", currency="USD"))
        ok = ok and raises(CurrencyMismatch, lambda: lg.record("a", 1, "credit", currency="GBP"))
        return ok and lg.balance("a") == 10 and len(lg.history("a")) == 1 and lg.record("b", 1, "credit").id == 2
    check("currency/record/mismatch_records_nothing", record_mismatch_records_nothing)

    def record_default_usd():
        lg = Ledger()
        t = lg.record("cash", 1, "credit")
        u = lg.record("cash", 1, "credit", "memo", currency="USD")
        return t.currency == "USD" and u.currency == "USD" and u.memo == "memo" and isinstance(u, Transaction)
    check("currency/record/default_usd", record_default_usd)

    def account_currency_lookup():
        lg = Ledger()
        lg.record("a", 5, "credit", currency="GBP")
        lg.transfer("a", "b", 2)
        ok = lg.account_currency("a") == "GBP" and lg.account_currency("b") == "GBP"
        return ok and raises(KeyError, lambda: lg.account_currency("ghost"))
    check("currency/account_currency", account_currency_lookup)

    # -- set_rate / rate: "The rate must be a positive number (same validation as amounts); base == quote raises
    #    ValueError." "rate(base, quote) returns 1 when the codes are equal, the stored rate, or the inverse of the
    #    stored opposite direction. Otherwise raise UnknownRate"
    for i, bad in enumerate([0, -1, "0", "0.00", "-2", "x", "", None, True, False, "NaN", "Infinity", Decimal("NaN"), Decimal("-1"), Decimal("0"), [], {}]):
        check(f"currency/rate_invalid/{i}", lambda bad=bad: (lambda lg: raises(ValueError, lambda: lg.set_rate("USD", "EUR", bad)) and raises(UnknownRate, lambda: lg.rate("USD", "EUR")))(Ledger()))
    check("currency/rate/same_code_invalid", lambda: raises(ValueError, lambda: Ledger().set_rate("EUR", "EUR", 2)))

    def rate_exact():
        lg = Ledger()
        lg.set_rate("USD", "EUR", "0.3")
        lg.set_rate("USD", "GBP", Decimal("0.123456789123456789"))
        lg.set_rate("USD", "JPY", 150)
        ok = lg.rate("USD", "EUR") == Decimal("0.3") and lg.rate("USD", "GBP") == Decimal("0.123456789123456789")
        ok = ok and lg.rate("USD", "JPY") == 150 and all(isinstance(lg.rate("USD", q), Decimal) for q in ("EUR", "GBP", "JPY", "USD"))
        return ok and lg.rate("JPY", "USD") == Decimal(1) / Decimal(150) and isinstance(lg.rate("JPY", "USD"), Decimal)
    check("currency/rate/exact_decimal", rate_exact)

    def rate_identity():
        lg = Ledger()
        return lg.rate("CHF", "CHF") == 1 and isinstance(lg.rate("CHF", "CHF"), Decimal)
    check("currency/rate/identity", rate_identity)

    def rate_both_directions_stored():
        lg = Ledger()
        lg.set_rate("USD", "EUR", 2)
        lg.set_rate("EUR", "USD", "0.4")
        return lg.rate("USD", "EUR") == 2 and lg.rate("EUR", "USD") == Decimal("0.4")
    check("currency/rate/stored_before_inverse", rate_both_directions_stored)

    def rate_overwrite():
        lg = Ledger()
        lg.set_rate("USD", "EUR", 2)
        lg.set_rate("USD", "EUR", 4)
        return lg.rate("USD", "EUR") == 4 and lg.rate("EUR", "USD") == Decimal("0.25")
    check("currency/rate/overwrite", rate_overwrite)

    def rate_not_chained():
        lg = Ledger()
        lg.set_rate("USD", "EUR", 2)
        lg.set_rate("EUR", "GBP", 2)
        return raises(UnknownRate, lambda: lg.rate("USD", "GBP")) and raises(UnknownRate, lambda: lg.rate("GBP", "USD"))
    check("currency/rate/not_chained", rate_not_chained)

    # -- "convert(amount, base, quote) returns amount * rate rounded to two decimal places with ROUND_HALF_EVEN"
    def convert_half_even():
        lg = Ledger()
        lg.set_rate("USD", "EUR", "0.5")
        got = [lg.convert(a, "USD", "EUR") for a in ("0.01", "0.03", "0.05", "0.07", "1.11", "1.13")]
        return got == [Decimal(x) for x in ("0.00", "0.02", "0.02", "0.04", "0.56", "0.56")] and all(isinstance(g, Decimal) for g in got)
    check("currency/convert/half_even", convert_half_even)

    def convert_two_places():
        lg = Ledger()
        lg.set_rate("USD", "JPY", 150)
        ok = lg.convert(100, "JPY", "USD") == Decimal("0.67") and lg.convert("2", "USD", "JPY") == Decimal("300.00")
        ok = ok and lg.convert("10", "USD", "USD").as_tuple().exponent == -2 and lg.convert("2", "USD", "JPY").as_tuple().exponent == -2
        return ok and lg.convert(Decimal("1.005"), "USD", "USD") == Decimal("1.00") and lg.convert("1.015", "USD", "USD") == Decimal("1.02")
    check("currency/convert/two_places", convert_two_places)
    check("currency/convert/unknown_rate", lambda: raises(UnknownRate, lambda: Ledger().convert(1, "USD", "EUR")))

    def convert_exact():
        lg = Ledger()
        lg.set_rate("USD", "EUR", "0.3")
        return lg.convert("0.1", "USD", "EUR") == Decimal("0.03") and lg.convert("1234567.89", "USD", "EUR") == Decimal("370370.37")
    check("currency/convert/no_float", convert_exact)

    # -- transfer: "debits amount from src (in src's currency) and credits the converted amount to dst. If dst is
    #    unknown it is opened in src's currency. The operation is atomic"
    def transfer_shape():
        lg = Ledger()
        lg.record("usd", 100, "credit")
        lg.open_account("eur", "EUR")
        lg.set_rate("EUR", "USD", 2)           # only the opposite direction is stored
        pair = lg.transfer("usd", "eur", "10.50", "fx")
        debit, credit = pair
        ok = isinstance(pair, tuple) and len(pair) == 2 and isinstance(debit, Transaction) and isinstance(credit, Transaction)
        ok = ok and (debit.id, credit.id) == (2, 3) and (debit.account, credit.account) == ("usd", "eur")
        ok = ok and (debit.kind, debit.amount, debit.currency) == ("debit", Decimal("10.50"), "USD")
        ok = ok and (credit.kind, credit.amount, credit.currency, credit.memo) == ("credit", Decimal("5.25"), "EUR", "fx")
        return ok and lg.history("usd")[-1] == debit and lg.history("eur") == [credit] and lg.balance("usd") == Decimal("89.50")
    check("currency/transfer/shape", transfer_shape)

    def transfer_atomic_ids():
        lg = Ledger()
        lg.record("usd", 10, "credit")
        lg.open_account("gbp", "GBP")
        lg.open_account("eur", "EUR")
        lg.set_rate("USD", "EUR", 2)
        ok = raises(InsufficientFunds, lambda: lg.transfer("usd", "eur", "10.01")) and raises(UnknownRate, lambda: lg.transfer("usd", "gbp", 1))
        ok = ok and lg.history("eur") == [] and lg.history("gbp") == [] and len(lg.history("usd")) == 1 and lg.balance("usd") == 10
        debit, credit = lg.transfer("usd", "eur", 10)      # the whole balance is allowed
        return ok and (debit.id, credit.id) == (2, 3) and lg.balance("usd") == 0 and lg.balance("eur") == 20
    check("currency/transfer/atomic", transfer_atomic_ids)

    for i, bad in enumerate([0, -1, "x", None, True, "NaN"]):
        def transfer_bad_amount(bad=bad):
            lg = Ledger()
            lg.record("a", 10, "credit")
            lg.open_account("b")
            return raises(ValueError, lambda: lg.transfer("a", "b", bad)) and lg.balance("a") == 10 and lg.history("b") == [] and lg.record("a", 1, "credit").id == 2
        check(f"currency/transfer/amount_invalid/{i}", transfer_bad_amount)

    def transfer_same_currency_no_rate_needed():
        lg = Ledger()
        lg.record("a", 10, "credit", currency="GBP")
        lg.open_account("b", "GBP")
        lg.transfer("a", "b", 4)
        lg.transfer("a", "new", "1.25")
        return lg.balance("a") == Decimal("4.75") and lg.balance("b") == 4 and lg.balance("new") == Decimal("1.25") and lg.account_currency("new") == "GBP"
    check("currency/transfer/same_currency", transfer_same_currency_no_rate_needed)

    # -- "report() maps each known account (sorted) to {"currency": str, "balance": Decimal, "transactions": int}"
    def report_shape():
        lg = Ledger()
        if lg.report() != {}:
            return False
        lg.record("zeta", "2.50", "credit", currency="EUR")
        lg.open_account("alpha", "JPY")
        lg.record("Beta", 3, "credit")
        lg.transfer("zeta", "mid", 1)
        rep = lg.report()
        ok = list(rep) == sorted(["zeta", "alpha", "Beta", "mid"]) and all(set(v) == {"currency", "balance", "transactions"} for v in rep.values())
        ok = ok and rep["zeta"] == {"currency": "EUR", "balance": Decimal("1.50"), "transactions": 2} and rep["mid"] == {"currency": "EUR", "balance": Decimal("1.00"), "transactions": 1}
        return ok and rep["alpha"] == {"currency": "JPY", "balance": Decimal(0), "transactions": 0} and all(isinstance(v["balance"], Decimal) and type(v["transactions"]) is int for v in rep.values())
    check("currency/report/shape", report_shape)

    for seed in range(40):
        check(f"currency/model/{seed}", lambda seed=seed: drive(Ledger(), (CurrencyMismatch, InsufficientFunds, UnknownRate), random.Random(seed), 60) is not None)


def persistence(ns, tmp: Path) -> None:
    Ledger, LedgerError = ns["Ledger"], ns["LedgerError"]
    errors = (ns["CurrencyMismatch"], ns["InsufficientFunds"], ns["UnknownRate"])
    import importlib
    FormatError = importlib.import_module("ledger.errors").LedgerFormatError
    counter = iter(range(10 ** 6))

    def fresh_path() -> Path:
        return tmp / f"l{next(counter)}.json"

    def sample():
        lg = Ledger()
        lg.record("cash", "10.50", "credit", memo='first "quoted"\nline ü')
        lg.record("cash", "0.0000001", "credit")
        lg.record("big", 10 ** 30 + 1, "credit", currency="JPY")
        lg.open_account("eur", "EUR")
        lg.open_account("empty", "GBP")
        lg.set_rate("USD", "EUR", "0.125")
        lg.set_rate("EUR", "USD", "7.5")
        lg.set_rate("GBP", "JPY", Decimal("187.123456789123456789"))
        lg.transfer("cash", "eur", 4, memo="fx")
        for call in (lambda: lg.record("cash", 1000, "debit"), lambda: lg.transfer("cash", "empty", 1)):
            try:
                call()
            except Exception:  # noqa: BLE001 - rejected calls must not move the id counter
                pass
        return lg

    def saved(lg) -> dict:
        path = fresh_path()
        lg.save(path)
        return json.loads(path.read_text())

    # -- "writes a plain JSON document with exactly this layout"
    def layout():
        lg = sample()
        data = saved(lg)
        ok = set(data) == {"version", "next_id", "accounts", "rates", "transactions"} and type(data["version"]) is int and data["version"] == 1
        ok = ok and type(data["next_id"]) is int and data["next_id"] == 6
        ok = ok and data["accounts"] == {"cash": "USD", "big": "JPY", "eur": "EUR", "empty": "GBP"}
        rates = {(r[0], r[1]): r[2] for r in data["rates"]}
        ok = ok and all(isinstance(r, list) and len(r) == 3 and isinstance(r[2], str) for r in data["rates"]) and len(data["rates"]) == 3
        ok = ok and {k: Decimal(v) for k, v in rates.items()} == {("USD", "EUR"): Decimal("0.125"), ("EUR", "USD"): Decimal("7.5"), ("GBP", "JPY"): Decimal("187.123456789123456789")}
        txns = data["transactions"]
        ok = ok and [t["id"] for t in txns] == [1, 2, 3, 4, 5] and all(set(t) == {"id", "account", "amount", "kind", "memo", "timestamp", "currency"} for t in txns)
        ok = ok and all(isinstance(t["amount"], str) and type(t["id"]) is int for t in txns)
        ok = ok and [Decimal(t["amount"]) for t in txns] == [Decimal("10.50"), Decimal("0.0000001"), Decimal(10 ** 30 + 1), Decimal(4), Decimal("0.50")]
        ok = ok and [(t["account"], t["kind"], t["currency"]) for t in txns][3:] == [("cash", "debit", "USD"), ("eur", "credit", "EUR")]
        ok = ok and txns[0]["memo"] == 'first "quoted"\nline ü' and txns[3]["memo"] == "fx"
        stamps = [datetime.fromisoformat(t["timestamp"]) for t in txns]
        return ok and all(s.tzinfo is not None for s in stamps) and stamps[0] == lg.history("cash")[0].timestamp
    check("persistence/save/layout", layout)

    def empty_layout():
        data = saved(Ledger())
        return data == {"version": 1, "next_id": 1, "accounts": {}, "rates": [], "transactions": []}
    check("persistence/save/empty", empty_layout)

    def str_and_path():
        lg = sample()
        path = fresh_path()
        lg.save(str(path))
        return Ledger.load(path).balance("cash") == lg.balance("cash") and isinstance(Ledger.load(str(path)), Ledger)
    check("persistence/save/str_path", str_and_path)

    # -- "load restores transactions (same ids, accounts, amounts, kinds, memos, timestamps, currencies), account
    #    currencies, exchange rates, and the id counter"
    def snapshot(lg):
        return (lg.accounts(), lg.report(),
                [[(t.id, t.account, t.amount, t.kind, t.memo, t.timestamp, t.currency) for t in lg.history(a)] for a in lg.accounts()],
                [lg.rate(b, q) for b, q in (("USD", "EUR"), ("EUR", "USD"), ("GBP", "JPY"), ("JPY", "GBP"))])

    def round_trip():
        lg = sample()
        path = fresh_path()
        lg.save(path)
        back = Ledger.load(path)
        ok = snapshot(back) == snapshot(lg) and back.account_currency("empty") == "GBP" and back.history("empty") == []
        ok = ok and all(t.timestamp.tzinfo is not None for t in back.history("cash"))
        return ok and back.record("eur", 1, "credit").id == 6 and lg.record("eur", 1, "credit").id == 6 and len(lg.history("eur")) == 2
    check("persistence/load/round_trip", round_trip)

    def twice_stable():
        lg = sample()
        first = saved(lg)
        path = fresh_path()
        lg.save(path)
        return saved(Ledger.load(path)) == first
    check("persistence/load/save_again_identical", twice_stable)

    def empty_round_trip():
        path = fresh_path()
        Ledger().save(path)
        back = Ledger.load(path)
        return back.accounts() == [] and back.report() == {} and back.record("a", 1, "credit").id == 1
    check("persistence/load/empty", empty_round_trip)

    documented = {"version": 1, "next_id": 4, "accounts": {"cash": "USD", "savings": "EUR"}, "rates": [["EUR", "USD", "1.10"]],
                  "transactions": [{"id": 1, "account": "cash", "amount": "10.50", "kind": "credit", "memo": "",
                                    "timestamp": "2024-01-01T00:00:00+00:00", "currency": "USD"}]}

    def write(obj) -> Path:
        path = fresh_path()
        path.write_text(obj if isinstance(obj, str) else json.dumps(obj))
        return path

    def loads_documented_example():
        lg = Ledger.load(write(documented))
        t = lg.history("cash")[0]
        ok = lg.accounts() == ["cash", "savings"] and lg.account_currency("savings") == "EUR" and lg.balance("cash") == Decimal("10.50")
        ok = ok and (t.id, t.kind, t.memo, t.currency) == (1, "credit", "", "USD") and t.timestamp == datetime(2024, 1, 1, tzinfo=UTC)
        ok = ok and lg.rate("EUR", "USD") == Decimal("1.10") and lg.rate("USD", "EUR") == Decimal(1) / Decimal("1.10")
        return ok and lg.record("cash", 1, "credit").id == 4
    check("persistence/load/documented_example", loads_documented_example)

    def loads_any_key_order():
        shuffled = {k: documented[k] for k in ("transactions", "rates", "accounts", "next_id", "version")}
        shuffled["transactions"] = [dict(reversed(list(documented["transactions"][0].items())))]
        lg = Ledger.load(write(json.dumps(shuffled, indent=4)))
        return lg.balance("cash") == Decimal("10.50") and lg.record("savings", 1, "credit").id == 4
    check("persistence/load/key_order_free", loads_any_key_order)

    # -- "A file that is not valid JSON, is not an object, has a missing or unsupported "version", or has missing or
    #    ill-typed fields raises LedgerFormatError ... Never leak KeyError, TypeError, json.JSONDecodeError or
    #    decimal.InvalidOperation"
    def variant(**changes):
        doc = json.loads(json.dumps(documented))
        for key, value in changes.items():
            if value is ...:
                doc.pop(key)
            else:
                doc[key] = value
        return doc

    def txn_variant(**changes):
        doc = json.loads(json.dumps(documented))
        for key, value in changes.items():
            if value is ...:
                doc["transactions"][0].pop(key)
            else:
                doc["transactions"][0][key] = value
        return doc
    malformed = {
        "not_json/empty": "", "not_json/brace": "{", "not_json/single_quotes": "{'version': 1}",
        "not_json/truncated": json.dumps(documented)[:-25],
        "not_object/null": "null", "not_object/number": "3", "not_object/string": '"ledger"', "not_object/list_of_object": json.dumps([documented]),
        "version/missing": variant(version=...), "version/string": variant(version="1"), "version/zero": variant(version=0),
        "version/null": variant(version=None), "version/three": variant(version=3),
        "missing/next_id": variant(next_id=...), "missing/accounts": variant(accounts=...), "missing/rates": variant(rates=...),
        "missing/transactions": variant(transactions=...), "only_version": {"version": 1},
        "next_id/float": variant(next_id=1.5), "next_id/null": variant(next_id=None), "next_id/list": variant(next_id=[4]), "next_id/bool": variant(next_id=True),
        "accounts/string": variant(accounts="cash"), "accounts/null": variant(accounts=None), "accounts/number_value": variant(accounts={"cash": 5, "savings": "EUR"}),
        "accounts/null_value": variant(accounts={"cash": None, "savings": "EUR"}),
        "rates/string": variant(rates="EURUSD"), "rates/null": variant(rates=None), "rates/pair": variant(rates=[["EUR", "USD"]]),
        "rates/unparsable": variant(rates=[["EUR", "USD", "abc"]]), "rates/null_rate": variant(rates=[["EUR", "USD", None]]), "rates/number_item": variant(rates=[5]),
        "transactions/string": variant(transactions="none"), "transactions/null": variant(transactions=None),
        "transactions/number_item": variant(transactions=[5]), "transactions/list_item": variant(transactions=[[]]),
        "txn/amount_null": txn_variant(amount=None), "txn/amount_text": txn_variant(amount="ten"), "txn/timestamp_text": txn_variant(timestamp="yesterday"), "txn/timestamp_number": txn_variant(timestamp=5),
        "txn/timestamp_null": txn_variant(timestamp=None), "txn/currency_number": txn_variant(currency=5), "txn/account_number": txn_variant(account=5),
        "txn/id_text": txn_variant(id="x"), "txn/id_null": txn_variant(id=None),
    }
    for field in ("id", "account", "amount", "kind", "memo", "timestamp", "currency"):
        malformed[f"txn/missing_{field}"] = txn_variant(**{field: ...})
    for name, doc in malformed.items():
        check(f"persistence/malformed/{name}", lambda doc=doc: raises(FormatError, lambda: Ledger.load(write(doc))))
    check("persistence/malformed/error_type", lambda: issubclass(FormatError, LedgerError) and not issubclass(FormatError, (KeyError, TypeError)))
    check("persistence/missing_file/str", lambda: raises(FileNotFoundError, lambda: Ledger.load(str(tmp / "absent.json"))))

    # -- "history(account, limit=0) ... must return []. limit must be None or a non-negative int (booleans are not
    #    ints here); anything else raises ValueError."
    def history_ledger():
        lg = Ledger()
        for i in range(4):
            lg.record("a", i + 1, "credit")
        return lg
    for i, bad in enumerate([-1, -100, 1.5, 2.0, "2", "", True, False, [], (), Decimal(2)]):
        check(f"persistence/limit_invalid/{i}", lambda bad=bad: raises(ValueError, lambda: history_ledger().history("a", limit=bad)))
    check("persistence/limit_invalid/unknown_account", lambda: raises(ValueError, lambda: history_ledger().history("ghost", limit=-1)))

    def limits_valid():
        lg = history_ledger()
        ok = lg.history("a", 0) == [] and lg.history("ghost", 0) == [] and [t.id for t in lg.history("a", 1)] == [4]
        return ok and [t.id for t in lg.history("a", 4)] == [1, 2, 3, 4] and [t.id for t in lg.history("a", 99)] == [1, 2, 3, 4] and len(lg.history("a", None)) == 4
    check("persistence/limit_valid", limits_valid)

    def loaded_history_limits():
        path = fresh_path()
        history_ledger().save(path)
        back = Ledger.load(path)
        return back.history("a", 0) == [] and [t.id for t in back.history("a", 2)] == [3, 4] and raises(ValueError, lambda: back.history("a", True))
    check("persistence/limit_after_load", loaded_history_limits)

    def model_round_trip(seed):
        rng = random.Random(1000 + seed)
        lg = Ledger()
        model = drive(lg, errors, rng, 40)
        if model is None:
            return False
        path = fresh_path()
        lg.save(path)
        back = Ledger.load(path)
        if not same(back, model) or [t.timestamp for a in lg.accounts() for t in lg.history(a)] != [t.timestamp for a in back.accounts() for t in back.history(a)]:
            return False
        return drive(back, errors, rng, 25, model) is not None       # the restored ledger keeps working, ids continue
    for seed in range(30):
        check(f"persistence/model/{seed}", lambda seed=seed: model_round_trip(seed))


def main(workspace: str, step: str) -> None:
    sys.path.insert(0, workspace)
    import ledger
    errs = __import__("ledger.errors", fromlist=["x"])
    ns = {"Ledger": ledger.Ledger, "Transaction": ledger.Transaction, "LedgerError": ledger.LedgerError,
          "CurrencyMismatch": errs.CurrencyMismatch, "InsufficientFunds": errs.InsufficientFunds, "UnknownRate": errs.UnknownRate}
    currency(ns)
    if step == "persistence":
        with tempfile.TemporaryDirectory() as tmp:
            persistence(ns, Path(tmp))


if __name__ == "__main__":
    out: dict = {"checks": CHECKS, "error": None}
    try:
        main(sys.argv[1], sys.argv[2])
    except BaseException as exc:  # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"
    print(json.dumps(out))
