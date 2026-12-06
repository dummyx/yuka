import json
from decimal import Decimal
from pathlib import Path

import pytest

from ledger import Ledger, LedgerError
from ledger.errors import AccountClosed, InsufficientFunds, LedgerFormatError, VoidError


def _ids(txns):
    return [t.id for t in txns]


def _fx() -> Ledger:
    """usd holds 100 (transaction 1); eur exists; 1 USD buys 0.5 EUR."""
    lg = Ledger()
    lg.record("usd", 100, "credit")
    lg.open_account("eur", "EUR")
    lg.set_rate("USD", "EUR", "0.5")
    return lg


def _audited() -> Ledger:
    lg = _fx()
    lg.transfer("usd", "eur", 40, memo="fx")        # 2 (usd debit 40), 3 (eur credit 20)
    lg.record("usd", 7, "debit", memo="fee")        # 4
    lg.void(4)                                      # 5 (usd credit 7, reverses 4)
    lg.open_account("old", "USD")
    lg.close_account("old")
    return lg


def test_new_errors_are_ledger_errors():
    assert issubclass(VoidError, LedgerError) and issubclass(AccountClosed, LedgerError)


# --- A. voiding -----------------------------------------------------------------------------

def test_ordinary_entries_have_no_links():
    t = Ledger().record("cash", 1, "credit")
    assert t.reverses is None and t.transfer is None


def test_void_credit_records_a_reversal():
    lg = Ledger()
    lg.record("cash", "12.50", "credit", memo="in")
    lg.record("cash", 5, "credit")
    out = lg.void(1)
    assert isinstance(out, list) and len(out) == 1
    r = out[0]
    assert (r.id, r.account, r.amount, r.kind, r.currency) == (3, "cash", Decimal("12.50"), "debit", "USD")
    assert (r.reverses, r.transfer, r.memo) == (1, None, "void #1")
    assert _ids(lg.history("cash")) == [1, 2, 3]
    first = lg.history("cash")[0]
    assert (first.kind, first.amount, first.memo, first.reverses) == ("credit", Decimal("12.50"), "in", None)


def test_void_debit_records_a_credit_with_the_given_memo():
    lg = Ledger()
    lg.record("eur", 10, "credit", currency="EUR")
    lg.record("eur", 4, "debit")
    (r,) = lg.void(2, memo="entered twice")
    assert (r.id, r.kind, r.amount, r.currency, r.reverses, r.memo) == (3, "credit", Decimal(4), "EUR", 2, "entered twice")
    assert lg.balance("eur") == Decimal(10)


def test_balance_and_report_count_reversals_like_any_entry():
    lg = Ledger()
    lg.record("cash", 10, "credit")
    lg.record("cash", 3, "credit")
    lg.void(2)
    assert lg.balance("cash") == Decimal(10)
    assert lg.report()["cash"] == {"currency": "USD", "balance": Decimal(10), "transactions": 3}


def test_ids_continue_after_a_void():
    lg = Ledger()
    lg.record("a", 5, "credit")
    lg.void(1)
    assert lg.record("b", 1, "credit").id == 3


def test_void_unknown_id_is_a_key_error():
    lg = Ledger()
    with pytest.raises(KeyError):
        lg.void(1)
    lg.record("a", 5, "credit")
    with pytest.raises(KeyError):
        lg.void(99)
    assert len(lg.history("a")) == 1


def test_void_twice_and_void_of_a_reversal():
    lg = Ledger()
    lg.record("a", 5, "credit")
    lg.record("a", 5, "credit")
    (r,) = lg.void(1)
    with pytest.raises(VoidError):
        lg.void(1)
    with pytest.raises(VoidError):
        lg.void(r.id)
    assert _ids(lg.history("a")) == [1, 2, 3] and lg.balance("a") == Decimal(5)


def test_void_of_a_credit_needs_the_funds():
    lg = Ledger()
    lg.record("a", 10, "credit")
    lg.record("a", 7, "debit")
    with pytest.raises(InsufficientFunds):
        lg.void(1)
    assert _ids(lg.history("a")) == [1, 2] and lg.balance("a") == Decimal(3)
    assert lg.is_voided(1) is False
    assert lg.record("a", 7, "credit").id == 3      # nothing was recorded by the failed void
    lg.void(1)                                      # the balance is exactly 10 now
    assert lg.balance("a") == Decimal(0)


def test_is_voided():
    lg = Ledger()
    lg.record("a", 5, "credit")
    lg.record("a", 6, "credit")
    assert lg.is_voided(1) is False
    (r,) = lg.void(1)
    assert lg.is_voided(1) is True and lg.is_voided(2) is False and lg.is_voided(r.id) is False
    with pytest.raises(KeyError):
        lg.is_voided(99)


def test_transfer_entries_name_each_other():
    lg = _fx()
    debit, credit = lg.transfer("usd", "eur", 40)
    assert (debit.id, credit.id) == (2, 3)
    assert (debit.transfer, credit.transfer) == (3, 2)
    assert debit.reverses is None and credit.reverses is None


def test_void_of_a_transfer_reverses_both_entries():
    lg = _fx()
    debit, credit = lg.transfer("usd", "eur", 40)
    out = lg.void(debit.id)
    assert len(out) == 2
    a, b = out
    assert (a.id, a.account, a.kind, a.amount, a.currency, a.reverses, a.transfer, a.memo) == \
           (4, "usd", "credit", Decimal(40), "USD", 2, None, "void #2")
    assert (b.id, b.account, b.kind, b.amount, b.currency, b.reverses, b.transfer, b.memo) == \
           (5, "eur", "debit", Decimal("20.00"), "EUR", 3, None, "void #3")
    assert lg.balance("usd") == Decimal(100) and lg.balance("eur") == Decimal(0)
    assert lg.is_voided(2) and lg.is_voided(3)


def test_void_of_a_transfer_through_its_credit_entry():
    lg = _fx()
    debit, credit = lg.transfer("usd", "eur", 40)
    out = lg.void(credit.id, memo="undo")
    assert [(r.reverses, r.memo) for r in out] == [(2, "undo"), (3, "undo")]
    assert _ids(out) == [4, 5]
    with pytest.raises(VoidError):
        lg.void(debit.id)
    with pytest.raises(VoidError):
        lg.void(credit.id)
    assert lg.balance("usd") == Decimal(100)


def test_void_of_a_transfer_is_atomic_when_the_destination_lacks_funds():
    lg = _fx()
    lg.transfer("usd", "eur", 40)                   # eur holds 20
    lg.record("eur", 15, "debit")                   # 4: eur holds 5
    with pytest.raises(InsufficientFunds):
        lg.void(2)
    assert lg.balance("usd") == Decimal(60) and lg.balance("eur") == Decimal(5)
    assert _ids(lg.history("usd")) == [1, 2] and _ids(lg.history("eur")) == [3, 4]
    assert not lg.is_voided(2) and not lg.is_voided(3)
    assert lg.record("usd", 1, "credit").id == 5


def test_history_active_only():
    lg = Ledger()
    for amount in (10, 20, 30):
        lg.record("cash", amount, "credit")
    lg.void(2)                                      # 4
    lg.record("cash", 5, "credit")                  # 5
    assert _ids(lg.history("cash")) == [1, 2, 3, 4, 5]
    assert _ids(lg.history("cash", active_only=True)) == [1, 3, 5]
    assert _ids(lg.history("cash", limit=2, active_only=True)) == [3, 5]
    assert _ids(lg.history("cash", limit=2)) == [4, 5]
    assert lg.history("cash", 0, True) == []
    with pytest.raises(ValueError):
        lg.history("cash", limit=-1, active_only=True)


def test_history_active_only_after_a_voided_transfer():
    lg = _fx()
    lg.transfer("usd", "eur", 40)
    lg.void(3)
    assert _ids(lg.history("usd", active_only=True)) == [1]
    assert lg.history("eur", active_only=True) == []
    assert _ids(lg.history("eur")) == [3, 5]


# --- B. closing -----------------------------------------------------------------------------

def test_close_account_rules():
    lg = Ledger()
    lg.record("a", 10, "credit")
    lg.open_account("b")
    with pytest.raises(KeyError):
        lg.close_account("nope")
    with pytest.raises(ValueError):
        lg.close_account("a")
    assert lg.is_closed("a") is False and lg.is_closed("b") is False
    assert lg.close_account("b") is None
    assert lg.is_closed("b") is True
    with pytest.raises(AccountClosed):
        lg.close_account("b")
    with pytest.raises(KeyError):
        lg.is_closed("nope")
    lg.record("a", 10, "debit")
    lg.close_account("a")
    assert lg.is_closed("a") is True


def test_closed_account_rejects_record():
    lg = Ledger()
    lg.open_account("b")
    lg.close_account("b")
    with pytest.raises(AccountClosed):
        lg.record("b", 1, "credit")
    with pytest.raises(AccountClosed):
        lg.record("b", 1, "debit")
    assert lg.history("b") == []
    assert lg.record("a", 1, "credit").id == 1


def test_closed_account_rejects_transfers_in_either_direction():
    lg = Ledger()
    lg.record("usd", 100, "credit")
    lg.open_account("old")
    lg.close_account("old")
    with pytest.raises(AccountClosed):
        lg.transfer("usd", "old", 10)
    with pytest.raises(AccountClosed):
        lg.transfer("old", "usd", 10)
    assert lg.balance("usd") == Decimal(100) and _ids(lg.history("usd")) == [1] and lg.history("old") == []
    assert lg.record("usd", 1, "credit").id == 2


def test_closed_account_stays_visible():
    lg = Ledger()
    lg.record("a", 5, "credit")
    lg.record("a", 5, "debit")
    lg.close_account("a")
    assert lg.accounts() == ["a"] and lg.balance("a") == Decimal(0) and _ids(lg.history("a")) == [1, 2]
    assert lg.report() == {"a": {"currency": "USD", "balance": Decimal(0), "transactions": 2}}


def test_void_on_a_closed_account():
    lg = Ledger()
    lg.record("a", 5, "credit")
    lg.record("a", 5, "debit")
    lg.close_account("a")
    with pytest.raises(AccountClosed):
        lg.void(2)
    with pytest.raises(AccountClosed):
        lg.void(1)
    assert _ids(lg.history("a")) == [1, 2] and not lg.is_voided(1) and not lg.is_voided(2)


def test_void_of_a_transfer_with_a_closed_account_records_nothing():
    lg = _fx()
    lg.transfer("usd", "eur", 40)                   # 2, 3
    lg.record("eur", 20, "debit")                   # 4
    lg.close_account("eur")
    with pytest.raises(AccountClosed):
        lg.void(2)
    assert lg.balance("usd") == Decimal(60) and _ids(lg.history("usd")) == [1, 2]
    assert not lg.is_voided(2) and not lg.is_voided(3)


# --- C. persistence -------------------------------------------------------------------------

def test_save_layout(tmp_path: Path):
    path = tmp_path / "ledger.json"
    _audited().save(path)
    data = json.loads(path.read_text())
    assert data["version"] == 1 and data["closed"] == ["old"]
    rows = {row["id"]: row for row in data["transactions"]}
    assert sorted(rows) == [1, 2, 3, 4, 5]
    assert (rows[1]["reverses"], rows[1]["transfer"]) == (None, None)
    assert (rows[2]["reverses"], rows[2]["transfer"]) == (None, 3)
    assert (rows[3]["reverses"], rows[3]["transfer"]) == (None, 2)
    assert (rows[5]["reverses"], rows[5]["transfer"]) == (4, None)
    Ledger().save(path)
    assert json.loads(path.read_text())["closed"] == []


def test_round_trip_keeps_voids_transfers_and_closed_accounts(tmp_path: Path):
    lg = _audited()
    path = tmp_path / "ledger.json"
    lg.save(path)
    restored = Ledger.load(path)
    for acct in lg.accounts():
        assert [(t.id, t.amount, t.kind, t.memo, t.reverses, t.transfer) for t in restored.history(acct)] == \
               [(t.id, t.amount, t.kind, t.memo, t.reverses, t.transfer) for t in lg.history(acct)]
    assert restored.is_voided(4) and not restored.is_voided(2)
    with pytest.raises(VoidError):
        restored.void(4)
    with pytest.raises(VoidError):
        restored.void(5)
    assert restored.is_closed("old") and not restored.is_closed("usd")
    with pytest.raises(AccountClosed):
        restored.record("old", 1, "credit")
    assert _ids(restored.history("usd", active_only=True)) == [1, 2]
    out = restored.void(3)
    assert [(r.id, r.reverses) for r in out] == [(6, 2), (7, 3)]
    assert restored.balance("usd") == Decimal(100) and restored.balance("eur") == Decimal(0)
    assert _ids(restored.history("usd", active_only=True)) == [1]


def test_files_without_the_new_keys_still_load(tmp_path: Path):
    def row(i, account, amount, kind, currency):
        return {"id": i, "account": account, "amount": amount, "kind": kind, "memo": "",
                "timestamp": "2024-01-01T00:00:00+00:00", "currency": currency}
    old = {"version": 1, "next_id": 4, "accounts": {"usd": "USD", "eur": "EUR"}, "rates": [["USD", "EUR", "0.5"]],
           "transactions": [row(1, "usd", "100", "credit", "USD"), row(2, "usd", "40", "debit", "USD"),
                            row(3, "eur", "20.00", "credit", "EUR")]}
    path = tmp_path / "old.json"
    path.write_text(json.dumps(old))
    lg = Ledger.load(path)
    assert all(t.reverses is None and t.transfer is None for a in ("usd", "eur") for t in lg.history(a))
    assert lg.is_closed("usd") is False and lg.is_voided(2) is False
    out = lg.void(2)                                # an old transfer is two unrelated entries
    assert [(r.id, r.account, r.reverses) for r in out] == [(4, "usd", 2)]
    assert lg.balance("usd") == Decimal(100) and lg.balance("eur") == Decimal("20.00")


def _set(row_id, key, value):
    def mutate(data):
        next(r for r in data["transactions"] if r["id"] == row_id)[key] = value
    return mutate


def _second_reversal(data):
    twin = dict(next(r for r in data["transactions"] if r["id"] == 5), id=6)
    data["transactions"].append(twin)
    data["next_id"] = 7


def _closed(value):
    def mutate(data):
        data["closed"] = value
    return mutate


@pytest.mark.parametrize("mutate", [
    _set(5, "reverses", 99),                # no such transaction
    _set(5, "reverses", "4"),               # not an int
    _set(5, "reverses", True),              # a boolean is not an id (True == 1, and 1 exists)
    _set(5, "reverses", 5),                 # itself
    _set(1, "transfer", 99),
    _set(2, "transfer", None),              # 3 still names 2
    _set(3, "transfer", 1),                 # 1 does not name 3
    _second_reversal,                       # 5 and 6 both reverse 4
    _closed(["nope"]),
    _closed([1]),
    _closed("old"),
], ids=["reverses-missing", "reverses-str", "reverses-bool", "reverses-self", "transfer-missing", "transfer-one-sided",
        "transfer-not-mutual", "reversed-twice", "closed-unknown", "closed-not-a-name", "closed-not-a-list"])
def test_malformed_links_raise_format_error(tmp_path: Path, mutate):
    path = tmp_path / "ledger.json"
    _audited().save(path)
    data = json.loads(path.read_text())
    mutate(data)
    path.write_text(json.dumps(data))
    with pytest.raises(LedgerFormatError):
        Ledger.load(path)
