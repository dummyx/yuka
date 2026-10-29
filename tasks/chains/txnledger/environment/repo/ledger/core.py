"""The ``Ledger`` class. Public API of the package."""

from __future__ import annotations

from decimal import Decimal

from .models import Transaction


class Ledger:
    """In-memory ledger. See README.md for the API contract."""

    def __init__(self) -> None:
        raise NotImplementedError

    def record(self, account: str, amount, kind: str, memo: str = "") -> Transaction:
        raise NotImplementedError

    def balance(self, account: str) -> Decimal:
        raise NotImplementedError

    def history(self, account: str, limit: int | None = None) -> list[Transaction]:
        raise NotImplementedError

    def accounts(self) -> list[str]:
        raise NotImplementedError
