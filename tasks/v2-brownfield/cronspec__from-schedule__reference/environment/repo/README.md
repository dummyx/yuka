# cronspec

A small library for five-field cron expressions, used by an internal job scheduler.

Layout:

- `cronspec/errors.py` – exception hierarchy (`CronError` is the base class)
- `cronspec/fields.py` – parsing of single cron fields into sets of allowed values
- `cronspec/expr.py` – the `CronExpr` class (public API)
- `tests/` – visible unit tests (`python -m pytest -q tests`)

Conventions: stdlib only (no third-party dependencies). Keep the package importable as
`cronspec` from the repository root. Times are `datetime.datetime` objects; the library never
reads the system clock or the system time zone.
