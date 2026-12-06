Two requests for the `gridcalc` package at `/app`:

**A. Inserting and deleting rows and columns.** Four new `Sheet` methods:

- `insert_rows(before, count=1)`: `count` empty rows appear above row `before`; the cells of
  row `before` and of all rows below it move down by `count`.
- `delete_rows(first, count=1)`: rows `first` to `first + count - 1` and their cells are
  removed; the cells below move up by `count`.
- `insert_cols(before, count=1)` and `delete_cols(first, count=1)`: the same for columns. The
  column is given by its letters (`"C"`, case-insensitive) and cells move right or left.

A row is an `int` from `1` to `9999`, a column one or two letters, `count` an `int` of at
least `1`; anything else raises `ValueError`. An insertion that would push a non-empty cell
beyond row `9999` or column `ZZ` raises `ValueError` and changes nothing. A deletion may reach
beyond the edge of the grid.

Formulas keep referring to the same cells:

- Every formula in the sheet is rewritten so that each reference follows its cell to the new
  position, and `raw()` returns the rewritten text. Only references change. A reference that
  has to change is replaced by its canonical upper-case form; everything else in the formula
  text is kept character for character: spacing, the spelling of function names, text
  literals (the literal `"A3"` is not a reference) and references that stay where they are.
  With `=sum( a1:a3 ) & "A3" & a1` in `B1`, `insert_rows(2)` makes it
  `=sum( A1:A4 ) & "A3" & a1`.
- A reference to a deleted cell becomes `#REF!` in the formula text: `=A1+B2` is `=A1+#REF!`
  after `delete_rows(2)`. From now on `#REF!` (upper case) is valid formula syntax wherever a
  reference or a range may stand, also in formulas passed to `set`. It evaluates to
  `CellError("#REF!")`, an error value like the others, and it is no precedent.
- A range keeps covering the same cells. Rows or columns inserted between its first and last
  row or column widen it (`A2:A4` is `A2:A5` after `insert_rows(3)` or `insert_rows(4)`, and
  `A3:A5` after `insert_rows(2)`); a deletion that removes part of it shrinks it to what
  remains, also when a corner cell is among the deleted ones (`A2:A4` is `A2:A3` after
  `delete_rows(2)`); a range whose cells are all deleted becomes `#REF!`. A rewritten range is
  written with its top-left corner first.
- A single-cell reference that would move beyond the grid becomes `#REF!`.
- Afterwards every value is up to date and `get`, `raw`, `cells`, `precedents` and
  `dependents` describe the new layout; later `set` calls behave as specified before
  (evaluation counts and change notifications included). The four methods themselves do not
  call `on_change` callbacks and may add any amount to `evaluations`.

**B. Bug fix.** `=SUM(B2:A1)` gives `0`: a range is only understood when its top-left corner
comes first. A range may name any two opposite corners in either order: `B2:A1`, `A2:B1` and
`B1:A2` all mean the rectangle `A1:B2`, for functions, for `precedents`/`dependents` and for
cycles. `raw()` keeps such a range as it was written until a row or column edit has to
rewrite it.

Keep all previous behaviour working. Hidden tests cover both requests and re-run the previous
steps' tests.
