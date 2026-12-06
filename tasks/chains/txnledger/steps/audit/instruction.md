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
