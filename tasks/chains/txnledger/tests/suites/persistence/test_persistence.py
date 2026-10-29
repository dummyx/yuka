import json
from decimal import Decimal
from pathlib import Path

import pytest

from ledger import Ledger, LedgerError
from ledger.errors import LedgerFormatError


def _sample() -> Ledger:
    lg = Ledger()
    lg.record("cash", "0.1", "credit", memo="a")
    lg.record("cash", "0.2", "credit", memo="b")
    lg.record("cash", "0.05", "debit")
    lg.open_account("eur", "EUR")
    lg.set_rate("USD", "EUR", "0.5")
    lg.transfer("cash", "eur", "0.1", memo="fx")
    lg.open_account("empty", "JPY")
    return lg


def test_round_trip(tmp_path: Path):
    lg = _sample()
    path = tmp_path / "ledger.json"
    lg.save(path)
    data = json.loads(path.read_text())
    assert data["version"] == 1
    restored = Ledger.load(str(path))
    assert restored.accounts() == lg.accounts()
    for acct in lg.accounts():
        assert restored.balance(acct) == lg.balance(acct)
        assert restored.account_currency(acct) == lg.account_currency(acct)
        old, new = lg.history(acct), restored.history(acct)
        assert [(t.id, t.amount, t.kind, t.memo, t.timestamp, t.currency) for t in old] == \
               [(t.id, t.amount, t.kind, t.memo, t.timestamp, t.currency) for t in new]
    assert restored.rate("USD", "EUR") == Decimal("0.5")
    assert restored.rate("EUR", "USD") == Decimal(2)
    nxt = restored.record("cash", 1, "credit")
    assert nxt.id == lg.record("cash", 1, "credit").id
    assert restored.balance("cash") == Decimal("1.15")


def test_amounts_serialised_as_strings(tmp_path: Path):
    lg = _sample()
    path = tmp_path / "l.json"
    lg.save(path)
    text = path.read_text()
    assert '"0.1"' in text or "'0.1'" in text or '"0.10"' in text
    assert "0.30000000000000004" not in text


def test_missing_file_is_file_not_found(tmp_path: Path):
    with pytest.raises(FileNotFoundError):
        Ledger.load(tmp_path / "nope.json")


@pytest.mark.parametrize("content", [
    "not json",
    "[]",
    '{"version": 2}',
    '{"next_id": 1}',
    '{"version": 1, "next_id": 1, "accounts": {"a": "USD"}, "rates": [], "transactions": [{"id": 1}]}',
    '{"version": 1, "next_id": 1, "accounts": {"a": "USD"}, "rates": [], "transactions": [{"id": 1, "account": "a", "amount": "abc", "kind": "credit", "memo": "", "timestamp": "2024-01-01T00:00:00+00:00", "currency": "USD"}]}',
    '{"version": 1, "next_id": "x", "accounts": {}, "rates": [], "transactions": []}',
    '{"version": 1, "next_id": 1, "accounts": [], "rates": [], "transactions": []}',
])
def test_malformed_files_raise_format_error(tmp_path: Path, content):
    path = tmp_path / "bad.json"
    path.write_text(content)
    with pytest.raises(LedgerFormatError):
        Ledger.load(path)
    assert issubclass(LedgerFormatError, LedgerError)


def test_history_limit_zero_and_validation():
    lg = Ledger()
    for i in range(3):
        lg.record("a", i + 1, "credit")
    assert lg.history("a", limit=0) == []
    assert len(lg.history("a", limit=None)) == 3
    assert [t.id for t in lg.history("a", limit=2)] == [2, 3]
    for bad in (-1, 1.5, "2", True):
        with pytest.raises(ValueError):
            lg.history("a", limit=bad)
