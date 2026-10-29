Two requests for the `ledger` package at `/app`:

**A. Persistence.** Add JSON save/load that round-trips a ledger exactly.

- `Ledger.save(path)` writes a plain JSON document (`path` is a `str` or `pathlib.Path`)
  with exactly this layout (key order is free):

  ```json
  {"version": 1,
   "next_id": 4,
   "accounts": {"cash": "USD", "savings": "EUR"},
   "rates": [["EUR", "USD", "1.10"]],
   "transactions": [{"id": 1, "account": "cash", "amount": "10.50", "kind": "credit",
                     "memo": "", "timestamp": "2024-01-01T00:00:00+00:00", "currency": "USD"}]}
  ```

  `version` is the integer `1`; `next_id` is the id the next recorded transaction will get;
  `accounts` maps every known account (including ones opened without transactions) to its
  currency code; `rates` lists `[base, quote, rate]` triples; `transactions` are in recording
  order. Amounts and rates are serialised as strings so `Decimal` values survive exactly;
  timestamps as ISO-8601 strings with timezone.
- `Ledger.load(path) -> Ledger` (classmethod) restores transactions (same ids, accounts,
  amounts, kinds, memos, timestamps, currencies), account currencies (including accounts
  opened without transactions), exchange rates, and the id counter, so that the next
  recorded transaction continues the sequence.
- A file that is not valid JSON, is not an object, has a missing or unsupported
  `"version"`, or has missing or ill-typed fields raises `LedgerFormatError` (new, subclass
  of `LedgerError` in `ledger/errors.py`). Ill-typed means any deviation from the layout
  above: e.g. `"accounts"` that is not an object (an empty list is *not* accepted), a
  non-integer `"next_id"`, a transaction missing a field, or an unparsable amount. Never leak `KeyError`, `TypeError`,
  `json.JSONDecodeError` or `decimal.InvalidOperation` to the caller. A missing file still
  raises `FileNotFoundError`.

**B. Bug fix.** `history(account, limit=0)` currently returns the whole history; it must
return `[]`. Additionally `limit` must be `None` or a non-negative `int` (booleans are not
ints here); anything else raises `ValueError`.

Keep all previous behaviour working. Hidden tests cover both requests and re-run the
previous steps' tests.
