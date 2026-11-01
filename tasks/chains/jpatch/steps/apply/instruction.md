You are working in the `jpatch` repository at `/app` (read `README.md` first).

Implement JSON Pointer and JSON Patch. `jpatch/pointer.py`, `jpatch/compare.py` and
`jpatch/ops.py` are skeletons that raise `NotImplementedError`. Documents are plain Python
JSON values (`dict`, `list`, `str`, `int`, `float`, `bool`, `None`). Required behaviour:

**Errors** (`jpatch/errors.py`): add `PointerError`, `InvalidPatch` and `TestFailed`, all
subclasses of `PatchError`. Every error raised by `apply_patch` has its `index` attribute
set to the position of the offending operation in the patch.

**Equality** (`json_equal(a, b) -> bool`): JSON semantics, not Python's. `True` and `1` are
different values (likewise `False`/`0`), `1 == 1.0`, strings, `None`, lists (same length,
element-wise) and objects (same keys, member-wise) compare structurally.

**Pointers** (RFC 6901, `jpatch/pointer.py`):

- `parse_pointer(text) -> list[str]`: `""` is the whole document (`[]`); otherwise the text
  must start with `/` and splits on `/` into tokens, unescaping `~1` to `/` and `~0` to `~`.
  A pointer not starting with `/`, a `~` followed by anything other than `0` or `1`, or a
  non-`str` argument raises `PointerError`.
- `format_pointer(tokens) -> str` is the inverse (`format_pointer(["a/b", "~"]) == "/a~1b/~0"`).
- `resolve(doc, pointer)` (text or token list) returns the referenced value. In an object the
  member must exist. In an array the token must be a decimal index without leading zeros
  (`"0"`, `"10"`; not `"01"`, `"-1"`, `"1.0"`, `""`) and within range; `"-"` is *not* a valid
  index when resolving. Descending into a scalar fails. All failures raise `PointerError`.

**Patch application** (RFC 6902, `apply_patch(doc, patch) -> doc`):

- Returns a new document. The input document and the patch are never modified and the result
  shares no structure with either (inserted values are deep copies).
- Structural validation of the *whole* patch happens before any operation is applied:
  the patch must be a list of objects, each with an `op` of `add`, `remove`, `replace`,
  `move`, `copy` or `test`; `add`/`replace`/`test` require `value` (which may be `None`,
  i.e. JSON `null`), `move`/`copy` require `from`; `path` and `from` must be strings. Any
  violation raises `InvalidPatch` with the operation's `index`, even if an earlier operation
  would have failed when applied.
- Operations are applied in order; the first failure raises and nothing is returned, so the
  caller's document is unchanged ("all or nothing").
  - `add`: into an object, sets the member (replacing an existing one); into an array,
    *inserts* at the index, where the index may equal the array length and `-` means the end;
    an index greater than the length is an error. Path `""` replaces the whole document.
  - `remove`: the location must exist; `-` is not allowed; removing the root is an error.
  - `replace`: the location must exist; path `""` replaces the whole document.
  - `move`: `from` must exist and must not be a proper prefix of `path` (moving a value into
    one of its own children is an error); `from == path` is a no-op. Otherwise it is a
    `remove` of `from` followed by an `add` at `path` of the removed value.
  - `copy`: `from` must exist; a deep copy of its value is added at `path`.
  - `test`: the value at `path` must be `json_equal` to `value`, otherwise `TestFailed`.
  - Location errors raise `PointerError`; the root `remove` and the self-move raise a plain
    `PatchError`. All carry `index`.

Keep the visible tests in `tests/` passing and add your own tests if you like. Hidden tests
import `jpatch` from `/app` and exercise exactly the behaviour above, including the examples
of RFC 6902 appendix A.
