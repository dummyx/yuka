"""Data records."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass(frozen=True)
class Transaction:
    """One ledger entry. ``kind`` is ``"credit"`` or ``"debit"``."""

    id: int
    account: str
    amount: Decimal
    kind: str
    memo: str = ""
    timestamp: datetime = field(default_factory=_now)
    currency: str = "USD"
