"""The ``Ledger`` class. Public API of the package."""

from __future__ import annotations

from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation

from .errors import InsufficientFunds
from .models import Transaction

KINDS = ("credit", "debit")


def to_amount(value) -> Decimal:
    """Convert user input to a positive, finite ``Decimal`` or raise ``ValueError``."""
    if isinstance(value, bool):
        raise ValueError("amount must be a number, not bool")
    try:
        amount = Decimal(str(value))
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(f"invalid amount: {value!r}") from exc
    if not amount.is_finite() or amount <= 0:
        raise ValueError("amount must be a positive finite number")
    return amount


class Ledger:
    """In-memory ledger. See README.md for the API contract."""

    def __init__(self) -> None:
        self._transactions: list[Transaction] = []
        self._next_id = 1

    def record(self, account: str, amount, kind: str, memo: str = "") -> Transaction:
        if not isinstance(account, str) or not account.strip():
            raise ValueError("account must be a non-empty string")
        if kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}, got {kind!r}")
        value = to_amount(amount)
        if kind == "debit" and self.balance(account) < value:
            raise InsufficientFunds(f"{account}: balance {self.balance(account)} < {value}")
        txn = Transaction(
            id=self._next_id, account=account, amount=value, kind=kind, memo=memo,
            timestamp=datetime.now(timezone.utc),
        )
        self._next_id += 1
        self._transactions.append(txn)
        return txn

    def balance(self, account: str) -> Decimal:
        total = Decimal("0")
        for txn in self._transactions:
            if txn.account != account:
                continue
            total += txn.amount if txn.kind == "credit" else -txn.amount
        return total

    def history(self, account: str, limit: int | None = None) -> list[Transaction]:
        txns = [t for t in self._transactions if t.account == account]
        return txns[-limit:] if limit else list(txns)

    def accounts(self) -> list[str]:
        return sorted({t.account for t in self._transactions})
