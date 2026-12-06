from decimal import Decimal

import pytest

from ledger import Ledger, LedgerError, Transaction
from ledger.errors import CurrencyMismatch, InsufficientFunds, UnknownRate


def test_transaction_has_currency_default_usd():
    txn = Transaction(id=1, account="a", amount=Decimal(1), kind="credit")
    assert txn.currency == "USD"


def test_default_currency_and_open_account():
    lg = Ledger()
    lg.record("cash", 1, "credit")
    assert lg.account_currency("cash") == "USD"
    assert lg.open_account("eur", "EUR") == "EUR"
    assert lg.accounts() == ["cash", "eur"]
    assert lg.open_account("eur", "EUR") == "EUR"
    with pytest.raises(CurrencyMismatch):
        lg.open_account("eur", "USD")
    with pytest.raises(KeyError):
        lg.account_currency("nope")
    assert issubclass(CurrencyMismatch, LedgerError) and issubclass(UnknownRate, LedgerError)


@pytest.mark.parametrize("code", ["usd", "US", "USDD", "U$D", "", None, 123])
def test_invalid_currency_codes(code):
    lg = Ledger()
    with pytest.raises(ValueError):
        lg.open_account("x", code)
    if code is not None:  # currency=None means "default / account currency"
        with pytest.raises(ValueError):
            lg.record("y", 1, "credit", currency=code)
    assert lg.accounts() == []


def test_record_with_currency_fixes_account_currency():
    lg = Ledger()
    t = lg.record("yen", 100, "credit", currency="JPY")
    assert t.currency == "JPY"
    assert lg.record("yen", 1, "credit").currency == "JPY"
    with pytest.raises(CurrencyMismatch):
        lg.record("yen", 1, "credit", currency="USD")
    assert len(lg.history("yen")) == 2


def test_rates_direct_inverse_identity_unknown():
    lg = Ledger()
    lg.set_rate("USD", "JPY", 150)
    assert lg.rate("USD", "JPY") == Decimal(150)
    assert lg.rate("JPY", "USD") == Decimal(1) / Decimal(150)
    assert lg.rate("EUR", "EUR") == Decimal(1)
    with pytest.raises(UnknownRate):
        lg.rate("USD", "EUR")
    with pytest.raises(ValueError):
        lg.set_rate("USD", "USD", 1)
    for bad in (0, -1, "x"):
        with pytest.raises(ValueError):
            lg.set_rate("USD", "GBP", bad)


def test_convert_rounds_half_even_to_cents():
    lg = Ledger()
    lg.set_rate("USD", "EUR", "0.5")
    assert lg.convert("10", "USD", "EUR") == Decimal("5.00")
    assert lg.convert("1", "EUR", "USD") == Decimal("2.00")
    lg.set_rate("USD", "GBP", "0.125")
    assert lg.convert("1", "USD", "GBP") == Decimal("0.12")  # 0.125 -> half even -> 0.12
    assert lg.convert("3", "USD", "GBP") == Decimal("0.38")  # 0.375 -> 0.38


def test_transfer_converts_and_is_atomic():
    lg = Ledger()
    lg.record("usd", 100, "credit")
    lg.open_account("eur", "EUR")
    lg.set_rate("USD", "EUR", "0.5")
    debit, credit = lg.transfer("usd", "eur", 40, memo="fx")
    assert debit.kind == "debit" and debit.amount == Decimal(40) and debit.currency == "USD"
    assert credit.kind == "credit" and credit.amount == Decimal("20.00") and credit.currency == "EUR"
    assert (debit.memo, credit.memo) == ("fx", "fx")
    assert lg.balance("usd") == Decimal(60) and lg.balance("eur") == Decimal("20.00")
    with pytest.raises(InsufficientFunds):
        lg.transfer("usd", "eur", 1000)
    assert lg.balance("usd") == Decimal(60) and lg.balance("eur") == Decimal("20.00")
    lg.open_account("gbp", "GBP")
    with pytest.raises(UnknownRate):
        lg.transfer("usd", "gbp", 1)
    assert lg.balance("usd") == Decimal(60) and lg.history("gbp") == []


def test_transfer_opens_destination_in_source_currency():
    lg = Ledger()
    lg.record("a", 10, "credit", currency="EUR")
    lg.transfer("a", "b", 4)
    assert lg.account_currency("b") == "EUR"
    assert lg.balance("b") == Decimal("4.00")


def test_report():
    lg = Ledger()
    lg.record("usd", 10, "credit")
    lg.record("usd", 4, "debit")
    lg.open_account("eur", "EUR")
    rep = lg.report()
    assert list(rep) == ["eur", "usd"]
    assert rep["usd"] == {"currency": "USD", "balance": Decimal(6), "transactions": 2}
    assert rep["eur"] == {"currency": "EUR", "balance": Decimal(0), "transactions": 0}
