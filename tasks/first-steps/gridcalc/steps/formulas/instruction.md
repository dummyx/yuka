You are working in the `gridcalc` repository at `/app` (read `README.md` first).

Implement the sheet and its formula language. `gridcalc/sheet.py` is a skeleton that raises
`NotImplementedError`; `gridcalc/errors.py` and `gridcalc/values.py` are complete. Add modules
under `gridcalc/` as you see fit. Required behaviour:

**References.** A cell reference is one or two column letters (`A`–`ZZ`) followed by a row
number `1`–`9999` without leading zeros: `A1`, `c12`, `ZZ9999`. Letters are case-insensitive;
the canonical form is upper case. Anything else passed as a reference to a `Sheet` method
(`"A0"`, `"A01"`, `"AAA1"`, `"A10000"`, `"1A"`, `" A1"`, `""`, a non-string) raises
`InvalidReference`.

**`Sheet` API.**

- `set(ref, raw)`: `raw` is an `int` or `float` (a number), a `str`, or `None`. A string that
  starts with `=` is a formula; any other non-empty string is text. `None` and `""` clear the
  cell. A `bool` or any other type raises `TypeError`. A formula that cannot be parsed raises
  `FormulaSyntaxError` and leaves the cell as it was.
- `raw(ref)` returns exactly what was set (`None` for an empty cell).
- `get(ref)` returns the cell's value: the number or text itself, `None` for an empty cell,
  and for a formula its result: a number, text, `True`/`False`, `None` or a `CellError`.
- `cells()` returns the canonical references of all non-empty cells, ordered by row and then
  by column (`["A1", "B1", "A2"]`).

**Formula syntax** (after the leading `=`; spaces and tabs between tokens are ignored):

- numbers `12`, `3.5` (digits, optionally a dot and more digits; no sign, no exponent);
- text literals in double quotes, a quote inside written twice: `"say ""hi"""`;
- `TRUE` and `FALSE` (case-insensitive);
- cell references (case-insensitive);
- function calls `NAME(arg, ...)`, names case-insensitive, zero or more arguments; an argument
  is an expression or a range `A1:B2`. Ranges are allowed only as function arguments;
- parentheses, unary `-` and `+`, and the binary operators, from lowest to highest precedence,
  all left-associative: comparisons `=` `<>` `<` `<=` `>` `>=`; text concatenation `&`;
  `+` `-`; `*` `/`. Unary minus binds tighter than any binary operator (`=-2*3` is `-6`).

Everything else is a syntax error (`=`, `=1+`, `=(1`, `=1 2`, `=A1:A2`, `=SUM(A1:)`, `=1.`,
`=.5`, `='a'`, `=AAA1`, `=A0`). An unknown function name is *not* a syntax error.

**Evaluation.** Errors are values, never exceptions: `CellError("#DIV/0!")`,
`CellError("#VALUE!")`, `CellError("#NAME?")`.

- A reference evaluates to that cell's value (`None` if it is empty); a cell that holds a
  formula is evaluated in turn. Circular references are out of scope for now.
- Arithmetic (`+ - * /`, unary `-` and `+`) works on numbers with Python semantics (`/` is true
  division: `=7/2` is `3.5`). As an operand, `TRUE` counts as `1`, `FALSE` and an empty cell as
  `0`, and text gives `#VALUE!`. Division by zero gives `#DIV/0!`.
- `&` joins the text forms of its operands: text as it is, `TRUE`/`FALSE`, `""` for an empty
  cell, integers as `str(n)`, floats as `repr(x)` unless they are whole, which print like
  integers (`=10/4 & "x"` is `"2.5x"`, `=6/3 & "x"` is `"2x"`).
- Comparisons yield `True`/`False`. Two numbers (booleans count as numbers) compare
  numerically; two texts compare case-insensitively. An empty cell counts as `0` against a
  number and as `""` against text; two empty cells are equal. A number against text: `=` is
  `False`, `<>` is `True`, the four ordering operators give `#VALUE!`.
- If an operand of an operator is an error value, the result is that error (the left
  operand's if both are).
- Functions:
  - `SUM`, `MIN`, `MAX`, `COUNT`, `AVERAGE` take any number of arguments. Each range argument
    contributes the numbers in its cells; text, booleans and empty cells in a range are
    skipped. Every other argument is an expression and contributes one number, coerced like
    an arithmetic operand (so text gives `#VALUE!`). `SUM` adds the numbers, `MIN`/`MAX` give
    the smallest/largest, `COUNT` how many there are, `AVERAGE` their mean. With no numbers,
    `SUM`, `MIN`, `MAX` and `COUNT` give `0` and `AVERAGE` gives `#DIV/0!`. An error value in
    any argument or range cell is the result (the first one, in argument order).
  - `IF(condition, a, b)` evaluates the condition like an arithmetic operand (non-zero is
    true; text gives `#VALUE!`; an error is the result) and then evaluates and returns only
    the chosen branch, so an error in the other branch does not matter. Anything but exactly
    three expression arguments gives `#VALUE!`.
  - Any other function name gives `#NAME?`.

Keep the visible tests in `tests/` passing and add your own tests if you like. Hidden tests
import `gridcalc` from `/app` and exercise exactly the behaviour above.
