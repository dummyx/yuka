# gridcalc

A small spreadsheet engine: a `Sheet` of cells addressed like `A1`, holding numbers, text or
formulas (`=SUM(A1:A3)*2`). It is the calculation core of an internal reporting tool.

Layout:

- `gridcalc/errors.py` – exceptions raised by the API (`InvalidReference`, `FormulaSyntaxError`)
- `gridcalc/values.py` – `CellError`, the error *value* a cell can hold (`#DIV/0!`, ...)
- `gridcalc/sheet.py` – `Sheet` (public API)
- `tests/` – visible unit tests (`python -m pytest -q tests`)

Conventions: stdlib only (no third-party dependencies); add modules under `gridcalc/` as the
code grows. Keep the package importable as `gridcalc` from the repository root.
