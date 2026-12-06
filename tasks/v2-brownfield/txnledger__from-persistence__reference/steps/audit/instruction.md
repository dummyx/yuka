Two audit features for the `ledger` package at `/app`. Recorded transactions are never
changed or removed; both features only add entries or state.

**A. Voiding a transaction.** `Ledger.void(txn_id, memo=None) -> list[Transaction]` cancels a
transaction by recording a *reversal*: a new entry on the same account with the same amount
and currency and the opposite kind.

- `Transaction` gains two fields, both `None` by default: `reverses` (on a reversal, the id of
  the transaction it reverses) and `transfer` (on each of the two entries of a transfer, the
  id of the other entry).
- A reversal gets the next id like any other entry. Its memo is `memo` if one is given,
  otherwise `"void #<id>"` with the id of the transaction it reverses.
- A transfer is voided as a whole: voiding either of its entries reverses both, the entry
  with the lower id first. Reversals are not transfer entries (their `transfer` is `None`).
- `void` returns the new entries in recording order: one, or two for a transfer.
- It raises, and then records nothing at all (for a transfer, neither reversal):
  - `KeyError` if no transaction has that id;
  - `VoidError` (new, subclass of `LedgerError` in `ledger/errors.py`) if the transaction
    has already been voided or is itself a reversal;
  - `InsufficientFunds` if reversing a credit would overdraw its account.
- `is_voided(txn_id) -> bool` tells whether a reversal of that transaction exists (`False`
  for a reversal itself); an unknown id raises `KeyError`.
- `history(account, limit=None, active_only=False)`: with `active_only=True` the result
  leaves out voided transactions and reversals, and `limit` applies to what remains.
- `balance` and `report()` are unchanged: a reversal counts like any other entry.

**B. Closing an account.** `Ledger.close_account(name) -> None` closes an account for good.

- An unknown account raises `KeyError`, a balance other than zero `ValueError`, an account
  that is already closed `AccountClosed` (new, subclass of `LedgerError`).
- `is_closed(name) -> bool`; an unknown account raises `KeyError`.
- No entry can be recorded on a closed account. `record`, `transfer` (if either account is
  closed) and `void` (if a reversal would go to a closed account) raise `AccountClosed` and
  record nothing: for a transfer, or the void of one, neither entry. Where both
  `AccountClosed` and `InsufficientFunds` apply, raise `AccountClosed`.
- A closed account stays in `accounts()` and `report()`, and its balance and history can
  still be read.

**C. Persistence.** `save` and `load` carry all of this across a round trip, so that after
loading, voiding and closing behave exactly as they would have before saving. The format
stays version 1, with three additions:

- every transaction object has `"reverses"` and `"transfer"`, each an id or `null`;
- the top level has `"closed"`, the sorted list of the closed accounts' names.

Files written before this change have none of the three keys and must still load: a missing
key means `null`, or no closed accounts. The two entries of a transfer in such a file are
then two unrelated entries.

`load` raises `LedgerFormatError` if `"reverses"` or `"transfer"` is neither `null` nor the
id (an `int`, not a boolean) of another transaction in the file, if `"transfer"` links are
not mutual (when A names B, B must name A), if two entries reverse the same transaction, or
if `"closed"` is not a list of names of accounts in the file.

Keep all previous behaviour working. Hidden tests cover the three parts and re-run the
previous steps' tests.

---
*Note:* this request continues work on an existing codebase. The previous request(s) have already been worked on by another developer; their changes are in the repository as you find it. Review the code before extending it.

For reference, these were the previous requests, in order:

Request 1:

> You are working in the `ledger` repository at `/app` (read `README.md` first).
>
> Implement the `Ledger` class in `ledger/core.py`. The skeleton currently raises
> `NotImplementedError`. Required behaviour:
>
> - `Ledger()` starts empty.
> - `record(account, amount, kind, memo="") -> Transaction` appends an entry and returns it.
>   - `account` must be a `str` that is neither empty nor whitespace-only (`"   "` is
>     rejected), otherwise `ValueError`.
>   - `kind` must be `"credit"` or `"debit"`, otherwise `ValueError`.
>   - `amount` may be an `int`, `str` or `Decimal` and is stored as a `Decimal` (exact, never
>     via `float`). Zero, negative, non-finite or unparsable amounts raise `ValueError`.
>     Booleans are not valid amounts.
>   - Transaction ids start at 1 and increase by 1 per recorded transaction, across all accounts.
>   - A debit that exceeds the account's current balance raises `InsufficientFunds` and
>     records nothing. Define `InsufficientFunds` in `ledger/errors.py` as a subclass of
>     `LedgerError`.
> - `balance(account) -> Decimal` is credits minus debits; unknown accounts have balance `0`.
> - `history(account, limit=None) -> list[Transaction]` returns that account's transactions in
>   recording order; with an integer `limit`, only the most recent `limit` entries.
> - `accounts() -> list[str]` returns the sorted account names that have transactions.
>
> Keep the visible tests in `tests/` passing and add your own tests if you like. Hidden tests
> import `ledger` from `/app` and exercise exactly the behaviour above.

Request 2:

> The `ledger` package at `/app` now needs multi-currency support. Existing behaviour must keep
> working: an account that is never given a currency is in `"USD"`.
>
> Changes:
>
> 1. `Transaction` gains a `currency: str = "USD"` field (ISO-4217 style code).
> 2. Every account has exactly one currency, fixed when it is first used.
>    - `Ledger.open_account(name, currency="USD") -> str` registers an account and returns
>      its currency. Opening an existing account with a different currency raises
>      `CurrencyMismatch` (new, subclass of `LedgerError` in `ledger/errors.py`).
>    - `record(...)` accepts an optional keyword `currency=None`. If the account is unknown
>      it is opened with that currency (or `"USD"`). If it is known and `currency` is given
>      but differs from the account currency, raise `CurrencyMismatch` and record nothing.
>      Recorded transactions carry the account's currency.
>    - `account_currency(name) -> str`; unknown account raises `KeyError`.
>    - Currency codes must be exactly three uppercase ASCII letters, otherwise `ValueError`.
>    - `accounts()` now lists every known account, including ones opened without transactions.
> 3. Exchange rates.
>    - `set_rate(base, quote, rate)` stores how many `quote` units one `base` unit buys. The
>      rate must be a positive number (same validation as amounts); `base == quote` raises
>      `ValueError`.
>    - `rate(base, quote) -> Decimal` returns `1` when the codes are equal, the stored rate,
>      or the inverse of the stored opposite direction. Otherwise raise `UnknownRate`
>      (new, subclass of `LedgerError`).
>    - `convert(amount, base, quote) -> Decimal` returns `amount * rate` rounded to two
>      decimal places with `ROUND_HALF_EVEN`.
> 4. `transfer(src, dst, amount, memo="") -> tuple[Transaction, Transaction]` debits `amount`
>    from `src` (in `src`'s currency) and credits the converted amount to `dst`. If `dst`
>    is unknown it is opened in `src`'s currency. The operation is atomic: if the debit would
>    overdraw `src` or the rate is unknown, raise the corresponding error and record nothing.
> 5. `report() -> dict[str, dict]` maps each known account (sorted) to
>    `{"currency": str, "balance": Decimal, "transactions": int}`.
>
> Hidden tests cover this step and re-run the previous step's tests.

Request 3:

> Two requests for the `ledger` package at `/app`:
>
> **A. Persistence.** Add JSON save/load that round-trips a ledger exactly.
>
> - `Ledger.save(path)` writes a plain JSON document (`path` is a `str` or `pathlib.Path`)
>   with exactly this layout (key order is free):
>
>   ```json
>   {"version": 1,
>    "next_id": 4,
>    "accounts": {"cash": "USD", "savings": "EUR"},
>    "rates": [["EUR", "USD", "1.10"]],
>    "transactions": [{"id": 1, "account": "cash", "amount": "10.50", "kind": "credit",
>                      "memo": "", "timestamp": "2024-01-01T00:00:00+00:00", "currency": "USD"}]}
>   ```
>
>   `version` is the integer `1`; `next_id` is the id the next recorded transaction will get;
>   `accounts` maps every known account (including ones opened without transactions) to its
>   currency code; `rates` lists `[base, quote, rate]` triples; `transactions` are in recording
>   order. Amounts and rates are serialised as strings so `Decimal` values survive exactly;
>   timestamps as ISO-8601 strings with timezone.
> - `Ledger.load(path) -> Ledger` (classmethod) restores transactions (same ids, accounts,
>   amounts, kinds, memos, timestamps, currencies), account currencies (including accounts
>   opened without transactions), exchange rates, and the id counter, so that the next
>   recorded transaction continues the sequence.
> - A file that is not valid JSON, is not an object, has a missing or unsupported
>   `"version"`, or has missing or ill-typed fields raises `LedgerFormatError` (new, subclass
>   of `LedgerError` in `ledger/errors.py`). Ill-typed means any deviation from the layout
>   above: e.g. `"accounts"` that is not an object (an empty list is *not* accepted), a
>   non-integer `"next_id"`, a transaction missing a field, or an unparsable amount. Never leak `KeyError`, `TypeError`,
>   `json.JSONDecodeError` or `decimal.InvalidOperation` to the caller. A missing file still
>   raises `FileNotFoundError`.
>
> **B. Bug fix.** `history(account, limit=0)` currently returns the whole history; it must
> return `[]`. Additionally `limit` must be `None` or a non-negative `int` (booleans are not
> ints here); anything else raises `ValueError`.
>
> Keep all previous behaviour working. Hidden tests cover both requests and re-run the
> previous steps' tests.
