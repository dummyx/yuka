The `ledger` package at `/app` now needs multi-currency support. Existing behaviour must keep
working: an account that is never given a currency is in `"USD"`.

Changes:

1. `Transaction` gains a `currency: str = "USD"` field (ISO-4217 style code).
2. Every account has exactly one currency, fixed when it is first used.
   - `Ledger.open_account(name, currency="USD") -> str` registers an account and returns
     its currency. Opening an existing account with a different currency raises
     `CurrencyMismatch` (new, subclass of `LedgerError` in `ledger/errors.py`).
   - `record(...)` accepts an optional keyword `currency=None`. If the account is unknown
     it is opened with that currency (or `"USD"`). If it is known and `currency` is given
     but differs from the account currency, raise `CurrencyMismatch` and record nothing.
     Recorded transactions carry the account's currency.
   - `account_currency(name) -> str`; unknown account raises `KeyError`.
   - Currency codes must be exactly three uppercase ASCII letters, otherwise `ValueError`.
   - `accounts()` now lists every known account, including ones opened without transactions.
3. Exchange rates.
   - `set_rate(base, quote, rate)` stores how many `quote` units one `base` unit buys. The
     rate must be a positive number (same validation as amounts); `base == quote` raises
     `ValueError`.
   - `rate(base, quote) -> Decimal` returns `1` when the codes are equal, the stored rate,
     or the inverse of the stored opposite direction. Otherwise raise `UnknownRate`
     (new, subclass of `LedgerError`).
   - `convert(amount, base, quote) -> Decimal` returns `amount * rate` rounded to two
     decimal places with `ROUND_HALF_EVEN`.
4. `transfer(src, dst, amount, memo="") -> tuple[Transaction, Transaction]` debits `amount`
   from `src` (in `src`'s currency) and credits the converted amount to `dst`. If `dst`
   is unknown it is opened in `src`'s currency. The operation is atomic: if the debit would
   overdraw `src` or the rate is unknown, raise the corresponding error and record nothing.
5. `report() -> dict[str, dict]` maps each known account (sorted) to
   `{"currency": str, "balance": Decimal, "transactions": int}`.

Hidden tests cover this step and re-run the previous step's tests.
