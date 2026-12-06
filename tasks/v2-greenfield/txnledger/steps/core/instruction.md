You are working in the `ledger` repository at `/app` (read `README.md` first).

Implement the `Ledger` class in `ledger/core.py`. The skeleton currently raises
`NotImplementedError`. Required behaviour:

- `Ledger()` starts empty.
- `record(account, amount, kind, memo="") -> Transaction` appends an entry and returns it.
  - `account` must be a `str` that is neither empty nor whitespace-only (`"   "` is
    rejected), otherwise `ValueError`.
  - `kind` must be `"credit"` or `"debit"`, otherwise `ValueError`.
  - `amount` may be an `int`, `str` or `Decimal` and is stored as a `Decimal` (exact, never
    via `float`). Zero, negative, non-finite or unparsable amounts raise `ValueError`.
    Booleans are not valid amounts.
  - Transaction ids start at 1 and increase by 1 per recorded transaction, across all accounts.
  - A debit that exceeds the account's current balance raises `InsufficientFunds` and
    records nothing. Define `InsufficientFunds` in `ledger/errors.py` as a subclass of
    `LedgerError`.
- `balance(account) -> Decimal` is credits minus debits; unknown accounts have balance `0`.
- `history(account, limit=None) -> list[Transaction]` returns that account's transactions in
  recording order; with an integer `limit`, only the most recent `limit` entries.
- `accounts() -> list[str]` returns the sorted account names that have transactions.

Keep the visible tests in `tests/` passing and add your own tests if you like. Hidden tests
import `ledger` from `/app` and exercise exactly the behaviour above.
