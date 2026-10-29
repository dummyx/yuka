# ledger

A small in-memory transaction ledger used by an internal billing tool.

Layout:

- `ledger/models.py` – `Transaction` record
- `ledger/errors.py` – exception hierarchy (`LedgerError` is the base class)
- `ledger/core.py` – the `Ledger` class (public API)
- `tests/` – visible unit tests (`python -m pytest -q tests`)

Conventions: amounts are `decimal.Decimal`, never floats. Keep the package importable as
`ledger` from the repository root. Do not add third-party dependencies.
