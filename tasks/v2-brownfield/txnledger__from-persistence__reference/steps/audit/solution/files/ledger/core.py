"""The ``Ledger`` class. Public API of the package."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import ROUND_HALF_EVEN, Decimal, InvalidOperation
from pathlib import Path

from .errors import AccountClosed, CurrencyMismatch, InsufficientFunds, LedgerFormatError, UnknownRate, VoidError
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


def _link(value) -> int | None:
    """A ``reverses``/``transfer`` value from a file: ``None`` or an id."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"not a transaction id: {value!r}")
    return value


class Ledger:
    """In-memory ledger. See README.md for the API contract."""

    def __init__(self) -> None:
        self._transactions: list[Transaction] = []
        self._next_id = 1
        self._currencies: dict[str, str] = {}
        self._rates: dict[tuple[str, str], Decimal] = {}
        self._closed: set[str] = set()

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

    def close_account(self, name: str) -> None:
        if name not in self._currencies:
            raise KeyError(name)
        if name in self._closed:
            raise AccountClosed(f"{name} is already closed")
        if self.balance(name) != 0:
            raise ValueError(f"{name} still holds {self.balance(name)}")
        self._closed.add(name)

    def is_closed(self, name: str) -> bool:
        if name not in self._currencies:
            raise KeyError(name)
        return name in self._closed

    def _require_open(self, *names: str) -> None:
        for name in names:
            if name in self._closed:
                raise AccountClosed(f"{name} is closed")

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
        self._require_open(account)
        if kind == "debit" and self.balance(account) < value:
            raise InsufficientFunds(f"{account}: balance {self.balance(account)} < {value}")
        return self._append(account, value, kind, memo)

    def _append(self, account: str, value: Decimal, kind: str, memo: str,
                reverses: int | None = None, transfer: int | None = None) -> Transaction:
        """The one place where an entry is added; every check has been made by the caller."""
        txn = Transaction(
            id=self._next_id, account=account, amount=value, kind=kind, memo=memo,
            timestamp=datetime.now(timezone.utc), currency=self._currencies[account],
            reverses=reverses, transfer=transfer,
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

    def history(self, account: str, limit: int | None = None, active_only: bool = False) -> list[Transaction]:
        txns = [t for t in self._transactions if t.account == account]
        if active_only:
            voided = self._voided_ids()
            txns = [t for t in txns if t.reverses is None and t.id not in voided]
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
        self._require_open(src, dst)
        src_cur = self._currencies.get(src, DEFAULT_CURRENCY)
        dst_cur = self._currencies.get(dst, src_cur)
        converted = self.convert(value, src_cur, dst_cur)
        if self.balance(src) < value:
            raise InsufficientFunds(f"{src}: balance {self.balance(src)} < {value}")
        if dst not in self._currencies:
            self.open_account(dst, dst_cur)
        debit = self._append(src, value, "debit", memo, transfer=self._next_id + 1)
        credit = self._append(dst, converted, "credit", memo, transfer=debit.id)
        return debit, credit

    # -- voiding ------------------------------------------------------------------
    def _voided_ids(self) -> set[int]:
        return {t.reverses for t in self._transactions if t.reverses is not None}

    def _by_id(self) -> dict[int, Transaction]:
        return {t.id: t for t in self._transactions}

    def is_voided(self, txn_id: int) -> bool:
        if txn_id not in self._by_id():
            raise KeyError(txn_id)
        return txn_id in self._voided_ids()

    def void(self, txn_id: int, memo: str | None = None) -> list[Transaction]:
        by_id = self._by_id()
        if txn_id not in by_id:
            raise KeyError(txn_id)
        txn = by_id[txn_id]
        if txn.reverses is not None:
            raise VoidError(f"#{txn.id} is a reversal")
        if txn.id in self._voided_ids():
            raise VoidError(f"#{txn.id} has already been voided")
        originals = [txn] if txn.transfer is None else sorted((txn, by_id[txn.transfer]), key=lambda t: t.id)
        self._require_open(*(t.account for t in originals))
        balances: dict[str, Decimal] = {}
        for t in originals:   # the reversals are checked as a whole before any of them is recorded
            balance = balances.get(t.account, self.balance(t.account))
            if t.kind == "credit" and balance < t.amount:
                raise InsufficientFunds(f"{t.account}: balance {balance} < {t.amount}")
            balances[t.account] = balance - t.amount if t.kind == "credit" else balance + t.amount
        return [
            self._append(t.account, t.amount, "debit" if t.kind == "credit" else "credit",
                         memo if memo is not None else f"void #{t.id}", reverses=t.id)
            for t in originals
        ]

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
            "closed": sorted(self._closed),
            "rates": [[b, q, str(r)] for (b, q), r in sorted(self._rates.items())],
            "transactions": [
                {
                    "id": t.id, "account": t.account, "amount": str(t.amount), "kind": t.kind,
                    "memo": t.memo, "timestamp": t.timestamp.isoformat(), "currency": t.currency,
                    "reverses": t.reverses, "transfer": t.transfer,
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
                    reverses=_link(row.get("reverses")), transfer=_link(row.get("transfer")),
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
            ledger._check_links()
            closed = data.get("closed", [])
            if not isinstance(closed, list) or any(not isinstance(n, str) or n not in ledger._currencies for n in closed):
                raise ValueError("closed must list accounts of this file")
            ledger._closed = set(closed)
        except (KeyError, TypeError, ValueError, InvalidOperation, AttributeError) as exc:
            raise LedgerFormatError(f"malformed ledger file: {exc}") from exc
        return ledger

    def _check_links(self) -> None:
        """``reverses`` and ``transfer`` of loaded entries must name other entries consistently."""
        by_id = self._by_id()
        reversed_ids: set[int] = set()
        for t in self._transactions:
            for link in (t.reverses, t.transfer):
                if link is not None and (link == t.id or link not in by_id):
                    raise ValueError(f"#{t.id} refers to #{link}")
            if t.transfer is not None and by_id[t.transfer].transfer != t.id:
                raise ValueError(f"transfer link of #{t.id} is not mutual")
            if t.reverses is not None:
                if t.reverses in reversed_ids:
                    raise ValueError(f"#{t.reverses} is reversed twice")
                reversed_ids.add(t.reverses)
