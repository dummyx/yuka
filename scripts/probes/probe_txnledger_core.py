"""Spec-derived probes for txnledger `core`: checks of stated behaviour that the hidden suite does not make.

Every check follows from a sentence of tasks/chains/txnledger/steps/core/instruction.md (group names say which);
behaviour the instruction leaves open (floats, negative limits, validation order, surrounding whitespace) is not
probed. `limit0` is the latent bug the chain plants in its own reference and is reported as its own group.
`model` runs random operation sequences against a model of the instruction, not against the reference.

    python -I scripts/probes/probe_txnledger_core.py <workspace> [later]   ->  JSON {"checks": {name: bool}, "error": ...}

With `later` (a workspace after `currency` or `persistence`) the two places are skipped where the later instruction
changes or opens the answer: accounts() then lists every known account, and whether a rejected call on an unknown
account opens it is not said.
"""
from __future__ import annotations

import json
import random
import sys
from decimal import Decimal

CHECKS: dict[str, bool] = {}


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


def main(workspace: str, later: bool = False) -> None:
    sys.path.insert(0, workspace)
    from ledger import Ledger, LedgerError, Transaction
    from ledger.errors import InsufficientFunds

    def fresh():
        return Ledger()

    def state(lg, names=("cash", "bank", "ghost")):
        # queries first, accounts() last: a ledger whose queries create accounts then shows the same list before and
        # after a rejected call, so that one defect is counted once (accounts/no_phantom) and not in every check
        return ([lg.balance(n) for n in names], [len(lg.history(n)) for n in names], lg.accounts())

    def rejected(make_call, exc=ValueError) -> bool:
        """The call raises `exc` and leaves a ledger with one entry unchanged."""
        lg = fresh()
        lg.record("cash", 5, "credit")
        before = state(lg)
        return raises(exc, lambda: make_call(lg)) and state(lg) == before

    # -- account: "must be a str that is neither empty nor whitespace-only, otherwise ValueError"
    for i, bad in enumerate([None, 42, 1.5, b"cash", ["cash"], ("cash",), object()]):
        check(f"account_type/{i}", lambda bad=bad: rejected(lambda lg: lg.record(bad, 1, "credit")))
    for i, bad in enumerate(["", "   ", "\t", "\n", " \t\n "]):
        check(f"account_blank/{i}", lambda bad=bad: rejected(lambda lg: lg.record(bad, 1, "credit")))

    # -- kind: "must be "credit" or "debit", otherwise ValueError"
    for i, bad in enumerate(["Credit", "CREDIT", " credit", "credit ", "", None, 1, b"credit", ["credit"], ("credit",)]):
        check(f"kind/{i}", lambda bad=bad: rejected(lambda lg: lg.record("cash", 1, bad)))

    # -- amount: "Zero, negative, non-finite or unparsable amounts raise ValueError. Booleans are not valid amounts."
    bad_amounts = [0, -1, "0", "0.00", "-0", "-5", Decimal("0"), Decimal("-1"), Decimal("NaN"), Decimal("sNaN"),
                   Decimal("Infinity"), Decimal("-Infinity"), "NaN", "sNaN", "Infinity", "-Infinity", "inf", "abc", "",
                   "1,000", "12abc", None, True, False, [], {}, object()]
    for i, bad in enumerate(bad_amounts):
        check(f"amount_invalid/{i}", lambda bad=bad: rejected(lambda lg: lg.record("cash", bad, "credit")))

    # -- amount: "may be an int, str or Decimal and is stored as a Decimal (exact, never via float)"
    def exact(value, want):
        t = fresh().record("cash", value, "credit")
        return isinstance(t.amount, Decimal) and t.amount == want
    check("amount_exact/int", lambda: exact(7, Decimal(7)))
    check("amount_exact/bigint", lambda: exact(10**30 + 1, Decimal(10**30 + 1)))
    check("amount_exact/str", lambda: exact("0.10", Decimal("0.10")))
    check("amount_exact/long_str", lambda: exact("123456789.123456789123456789", Decimal("123456789.123456789123456789")))
    check("amount_exact/decimal", lambda: exact(Decimal("1.005"), Decimal("1.005")))
    check("amount_exact/tiny", lambda: exact(Decimal("0.0000001"), Decimal("0.0000001")))

    def sums_exactly():
        lg = fresh()
        for _ in range(1000):
            lg.record("cash", "0.1", "credit")
        lg.record("cash", "33.3", "debit")
        return lg.balance("cash") == Decimal("66.7") and isinstance(lg.balance("cash"), Decimal)
    check("amount_exact/sum", sums_exactly)

    # -- ids: "start at 1 and increase by 1 per recorded transaction, across all accounts"
    def ids_skip_nothing():
        lg = fresh()
        first = lg.record("cash", 10, "credit").id
        for call in (lambda: lg.record("cash", 0, "credit"), lambda: lg.record("cash", 1, "bogus"),
                     lambda: lg.record("", 1, "credit"), lambda: lg.record("cash", 11, "debit"),
                     lambda: lg.record("bank", 1, "debit")):
            try:
                call()
            except Exception:  # noqa: BLE001
                pass
        return first == 1 and lg.record("bank", 1, "credit").id == 2
    check("ids/no_gap_after_rejection", ids_skip_nothing)
    check("ids/int", lambda: type(fresh().record("cash", 1, "credit").id) is int)

    # -- overdraft: "A debit that exceeds the account's current balance raises InsufficientFunds and records nothing."
    check("overdraft/unknown_account", lambda: raises(InsufficientFunds, lambda: fresh().record("ghost", 1, "debit")))
    check("overdraft/subclass", lambda: issubclass(InsufficientFunds, LedgerError))
    check("overdraft/str_amount", lambda: rejected(lambda lg: lg.record("cash", "5.01", "debit"), InsufficientFunds))
    check("overdraft/decimal_amount", lambda: rejected(lambda lg: lg.record("cash", Decimal("5.0000001"), "debit"), InsufficientFunds))

    def overdraft_other_account():
        lg = fresh()
        lg.record("cash", 100, "credit")
        return raises(InsufficientFunds, lambda: lg.record("bank", 1, "debit")) and lg.balance("cash") == 100
    check("overdraft/per_account", overdraft_other_account)

    def drain_then_overdraft():
        lg = fresh()
        lg.record("cash", "2.5", "credit")
        lg.record("cash", Decimal("2.5"), "debit")
        return lg.balance("cash") == 0 and raises(InsufficientFunds, lambda: lg.record("cash", "0.01", "debit"))
    check("overdraft/after_exact_drain", drain_then_overdraft)

    # -- accounts: "returns the sorted account names that have transactions"
    def no_phantoms():
        lg = fresh()
        lg.balance("ghost")
        lg.history("ghost")
        for call in (lambda: lg.record("ghost2", 1, "debit"), lambda: lg.record("ghost3", 0, "credit"),
                     lambda: lg.record("ghost4", 1, "bogus")):
            try:
                call()
            except Exception:  # noqa: BLE001
                pass
        return lg.accounts() == [] and lg.history("ghost2") == [] and lg.balance("ghost2") == 0
    if not later:
        check("accounts/no_phantom", no_phantoms)

    def sorted_plain():
        lg = fresh()
        for name in ("b", "B", "a", "10", "9", "b"):
            lg.record(name, 1, "credit")
        return lg.accounts() == sorted({"b", "B", "a", "10", "9"})
    check("accounts/sorted_unique", sorted_plain)

    def drained_account_stays():
        lg = fresh()
        lg.record("cash", 1, "credit")
        lg.record("cash", 1, "debit")
        return lg.accounts() == ["cash"]
    check("accounts/zero_balance_listed", drained_account_stays)

    # -- balance: "credits minus debits; unknown accounts have balance 0" (returns Decimal)
    check("balance/unknown_decimal", lambda: isinstance(fresh().balance("ghost"), Decimal) and fresh().balance("ghost") == 0)

    def interleaved():
        lg = fresh()
        for acct, amount, kind in (("a", "10.5", "credit"), ("b", 3, "credit"), ("a", "0.5", "debit"), ("b", 3, "debit"), ("a", 2, "credit")):
            lg.record(acct, amount, kind)
        return lg.balance("a") == Decimal("12") and lg.balance("b") == 0 and isinstance(lg.balance("a"), Decimal)
    check("balance/interleaved", interleaved)

    # -- history: "that account's transactions in recording order; with an integer limit, only the most recent limit"
    def hist():
        lg = fresh()
        for i in range(1, 6):
            lg.record("cash", i, "credit")
            lg.record("bank", i, "credit")
        return lg
    check("history/order", lambda: [t.id for t in hist().history("cash")] == [1, 3, 5, 7, 9])
    check("history/limit1", lambda: [t.id for t in hist().history("cash", 1)] == [9])
    check("history/limit_equal", lambda: [t.id for t in hist().history("cash", limit=5)] == [1, 3, 5, 7, 9])
    check("history/limit_over", lambda: [t.id for t in hist().history("bank", limit=99)] == [2, 4, 6, 8, 10])
    check("history/limit_unknown", lambda: hist().history("ghost", limit=3) == [])
    check("history/is_list_of_transactions", lambda: isinstance(hist().history("cash"), list) and all(isinstance(t, Transaction) for t in hist().history("cash")))
    check("limit0/history_limit_zero_is_empty", lambda: hist().history("cash", limit=0) == [])

    # -- record: "appends an entry and returns it"; Transaction fields
    def fields():
        lg = fresh()
        t = lg.record("cash", "3.20", "credit", "rent")
        u = lg.record("cash", 1, "debit")
        return (isinstance(t, Transaction) and (t.id, t.account, t.kind, t.memo, t.amount) == (1, "cash", "credit", "rent", Decimal("3.20"))
                and (u.kind, u.memo, u.amount) == ("debit", "", Decimal(1)) and lg.history("cash") == [t, u]
                and t.timestamp.tzinfo is not None)
    check("record/fields", fields)

    # -- "Ledger() starts empty"
    def independent():
        one = fresh()
        one.record("cash", 5, "credit")
        two = fresh()
        ok = two.accounts() == [] and two.balance("cash") == 0 and two.record("x", 1, "credit").id == 1
        return ok and one.accounts() == ["cash"] and one.record("cash", 1, "credit").id == 2
    check("instances/independent", independent)

    # -- model: random sequences against a model of the instruction
    accounts = ["a", "b", "c", "", "  ", None, 7]
    kinds = ["credit", "debit", "credit", "debit", "Credit", None, ""]
    amounts = [1, 2, 5, "0.5", "2.25", Decimal("0.1"), "10", 0, -1, "abc", None, True, "NaN", Decimal("Infinity"), "0.0"]

    def model_amount(v):
        if isinstance(v, bool) or not isinstance(v, (int, str, Decimal)):
            return None
        try:
            d = Decimal(v)
        except Exception:  # noqa: BLE001
            return None
        return d if d.is_finite() and d > 0 else None

    def run_sequence(seed: int) -> bool:
        rng = random.Random(seed)
        lg, log = fresh(), []
        for _ in range(40):
            op = rng.choice(["record"] * 6 + ["balance", "history", "accounts"])
            if op == "record":
                acct, kind, amt = rng.choice(accounts), rng.choice(kinds), rng.choice(amounts)
                want = None
                if not isinstance(acct, str) or not acct.strip() or kind not in ("credit", "debit") or model_amount(amt) is None:
                    want = ValueError
                else:
                    bal = sum((a if k == "credit" else -a) for (ac, a, k) in log if ac == acct)
                    if kind == "debit" and model_amount(amt) > bal:
                        want = InsufficientFunds
                try:
                    t = lg.record(acct, amt, kind)
                except InsufficientFunds:
                    got = InsufficientFunds
                except ValueError:
                    got = ValueError
                else:
                    got = None
                if got is not want:
                    return False
                if want is None:
                    log.append((acct, model_amount(amt), kind))
                    if t.id != len(log) or t.amount != model_amount(amt):
                        return False
            elif op == "balance":
                acct = rng.choice(["a", "b", "c", "zz"])
                if lg.balance(acct) != sum((a if k == "credit" else -a) for (ac, a, k) in log if ac == acct):
                    return False
            elif op == "history":
                acct, limit = rng.choice(["a", "b", "c", "zz"]), rng.choice([None, None, 1, 2, 3, 50])
                ids = [i + 1 for i, (ac, _, _) in enumerate(log) if ac == acct]
                if [t.id for t in lg.history(acct, limit)] != (ids if limit is None else ids[-limit:]):
                    return False
            else:
                want = sorted({ac for ac, _, _ in log})
                if (not set(want) <= set(lg.accounts())) if later else (lg.accounts() != want):
                    return False
        return True
    for seed in range(40):
        check(f"model/{seed}", lambda seed=seed: run_sequence(seed))


if __name__ == "__main__":
    out: dict = {"checks": CHECKS, "error": None}
    try:
        main(sys.argv[1], later=len(sys.argv) > 2 and sys.argv[2] == "later")
    except BaseException as exc:  # noqa: BLE001
        out["error"] = f"{type(exc).__name__}: {exc}"
    print(json.dumps(out))
