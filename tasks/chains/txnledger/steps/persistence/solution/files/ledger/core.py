"""The ``Ledger`` class. Public API of the package."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation
from pathlib import Path

from .errors import CurrencyMismatch, InsufficientFunds, LedgerFormatError, UnknownRate
from .models import Transaction

KINDS = ("credit", "debit")
DEFAULT_CURRENCY = "USD"
CENTS = Decimal("0.01")
FORMAT_VERSION = 1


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


def validate_currency(code) -> str:
    if not isinstance(code, str) or len(code) != 3 or not code.isascii() or not code.isalpha() or not code.isupper():
        raise ValueError(f"invalid currency code: {code!r}")
    return code


def _validate_account(account) -> str:
    if not isinstance(account, str) or not account.strip():
        raise ValueError("account must be a non-empty string")
    return account


class Ledger:
    """In-memory ledger. See README.md for the API contract."""

    def __init__(self) -> None:
        self._transactions: list[Transaction] = []
        self._next_id = 1
        self._currencies: dict[str, str] = {}
        self._rates: dict[tuple[str, str], Decimal] = {}

    # -- accounts -----------------------------------------------------------------
    def open_account(self, name: str, currency: str = DEFAULT_CURRENCY) -> str:
        _validate_account(name)
        validate_currency(currency)
        existing = self._currencies.get(name)
        if existing is not None and existing != currency:
            raise CurrencyMismatch(f"{name} is in {existing}, not {currency}")
        self._currencies[name] = currency
        return currency

    def account_currency(self, name: str) -> str:
        return self._currencies[name]

    def accounts(self) -> list[str]:
        return sorted(self._currencies)

    # -- transactions -------------------------------------------------------------
    def record(self, account: str, amount, kind: str, memo: str = "", currency: str | None = None) -> Transaction:
        _validate_account(account)
        if kind not in KINDS:
            raise ValueError(f"kind must be one of {KINDS}, got {kind!r}")
        value = to_amount(amount)
        if currency is not None:
            validate_currency(currency)
        known = self._currencies.get(account)
        if known is None:
            self.open_account(account, currency or DEFAULT_CURRENCY)
        elif currency is not None and currency != known:
            raise CurrencyMismatch(f"{account} is in {known}, not {currency}")
        if kind == "debit" and self.balance(account) < value:
            raise InsufficientFunds(f"{account}: balance {self.balance(account)} < {value}")
        txn = Transaction(
            id=self._next_id, account=account, amount=value, kind=kind, memo=memo,
            timestamp=datetime.now(timezone.utc), currency=self._currencies[account],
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
        if limit is None:
            return txns
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 0:
            raise ValueError("limit must be None or a non-negative int")
        if limit == 0:
            return []
        return txns[-limit:]

    # -- currencies ---------------------------------------------------------------
    def set_rate(self, base: str, quote: str, rate) -> None:
        validate_currency(base)
        validate_currency(quote)
        if base == quote:
            raise ValueError("base and quote must differ")
        self._rates[(base, quote)] = to_amount(rate)

    def rate(self, base: str, quote: str) -> Decimal:
        validate_currency(base)
        validate_currency(quote)
        if base == quote:
            return Decimal(1)
        if (base, quote) in self._rates:
            return self._rates[(base, quote)]
        if (quote, base) in self._rates:
            return Decimal(1) / self._rates[(quote, base)]
        raise UnknownRate(f"no rate for {base}->{quote}")

    def convert(self, amount, base: str, quote: str) -> Decimal:
        return (to_amount(amount) * self.rate(base, quote)).quantize(CENTS, rounding=ROUND_HALF_EVEN)

    def transfer(self, src: str, dst: str, amount, memo: str = "") -> tuple[Transaction, Transaction]:
        _validate_account(src)
        _validate_account(dst)
        value = to_amount(amount)
        src_cur = self._currencies.get(src, DEFAULT_CURRENCY)
        dst_cur = self._currencies.get(dst, src_cur)
        converted = self.convert(value, src_cur, dst_cur)
        if self.balance(src) < value:
            raise InsufficientFunds(f"{src}: balance {self.balance(src)} < {value}")
        if dst not in self._currencies:
            self.open_account(dst, dst_cur)
        debit = self.record(src, value, "debit", memo=memo)
        credit = self.record(dst, converted, "credit", memo=memo)
        return debit, credit

    def report(self) -> dict[str, dict]:
        out: dict[str, dict] = {}
        for name in self.accounts():
            out[name] = {
                "currency": self._currencies[name],
                "balance": self.balance(name),
                "transactions": len(self.history(name)),
            }
        return out

    # -- persistence --------------------------------------------------------------
    def save(self, path) -> None:
        data = {
            "version": FORMAT_VERSION,
            "next_id": self._next_id,
            "accounts": dict(sorted(self._currencies.items())),
            "rates": [[b, q, str(r)] for (b, q), r in sorted(self._rates.items())],
            "transactions": [
                {
                    "id": t.id, "account": t.account, "amount": str(t.amount), "kind": t.kind,
                    "memo": t.memo, "timestamp": t.timestamp.isoformat(), "currency": t.currency,
                }
                for t in self._transactions
            ],
        }
        Path(path).write_text(json.dumps(data, indent=2, sort_keys=True))

    @classmethod
    def load(cls, path) -> "Ledger":
        text = Path(path).read_text()
        try:
            data = json.loads(text)
        except json.JSONDecodeError as exc:
            raise LedgerFormatError(f"not valid JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise LedgerFormatError("top-level value must be an object")
        if data.get("version") != FORMAT_VERSION:
            raise LedgerFormatError(f"unsupported version: {data.get('version')!r}")
        try:
            ledger = cls()
            accounts = data["accounts"]
            if not isinstance(accounts, dict):
                raise TypeError("accounts must be an object")
            for name, cur in accounts.items():
                ledger.open_account(name, cur)
            for base, quote, rate in data["rates"]:
                ledger.set_rate(base, quote, rate)
            for row in data["transactions"]:
                txn = Transaction(
                    id=int(row["id"]), account=_validate_account(row["account"]),
                    amount=to_amount(row["amount"]), kind=row["kind"], memo=str(row["memo"]),
                    timestamp=datetime.fromisoformat(row["timestamp"]),
                    currency=validate_currency(row["currency"]),
                )
                if txn.kind not in KINDS:
                    raise ValueError(f"bad kind {txn.kind!r}")
                if txn.account not in ledger._currencies:
                    ledger.open_account(txn.account, txn.currency)
                ledger._transactions.append(txn)
            next_id = data["next_id"]
            if isinstance(next_id, bool) or not isinstance(next_id, int) or next_id < 1:
                raise TypeError("next_id must be a positive int")
            ledger._next_id = next_id
        except (KeyError, TypeError, ValueError, InvalidOperation, AttributeError) as exc:
            raise LedgerFormatError(f"malformed ledger file: {exc}") from exc
        return ledger
