The reporting tool now loads sheets with thousands of formulas, and `gridcalc` (at `/app`)
recomputes a formula every time its value is read. Users have also managed to enter circular
references. Three requests:

**A. Values are kept.** Formulas are evaluated when cells are set, never by `get`.
`Sheet.evaluations` is an `int` attribute, `0` for a new sheet, that counts formula
evaluations. One `set(ref, raw)` performs exactly these evaluations:

- the cell `ref` itself, once, if it now holds a formula (also when it held the same formula
  before);
- every other formula cell with at least one direct precedent whose value changed during this
  update: once, and only after all of its precedents have their final values.

The order matters when a cell can be reached from `ref` along paths of different lengths. With
`B1` = `=A1+1`, `C1` = `=B1*2` and `D1` = `=A1+C1`, changing `A1` evaluates `B1`, then `C1`,
then `D1`: `D1` reads `A1` directly, but it is evaluated once, after `C1` has its new value,
not as soon as `A1` has changed.

Nothing else is evaluated: not cells that do not depend on `ref`, and not cells downstream of
a cell whose value came out the same. With `B1` = `=A1>0` and `C1` = `=IF(B1, 1, 2)`, changing
`A1` from `5` to `7` evaluates `B1` only. A value has changed when its type or its value
differs: `2` to `2.0` is a change, `"a"` to `"a"` is not, and error values are equal when their
codes are. An empty cell has the value `None`. Dependency chains thousands of cells long must
work (no `RecursionError`).

**B. Dependencies and cycles.**

- `precedents(ref) -> list[str]`: the cells the formula in `ref` refers to directly: every
  reference and every cell of every range in the formula text, whether or not evaluation
  reaches it (both branches of an `IF`), empty cells included, without duplicates, as
  canonical references ordered by row and then by column. `[]` for a cell without a formula.
- `dependents(ref) -> list[str]`: the cells whose formulas refer to `ref` directly, in the
  same form and order. Both raise `InvalidReference` like the other methods.
- A cell that is part of a reference cycle (`A1` = `=A1`; or `A1` = `=B1` with `B1` =
  `=SUM(A1:A3)`), and every cell that depends on such a cell directly or indirectly, has the
  value `CellError("#CYCLE!")`. Cycles are judged by `precedents`, that is by the formula
  text: `=IF(TRUE, 1, A1)` in `A1` is a cycle. `set` never raises because of a cycle, and
  when a later `set` breaks the cycle the cells get their normal values again. (`evaluations`
  is not checked for updates in which a cell is, becomes or stops being `#CYCLE!`.)

**C. Change notification.**

- `on_change(callback)` registers a callback; several may be registered and are called in
  registration order. After every `set` that changed the value of at least one cell, each
  callback is called once with a `dict` `{ref: (old_value, new_value)}` containing every cell
  whose value changed in that update (the cell that was set, recalculated formulas, cells
  turning into or out of `#CYCLE!`) and no others. Keys are canonical references. When no
  value changed there is no call.

Keep all previous behaviour working. Hidden tests cover the three requests and re-run the
previous step's tests.
