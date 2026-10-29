from datetime import datetime
from decimal import Decimal

import pytest

from ledger import Ledger, LedgerError, Transaction
from ledger.errors import InsufficientFunds


def test_starts_empty():
    lg = Ledger()
    assert lg.accounts() == []
    assert lg.balance("nobody") == Decimal("0")
    assert lg.history("nobody") == []


def test_record_returns_transaction_with_sequential_ids():
    lg = Ledger()
    a = lg.record("cash", 10, "credit")
    b = lg.record("bank", "5.25", "credit", memo="deposit")
    assert isinstance(a, Transaction)
    assert (a.id, b.id) == (1, 2)
    assert b.memo == "deposit"
    assert b.amount == Decimal("5.25") and isinstance(b.amount, Decimal)
    assert isinstance(a.timestamp, datetime) and a.timestamp.tzinfo is not None


def test_balance_is_exact_decimal_arithmetic():
    lg = Ledger()
    lg.record("cash", "0.1", "credit")
    lg.record("cash", "0.2", "credit")
    assert lg.balance("cash") == Decimal("0.3")
    lg.record("cash", Decimal("0.05"), "debit")
    assert lg.balance("cash") == Decimal("0.25")


@pytest.mark.parametrize("bad", [0, -1, "-0.01", "abc", "NaN", "Infinity", None, True, 1.5e400])
def test_invalid_amounts_rejected(bad):
    lg = Ledger()
    with pytest.raises(ValueError):
        lg.record("cash", bad, "credit")
    assert lg.history("cash") == []


@pytest.mark.parametrize("kind", ["Credit", "withdrawal", "", None])
def test_invalid_kind_rejected(kind):
    with pytest.raises(ValueError):
        Ledger().record("cash", 1, kind)


@pytest.mark.parametrize("account", ["", "   ", None, 42])
def test_invalid_account_rejected(account):
    with pytest.raises(ValueError):
        Ledger().record(account, 1, "credit")


def test_overdraft_raises_and_records_nothing():
    lg = Ledger()
    lg.record("cash", 10, "credit")
    with pytest.raises(InsufficientFunds):
        lg.record("cash", "10.01", "debit")
    assert lg.balance("cash") == Decimal("10")
    assert len(lg.history("cash")) == 1
    assert issubclass(InsufficientFunds, LedgerError)
    lg.record("cash", 10, "debit")  # exactly the balance is allowed
    assert lg.balance("cash") == Decimal("0")


def test_history_order_and_limit():
    lg = Ledger()
    for i in range(1, 6):
        lg.record("cash", i, "credit")
    lg.record("other", 1, "credit")
    ids = [t.id for t in lg.history("cash")]
    assert ids == [1, 2, 3, 4, 5]
    assert [t.id for t in lg.history("cash", limit=2)] == [4, 5]
    assert [t.id for t in lg.history("cash", limit=10)] == [1, 2, 3, 4, 5]


def test_accounts_sorted_unique():
    lg = Ledger()
    lg.record("zeta", 1, "credit")
    lg.record("alpha", 1, "credit")
    lg.record("zeta", 1, "credit")
    assert lg.accounts() == ["alpha", "zeta"]


def test_ids_are_global_across_accounts():
    lg = Ledger()
    lg.record("a", 1, "credit")
    lg.record("b", 1, "credit")
    assert lg.record("a", 1, "credit").id == 3
