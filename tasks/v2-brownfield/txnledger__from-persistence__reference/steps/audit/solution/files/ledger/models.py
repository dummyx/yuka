"""Data records."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class Transaction:
    """One ledger entry. ``kind`` is ``"credit"`` or ``"debit"``.

    ``reverses`` is set on a reversal (the id of the entry it cancels), ``transfer`` on the two
    entries of a transfer (the id of the other one)."""

    id: int
    account: str
    amount: Decimal
    kind: str
    memo: str = ""
    timestamp: datetime = field(default_factory=_now)
    currency: str = "USD"
    reverses: int | None = None
    transfer: int | None = None
