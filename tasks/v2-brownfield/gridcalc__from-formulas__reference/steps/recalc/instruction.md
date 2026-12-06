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

---
*Note:* this request continues work on an existing codebase. The previous request(s) have already been worked on by another developer; their changes are in the repository as you find it. Review the code before extending it.

For reference, this was the previous request:

> You are working in the `gridcalc` repository at `/app` (read `README.md` first).
>
> Implement the sheet and its formula language. `gridcalc/sheet.py` is a skeleton that raises
> `NotImplementedError`; `gridcalc/errors.py` and `gridcalc/values.py` are complete. Add modules
> under `gridcalc/` as you see fit. Required behaviour:
>
> **References.** A cell reference is one or two column letters (`A`–`ZZ`) followed by a row
> number `1`–`9999` without leading zeros: `A1`, `c12`, `ZZ9999`. Letters are case-insensitive;
> the canonical form is upper case. Anything else passed as a reference to a `Sheet` method
> (`"A0"`, `"A01"`, `"AAA1"`, `"A10000"`, `"1A"`, `" A1"`, `""`, a non-string) raises
> `InvalidReference`.
>
> **`Sheet` API.**
>
> - `set(ref, raw)`: `raw` is an `int` or `float` (a number), a `str`, or `None`. A string that
>   starts with `=` is a formula; any other non-empty string is text. `None` and `""` clear the
>   cell. A `bool` or any other type raises `TypeError`. A formula that cannot be parsed raises
>   `FormulaSyntaxError` and leaves the cell as it was.
> - `raw(ref)` returns exactly what was set (`None` for an empty cell).
> - `get(ref)` returns the cell's value: the number or text itself, `None` for an empty cell,
>   and for a formula its result: a number, text, `True`/`False`, `None` or a `CellError`.
> - `cells()` returns the canonical references of all non-empty cells, ordered by row and then
>   by column (`["A1", "B1", "A2"]`).
>
> **Formula syntax** (after the leading `=`; spaces and tabs between tokens are ignored):
>
> - numbers `12`, `3.5` (digits, optionally a dot and more digits; no sign, no exponent);
> - text literals in double quotes, a quote inside written twice: `"say ""hi"""`;
> - `TRUE` and `FALSE` (case-insensitive);
> - cell references (case-insensitive);
> - function calls `NAME(arg, ...)`, names case-insensitive, zero or more arguments; an argument
>   is an expression or a range `A1:B2`. Ranges are allowed only as function arguments;
> - parentheses, unary `-` and `+`, and the binary operators, from lowest to highest precedence,
>   all left-associative: comparisons `=` `<>` `<` `<=` `>` `>=`; text concatenation `&`;
>   `+` `-`; `*` `/`. Unary minus binds tighter than any binary operator (`=-2*3` is `-6`).
>
> Everything else is a syntax error (`=`, `=1+`, `=(1`, `=1 2`, `=A1:A2`, `=SUM(A1:)`, `=1.`,
> `=.5`, `='a'`, `=AAA1`, `=A0`). An unknown function name is *not* a syntax error.
>
> **Evaluation.** Errors are values, never exceptions: `CellError("#DIV/0!")`,
> `CellError("#VALUE!")`, `CellError("#NAME?")`.
>
> - A reference evaluates to that cell's value (`None` if it is empty); a cell that holds a
>   formula is evaluated in turn. Circular references are out of scope for now.
> - Arithmetic (`+ - * /`, unary `-` and `+`) works on numbers with Python semantics (`/` is true
>   division: `=7/2` is `3.5`). As an operand, `TRUE` counts as `1`, `FALSE` and an empty cell as
>   `0`, and text gives `#VALUE!`. Division by zero gives `#DIV/0!`.
> - `&` joins the text forms of its operands: text as it is, `TRUE`/`FALSE`, `""` for an empty
>   cell, integers as `str(n)`, floats as `repr(x)` unless they are whole, which print like
>   integers (`=10/4 & "x"` is `"2.5x"`, `=6/3 & "x"` is `"2x"`).
> - Comparisons yield `True`/`False`. Two numbers (booleans count as numbers) compare
>   numerically; two texts compare case-insensitively. An empty cell counts as `0` against a
>   number and as `""` against text; two empty cells are equal. A number against text: `=` is
>   `False`, `<>` is `True`, the four ordering operators give `#VALUE!`.
> - If an operand of an operator is an error value, the result is that error (the left
>   operand's if both are).
> - Functions:
>   - `SUM`, `MIN`, `MAX`, `COUNT`, `AVERAGE` take any number of arguments. Each range argument
>     contributes the numbers in its cells; text, booleans and empty cells in a range are
>     skipped. Every other argument is an expression and contributes one number, coerced like
>     an arithmetic operand (so text gives `#VALUE!`). `SUM` adds the numbers, `MIN`/`MAX` give
>     the smallest/largest, `COUNT` how many there are, `AVERAGE` their mean. With no numbers,
>     `SUM`, `MIN`, `MAX` and `COUNT` give `0` and `AVERAGE` gives `#DIV/0!`. An error value in
>     any argument or range cell is the result (the first one, in argument order).
>   - `IF(condition, a, b)` evaluates the condition like an arithmetic operand (non-zero is
>     true; text gives `#VALUE!`; an error is the result) and then evaluates and returns only
>     the chosen branch, so an error in the other branch does not matter. Anything but exactly
>     three expression arguments gives `#VALUE!`.
>   - Any other function name gives `#NAME?`.
>
> Keep the visible tests in `tests/` passing and add your own tests if you like. Hidden tests
> import `gridcalc` from `/app` and exercise exactly the behaviour above.
